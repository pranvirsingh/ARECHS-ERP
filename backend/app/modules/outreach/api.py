"""Public interface for the Outreach module.

Exposed functions for cross-module use:
- get_campaign_stats(db, campaign_id) -> dict
- get_contact_outreach_history(db, contact_id) -> list[dict]
- trigger_reply_check(db) -> int
"""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.models import (
    OutCampaign,
    OutEmailAccount,
    OutReply,
    OutSendLog,
)


async def get_campaign_stats(db: AsyncSession, campaign_id: uuid.UUID) -> dict:
    """Get campaign performance statistics.

    Returns a dict with totals and computed rates (open_rate, reply_rate, bounce_rate).
    Usable by dashboard widgets, reports, and cross-module analytics.
    """
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        return {}

    total_sent = campaign.total_sent or 0
    open_rate = (campaign.total_opened / total_sent * 100) if total_sent > 0 else 0.0
    reply_rate = (campaign.total_replied / total_sent * 100) if total_sent > 0 else 0.0
    bounce_rate = (campaign.total_bounced / total_sent * 100) if total_sent > 0 else 0.0

    return {
        "campaign_id": str(campaign.id),
        "name": campaign.name,
        "status": campaign.status,
        "total_recipients": campaign.total_recipients,
        "total_sent": total_sent,
        "total_opened": campaign.total_opened,
        "total_clicked": campaign.total_clicked,
        "total_replied": campaign.total_replied,
        "total_bounced": campaign.total_bounced,
        "total_failed": campaign.total_failed,
        "open_rate": round(open_rate, 2),
        "reply_rate": round(reply_rate, 2),
        "bounce_rate": round(bounce_rate, 2),
        "started_at": str(campaign.started_at) if campaign.started_at else None,
        "completed_at": str(campaign.completed_at) if campaign.completed_at else None,
    }


async def get_contact_outreach_history(
    db: AsyncSession, contact_id: uuid.UUID
) -> list[dict]:
    """Get all outreach activity for a contact.

    Returns a chronological list of send logs with reply info,
    usable by the sales contact detail view.
    """
    result = await db.execute(
        select(OutSendLog)
        .where(OutSendLog.contact_id == contact_id)
        .order_by(OutSendLog.sent_at.desc())
    )
    logs = result.scalars().all()

    history = []
    for log in logs:
        # Count replies for this send log
        reply_count_result = await db.execute(
            select(func.count(OutReply.id)).where(OutReply.send_log_id == log.id)
        )
        reply_count = reply_count_result.scalar() or 0

        history.append({
            "id": str(log.id),
            "channel": log.channel,
            "campaign_id": str(log.campaign_id) if log.campaign_id else None,
            "sequence_id": str(log.sequence_id) if log.sequence_id else None,
            "recipient_email": log.recipient_email,
            "subject": log.subject,
            "status": log.status,
            "sent_at": str(log.sent_at) if log.sent_at else None,
            "opened_at": str(log.opened_at) if log.opened_at else None,
            "clicked_at": str(log.clicked_at) if log.clicked_at else None,
            "replied_at": str(log.replied_at) if log.replied_at else None,
            "reply_classification": log.reply_classification,
            "reply_count": reply_count,
            "followup_step": log.followup_step,
            "error_message": log.error_message,
        })

    return history


async def trigger_reply_check(db: AsyncSession) -> int:
    """Trigger reply polling across all active email accounts.

    Called by background scheduler or manual inbox check.
    Returns total number of new replies found.
    """
    from app.modules.outreach.reply_service import ReplyPollingService

    result = await db.execute(
        select(OutEmailAccount).where(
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
        except Exception:
            pass  # Errors logged inside ReplyPollingService

    return total_replies
