"""Outreach module router. Mounted at /api/outreach/.

Covers: email accounts, campaigns, templates, sequences, inbox,
WhatsApp, enrichment, and tracking pixel/click endpoints.
"""

import asyncio
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_accessible_org_nodes, get_current_user, has_permission
from app.core.models.user import User
from app.modules.outreach.models import (
    MessageDirection,
    OutCampaign,
    OutCampaignVariant,
    OutEmailAccount,
    OutFollowupRule,
    OutReply,
    OutSendLog,
    OutSequence,
    OutSequenceEnrollment,
    OutSequenceStep,
    OutTemplate,
    OutWhatsAppMessage,
    OutWhatsAppSession,
)
from app.modules.outreach.schemas import (
    CampaignCreate,
    CampaignList,
    CampaignResponse,
    CampaignUpdate,
    CampaignVariantResponse,
    EmailAccountResponse,
    EnrichmentEnrichResponse,
    EnrichmentSearchRequest,
    EnrichmentSearchResponse,
    FollowupRuleResponse,
    InboxList,
    InboxSendRequest,
    InboxThread,
    InboxThreadResponse,
    ReplyResponse,
    SendLogResponse,
    SequenceCreate,
    SequenceDetailResponse,
    SequenceEnrollRequest,
    SequenceEnrollResponse,
    SequenceResponse,
    SequenceStepResponse,
    SequenceUpdate,
    TemplateCreate,
    TemplateResponse,
    TemplateUpdate,
    TemplateValidation,
    WhatsAppMessageResponse,
    WhatsAppSendRequest,
    WhatsAppStatusResponse,
)

router = APIRouter(prefix="/api/outreach", tags=["outreach"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _send_log_to_response(log: OutSendLog) -> SendLogResponse:
    return SendLogResponse(
        id=str(log.id),
        campaign_id=str(log.campaign_id) if log.campaign_id else None,
        sequence_id=str(log.sequence_id) if log.sequence_id else None,
        contact_id=str(log.contact_id) if log.contact_id else None,
        variant_id=str(log.variant_id) if log.variant_id else None,
        variant_name=log.variant_name,
        recipient_email=log.recipient_email,
        recipient_name=log.recipient_name,
        channel=log.channel,
        subject=log.subject,
        status=log.status,
        sent_at=log.sent_at,
        opened_at=log.opened_at,
        clicked_at=log.clicked_at,
        replied_at=log.replied_at,
        reply_classification=log.reply_classification,
        extracted_email=log.extracted_email,
        extracted_name=log.extracted_name,
        extracted_contacts=log.extracted_contacts,
        followup_step=log.followup_step,
        error_message=log.error_message,
        message_id=log.message_id,
        thread_id=log.thread_id,
        created_at=log.created_at,
    )


def _campaign_to_response(
    c: OutCampaign,
    include_variants: bool = False,
    include_followups: bool = False,
) -> CampaignResponse:
    variants = None
    if include_variants and c.variants:
        variants = [
            CampaignVariantResponse(
                id=str(v.id),
                variant_name=v.variant_name,
                subject_template=v.subject_template,
                body_template=v.body_template,
                weight=v.weight,
                hypothesis=v.hypothesis,
                total_sent=v.total_sent,
                total_opened=v.total_opened,
                total_clicked=v.total_clicked,
                total_replied=v.total_replied,
                total_bounced=v.total_bounced,
            )
            for v in c.variants
        ]

    followups = None
    if include_followups and c.followup_rules:
        followups = [
            FollowupRuleResponse(
                id=str(f.id),
                step_number=f.step_number,
                delay_days=f.delay_days,
                subject_template=f.subject_template,
                body_template=f.body_template,
                skip_if_replied=f.skip_if_replied,
            )
            for f in c.followup_rules
        ]

    return CampaignResponse(
        id=str(c.id),
        name=c.name,
        description=c.description,
        business_unit=c.business_unit,
        channel=c.channel,
        subject_template=c.subject_template,
        body_template=c.body_template,
        sender_email_id=str(c.sender_email_id) if c.sender_email_id else None,
        status=c.status,
        requires_approval=c.requires_approval,
        approval_status=c.approval_status,
        approved_by=str(c.approved_by) if c.approved_by else None,
        approved_at=c.approved_at,
        rejection_reason=c.rejection_reason,
        is_ab_test=c.is_ab_test,
        ab_test_metric=c.ab_test_metric,
        winning_variant=c.winning_variant,
        scheduled_at=c.scheduled_at,
        started_at=c.started_at,
        completed_at=c.completed_at,
        send_delay_seconds=c.send_delay_seconds,
        daily_send_limit=c.daily_send_limit,
        skip_weekends=c.skip_weekends,
        followup_enabled=c.followup_enabled,
        max_followups=c.max_followups,
        total_recipients=c.total_recipients,
        total_sent=c.total_sent,
        total_opened=c.total_opened,
        total_clicked=c.total_clicked,
        total_replied=c.total_replied,
        total_bounced=c.total_bounced,
        total_failed=c.total_failed,
        last_error=c.last_error,
        variants=variants,
        followup_rules=followups,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


# ===========================================================================
# Email Accounts
# ===========================================================================

@router.get("/accounts", response_model=list[EmailAccountResponse])
async def list_email_accounts(
    user: User = Depends(has_permission("outreach", "accounts.read")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutEmailAccount)
        .where(
            OutEmailAccount.org_node_id.in_(org_nodes),
            OutEmailAccount.is_active == True,  # noqa: E712
        )
        .order_by(OutEmailAccount.email)
    )
    accounts = result.scalars().all()
    return [
        EmailAccountResponse(
            id=str(a.id),
            email=a.email,
            display_name=a.display_name,
            provider=a.provider,
            is_active=a.is_active,
            needs_reauth=a.needs_reauth,
            last_used_at=a.last_used_at,
            daily_sent_count=a.daily_sent_count,
            hourly_sent_count=a.hourly_sent_count,
            profile_picture=a.profile_picture,
            created_at=a.created_at,
        )
        for a in accounts
    ]


@router.get("/accounts/gmail/auth-url")
async def gmail_auth_url(
    login_hint: str | None = None,
    user: User = Depends(has_permission("outreach", "accounts.write")),
):
    from app.modules.outreach.gmail_service import generate_auth_url

    try:
        auth_url = await generate_auth_url(
            user_email=user.email, login_hint=login_hint
        )
        return {"auth_url": auth_url}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/accounts/gmail/callback")
async def gmail_oauth_callback(
    code: str,
    state: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Handle OAuth callback from Google. Public endpoint (no auth, callback from Google)."""
    from app.modules.outreach.gmail_service import exchange_code_for_tokens

    try:
        tokens = await exchange_code_for_tokens(code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Upsert email account
    result = await db.execute(
        select(OutEmailAccount).where(OutEmailAccount.email == tokens["email"])
    )
    account = result.scalar_one_or_none()

    if account:
        account.access_token = tokens["access_token"]
        account.refresh_token = tokens["refresh_token"] or account.refresh_token
        account.token_expiry = datetime.now(timezone.utc) + __import__("datetime").timedelta(
            seconds=tokens.get("expires_in", 3600)
        )
        account.provider_user_id = tokens.get("google_user_id")
        account.profile_picture = tokens.get("profile_picture")
        account.display_name = tokens.get("name") or account.display_name
        account.is_active = True
        account.needs_reauth = False
    else:
        from datetime import timedelta

        account = OutEmailAccount(
            email=tokens["email"],
            display_name=tokens.get("name", ""),
            provider="google",
            access_token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            token_expiry=datetime.now(timezone.utc) + timedelta(
                seconds=tokens.get("expires_in", 3600)
            ),
            provider_user_id=tokens.get("google_user_id"),
            profile_picture=tokens.get("profile_picture"),
            is_active=True,
            # org_node_id and owner_id need to be set from state or defaults
            # In production, parse state to extract user context
            org_node_id=uuid.UUID(state) if state and len(state) == 36 else uuid.uuid4(),
            owner_id=uuid.uuid4(),
        )
        db.add(account)

    await db.commit()

    # Redirect to frontend
    frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
    return RedirectResponse(
        url=f"{frontend_url}/outreach/accounts?connected={tokens['email']}"
    )


@router.delete("/accounts/{account_id}")
async def delete_email_account(
    account_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "accounts.admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutEmailAccount).where(OutEmailAccount.id == account_id)
    )
    account = result.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    account.is_active = False
    await db.commit()
    return {"message": f"Email account {account.email} deactivated"}


# ===========================================================================
# Campaigns
# ===========================================================================

@router.get("/campaigns", response_model=CampaignList)
async def list_campaigns(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    search: str | None = None,
    user: User = Depends(has_permission("outreach", "campaigns.read")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    query = select(OutCampaign).where(OutCampaign.org_node_id.in_(org_nodes))
    count_query = select(func.count(OutCampaign.id)).where(
        OutCampaign.org_node_id.in_(org_nodes)
    )

    if status_filter:
        query = query.where(OutCampaign.status == status_filter)
        count_query = count_query.where(OutCampaign.status == status_filter)
    if search:
        query = query.where(OutCampaign.name.ilike(f"%{search}%"))
        count_query = count_query.where(OutCampaign.name.ilike(f"%{search}%"))

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    offset = (page - 1) * page_size
    result = await db.execute(
        query.order_by(OutCampaign.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    campaigns = result.scalars().all()

    return CampaignList(
        items=[_campaign_to_response(c) for c in campaigns],
        total=total,
    )


@router.post("/campaigns", response_model=CampaignResponse, status_code=201)
async def create_campaign(
    data: CampaignCreate,
    user: User = Depends(has_permission("outreach", "campaigns.write")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    if not org_nodes:
        raise HTTPException(status_code=403, detail="No accessible org nodes")

    campaign = OutCampaign(
        org_node_id=org_nodes[0],
        created_by=user.id,
        owner_id=user.id,
        name=data.name,
        description=data.description,
        business_unit=data.business_unit,
        channel=data.channel,
        subject_template=data.subject_template,
        body_template=data.body_template,
        sender_email_id=uuid.UUID(data.sender_email_id) if data.sender_email_id else None,
        target_contact_ids=data.target_contact_ids,
        recipient_list=data.recipient_list,
        daily_send_limit=data.daily_send_limit,
        skip_weekends=data.skip_weekends,
        send_delay_seconds=data.send_delay_seconds,
        attachment_filename=data.attachment_filename,
        attachment_path=data.attachment_path,
        attachment_mime_type=data.attachment_mime_type,
        is_ab_test=data.is_ab_test,
        ab_test_metric=data.ab_test_metric,
        requires_approval=data.requires_approval,
        status="draft",
    )
    db.add(campaign)
    await db.flush()

    # Create variants if A/B test
    if data.is_ab_test and data.variants:
        for v in data.variants:
            variant = OutCampaignVariant(
                campaign_id=campaign.id,
                variant_name=v.variant_name,
                subject_template=v.subject_template,
                body_template=v.body_template,
                weight=v.weight,
                hypothesis=v.hypothesis,
            )
            db.add(variant)

    # Create follow-up rules
    if data.followup_rules:
        campaign.followup_enabled = True
        campaign.max_followups = len(data.followup_rules)
        for fr in data.followup_rules:
            rule = OutFollowupRule(
                campaign_id=campaign.id,
                step_number=fr.step_number,
                delay_days=fr.delay_days,
                subject_template=fr.subject_template,
                body_template=fr.body_template,
                skip_if_replied=fr.skip_if_replied,
            )
            db.add(rule)

    await db.commit()
    await db.refresh(campaign)
    return _campaign_to_response(campaign)


@router.get("/campaigns/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(
    campaign_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "campaigns.read")),
    db: AsyncSession = Depends(get_db),
):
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
        raise HTTPException(status_code=404, detail="Campaign not found")
    return _campaign_to_response(
        campaign, include_variants=True, include_followups=True
    )


@router.patch("/campaigns/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: uuid.UUID,
    data: CampaignUpdate,
    user: User = Depends(has_permission("outreach", "campaigns.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if campaign.status not in ("draft", "paused"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot edit campaign in '{campaign.status}' status",
        )

    update_data = data.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        if key == "sender_email_id" and val:
            val = uuid.UUID(val)
        setattr(campaign, key, val)
    campaign.updated_by = user.id

    await db.commit()
    await db.refresh(campaign)
    return _campaign_to_response(campaign)


@router.post("/campaigns/{campaign_id}/submit-for-approval")
async def submit_for_campaign_approval(
    campaign_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "campaigns.write")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.services import submit_campaign_for_approval

    try:
        result = await submit_campaign_for_approval(db, campaign_id, user.id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/campaigns/{campaign_id}/send")
async def send_campaign(
    campaign_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "campaigns.send")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.services import (
        campaign_sender,
        check_campaign_sendable,
    )

    sendable = await check_campaign_sendable(db, campaign_id)
    if not sendable:
        raise HTTPException(
            status_code=403, detail="Campaign not approved for sending"
        )

    # Validate sender account
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if campaign.sender_email_id:
        acct = await db.execute(
            select(OutEmailAccount).where(
                OutEmailAccount.id == campaign.sender_email_id,
                OutEmailAccount.is_active == True,  # noqa: E712
            )
        )
        if not acct.scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail="Sender email account is inactive or not found",
            )

    # Start background send task
    asyncio.create_task(campaign_sender(db, campaign_id))
    return {"message": "Campaign sending started"}


@router.post("/campaigns/{campaign_id}/pause")
async def pause_campaign(
    campaign_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "campaigns.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    campaign.status = "paused"
    await db.commit()
    return {"message": "Campaign paused"}


@router.post("/campaigns/{campaign_id}/resume")
async def resume_campaign(
    campaign_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "campaigns.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if campaign.status != "paused":
        raise HTTPException(
            status_code=400, detail="Campaign is not paused"
        )
    campaign.status = "sending"
    await db.commit()
    return {"message": "Campaign resumed"}


# ===========================================================================
# Templates
# ===========================================================================

@router.get("/templates", response_model=list[TemplateResponse])
async def list_templates(
    category: str | None = None,
    user: User = Depends(has_permission("outreach", "templates.read")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    query = select(OutTemplate).where(
        OutTemplate.org_node_id.in_(org_nodes),
        OutTemplate.is_active == True,  # noqa: E712
    )
    if category:
        query = query.where(OutTemplate.category == category)

    result = await db.execute(query.order_by(OutTemplate.name))
    templates = result.scalars().all()
    return [
        TemplateResponse(
            id=str(t.id),
            name=t.name,
            category=t.category,
            subject_template=t.subject_template,
            body_template=t.body_template,
            variables_used=t.variables_used,
            is_active=t.is_active,
            created_at=t.created_at,
        )
        for t in templates
    ]


@router.post("/templates", response_model=TemplateResponse, status_code=201)
async def create_template(
    data: TemplateCreate,
    user: User = Depends(has_permission("outreach", "templates.write")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.gmail_service import EmailTemplateEngine

    if not org_nodes:
        raise HTTPException(status_code=403, detail="No accessible org nodes")

    # Validate template
    validation = EmailTemplateEngine.validate_template(
        data.subject_template + " " + data.body_template
    )

    import re

    variables_used = re.findall(
        r"\{\{(\w+)\}\}", data.subject_template + " " + data.body_template
    )

    template = OutTemplate(
        org_node_id=org_nodes[0],
        created_by=user.id,
        name=data.name,
        category=data.category,
        subject_template=data.subject_template,
        body_template=data.body_template,
        variables_used=list(set(variables_used)) if variables_used else None,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)

    return TemplateResponse(
        id=str(template.id),
        name=template.name,
        category=template.category,
        subject_template=template.subject_template,
        body_template=template.body_template,
        variables_used=template.variables_used,
        is_active=template.is_active,
        created_at=template.created_at,
    )


@router.patch("/templates/{template_id}", response_model=TemplateResponse)
async def update_template(
    template_id: uuid.UUID,
    data: TemplateUpdate,
    user: User = Depends(has_permission("outreach", "templates.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutTemplate).where(OutTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    update_data = data.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        setattr(template, key, val)

    await db.commit()
    await db.refresh(template)

    return TemplateResponse(
        id=str(template.id),
        name=template.name,
        category=template.category,
        subject_template=template.subject_template,
        body_template=template.body_template,
        variables_used=template.variables_used,
        is_active=template.is_active,
        created_at=template.created_at,
    )


@router.delete("/templates/{template_id}")
async def delete_template(
    template_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "templates.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutTemplate).where(OutTemplate.id == template_id)
    )
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    template.is_active = False
    await db.commit()
    return {"message": f"Template '{template.name}' deactivated"}


# ===========================================================================
# Sequences
# ===========================================================================

@router.get("/sequences", response_model=list[SequenceResponse])
async def list_sequences(
    status_filter: str | None = Query(None, alias="status"),
    user: User = Depends(has_permission("outreach", "sequences.read")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    query = select(OutSequence).where(OutSequence.org_node_id.in_(org_nodes))
    if status_filter:
        query = query.where(OutSequence.status == status_filter)

    result = await db.execute(query.order_by(OutSequence.created_at.desc()))
    sequences = result.scalars().all()
    return [
        SequenceResponse(
            id=str(s.id),
            name=s.name,
            description=s.description,
            status=s.status,
            sender_email_id=str(s.sender_email_id) if s.sender_email_id else None,
            trigger_type=s.trigger_type,
            total_enrolled=s.total_enrolled,
            total_completed=s.total_completed,
            total_replied=s.total_replied,
            created_at=s.created_at,
        )
        for s in sequences
    ]


@router.post("/sequences", response_model=SequenceDetailResponse, status_code=201)
async def create_sequence(
    data: SequenceCreate,
    user: User = Depends(has_permission("outreach", "sequences.write")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    if not org_nodes:
        raise HTTPException(status_code=403, detail="No accessible org nodes")

    sequence = OutSequence(
        org_node_id=org_nodes[0],
        created_by=user.id,
        owner_id=user.id,
        name=data.name,
        description=data.description,
        sender_email_id=(
            uuid.UUID(data.sender_email_id) if data.sender_email_id else None
        ),
        trigger_type=data.trigger_type,
        status="draft",
    )
    db.add(sequence)
    await db.flush()

    step_responses = []
    for s in data.steps:
        step = OutSequenceStep(
            sequence_id=sequence.id,
            step_order=s.step_order,
            step_type=s.step_type,
            subject_template=s.subject_template,
            body_template=s.body_template,
            template_id=uuid.UUID(s.template_id) if s.template_id else None,
            delay_days=s.delay_days,
            delay_hours=s.delay_hours,
            condition_type=s.condition_type,
            condition_branch_yes=s.condition_branch_yes,
            condition_branch_no=s.condition_branch_no,
        )
        db.add(step)
        await db.flush()
        step_responses.append(
            SequenceStepResponse(
                id=str(step.id),
                step_order=step.step_order,
                step_type=step.step_type,
                subject_template=step.subject_template,
                body_template=step.body_template,
                template_id=str(step.template_id) if step.template_id else None,
                delay_days=step.delay_days,
                delay_hours=step.delay_hours,
                condition_type=step.condition_type,
                condition_branch_yes=step.condition_branch_yes,
                condition_branch_no=step.condition_branch_no,
            )
        )

    await db.commit()
    await db.refresh(sequence)

    return SequenceDetailResponse(
        id=str(sequence.id),
        name=sequence.name,
        description=sequence.description,
        status=sequence.status,
        sender_email_id=(
            str(sequence.sender_email_id) if sequence.sender_email_id else None
        ),
        trigger_type=sequence.trigger_type,
        total_enrolled=sequence.total_enrolled,
        total_completed=sequence.total_completed,
        total_replied=sequence.total_replied,
        created_at=sequence.created_at,
        steps=step_responses,
    )


@router.get("/sequences/{sequence_id}", response_model=SequenceDetailResponse)
async def get_sequence(
    sequence_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "sequences.read")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutSequence)
        .where(OutSequence.id == sequence_id)
        .options(selectinload(OutSequence.steps))
    )
    seq = result.scalar_one_or_none()
    if not seq:
        raise HTTPException(status_code=404, detail="Sequence not found")

    steps = [
        SequenceStepResponse(
            id=str(s.id),
            step_order=s.step_order,
            step_type=s.step_type,
            subject_template=s.subject_template,
            body_template=s.body_template,
            template_id=str(s.template_id) if s.template_id else None,
            delay_days=s.delay_days,
            delay_hours=s.delay_hours,
            condition_type=s.condition_type,
            condition_branch_yes=s.condition_branch_yes,
            condition_branch_no=s.condition_branch_no,
        )
        for s in seq.steps
    ]

    return SequenceDetailResponse(
        id=str(seq.id),
        name=seq.name,
        description=seq.description,
        status=seq.status,
        sender_email_id=str(seq.sender_email_id) if seq.sender_email_id else None,
        trigger_type=seq.trigger_type,
        total_enrolled=seq.total_enrolled,
        total_completed=seq.total_completed,
        total_replied=seq.total_replied,
        created_at=seq.created_at,
        steps=steps,
    )


@router.patch("/sequences/{sequence_id}", response_model=SequenceResponse)
async def update_sequence(
    sequence_id: uuid.UUID,
    data: SequenceUpdate,
    user: User = Depends(has_permission("outreach", "sequences.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutSequence).where(OutSequence.id == sequence_id)
    )
    seq = result.scalar_one_or_none()
    if not seq:
        raise HTTPException(status_code=404, detail="Sequence not found")

    update_data = data.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        if key == "sender_email_id" and val:
            val = uuid.UUID(val)
        setattr(seq, key, val)

    await db.commit()
    await db.refresh(seq)

    return SequenceResponse(
        id=str(seq.id),
        name=seq.name,
        description=seq.description,
        status=seq.status,
        sender_email_id=str(seq.sender_email_id) if seq.sender_email_id else None,
        trigger_type=seq.trigger_type,
        total_enrolled=seq.total_enrolled,
        total_completed=seq.total_completed,
        total_replied=seq.total_replied,
        created_at=seq.created_at,
    )


@router.post("/sequences/{sequence_id}/enroll", response_model=SequenceEnrollResponse)
async def enroll_in_sequence(
    sequence_id: uuid.UUID,
    data: SequenceEnrollRequest,
    user: User = Depends(has_permission("outreach", "sequences.write")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.sequence_service import SequenceService

    svc = SequenceService(db)
    try:
        contact_uuids = [uuid.UUID(cid) for cid in data.contact_ids]
        enrolled = await svc.enroll_contacts(sequence_id, contact_uuids)
        skipped = len(data.contact_ids) - len(enrolled)
        return SequenceEnrollResponse(enrolled=len(enrolled), skipped=skipped)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sequences/{sequence_id}/pause")
async def pause_sequence(
    sequence_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "sequences.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutSequence).where(OutSequence.id == sequence_id)
    )
    seq = result.scalar_one_or_none()
    if not seq:
        raise HTTPException(status_code=404, detail="Sequence not found")
    seq.status = "paused"
    await db.commit()
    return {"message": "Sequence paused"}


@router.post("/sequences/{sequence_id}/activate")
async def activate_sequence(
    sequence_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "sequences.write")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutSequence).where(OutSequence.id == sequence_id)
    )
    seq = result.scalar_one_or_none()
    if not seq:
        raise HTTPException(status_code=404, detail="Sequence not found")
    seq.status = "active"
    await db.commit()
    return {"message": "Sequence activated"}


# ===========================================================================
# Inbox
# ===========================================================================

@router.get("/inbox", response_model=InboxList)
async def list_inbox(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    classification: str | None = None,
    campaign_id: uuid.UUID | None = None,
    user: User = Depends(has_permission("outreach", "inbox.read")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(OutSendLog)
        .join(OutCampaign, OutSendLog.campaign_id == OutCampaign.id, isouter=True)
        .where(OutSendLog.reply_classification.isnot(None))
    )
    count_query = (
        select(func.count(OutSendLog.id))
        .join(OutCampaign, OutSendLog.campaign_id == OutCampaign.id, isouter=True)
        .where(OutSendLog.reply_classification.isnot(None))
    )

    if classification:
        query = query.where(OutSendLog.reply_classification == classification)
        count_query = count_query.where(
            OutSendLog.reply_classification == classification
        )
    if campaign_id:
        query = query.where(OutSendLog.campaign_id == campaign_id)
        count_query = count_query.where(OutSendLog.campaign_id == campaign_id)

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    offset = (page - 1) * page_size
    result = await db.execute(
        query.order_by(OutSendLog.replied_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    logs = result.scalars().all()

    items = []
    for log in logs:
        reply_count_result = await db.execute(
            select(func.count(OutReply.id)).where(OutReply.send_log_id == log.id)
        )
        reply_count = reply_count_result.scalar() or 0

        items.append(
            InboxThread(
                send_log=_send_log_to_response(log),
                reply_count=reply_count,
                latest_reply_at=log.replied_at,
                classification=log.reply_classification,
            )
        )

    return InboxList(items=items, total=total)


@router.get("/inbox/{send_log_id}/thread", response_model=InboxThreadResponse)
async def get_inbox_thread(
    send_log_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "inbox.read")),
    db: AsyncSession = Depends(get_db),
):
    log_result = await db.execute(
        select(OutSendLog).where(OutSendLog.id == send_log_id)
    )
    log = log_result.scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=404, detail="Send log not found")

    replies_result = await db.execute(
        select(OutReply)
        .where(OutReply.send_log_id == send_log_id)
        .order_by(OutReply.received_at)
    )
    replies = replies_result.scalars().all()

    return InboxThreadResponse(
        send_log=_send_log_to_response(log),
        replies=[
            ReplyResponse(
                id=str(r.id),
                send_log_id=str(r.send_log_id),
                message_id=r.message_id,
                thread_id=r.thread_id,
                direction=r.direction.value if isinstance(r.direction, MessageDirection) else r.direction,
                from_email=r.from_email,
                to_email=r.to_email,
                subject=r.subject,
                body=r.body,
                sent_at=r.sent_at,
                received_at=r.received_at,
                created_at=r.created_at,
            )
            for r in replies
        ],
    )


@router.post("/inbox/send")
async def send_inbox_reply(
    data: InboxSendRequest,
    user: User = Depends(has_permission("outreach", "inbox.write")),
    db: AsyncSession = Depends(get_db),
):
    log_result = await db.execute(
        select(OutSendLog).where(OutSendLog.id == uuid.UUID(data.send_log_id))
    )
    log = log_result.scalar_one_or_none()
    if not log or not log.thread_id or not log.message_id:
        raise HTTPException(
            status_code=400, detail="Send log not found or missing thread info"
        )

    # Find the sender account via the campaign
    campaign_result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == log.campaign_id)
    )
    campaign = campaign_result.scalar_one_or_none()
    if not campaign or not campaign.sender_email_id:
        raise HTTPException(
            status_code=400, detail="No sender account for this campaign"
        )

    acct_result = await db.execute(
        select(OutEmailAccount).where(
            OutEmailAccount.id == campaign.sender_email_id
        )
    )
    account = acct_result.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=400, detail="Sender account not found")

    from app.modules.outreach.gmail_service import GmailService

    gmail = GmailService(db, account)
    result = await gmail.send_reply_in_thread(
        to_email=log.recipient_email,
        subject=f"Re: {log.subject or ''}",
        body=data.body,
        thread_id=log.thread_id,
        in_reply_to_message_id=log.message_id,
        from_email=account.email,
        is_html=data.is_html,
    )

    if result.get("success"):
        out_reply = OutReply(
            send_log_id=log.id,
            message_id=result.get("message_id"),
            thread_id=result.get("thread_id"),
            in_reply_to=log.message_id,
            direction=MessageDirection.SENT,
            from_email=account.email,
            to_email=log.recipient_email,
            subject=f"Re: {log.subject or ''}",
            body=data.body,
            sent_at=datetime.now(timezone.utc),
        )
        db.add(out_reply)
        await db.commit()

    return {
        "success": result.get("success", False),
        "message_id": result.get("message_id"),
    }


@router.post("/inbox/check-now")
async def check_replies_now(
    user: User = Depends(has_permission("outreach", "inbox.write")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.reply_service import ReplyPollingService

    result = await db.execute(
        select(OutEmailAccount).where(
            OutEmailAccount.org_node_id.in_(org_nodes),
            OutEmailAccount.is_active == True,  # noqa: E712
        )
    )
    accounts = result.scalars().all()

    total_replies = 0
    for account in accounts:
        try:
            svc = ReplyPollingService(db, account)
            found = await svc.check_for_replies()
            total_replies += found
        except Exception as e:
            logger.error("Error checking replies for %s: %s", account.email, e)

    return {"replies_found": total_replies}


# ===========================================================================
# WhatsApp
# ===========================================================================

@router.get("/whatsapp/status", response_model=WhatsAppStatusResponse)
async def whatsapp_status(
    user: User = Depends(has_permission("outreach", "whatsapp.read")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.whatsapp_service import WhatsAppService

    svc = WhatsAppService(db)
    status_data = await svc.get_status(user.id)
    return WhatsAppStatusResponse(**status_data)


@router.post("/whatsapp/connect")
async def whatsapp_connect(
    user: User = Depends(has_permission("outreach", "whatsapp.write")),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.whatsapp_service import WhatsAppService

    if not org_nodes:
        raise HTTPException(status_code=403, detail="No accessible org nodes")

    svc = WhatsAppService(db)
    result = await svc.connect(user.id, org_nodes[0])
    if result.get("error"):
        raise HTTPException(status_code=503, detail=result["error"])
    return {
        "qr_data": result.get("qr_data"),
        "session_id": result.get("session_id"),
    }


@router.post("/whatsapp/disconnect")
async def whatsapp_disconnect(
    user: User = Depends(has_permission("outreach", "whatsapp.write")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.whatsapp_service import WhatsAppService

    svc = WhatsAppService(db)
    result = await svc.disconnect(user.id)
    return result


@router.post("/whatsapp/send")
async def whatsapp_send(
    data: WhatsAppSendRequest,
    user: User = Depends(has_permission("outreach", "whatsapp.write")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.whatsapp_service import WhatsAppService

    svc = WhatsAppService(db)
    result = await svc.send_message(
        user_id=user.id,
        contact_id=uuid.UUID(data.contact_id),
        message=data.message,
        message_type=data.message_type,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Send failed"))
    return {
        "success": True,
        "wa_message_id": result.get("wa_message_id"),
    }


@router.get("/whatsapp/messages/{contact_id}", response_model=list[WhatsAppMessageResponse])
async def whatsapp_messages(
    contact_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: User = Depends(has_permission("outreach", "whatsapp.read")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.whatsapp_service import WhatsAppService

    svc = WhatsAppService(db)
    messages = await svc.get_messages(contact_id, page, page_size)
    return [WhatsAppMessageResponse(**m) for m in messages]


# ===========================================================================
# Enrichment
# ===========================================================================

@router.post("/enrichment/search", response_model=EnrichmentSearchResponse)
async def enrichment_search(
    data: EnrichmentSearchRequest,
    user: User = Depends(has_permission("outreach", "enrichment.write")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.enrichment_service import EnrichmentService

    svc = EnrichmentService(db)
    result = await svc.search_person(
        email=data.email, company=data.company, name=data.name
    )
    return EnrichmentSearchResponse(**result)


@router.post("/enrichment/enrich/{contact_id}", response_model=EnrichmentEnrichResponse)
async def enrichment_enrich(
    contact_id: uuid.UUID,
    user: User = Depends(has_permission("outreach", "enrichment.write")),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.outreach.enrichment_service import EnrichmentService
    from app.modules.sales.models import SalesContact

    contact_result = await db.execute(
        select(SalesContact).where(SalesContact.id == contact_id)
    )
    contact = contact_result.scalar_one_or_none()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")

    svc = EnrichmentService(db)
    result = await svc.enrich_contact(str(contact_id), contact.email or "")
    return EnrichmentEnrichResponse(**result)


# ===========================================================================
# Tracking (public, no auth)
# ===========================================================================

# 1x1 transparent GIF for open tracking
TRACKING_PIXEL = (
    b"\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00\x80\x00\x00"
    b"\xff\xff\xff\x00\x00\x00\x21\xf9\x04\x00\x00\x00\x00"
    b"\x00\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02"
    b"\x44\x01\x00\x3b"
)


@router.get("/tracking/pixel/{send_log_id}")
async def tracking_pixel(
    send_log_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """1x1 transparent GIF open tracking pixel. No auth required."""
    result = await db.execute(
        select(OutSendLog).where(OutSendLog.id == send_log_id)
    )
    log = result.scalar_one_or_none()
    if log and not log.opened_at:
        log.opened_at = datetime.now(timezone.utc)
        # Update campaign counter
        if log.campaign_id:
            campaign_result = await db.execute(
                select(OutCampaign).where(OutCampaign.id == log.campaign_id)
            )
            campaign = campaign_result.scalar_one_or_none()
            if campaign:
                campaign.total_opened = (campaign.total_opened or 0) + 1
        await db.commit()

    return Response(
        content=TRACKING_PIXEL,
        media_type="image/gif",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@router.get("/tracking/click/{send_log_id}")
async def tracking_click(
    send_log_id: uuid.UUID,
    url: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """Click redirect tracking. No auth required."""
    result = await db.execute(
        select(OutSendLog).where(OutSendLog.id == send_log_id)
    )
    log = result.scalar_one_or_none()
    if log and not log.clicked_at:
        log.clicked_at = datetime.now(timezone.utc)
        # Update campaign counter
        if log.campaign_id:
            campaign_result = await db.execute(
                select(OutCampaign).where(OutCampaign.id == log.campaign_id)
            )
            campaign = campaign_result.scalar_one_or_none()
            if campaign:
                campaign.total_clicked = (campaign.total_clicked or 0) + 1
        await db.commit()

    return RedirectResponse(url=url, status_code=302)


# ---------------------------------------------------------------------------
# Conferences
# ---------------------------------------------------------------------------


from fastapi import Body  # noqa: E402

from app.modules.outreach.models import (  # noqa: E402
    OutCanaryProbe,
    OutConference,
    OutDomainEmailPattern,
    OutExhibitor,
    OutRecipient,
    OutWarmupEmail,
)


def _conference_to_dict(c: OutConference) -> dict:
    return {
        "id": str(c.id),
        "org_node_id": str(c.org_node_id) if c.org_node_id else None,
        "name": c.name,
        "website_url": c.website_url,
        "location": c.location,
        "start_date": c.start_date.isoformat() if c.start_date else None,
        "end_date": c.end_date.isoformat() if c.end_date else None,
        "industry": c.industry,
        "scrape_status": c.scrape_status,
        "exhibitor_count": c.exhibitor_count,
        "lead_count": c.lead_count,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("/conferences")
async def list_conferences(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    result = await db.execute(
        select(OutConference)
        .where(OutConference.org_node_id.in_(org_nodes))
        .order_by(OutConference.start_date.desc().nullslast(), OutConference.name)
    )
    items = result.scalars().all()
    return [_conference_to_dict(c) for c in items]


@router.post("/conferences", status_code=201)
async def create_conference(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    name = data.get("name")
    if not name:
        raise HTTPException(status_code=400, detail="name is required")

    org_node_id = data.get("org_node_id") or (
        str(user.current_company_id) if user.current_company_id else None
    )
    if not org_node_id and org_nodes:
        org_node_id = str(org_nodes[0])
    if not org_node_id:
        raise HTTPException(status_code=400, detail="org_node_id is required")

    from datetime import date as _date

    start_date = data.get("start_date")
    end_date = data.get("end_date")
    if isinstance(start_date, str):
        start_date = _date.fromisoformat(start_date)
    if isinstance(end_date, str):
        end_date = _date.fromisoformat(end_date)

    conference = OutConference(
        id=uuid.uuid4(),
        org_node_id=uuid.UUID(org_node_id),
        name=name,
        website_url=data.get("website_url"),
        location=data.get("location"),
        start_date=start_date,
        end_date=end_date,
        industry=data.get("industry"),
        scrape_status=data.get("scrape_status", "pending"),
        created_by=user.id,
    )
    db.add(conference)
    await db.commit()
    await db.refresh(conference)
    return _conference_to_dict(conference)


@router.get("/conferences/{conference_id}")
async def get_conference(
    conference_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    result = await db.execute(
        select(OutConference).where(
            OutConference.id == conference_id,
            OutConference.org_node_id.in_(org_nodes),
        )
    )
    conference = result.scalar_one_or_none()
    if not conference:
        raise HTTPException(status_code=404, detail="Conference not found")

    exh_result = await db.execute(
        select(OutExhibitor).where(OutExhibitor.conference_id == conference_id)
    )
    exhibitors = exh_result.scalars().all()

    data = _conference_to_dict(conference)
    data["exhibitors"] = [
        {
            "id": str(e.id),
            "company_name": e.company_name,
            "company_domain": e.company_domain,
            "booth_number": e.booth_number,
            "industry": e.industry,
            "country": e.country,
            "lead_gen_status": e.lead_gen_status,
            "lead_count": e.lead_count,
        }
        for e in exhibitors
    ]
    return data


# ---------------------------------------------------------------------------
# Warmup
# ---------------------------------------------------------------------------


@router.get("/warmup/accounts")
async def warmup_accounts(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    result = await db.execute(
        select(OutEmailAccount)
        .where(OutEmailAccount.org_node_id.in_(org_nodes))
        .order_by(OutEmailAccount.email)
    )
    accounts = result.scalars().all()
    return [
        {
            "id": str(a.id),
            "email": a.email,
            "display_name": a.display_name,
            "provider": a.provider,
            "is_active": a.is_active,
            "warmup_status": a.warmup_status,
            "warmup_day": a.warmup_day,
            "warmup_daily_limit": a.warmup_daily_limit,
            "warmup_emails_sent_today": a.warmup_emails_sent_today,
            "warmup_total_sent": a.warmup_total_sent,
            "warmup_total_replies": a.warmup_total_replies,
            "warmup_reputation_score": a.warmup_reputation_score,
            "initial_warmup_completed": a.initial_warmup_completed,
            "daily_send_limit": a.daily_send_limit,
            "emails_sent_today": a.emails_sent_today,
        }
        for a in accounts
    ]


@router.get("/warmup/domains")
async def warmup_domains(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(OutDomainEmailPattern).order_by(OutDomainEmailPattern.domain)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(p.id),
            "domain": p.domain,
            "pattern": p.pattern,
            "mx_type": p.mx_type,
            "confidence": float(p.confidence) if p.confidence is not None else None,
            "verified_count": p.verified_count,
            "is_multi_pattern": p.is_multi_pattern,
            "is_catch_all": p.is_catch_all,
            "bounce_count": p.bounce_count,
        }
        for p in items
    ]


# ---------------------------------------------------------------------------
# Dashboard / Pipeline Stats
# ---------------------------------------------------------------------------


@router.get("/dashboard/stats")
async def outreach_dashboard_stats(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    return {
        "total_campaigns": 0,
        "active_sequences": 0,
        "emails_sent_today": 0,
        "open_rate": 0.0,
        "reply_rate": 0.0,
    }


@router.get("/pipeline/stats")
async def outreach_pipeline_stats(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    return {
        "sourced": 0,
        "enriched": 0,
        "verified": 0,
        "contacted": 0,
        "replied": 0,
        "meetings": 0,
    }


# ---------------------------------------------------------------------------
# WhatsApp Sessions
# ---------------------------------------------------------------------------


@router.get("/whatsapp/sessions")
async def whatsapp_sessions(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    result = await db.execute(
        select(OutWhatsAppSession)
        .where(OutWhatsAppSession.org_node_id.in_(org_nodes))
        .order_by(OutWhatsAppSession.created_at.desc())
    )
    sessions = result.scalars().all()
    return [
        {
            "id": str(s.id),
            "org_node_id": str(s.org_node_id) if s.org_node_id else None,
            "owner_id": str(s.owner_id) if s.owner_id else None,
            "status": s.status,
            "phone_number": s.phone_number,
            "connected_at": s.connected_at.isoformat() if s.connected_at else None,
            "last_sync_at": s.last_sync_at.isoformat() if s.last_sync_at else None,
            "error_message": s.error_message,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in sessions
    ]

