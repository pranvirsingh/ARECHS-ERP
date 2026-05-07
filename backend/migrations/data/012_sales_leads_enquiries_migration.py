"""
Migrate leads and enquiries from New ERP -> sales_lead, sales_enquiry, sales_follow_up.

Source: New ERP SQL Server
Tables:
  - Tbl_Lead: company, contact, email, phone, type, source, BU, status, verified, turnover
  - Tbl_Enquiry: enquiry_number, date, taken_by, assigned_to, status, priority, source, BU
  - Tbl_Enquiry_FollowUp: follow-up chain per enquiry

Field mapping from New ERP dropdown values:
  Lead:
    DDType / PartyType         -> lead_type (end_user, distributor, manufacturer, trader, agent)
    DDSource / QuerySource     -> source (website_form, campaign, referral, trade_show, cold_call, manual)
    DDBusinessUnit / Division  -> business_unit
    DDStatus / LeadStatus      -> status (new, contacted, qualified, converted, lost)
    DDVerified / LeadVerified  -> verified_status (unverified, verified, rejected)
    DDPriority / TurnOver      -> turnover_range

  Enquiry:
    QueryStatus                -> status (open, in_progress, quoted, won, lost, closed)
    QueryPriority              -> priority (low, normal, high, urgent)
    QuerySource                -> source
    Division                   -> business_unit
    Product grid               -> product_requirements JSONB

Run: python -m backend.migrations.data.012_sales_leads_enquiries_migration
"""

import asyncio
import logging
import os
import uuid
from datetime import datetime
from typing import Any

import pyodbc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# New ERP value normalization maps
# ---------------------------------------------------------------------------

LEAD_TYPE_MAP = {
    "End User": "end_user",
    "Distributor": "distributor",
    "Manufacturer": "manufacturer",
    "Trader": "trader",
    "Agent": "agent",
}

LEAD_SOURCE_MAP = {
    "Website": "website_form",
    "Website Form": "website_form",
    "Campaign": "campaign",
    "Email Campaign": "campaign",
    "Referral": "referral",
    "Reference": "referral",
    "Trade Show": "trade_show",
    "Exhibition": "trade_show",
    "Cold Call": "cold_call",
    "Walk In": "manual",
    "Manual": "manual",
    "Direct": "manual",
}

LEAD_STATUS_MAP = {
    "New": "new",
    "Open": "new",
    "Contacted": "contacted",
    "Follow Up": "contacted",
    "Qualified": "qualified",
    "Converted": "converted",
    "Won": "converted",
    "Lost": "lost",
    "Closed": "lost",
    "Rejected": "lost",
}

VERIFIED_STATUS_MAP = {
    "Verified": "verified",
    "Yes": "verified",
    "Unverified": "unverified",
    "No": "unverified",
    "Pending": "unverified",
    "Rejected": "rejected",
}

ENQUIRY_STATUS_MAP = {
    "Open": "open",
    "New": "open",
    "In Progress": "in_progress",
    "WIP": "in_progress",
    "Quoted": "quoted",
    "Quote Sent": "quoted",
    "Won": "won",
    "Closed Won": "won",
    "Lost": "lost",
    "Closed Lost": "lost",
    "Closed": "closed",
}

ENQUIRY_PRIORITY_MAP = {
    "Low": "low",
    "Normal": "normal",
    "Medium": "normal",
    "High": "high",
    "Urgent": "urgent",
    "Critical": "urgent",
}


def normalize_map(value: str | None, mapping: dict[str, str], default: str = "") -> str:
    if not value or not value.strip():
        return default
    return mapping.get(value.strip(), mapping.get(value.strip().title(), default))


# ---------------------------------------------------------------------------
# Extract leads from New ERP
# ---------------------------------------------------------------------------

async def extract_leads(new_erp_conn_str: str) -> list[dict[str, Any]]:
    """Read leads from Tbl_Lead."""
    leads: list[dict[str, Any]] = []
    logger.info("Extracting leads from New ERP...")

    conn = pyodbc.connect(new_erp_conn_str)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT LeadID, CompanyName, ContactName, Email, Phone, Designation,
               PartyType, QuerySource, Division, LeadStatus,
               LeadVerifiedStatus, TurnOver,
               Remarks, CreatedDate, FollowUpDate
        FROM Tbl_Lead
        WHERE ISNULL(CompanyName, '') <> '' OR ISNULL(ContactName, '') <> ''
    """)

    for row in cursor.fetchall():
        leads.append({
            "source_id": str(row.LeadID),
            "company_name": (row.CompanyName or "").strip() or None,
            "contact_name": (row.ContactName or "").strip() or None,
            "email": (row.Email or "").strip() or None,
            "phone": (row.Phone or "").strip() or None,
            "title": (row.Designation or "").strip() or None,
            "lead_type": normalize_map(row.PartyType, LEAD_TYPE_MAP, "end_user"),
            "source": normalize_map(row.QuerySource, LEAD_SOURCE_MAP, "manual"),
            "business_unit": (row.Division or "").strip() or None,
            "status": normalize_map(row.LeadStatus, LEAD_STATUS_MAP, "new"),
            "verified_status": normalize_map(row.LeadVerifiedStatus, VERIFIED_STATUS_MAP, "unverified"),
            "turnover_range": (row.TurnOver or "").strip() or None,
            "notes": (row.Remarks or "").strip() or None,
            "created_date": row.CreatedDate,
            "next_followup": row.FollowUpDate,
        })

    cursor.close()
    conn.close()
    logger.info("Extracted %d leads", len(leads))
    return leads


# ---------------------------------------------------------------------------
# Extract enquiries from New ERP
# ---------------------------------------------------------------------------

async def extract_enquiries(new_erp_conn_str: str) -> list[dict[str, Any]]:
    """Read enquiries from Tbl_Enquiry with product grid."""
    enquiries: list[dict[str, Any]] = []
    logger.info("Extracting enquiries from New ERP...")

    conn = pyodbc.connect(new_erp_conn_str)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT e.EnquiryID, e.EnquiryNo, e.EnquiryDate, e.TakenBy, e.AssignedTo,
               e.QueryStatus, e.QueryPriority, e.QuerySource, e.Division,
               e.Description, e.Remarks, e.ContactID, e.CompanyName,
               e.CreatedDate
        FROM Tbl_Enquiry e
    """)

    enquiry_rows = cursor.fetchall()

    # Load product requirements for each enquiry
    product_reqs: dict[str, list[dict]] = {}
    cursor.execute("""
        SELECT EnquiryID, Category, SubCategory, Product, Qty
        FROM Tbl_Enquiry_Products
    """)
    for row in cursor.fetchall():
        eid = str(row.EnquiryID)
        product_reqs.setdefault(eid, []).append({
            "category": (row.Category or "").strip(),
            "sub_category": (row.SubCategory or "").strip(),
            "product": (row.Product or "").strip(),
            "qty": (row.Qty or "").strip(),
        })

    for row in enquiry_rows:
        eid = str(row.EnquiryID)
        enquiries.append({
            "source_id": eid,
            "enquiry_number": (row.EnquiryNo or "").strip() or None,
            "enquiry_date": row.EnquiryDate,
            "status": normalize_map(row.QueryStatus, ENQUIRY_STATUS_MAP, "open"),
            "priority": normalize_map(row.QueryPriority, ENQUIRY_PRIORITY_MAP, "normal"),
            "source": normalize_map(row.QuerySource, LEAD_SOURCE_MAP, "manual"),
            "business_unit": (row.Division or "").strip() or None,
            "description": (row.Description or "").strip() or None,
            "remarks": (row.Remarks or "").strip() or None,
            "contact_source_id": str(row.ContactID) if row.ContactID else None,
            "company_name": (row.CompanyName or "").strip() or None,
            "product_requirements": product_reqs.get(eid, []),
            "created_date": row.CreatedDate,
        })

    cursor.close()
    conn.close()
    logger.info("Extracted %d enquiries", len(enquiries))
    return enquiries


# ---------------------------------------------------------------------------
# Extract follow-ups from New ERP
# ---------------------------------------------------------------------------

async def extract_follow_ups(new_erp_conn_str: str) -> list[dict[str, Any]]:
    """Read follow-ups from Tbl_Enquiry_FollowUp."""
    follow_ups: list[dict[str, Any]] = []
    logger.info("Extracting follow-ups from New ERP...")

    conn = pyodbc.connect(new_erp_conn_str)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT FollowUpID, EnquiryID, FollowUpDate, CompletedDate,
               FollowUpType, Notes, Outcome, AssignedTo
        FROM Tbl_Enquiry_FollowUp
        ORDER BY EnquiryID, FollowUpDate
    """)

    for row in cursor.fetchall():
        follow_ups.append({
            "source_id": str(row.FollowUpID),
            "enquiry_source_id": str(row.EnquiryID),
            "scheduled_at": row.FollowUpDate,
            "completed_at": row.CompletedDate,
            "follow_up_type": (row.FollowUpType or "call").strip().lower(),
            "notes": (row.Notes or "").strip() or None,
            "outcome": (row.Outcome or "").strip() or None,
        })

    cursor.close()
    conn.close()
    logger.info("Extracted %d follow-ups", len(follow_ups))
    return follow_ups


# ---------------------------------------------------------------------------
# Load leads into target database
# ---------------------------------------------------------------------------

async def load_leads(
    target_db: AsyncSession,
    leads: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    stats = {"inserted": 0, "errors": 0}

    for lead in leads:
        try:
            await target_db.execute(
                text("""
                    INSERT INTO sales_lead (
                        id, org_node_id, created_by, assigned_to,
                        company_name, contact_name, email, phone, title,
                        lead_type, source, business_unit,
                        status, verified_status, turnover_range,
                        notes, next_followup,
                        source_system, source_id,
                        score, created_at, updated_at
                    ) VALUES (
                        :id, :org_node_id, :created_by, :assigned_to,
                        :company_name, :contact_name, :email, :phone, :title,
                        :lead_type, :source, :business_unit,
                        :status, :verified_status, :turnover_range,
                        :notes, :next_followup,
                        'new_erp', :source_id,
                        0, COALESCE(:created_date, NOW()), NOW()
                    )
                """),
                {
                    "id": str(uuid.uuid4()),
                    "org_node_id": str(org_node_id),
                    "created_by": str(system_user_id),
                    "assigned_to": str(system_user_id),
                    "company_name": lead["company_name"],
                    "contact_name": lead["contact_name"],
                    "email": lead["email"],
                    "phone": lead["phone"],
                    "title": lead["title"],
                    "lead_type": lead["lead_type"],
                    "source": lead["source"],
                    "business_unit": lead["business_unit"],
                    "status": lead["status"],
                    "verified_status": lead["verified_status"],
                    "turnover_range": lead["turnover_range"],
                    "notes": lead["notes"],
                    "next_followup": lead["next_followup"],
                    "source_id": lead["source_id"],
                    "created_date": lead["created_date"],
                },
            )
            stats["inserted"] += 1
        except Exception:
            logger.exception("Failed to insert lead %s", lead["source_id"])
            stats["errors"] += 1

    await target_db.commit()
    return stats


# ---------------------------------------------------------------------------
# Load enquiries into target database
# ---------------------------------------------------------------------------

async def load_enquiries(
    target_db: AsyncSession,
    enquiries: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> tuple[dict[str, int], dict[str, str]]:
    """Insert enquiries and return source_id -> new_uuid map for follow-up linking."""
    stats = {"inserted": 0, "errors": 0}
    enquiry_id_map: dict[str, str] = {}

    for enq in enquiries:
        new_id = str(uuid.uuid4())
        enquiry_id_map[enq["source_id"]] = new_id

        try:
            await target_db.execute(
                text("""
                    INSERT INTO sales_enquiry (
                        id, org_node_id, created_by, taken_by, assigned_to,
                        enquiry_number, enquiry_date,
                        status, priority, source, business_unit,
                        product_requirements, description, remarks,
                        source_system, source_id,
                        created_at, updated_at
                    ) VALUES (
                        :id, :org_node_id, :created_by, :taken_by, :assigned_to,
                        :enquiry_number, :enquiry_date,
                        :status, :priority, :source, :business_unit,
                        :product_requirements, :description, :remarks,
                        'new_erp', :source_id,
                        COALESCE(:created_date, NOW()), NOW()
                    )
                """),
                {
                    "id": new_id,
                    "org_node_id": str(org_node_id),
                    "created_by": str(system_user_id),
                    "taken_by": str(system_user_id),
                    "assigned_to": str(system_user_id),
                    "enquiry_number": enq["enquiry_number"],
                    "enquiry_date": enq["enquiry_date"],
                    "status": enq["status"],
                    "priority": enq["priority"],
                    "source": enq["source"],
                    "business_unit": enq["business_unit"],
                    "product_requirements": enq["product_requirements"] or None,
                    "description": enq["description"],
                    "remarks": enq["remarks"],
                    "source_id": enq["source_id"],
                    "created_date": enq["created_date"],
                },
            )
            stats["inserted"] += 1
        except Exception:
            logger.exception("Failed to insert enquiry %s", enq["source_id"])
            stats["errors"] += 1

    await target_db.commit()
    return stats, enquiry_id_map


# ---------------------------------------------------------------------------
# Load follow-ups into target database
# ---------------------------------------------------------------------------

async def load_follow_ups(
    target_db: AsyncSession,
    follow_ups: list[dict[str, Any]],
    enquiry_id_map: dict[str, str],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    stats = {"inserted": 0, "skipped_no_enquiry": 0, "errors": 0}

    for fu in follow_ups:
        new_enquiry_id = enquiry_id_map.get(fu["enquiry_source_id"])
        if not new_enquiry_id:
            stats["skipped_no_enquiry"] += 1
            continue

        # Normalize follow-up type
        fu_type = fu["follow_up_type"]
        if fu_type not in ("call", "email", "visit", "meeting", "whatsapp"):
            fu_type = "call"

        try:
            await target_db.execute(
                text("""
                    INSERT INTO sales_follow_up (
                        id, org_node_id, created_by, enquiry_id, assigned_to,
                        scheduled_at, completed_at, follow_up_type,
                        notes, outcome,
                        created_at, updated_at
                    ) VALUES (
                        :id, :org_node_id, :created_by, :enquiry_id, :assigned_to,
                        :scheduled_at, :completed_at, :follow_up_type,
                        :notes, :outcome,
                        NOW(), NOW()
                    )
                """),
                {
                    "id": str(uuid.uuid4()),
                    "org_node_id": str(org_node_id),
                    "created_by": str(system_user_id),
                    "enquiry_id": new_enquiry_id,
                    "assigned_to": str(system_user_id),
                    "scheduled_at": fu["scheduled_at"],
                    "completed_at": fu["completed_at"],
                    "follow_up_type": fu_type,
                    "notes": fu["notes"],
                    "outcome": fu["outcome"],
                },
            )
            stats["inserted"] += 1
        except Exception:
            logger.exception("Failed to insert follow-up %s", fu["source_id"])
            stats["errors"] += 1

    await target_db.commit()
    return stats


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    new_erp_conn_str = os.environ.get("NEW_ERP_CONN_STR", "")
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    system_user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))

    logger.info("=== Sales Leads & Enquiries Migration ===")

    if not new_erp_conn_str:
        logger.error("NEW_ERP_CONN_STR not set. Cannot migrate leads/enquiries.")
        return

    # Step 1: Extract
    leads = await extract_leads(new_erp_conn_str)
    enquiries = await extract_enquiries(new_erp_conn_str)
    follow_ups = await extract_follow_ups(new_erp_conn_str)

    # Step 2: Load
    engine = create_async_engine(target_db_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        lead_stats = await load_leads(session, leads, org_node_id, system_user_id)
        enquiry_stats, enquiry_id_map = await load_enquiries(session, enquiries, org_node_id, system_user_id)
        followup_stats = await load_follow_ups(session, follow_ups, enquiry_id_map, org_node_id, system_user_id)

    await engine.dispose()

    # Step 3: Report
    logger.info("=== Migration Complete ===")
    logger.info("  Leads inserted:       %d (errors: %d)", lead_stats["inserted"], lead_stats["errors"])
    logger.info("  Enquiries inserted:   %d (errors: %d)", enquiry_stats["inserted"], enquiry_stats["errors"])
    logger.info("  Follow-ups inserted:  %d (skipped: %d, errors: %d)",
                followup_stats["inserted"], followup_stats["skipped_no_enquiry"], followup_stats["errors"])


if __name__ == "__main__":
    asyncio.run(main())
