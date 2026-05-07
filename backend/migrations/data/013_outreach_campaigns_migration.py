"""
Migrate campaigns from MPS Commercial + ContactSwift -> outreach tables.

Source 1: MPS Commercial (campaigns, campaign_variants, outreach_log,
          conversation_messages, email_accounts)
Source 2: ContactSwift (contactswift_campaigns, contactswift_campaign_variants,
          contactswift_outreach_logs, contactswift_conversation_messages,
          contactswift_email_accounts)

Email accounts: deduplicate on email address (MPS and ContactSwift share
the same "MPS Internal" Gmail OAuth client, so accounts may overlap).

Campaigns: no dedup needed (different systems, different campaigns).
Just assign org_node_id and port all data.

Send logs / outreach: port with contact_id mapping
(map old contact IDs to new sales_contact UUIDs via source_system + source_id).

Run: python -m backend.migrations.data.013_outreach_campaigns_migration
"""

import asyncio
import logging
import os
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Contact ID mapping helper
# ---------------------------------------------------------------------------

async def build_contact_id_map(
    target_db: AsyncSession,
    source_system: str,
) -> dict[str, str]:
    """Build a mapping of old source_id -> new sales_contact.id for a given source_system.

    This allows us to relink send logs to the correct migrated contact.
    """
    result = await target_db.execute(
        text("""
            SELECT source_id, id::text FROM sales_contact
            WHERE source_system = :source_system AND source_id IS NOT NULL
        """),
        {"source_system": source_system},
    )
    return {row[0]: row[1] for row in result.fetchall()}


# ---------------------------------------------------------------------------
# Email accounts migration (with dedup on email address)
# ---------------------------------------------------------------------------

async def migrate_email_accounts(
    target_db: AsyncSession,
    source_db_url: str,
    source_system: str,
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
    table_name: str = "email_accounts",
) -> tuple[dict[str, int], dict[str, str]]:
    """Migrate email accounts, deduplicating on email address.

    Returns stats and source_id -> new_uuid map.
    """
    stats = {"inserted": 0, "skipped_dupe": 0, "errors": 0}
    account_id_map: dict[str, str] = {}

    engine = create_async_engine(source_db_url)
    async with engine.connect() as conn:
        # Introspect columns once so we can tolerate schema drift between
        # mps_db (has `name`) and older dumps (had `display_name`/`provider`)
        cols_result = await conn.execute(text(f"""
            SELECT column_name FROM information_schema.columns
            WHERE table_schema='public' AND table_name='{table_name}'
        """))
        available = {r[0] for r in cols_result.fetchall()}

        name_col = "display_name" if "display_name" in available \
                   else ("name" if "name" in available else None)
        provider_col = "provider" if "provider" in available else None
        select_cols = ["id", "email"]
        if name_col:
            select_cols.append(f"{name_col} AS display_name")
        if provider_col:
            select_cols.append("provider")
        select_cols += [
            "access_token", "refresh_token", "token_expiry",
            "is_active", "created_at",
        ]

        result = await conn.execute(text(
            f"SELECT {', '.join(select_cols)} FROM {table_name}"
        ))
        rows = [dict(r) for r in result.mappings()]
    await engine.dispose()

    for row in rows:
        email_addr = (row.get("email") or "").strip().lower()
        if not email_addr:
            continue

        old_id = str(row["id"])

        # Check if this email already exists in the target
        existing = await target_db.execute(
            text("SELECT id::text FROM out_email_account WHERE email = :email"),
            {"email": email_addr},
        )
        existing_row = existing.fetchone()

        if existing_row:
            account_id_map[old_id] = existing_row[0]
            stats["skipped_dupe"] += 1
            continue

        new_id = str(uuid.uuid4())
        account_id_map[old_id] = new_id

        try:
            await target_db.execute(
                text("""
                    INSERT INTO out_email_account (
                        id, org_node_id, owner_id,
                        email, display_name, provider,
                        access_token, refresh_token, token_expiry,
                        is_active, source_system, source_id,
                        daily_sent_count, hourly_sent_count,
                        needs_reauth,
                        created_at, updated_at
                    ) VALUES (
                        :id, :org_node_id, :owner_id,
                        :email, :display_name, :provider,
                        :access_token, :refresh_token, :token_expiry,
                        :is_active, :source_system, :source_id,
                        0, 0,
                        false,
                        COALESCE(:created_at_src, NOW()), NOW()
                    )
                """),
                {
                    "id": new_id,
                    "org_node_id": str(org_node_id),
                    "owner_id": str(system_user_id),
                    "email": email_addr,
                    "display_name": row.get("display_name"),
                    "provider": row.get("provider", "google"),
                    "access_token": row.get("access_token", ""),
                    "refresh_token": row.get("refresh_token", ""),
                    "token_expiry": row.get("token_expiry"),
                    "is_active": row.get("is_active", True),
                    "source_system": source_system,
                    "source_id": old_id,
                    "created_at_src": row.get("created_at"),
                },
            )
            stats["inserted"] += 1
        except Exception:
            logger.exception("Failed to insert email account %s", email_addr)
            stats["errors"] += 1

    await target_db.commit()
    return stats, account_id_map


# ---------------------------------------------------------------------------
# Campaigns migration
# ---------------------------------------------------------------------------

async def migrate_campaigns(
    target_db: AsyncSession,
    source_db_url: str,
    source_system: str,
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
    account_id_map: dict[str, str],
    campaigns_table: str = "campaigns",
    variants_table: str = "campaign_variants",
) -> tuple[dict[str, int], dict[str, str]]:
    """Migrate campaigns and their A/B variants.

    Returns stats and campaign source_id -> new_uuid map.
    """
    stats = {"campaigns": 0, "variants": 0, "errors": 0}
    campaign_id_map: dict[str, str] = {}

    engine = create_async_engine(source_db_url)
    async with engine.connect() as conn:
        # Introspect campaigns columns since MPS vs older ContactSwift dumps
        # have drifted (sender_email_id vs email_account_id, etc.)
        cols_result = await conn.execute(text(f"""
            SELECT column_name FROM information_schema.columns
            WHERE table_schema='public' AND table_name='{campaigns_table}'
        """))
        available = {r[0] for r in cols_result.fetchall()}

        sender_col = (
            "sender_email_id" if "sender_email_id" in available
            else ("email_account_id" if "email_account_id" in available else None)
        )

        optional = []
        for c in (
            "daily_send_limit", "skip_weekends", "is_ab_test",
            "total_bounced", "total_failed",
        ):
            if c in available:
                optional.append(c)

        sender_select = (
            f"{sender_col} AS email_account_id" if sender_col
            else "NULL::integer AS email_account_id"
        )

        select_cols = [
            "id", "name", "description",
            "subject_template", "body_template",
            "status", sender_select,
            "total_recipients", "total_sent", "total_opened",
            "total_clicked", "total_replied",
            "scheduled_at", "started_at", "completed_at",
            "send_delay_seconds",
            "created_at",
        ] + optional

        # Campaigns
        camp_result = await conn.execute(text(
            f"SELECT {', '.join(select_cols)} FROM {campaigns_table}"
        ))
        campaign_rows = [dict(r) for r in camp_result.mappings()]

        # Variants
        var_result = await conn.execute(text(f"""
            SELECT id, campaign_id, variant_name, subject_template, body_template,
                   weight, hypothesis,
                   total_sent, total_opened, total_clicked, total_replied, total_bounced
            FROM {variants_table}
        """))
        variant_rows = [dict(r) for r in var_result.mappings()]

    await engine.dispose()

    # Group variants by campaign
    variants_by_campaign: dict[str, list[dict]] = {}
    for v in variant_rows:
        cid = str(v["campaign_id"])
        variants_by_campaign.setdefault(cid, []).append(v)

    for camp in campaign_rows:
        old_id = str(camp["id"])
        new_id = str(uuid.uuid4())
        campaign_id_map[old_id] = new_id

        sender_id = None
        if camp.get("email_account_id"):
            sender_id = account_id_map.get(str(camp["email_account_id"]))

        try:
            await target_db.execute(
                text("""
                    INSERT INTO out_campaign (
                        id, org_node_id, created_by, owner_id, sender_email_id,
                        name, description, channel,
                        subject_template, body_template,
                        status, is_ab_test,
                        total_recipients, total_sent, total_opened,
                        total_clicked, total_replied, total_bounced, total_failed,
                        scheduled_at, started_at, completed_at,
                        send_delay_seconds, daily_send_limit, skip_weekends,
                        requires_approval, followup_enabled, max_followups,
                        created_at, updated_at
                    ) VALUES (
                        :id, :org_node_id, :created_by, :owner_id, :sender_email_id,
                        :name, :description, 'email',
                        :subject_template, :body_template,
                        :status, :is_ab_test,
                        :total_recipients, :total_sent, :total_opened,
                        :total_clicked, :total_replied, :total_bounced, :total_failed,
                        :scheduled_at, :started_at, :completed_at,
                        :send_delay_seconds, :daily_send_limit, :skip_weekends,
                        false, false, 0,
                        COALESCE(:created_at_src, NOW()), NOW()
                    )
                """),
                {
                    "id": new_id,
                    "org_node_id": str(org_node_id),
                    "created_by": str(system_user_id),
                    "owner_id": str(system_user_id),
                    "sender_email_id": sender_id,
                    "name": camp.get("name", "Untitled Campaign"),
                    "description": camp.get("description"),
                    "subject_template": camp.get("subject_template", ""),
                    "body_template": camp.get("body_template", ""),
                    "status": camp.get("status", "draft"),
                    "is_ab_test": camp.get("is_ab_test", False),
                    "total_recipients": camp.get("total_recipients", 0),
                    "total_sent": camp.get("total_sent", 0),
                    "total_opened": camp.get("total_opened", 0),
                    "total_clicked": camp.get("total_clicked", 0),
                    "total_replied": camp.get("total_replied", 0),
                    "total_bounced": camp.get("total_bounced", 0),
                    "total_failed": camp.get("total_failed", 0),
                    "scheduled_at": camp.get("scheduled_at"),
                    "started_at": camp.get("started_at"),
                    "completed_at": camp.get("completed_at"),
                    "send_delay_seconds": camp.get("send_delay_seconds", 3),
                    "daily_send_limit": camp.get("daily_send_limit"),
                    "skip_weekends": camp.get("skip_weekends", False),
                    "created_at_src": camp.get("created_at"),
                },
            )
            stats["campaigns"] += 1

            # Insert variants for this campaign
            for var in variants_by_campaign.get(old_id, []):
                await target_db.execute(
                    text("""
                        INSERT INTO out_campaign_variant (
                            id, campaign_id, variant_name,
                            subject_template, body_template,
                            weight, hypothesis,
                            total_sent, total_opened, total_clicked,
                            total_replied, total_bounced,
                            created_at, updated_at
                        ) VALUES (
                            :id, :campaign_id, :variant_name,
                            :subject_template, :body_template,
                            :weight, :hypothesis,
                            :total_sent, :total_opened, :total_clicked,
                            :total_replied, :total_bounced,
                            NOW(), NOW()
                        )
                    """),
                    {
                        "id": str(uuid.uuid4()),
                        "campaign_id": new_id,
                        "variant_name": var.get("variant_name", "A"),
                        "subject_template": var.get("subject_template", ""),
                        "body_template": var.get("body_template", ""),
                        "weight": var.get("weight", 0.5),
                        "hypothesis": var.get("hypothesis"),
                        "total_sent": var.get("total_sent", 0),
                        "total_opened": var.get("total_opened", 0),
                        "total_clicked": var.get("total_clicked", 0),
                        "total_replied": var.get("total_replied", 0),
                        "total_bounced": var.get("total_bounced", 0),
                    },
                )
                stats["variants"] += 1

        except Exception:
            logger.exception("Failed to insert campaign %s", camp.get("name"))
            stats["errors"] += 1

    await target_db.commit()
    return stats, campaign_id_map


# ---------------------------------------------------------------------------
# Send logs / outreach migration
# ---------------------------------------------------------------------------

async def migrate_send_logs(
    target_db: AsyncSession,
    source_db_url: str,
    source_system: str,
    campaign_id_map: dict[str, str],
    contact_id_map: dict[str, str],
    outreach_table: str = "outreach_log",
) -> dict[str, int]:
    """Migrate send logs with campaign and contact ID remapping."""
    stats = {"inserted": 0, "skipped_no_campaign": 0, "errors": 0}

    engine = create_async_engine(source_db_url)
    async with engine.connect() as conn:
        result = await conn.execute(text(f"""
            SELECT id, campaign_id, contact_id,
                   recipient_email, recipient_name,
                   subject, body, sent_at,
                   message_id, thread_id,
                   status, opened_at, clicked_at, replied_at,
                   reply_content, reply_classification,
                   error_message, variant_name,
                   followup_step
            FROM {outreach_table}
        """))
        rows = [dict(r) for r in result.mappings()]
    await engine.dispose()

    for row in rows:
        old_campaign_id = str(row["campaign_id"]) if row.get("campaign_id") else None
        new_campaign_id = campaign_id_map.get(old_campaign_id) if old_campaign_id else None

        if old_campaign_id and not new_campaign_id:
            stats["skipped_no_campaign"] += 1
            continue

        old_contact_id = str(row["contact_id"]) if row.get("contact_id") else None
        new_contact_id = contact_id_map.get(old_contact_id) if old_contact_id else None

        try:
            async with target_db.begin_nested():
                await target_db.execute(
                    text("""
                        INSERT INTO out_send_log (
                            id, campaign_id, contact_id,
                            recipient_email, recipient_name,
                            channel, subject, body, sent_at,
                            message_id, thread_id,
                            status, opened_at, clicked_at, replied_at,
                            reply_content, reply_classification,
                            error_message, variant_name,
                            followup_step, created_at
                        ) VALUES (
                            :id, :campaign_id, :contact_id,
                            :recipient_email, :recipient_name,
                            'email', :subject, :body, :sent_at,
                            :message_id, :thread_id,
                            :status, :opened_at, :clicked_at, :replied_at,
                            :reply_content, :reply_classification,
                            :error_message, :variant_name,
                            :followup_step, NOW()
                        )
                    """),
                    {
                        "id": str(uuid.uuid4()),
                        "campaign_id": new_campaign_id,
                        "contact_id": new_contact_id,
                        "recipient_email": (row.get("recipient_email") or "")[:255],
                        "recipient_name": (row.get("recipient_name") or None),
                        "subject": row.get("subject"),
                        "body": row.get("body"),
                        "sent_at": row.get("sent_at"),
                        "message_id": (row.get("message_id") or None),
                        "thread_id": (row.get("thread_id") or None),
                        "status": (row.get("status") or "sent")[:30],
                        "opened_at": row.get("opened_at"),
                        "clicked_at": row.get("clicked_at"),
                        "replied_at": row.get("replied_at"),
                        "reply_content": row.get("reply_content"),
                        "reply_classification": (
                            (row.get("reply_classification") or None)
                        ),
                        "error_message": row.get("error_message"),
                        "variant_name": row.get("variant_name"),
                        "followup_step": row.get("followup_step") or 0,
                    },
                )
            stats["inserted"] += 1
        except Exception as exc:
            # Log first 5 errors with full traceback, rest just count
            if stats["errors"] < 5:
                logger.exception(
                    "Failed to insert send log for %s (error #%d)",
                    row.get("recipient_email"),
                    stats["errors"] + 1,
                )
            else:
                logger.debug(
                    "send log error #%d: %s",
                    stats["errors"] + 1,
                    str(exc)[:200],
                )
            stats["errors"] += 1

    await target_db.commit()
    return stats


# ---------------------------------------------------------------------------
# Conversation messages / replies migration
# ---------------------------------------------------------------------------

async def migrate_replies(
    target_db: AsyncSession,
    source_db_url: str,
    messages_table: str = "conversation_messages",
) -> dict[str, int]:
    """Migrate conversation messages as out_reply records.

    Links to send logs by matching on thread_id.
    """
    stats = {"inserted": 0, "skipped_no_thread": 0, "errors": 0}

    engine = create_async_engine(source_db_url)
    async with engine.connect() as conn:
        result = await conn.execute(text(f"""
            SELECT id, message_id, thread_id, in_reply_to,
                   direction, from_email, to_email,
                   subject, body, html_body,
                   sent_at, received_at
            FROM {messages_table}
        """))
        rows = [dict(r) for r in result.mappings()]
    await engine.dispose()

    for row in rows:
        thread_id = row.get("thread_id")
        if not thread_id:
            stats["skipped_no_thread"] += 1
            continue

        # Find the matching send log by thread_id
        send_log = await target_db.execute(
            text("SELECT id::text FROM out_send_log WHERE thread_id = :thread_id LIMIT 1"),
            {"thread_id": thread_id},
        )
        send_log_row = send_log.fetchone()
        if not send_log_row:
            stats["skipped_no_thread"] += 1
            continue

        # out_reply.direction is a Postgres enum with UPPERCASE labels
        direction_raw = (row.get("direction") or "received").upper()
        direction = direction_raw if direction_raw in ("SENT", "RECEIVED") else "RECEIVED"

        try:
            async with target_db.begin_nested():
                await target_db.execute(
                    text("""
                        INSERT INTO out_reply (
                            id, send_log_id,
                            message_id, thread_id, in_reply_to,
                            direction, from_email, to_email,
                            subject, body, html_body,
                            sent_at, received_at, created_at
                        ) VALUES (
                            :id, :send_log_id,
                            :message_id, :thread_id, :in_reply_to,
                            :direction, :from_email, :to_email,
                            :subject, :body, :html_body,
                            :sent_at, :received_at, NOW()
                        )
                        ON CONFLICT (message_id) DO NOTHING
                    """),
                    {
                        "id": str(uuid.uuid4()),
                        "send_log_id": send_log_row[0],
                        "message_id": row.get("message_id"),
                        "thread_id": thread_id,
                        "in_reply_to": row.get("in_reply_to"),
                        "direction": direction,
                        "from_email": row.get("from_email") or "",
                        "to_email": row.get("to_email") or "",
                        "subject": row.get("subject"),
                        "body": row.get("body"),
                        "html_body": row.get("html_body"),
                        "sent_at": row.get("sent_at"),
                        "received_at": row.get("received_at"),
                    },
                )
            stats["inserted"] += 1
        except Exception as exc:
            if stats["errors"] < 3:
                logger.exception(
                    "Failed to insert reply %s", row.get("message_id")
                )
            else:
                logger.debug("reply error: %s", str(exc)[:200])
            stats["errors"] += 1

    await target_db.commit()
    return stats


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    mps_db_url = os.environ.get("MPS_DB_URL", "")
    cs_db_url = os.environ.get("CONTACTSWIFT_DB_URL", "")
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    system_user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))

    logger.info("=== Outreach Campaigns Migration ===")

    engine = create_async_engine(target_db_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Build contact ID maps for relinking send logs
        mps_contact_map = await build_contact_id_map(session, "mps_catalyst")
        cs_contact_map = await build_contact_id_map(session, "contactswift")

        # --- MPS Commercial ---
        if mps_db_url:
            logger.info("--- Migrating MPS Commercial outreach data ---")

            acct_stats, mps_acct_map = await migrate_email_accounts(
                session, mps_db_url, "mps_catalyst", org_node_id, system_user_id,
                table_name="email_accounts",
            )
            logger.info("  Email accounts: %d inserted, %d deduped, %d errors",
                        acct_stats["inserted"], acct_stats["skipped_dupe"], acct_stats["errors"])

            camp_stats, mps_camp_map = await migrate_campaigns(
                session, mps_db_url, "mps_catalyst", org_node_id, system_user_id,
                mps_acct_map,
                campaigns_table="campaigns",
                variants_table="campaign_variants",
            )
            logger.info("  Campaigns: %d, Variants: %d, Errors: %d",
                        camp_stats["campaigns"], camp_stats["variants"], camp_stats["errors"])

            log_stats = await migrate_send_logs(
                session, mps_db_url, "mps_catalyst",
                mps_camp_map, mps_contact_map,
                outreach_table="outreach_log",
            )
            logger.info("  Send logs: %d inserted, %d skipped, %d errors",
                        log_stats["inserted"], log_stats["skipped_no_campaign"], log_stats["errors"])

            reply_stats = await migrate_replies(
                session, mps_db_url,
                messages_table="conversation_messages",
            )
            logger.info("  Replies: %d inserted, %d skipped, %d errors",
                        reply_stats["inserted"], reply_stats["skipped_no_thread"], reply_stats["errors"])
        else:
            logger.warning("MPS_DB_URL not set, skipping MPS outreach migration")

        # --- ContactSwift ---
        if cs_db_url:
            logger.info("--- Migrating ContactSwift outreach data ---")

            cs_acct_stats, cs_acct_map = await migrate_email_accounts(
                session, cs_db_url, "contactswift", org_node_id, system_user_id,
                table_name="contactswift_email_accounts",
            )
            logger.info("  Email accounts: %d inserted, %d deduped, %d errors",
                        cs_acct_stats["inserted"], cs_acct_stats["skipped_dupe"], cs_acct_stats["errors"])

            cs_camp_stats, cs_camp_map = await migrate_campaigns(
                session, cs_db_url, "contactswift", org_node_id, system_user_id,
                cs_acct_map,
                campaigns_table="contactswift_campaigns",
                variants_table="contactswift_campaign_variants",
            )
            logger.info("  Campaigns: %d, Variants: %d, Errors: %d",
                        cs_camp_stats["campaigns"], cs_camp_stats["variants"], cs_camp_stats["errors"])

            cs_log_stats = await migrate_send_logs(
                session, cs_db_url, "contactswift",
                cs_camp_map, cs_contact_map,
                outreach_table="contactswift_outreach_logs",
            )
            logger.info("  Send logs: %d inserted, %d skipped, %d errors",
                        cs_log_stats["inserted"], cs_log_stats["skipped_no_campaign"], cs_log_stats["errors"])

            cs_reply_stats = await migrate_replies(
                session, cs_db_url,
                messages_table="contactswift_conversation_messages",
            )
            logger.info("  Replies: %d inserted, %d skipped, %d errors",
                        cs_reply_stats["inserted"], cs_reply_stats["skipped_no_thread"], cs_reply_stats["errors"])
        else:
            logger.warning("CONTACTSWIFT_DB_URL not set, skipping ContactSwift outreach migration")

    await engine.dispose()
    logger.info("=== Outreach Migration Complete ===")


if __name__ == "__main__":
    asyncio.run(main())
