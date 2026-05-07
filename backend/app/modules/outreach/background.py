"""Background tasks for the Outreach module.

Ported from MPS Commercial's daemon thread pattern
(MPS uses scheduler_stop_event + threading; ARECHS uses FastAPI lifespan + asyncio).

Tasks:
1. Reply Poller: every 5 minutes, check Gmail for new replies
2. Sequence Executor: every 10 minutes, process due sequence steps
3. Follow-up Sender: every 30 minutes, send due campaign follow-ups
4. Daily Limit Resume: every 30 minutes, resume campaigns paused by daily limit
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.modules.outreach.models import (
    OutEmailAccount,
    OutCampaign,
    OutSendLog,
    OutFollowupRule,
)
from app.modules.outreach.reply_service import ReplyPollingService
from app.modules.outreach.sequence_service import SequenceService
from app.modules.outreach.gmail_service import (
    GmailService,
    EmailTemplateEngine,
    RateLimitExceeded,
)

logger = logging.getLogger(__name__)

_stop_event = asyncio.Event()


async def reply_poller():
    """Poll all connected Gmail accounts for new replies.
    Ported from MPS scheduler.py reply_poller thread.
    """
    while not _stop_event.is_set():
        try:
            async with async_session() as db:
                result = await db.execute(
                    select(OutEmailAccount).where(
                        OutEmailAccount.is_active.is_(True),
                        OutEmailAccount.refresh_token.isnot(None),
                    )
                )
                accounts = list(result.scalars().all())

                total_replies = 0
                for account in accounts:
                    try:
                        svc = ReplyPollingService(db, account)
                        count = await svc.check_for_replies(since_days=7)
                        total_replies += count
                        logger.info(
                            "Reply poll for %s: %d new replies", account.email, count
                        )
                    except Exception as e:
                        logger.error("Reply poll error for %s: %s", account.email, e)
                        continue

                if total_replies > 0:
                    logger.info("Reply poller cycle: %d total new replies", total_replies)

        except Exception:
            logger.exception("Reply poller error")

        await asyncio.sleep(300)  # 5 minutes


async def sequence_executor():
    """Process due sequence enrollment steps.
    Calls SequenceService.execute_due_enrollments() which queries
    enrollments where next_step_at <= now() and status = 'active'.
    """
    while not _stop_event.is_set():
        try:
            async with async_session() as db:
                svc = SequenceService(db)
                executed = await svc.execute_due_enrollments()
                if executed > 0:
                    logger.info("Sequence executor: processed %d steps", executed)

        except Exception:
            logger.exception("Sequence executor error")

        await asyncio.sleep(600)  # 10 minutes


async def followup_sender():
    """Send due campaign follow-ups.
    Ported from MPS FollowupScheduler.check_and_send_followups().
    Iterates campaigns with followup_enabled, checks each followup rule,
    finds eligible send_logs, and sends follow-up emails in-thread.
    """
    while not _stop_event.is_set():
        try:
            async with async_session() as db:
                campaigns_result = await db.execute(
                    select(OutCampaign).where(
                        OutCampaign.followup_enabled.is_(True),
                        OutCampaign.status.in_(["completed", "sending"]),
                    )
                )
                campaigns = list(campaigns_result.scalars().all())

                total_sent = 0
                for campaign in campaigns:
                    try:
                        sent = await _process_campaign_followups(db, campaign)
                        total_sent += sent
                    except RateLimitExceeded:
                        logger.warning(
                            "Rate limit hit during followup for campaign %s", campaign.id
                        )
                        break
                    except Exception as e:
                        logger.error(
                            "Followup error for campaign %s: %s", campaign.id, e
                        )

                if total_sent > 0:
                    logger.info("Follow-up sender: sent %d follow-up emails", total_sent)

        except Exception:
            logger.exception("Follow-up sender error")

        await asyncio.sleep(1800)  # 30 minutes


async def _process_campaign_followups(db: AsyncSession, campaign: OutCampaign) -> int:
    """Process follow-ups for a single campaign.
    Ported from MPS FollowupScheduler._process_campaign_followups().
    """
    rules_result = await db.execute(
        select(OutFollowupRule)
        .where(OutFollowupRule.campaign_id == campaign.id)
        .order_by(OutFollowupRule.step_number)
    )
    rules = list(rules_result.scalars().all())
    if not rules:
        return 0

    if not campaign.sender_email_id:
        return 0
    acct_result = await db.execute(
        select(OutEmailAccount).where(OutEmailAccount.id == campaign.sender_email_id)
    )
    account = acct_result.scalar_one_or_none()
    if not account:
        return 0

    gmail = GmailService(db, account)
    template_engine = EmailTemplateEngine()
    total_sent = 0

    for rule in rules:
        previous_step = rule.step_number - 1
        cutoff = datetime.now(timezone.utc) - timedelta(days=rule.delay_days)

        eligible_result = await db.execute(
            select(OutSendLog).where(
                OutSendLog.campaign_id == campaign.id,
                OutSendLog.followup_step == previous_step,
                OutSendLog.status == "sent",
                OutSendLog.sent_at <= cutoff,
                OutSendLog.thread_id.isnot(None),
                OutSendLog.message_id.isnot(None),
                OutSendLog.replied_at.is_(None),
                OutSendLog.reply_classification.notin_(["human_reply", "bounce"]),
            )
        )
        eligible_logs = list(eligible_result.scalars().all())

        for log in eligible_logs:
            dup_check = await db.execute(
                select(OutSendLog).where(
                    OutSendLog.campaign_id == campaign.id,
                    OutSendLog.recipient_email == log.recipient_email,
                    OutSendLog.followup_step == rule.step_number,
                )
            )
            if dup_check.scalar_one_or_none():
                continue

            variables = {
                "first_name": (
                    (log.recipient_name or "").split()[0] if log.recipient_name else ""
                ),
                "last_name": (
                    " ".join((log.recipient_name or "").split()[1:])
                    if log.recipient_name
                    else ""
                ),
                "company_name": "",
                "your_name": account.display_name or account.email.split("@")[0],
            }

            subject = template_engine.substitute_variables(
                rule.subject_template, variables
            )
            body = template_engine.substitute_variables(rule.body_template, variables)
            html_body = body
            if not body.strip().startswith("<"):
                html_body = (
                    f"<html><body><p>{body.replace(chr(10), '<br>')}</p></body></html>"
                )

            result = await gmail.send_reply_in_thread(
                to_email=log.recipient_email,
                subject=subject,
                body=html_body,
                thread_id=log.thread_id,
                in_reply_to_message_id=log.message_id,
                from_email=account.email,
                is_html=True,
            )

            if result["success"]:
                followup_log = OutSendLog(
                    campaign_id=campaign.id,
                    contact_id=log.contact_id,
                    variant_id=log.variant_id,
                    variant_name=log.variant_name,
                    recipient_email=log.recipient_email,
                    recipient_name=log.recipient_name,
                    subject=subject,
                    body=body,
                    status="sent",
                    sent_at=datetime.now(timezone.utc),
                    message_id=result.get("message_id"),
                    thread_id=result.get("thread_id"),
                    followup_step=rule.step_number,
                    parent_send_log_id=log.id,
                )
                db.add(followup_log)
                campaign.total_sent = (campaign.total_sent or 0) + 1
                await db.commit()
                total_sent += 1

    return total_sent


async def daily_limit_resumer():
    """Resume campaigns paused by daily send limits.
    Ported from MPS scheduler.py daily_limit_resume thread.
    Resets daily_sent_count on accounts and resumes paused campaigns.
    """
    while not _stop_event.is_set():
        try:
            async with async_session() as db:
                now = datetime.now(timezone.utc)

                accts_result = await db.execute(
                    select(OutEmailAccount).where(
                        OutEmailAccount.is_active.is_(True),
                        OutEmailAccount.daily_sent_count > 0,
                    )
                )
                for acct in accts_result.scalars().all():
                    if (
                        not acct.last_daily_reset
                        or acct.last_daily_reset <= now - timedelta(hours=24)
                    ):
                        acct.daily_sent_count = 0
                        acct.last_daily_reset = now
                        logger.info("Reset daily send count for %s", acct.email)

                paused_result = await db.execute(
                    select(OutCampaign).where(
                        OutCampaign.status == "paused_daily_limit",
                    )
                )
                for campaign in paused_result.scalars().all():
                    if campaign.sender_email_id:
                        sender_result = await db.execute(
                            select(OutEmailAccount).where(
                                OutEmailAccount.id == campaign.sender_email_id,
                            )
                        )
                        sender = sender_result.scalar_one_or_none()
                        if sender and sender.daily_sent_count == 0:
                            campaign.status = "sending"
                            logger.info(
                                "Resumed campaign %s (was paused_daily_limit)",
                                campaign.id,
                            )

                await db.commit()

        except Exception:
            logger.exception("Daily limit resumer error")

        await asyncio.sleep(1800)  # 30 minutes


async def start_background_tasks():
    """Start all background tasks. Called from FastAPI lifespan."""
    asyncio.create_task(reply_poller())
    asyncio.create_task(sequence_executor())
    asyncio.create_task(followup_sender())
    asyncio.create_task(daily_limit_resumer())
    logger.info("Outreach background tasks started")


async def stop_background_tasks():
    """Stop all background tasks. Called from FastAPI lifespan."""
    _stop_event.set()
    logger.info("Outreach background tasks stopped")
