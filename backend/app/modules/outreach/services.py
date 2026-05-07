"""Campaign orchestration, template rendering, and campaign CRUD with approval gate.

Handles:
- Campaign submission for approval via Phase 0 generic approval engine
- Campaign sendability checks (draft/approved/paused guards)
- Campaign sender task orchestration
- Template rendering via EmailTemplateEngine
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services.approval_service import submit_for_approval
from app.modules.outreach.models import (
    OutCampaign,
    OutCampaignVariant,
    OutEmailAccount,
    OutSendLog,
)
from app.modules.outreach.gmail_service import (
    GmailService,
    EmailTemplateEngine,
    RateLimitExceeded,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Campaign approval
# ---------------------------------------------------------------------------

async def submit_campaign_for_approval(
    db: AsyncSession,
    campaign_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Submit a campaign for approval via the Phase 0 generic approval engine.

    Preconditions:
    - Campaign must be in "draft" status.
    - An approval chain for entity_type="campaign" must be configured for the org.

    Flow:
    1. Load campaign, verify status = "draft"
    2. Call approval_service.submit_for_approval(company_id, "campaign", campaign.id, user.id)
    3. If approval chain exists: set campaign.status = "pending_approval"
    4. If no approval chain configured: auto-approve, set status = "approved"
    """
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise ValueError("Campaign not found")
    if campaign.status != "draft":
        raise ValueError(
            f"Campaign must be in draft status to submit for approval (current: {campaign.status})"
        )

    instance = await submit_for_approval(
        db,
        company_id=campaign.org_node_id,
        entity_type="campaign",
        entity_id=campaign.id,
        submitted_by=user_id,
    )

    if instance:
        campaign.status = "pending_approval"
        campaign.requires_approval = True
        await db.commit()
        return {
            "approval_instance_id": instance.id,
            "status": "pending_approval",
            "message": "Campaign submitted for approval",
        }
    else:
        campaign.status = "approved"
        campaign.approved_at = datetime.now(timezone.utc)
        campaign.approved_by = user_id
        await db.commit()
        return {
            "approval_instance_id": None,
            "status": "approved",
            "message": "No approval chain configured; campaign auto-approved",
        }


async def check_campaign_sendable(
    db: AsyncSession,
    campaign_id: uuid.UUID,
) -> bool:
    """Check if a campaign can be sent. Called by POST /campaigns/{id}/send.

    A campaign can be sent if:
    - status is "draft" (and requires_approval is False, i.e., no chain configured)
    - status is "approved" (approval chain completed)
    - status is "paused" (resuming)

    Cannot send if status is "pending_approval" or "rejected".
    """
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        return False

    if campaign.status in ("pending_approval", "rejected"):
        return False

    if campaign.requires_approval and campaign.status != "approved":
        return False

    return campaign.status in ("draft", "approved", "paused")


# ---------------------------------------------------------------------------
# Campaign sender task
# ---------------------------------------------------------------------------

async def campaign_sender(db: AsyncSession, campaign_id: uuid.UUID) -> None:
    """Background task that iterates through campaign recipients and sends emails.

    Respects:
    - Rate limits (10/hr, daily limit per account)
    - send_delay_seconds between sends
    - skip_weekends flag
    - Campaign paused/stopped status (checked each iteration)
    - A/B variant assignment (round-robin by weight)
    """
    result = await db.execute(
        select(OutCampaign)
        .where(OutCampaign.id == campaign_id)
        .options(
            selectinload(OutCampaign.variants),
            selectinload(OutCampaign.followup_rules),
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        logger.error("Campaign %s not found for sending", campaign_id)
        return

    if not campaign.sender_email_id:
        campaign.status = "failed"
        campaign.last_error = "No sender email account configured"
        await db.commit()
        return

    acct_result = await db.execute(
        select(OutEmailAccount).where(OutEmailAccount.id == campaign.sender_email_id)
    )
    account = acct_result.scalar_one_or_none()
    if not account or not account.is_active:
        campaign.status = "failed"
        campaign.last_error = "Sender email account inactive or not found"
        await db.commit()
        return

    campaign.status = "sending"
    campaign.started_at = datetime.now(timezone.utc)
    await db.commit()

    gmail = GmailService(db, account)
    template_engine = EmailTemplateEngine()

    recipients = campaign.recipient_list or []
    if campaign.target_contact_ids:
        from app.modules.outreach._contact_helpers import resolve_contacts
        resolved = await resolve_contacts(db, campaign.target_contact_ids)
        recipients.extend(resolved)

    campaign.total_recipients = len(recipients)
    await db.commit()

    variants = list(campaign.variants) if campaign.is_ab_test and campaign.variants else []
    variant_index = 0

    for i, recipient in enumerate(recipients):
        # Check campaign status each iteration
        await db.refresh(campaign)
        if campaign.status in ("paused", "paused_daily_limit"):
            logger.info("Campaign %s paused at recipient %d/%d", campaign_id, i, len(recipients))
            return

        # Skip weekends if configured
        if campaign.skip_weekends and datetime.now(timezone.utc).weekday() >= 5:
            campaign.status = "paused"
            campaign.last_error = "Paused: weekend skip enabled"
            await db.commit()
            return

        email = recipient.get("email", "")
        name = recipient.get("name", "")
        company = recipient.get("company", "")
        if not email:
            continue

        # Select variant for A/B test
        variant = None
        if variants:
            variant = variants[variant_index % len(variants)]
            variant_index += 1

        subject_tpl = variant.subject_template if variant else campaign.subject_template
        body_tpl = variant.body_template if variant else campaign.body_template

        first_name = name.split()[0] if name else ""
        last_name = " ".join(name.split()[1:]) if name and len(name.split()) > 1 else ""
        variables = {
            "first_name": first_name,
            "last_name": last_name,
            "company_name": company,
            "your_name": account.display_name or account.email.split("@")[0],
        }

        subject = template_engine.substitute_variables(subject_tpl, variables)
        body = template_engine.substitute_variables(body_tpl, variables)

        html_body = body
        if not body.strip().startswith("<"):
            html_body = f"<html><body><p>{body.replace(chr(10), '<br>')}</p></body></html>"

        try:
            send_result = await gmail.send_email(
                to_email=email,
                subject=subject,
                body=html_body,
                from_email=account.email,
                is_html=True,
            )
        except RateLimitExceeded as e:
            logger.warning("Rate limit during campaign %s: %s", campaign_id, e)
            campaign.status = "paused_daily_limit"
            campaign.last_error = str(e)
            await db.commit()
            return

        contact_id = recipient.get("contact_id")
        send_log = OutSendLog(
            campaign_id=campaign.id,
            contact_id=uuid.UUID(contact_id) if contact_id else None,
            variant_id=variant.id if variant else None,
            variant_name=variant.variant_name if variant else None,
            recipient_email=email,
            recipient_name=name or None,
            subject=subject,
            body=body,
            channel="email",
            status="sent" if send_result.get("success") else "failed",
            sent_at=datetime.now(timezone.utc) if send_result.get("success") else None,
            message_id=send_result.get("message_id"),
            thread_id=send_result.get("thread_id"),
            error_message=send_result.get("error"),
        )
        db.add(send_log)

        if send_result.get("success"):
            campaign.total_sent = (campaign.total_sent or 0) + 1
            if variant:
                variant.total_sent = (variant.total_sent or 0) + 1
        else:
            campaign.total_failed = (campaign.total_failed or 0) + 1

        await db.commit()

        if campaign.send_delay_seconds > 0:
            await asyncio.sleep(campaign.send_delay_seconds)

    campaign.status = "completed"
    campaign.completed_at = datetime.now(timezone.utc)
    await db.commit()
    logger.info("Campaign %s completed: %d sent, %d failed", campaign_id, campaign.total_sent, campaign.total_failed)
