"""
Migrate customer complaints from Alpha ERP t_CustomerComplaint2
into qc_customer_complaint.

Source: Alpha ERP SQL Server (203.115.112.61:1433)

Mapping:
  t_CustomerComplaint2 -> qc_customer_complaint
    ComplaintNo -> complaint_number
    ComplaintFrom -> complaint_from
    ComplaintFromEmailID -> complaint_from_email
    ComplaintCategory -> complaint_category
    ComplaintToDept -> complaint_to_dept
    ComplaintType -> complaint_type
    ProductName -> product_name
    CustomerName -> customer_name
    ReceivedOn -> received_on
    BatchNo -> batch_number
    BatchQty -> batch_qty
    ComplaintQty -> complaint_qty
    MfgDate -> mfg_date
    ExpDate -> expiry_date
    InvestigationStartDate -> investigation_start_date
    InvestigationEndDate -> investigation_end_date
    ComplaintDetails -> complaint_details
    RemarksStores -> remarks_stores
    RemarksQC -> remarks_qc
    RemarksProduction -> remarks_production
    IdentificationCause -> identification_cause
    CorrectiveActions -> corrective_actions
    PreventiveActions -> preventive_actions
    Conclusion -> conclusion
    IsClosed -> is_closed

Run: python -m backend.migrations.data.017_quality_complaints
"""

import asyncio
import logging
import os
import uuid
from datetime import date, datetime
from typing import Any

import pyodbc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)


def safe_date(val) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return None


def safe_str(val, max_len: int = 255) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s[:max_len] if s else None


def safe_int(val) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def safe_bool(val) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "y")


# ---------------------------------------------------------------------------
# Extract complaints
# ---------------------------------------------------------------------------

async def extract_complaints(alpha_conn_str: str) -> list[dict[str, Any]]:
    """Extract t_CustomerComplaint2 from Alpha ERP."""
    logger.info("Connecting to Alpha ERP for complaint extraction...")
    conn = pyodbc.connect(alpha_conn_str)
    cursor = conn.cursor()

    complaints: list[dict[str, Any]] = []

    cursor.execute("""
        SELECT ComplaintID, ComplaintNo, ComplaintFrom, ComplaintFromEmailID,
               ComplaintCategory, ComplaintToDept, ComplaintType,
               ProductName, CustomerName, ReceivedOn,
               BatchNo, BatchQty, ComplaintQty,
               MfgDate, ExpDate,
               InvestigationStartDate, InvestigationEndDate,
               ComplaintDetails, RemarksStores, RemarksQC, RemarksProduction,
               IdentificationCause, CorrectiveActions, PreventiveActions,
               Conclusion, IsClosed, ClosedDate
        FROM t_CustomerComplaint2
        ORDER BY ComplaintID
    """)

    for row in cursor.fetchall():
        complaint_number = safe_str(row.ComplaintNo, 20)
        if not complaint_number:
            complaint_number = f"RC{row.ComplaintID:03d}"

        complaints.append({
            "id": str(uuid.uuid4()),
            "complaint_number": complaint_number,
            "complaint_from": safe_str(row.ComplaintFrom) or "Unknown",
            "complaint_from_email": safe_str(row.ComplaintFromEmailID),
            "complaint_category": safe_str(row.ComplaintCategory, 50),
            "complaint_to_dept": safe_str(row.ComplaintToDept, 500),
            "complaint_type": safe_str(row.ComplaintType, 500),
            "product_name": safe_str(row.ProductName),
            "customer_name": safe_str(row.CustomerName),
            "received_on": safe_date(row.ReceivedOn),
            "batch_number": safe_str(row.BatchNo, 50),
            "batch_qty": safe_int(row.BatchQty),
            "complaint_qty": safe_int(row.ComplaintQty),
            "mfg_date": safe_date(row.MfgDate),
            "expiry_date": safe_date(row.ExpDate),
            "investigation_start_date": safe_date(row.InvestigationStartDate),
            "investigation_end_date": safe_date(row.InvestigationEndDate),
            "complaint_details": safe_str(row.ComplaintDetails, 5000),
            "remarks_stores": safe_str(row.RemarksStores, 5000),
            "remarks_qc": safe_str(row.RemarksQC, 5000),
            "remarks_production": safe_str(row.RemarksProduction, 5000),
            "identification_cause": safe_str(row.IdentificationCause, 5000),
            "corrective_actions": safe_str(row.CorrectiveActions, 5000),
            "preventive_actions": safe_str(row.PreventiveActions, 5000),
            "conclusion": safe_str(row.Conclusion, 5000),
            "is_closed": safe_bool(row.IsClosed),
            "closed_date": safe_date(row.ClosedDate),
            "legacy_id": row.ComplaintID,
        })

    logger.info("Extracted %d complaints", len(complaints))

    cursor.close()
    conn.close()
    return complaints


# ---------------------------------------------------------------------------
# Load into target
# ---------------------------------------------------------------------------

async def load_complaints(
    target_db_url: str,
    complaints: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    """Insert complaints into the target database."""
    engine = create_async_engine(target_db_url)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    stats = {"inserted": 0, "errors": 0}

    async with async_session() as session:
        for c in complaints:
            try:
                await session.execute(
                    text("""
                        INSERT INTO qc_customer_complaint (
                            id, org_node_id, complaint_number,
                            complaint_from, complaint_from_email,
                            complaint_category, complaint_to_dept, complaint_type,
                            product_name, customer_name, received_on,
                            batch_number, batch_qty, complaint_qty,
                            mfg_date, expiry_date,
                            investigation_start_date, investigation_end_date,
                            complaint_details, remarks_stores, remarks_qc,
                            remarks_production, identification_cause,
                            corrective_actions, preventive_actions, conclusion,
                            is_closed, closed_date,
                            created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :complaint_number,
                            :complaint_from, :complaint_from_email,
                            :complaint_category, :complaint_to_dept, :complaint_type,
                            :product_name, :customer_name, :received_on,
                            :batch_number, :batch_qty, :complaint_qty,
                            :mfg_date, :expiry_date,
                            :investigation_start_date, :investigation_end_date,
                            :complaint_details, :remarks_stores, :remarks_qc,
                            :remarks_production, :identification_cause,
                            :corrective_actions, :preventive_actions, :conclusion,
                            :is_closed, :closed_date,
                            :created_by, NOW(), NOW()
                        )
                        ON CONFLICT (complaint_number) DO NOTHING
                    """),
                    {
                        "id": c["id"],
                        "org_node_id": str(org_node_id),
                        "complaint_number": c["complaint_number"],
                        "complaint_from": c["complaint_from"],
                        "complaint_from_email": c["complaint_from_email"],
                        "complaint_category": c["complaint_category"],
                        "complaint_to_dept": c["complaint_to_dept"],
                        "complaint_type": c["complaint_type"],
                        "product_name": c["product_name"],
                        "customer_name": c["customer_name"],
                        "received_on": c["received_on"],
                        "batch_number": c["batch_number"],
                        "batch_qty": c["batch_qty"],
                        "complaint_qty": c["complaint_qty"],
                        "mfg_date": c["mfg_date"],
                        "expiry_date": c["expiry_date"],
                        "investigation_start_date": c["investigation_start_date"],
                        "investigation_end_date": c["investigation_end_date"],
                        "complaint_details": c["complaint_details"],
                        "remarks_stores": c["remarks_stores"],
                        "remarks_qc": c["remarks_qc"],
                        "remarks_production": c["remarks_production"],
                        "identification_cause": c["identification_cause"],
                        "corrective_actions": c["corrective_actions"],
                        "preventive_actions": c["preventive_actions"],
                        "conclusion": c["conclusion"],
                        "is_closed": c["is_closed"],
                        "closed_date": c["closed_date"],
                        "created_by": str(system_user_id),
                    },
                )
                stats["inserted"] += 1
            except Exception:
                logger.exception("Failed to insert complaint %s", c["complaint_number"])
                stats["errors"] += 1

        await session.commit()

    await engine.dispose()
    return stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    alpha_conn_str = os.environ.get("ALPHA_ERP_CONN_STR", "")
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(
        os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001")
    )
    system_user_id = uuid.UUID(
        os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001")
    )

    logger.info("=== Quality Customer Complaints Migration ===")

    if not alpha_conn_str:
        logger.error("ALPHA_ERP_CONN_STR not set. Cannot proceed.")
        return
    if not target_db_url:
        logger.error("DATABASE_URL not set. Cannot proceed.")
        return

    complaints = await extract_complaints(alpha_conn_str)

    if not complaints:
        logger.warning("No complaints to migrate. Exiting.")
        return

    stats = await load_complaints(target_db_url, complaints, org_node_id, system_user_id)

    logger.info("=== Migration Complete ===")
    logger.info("  Inserted: %d", stats["inserted"])
    logger.info("  Errors:   %d", stats["errors"])


if __name__ == "__main__":
    asyncio.run(main())
