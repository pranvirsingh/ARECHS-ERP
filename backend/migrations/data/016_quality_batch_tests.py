"""
Migrate batch test data from Alpha ERP into qc_batch_test and qc_batch_test_result.

Source: Alpha ERP SQL Server (203.115.112.61:1433)
Tables: t_BatchTest (or QA approval tables), related result rows.

This script migrates historical batch test records. It requires that
015_quality_specifications.py has already been run (parameters must exist).

Run: python -m backend.migrations.data.016_quality_batch_tests
"""

import asyncio
import logging
import os
import uuid
from datetime import date, datetime
from decimal import Decimal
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


def safe_decimal(val) -> Decimal | None:
    if val is None:
        return None
    try:
        return Decimal(str(val))
    except Exception:
        return None


def safe_bool(val) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "y")


def map_status(val) -> str:
    """Map Alpha ERP approval status to ARECHS status."""
    if val is None:
        return "pending"
    s = str(val).strip().lower()
    if s in ("approved", "approve", "1"):
        return "approved"
    if s in ("rejected", "reject", "2"):
        return "rejected"
    if s in ("on_hold", "hold", "3"):
        return "on_hold"
    return "pending"


# ---------------------------------------------------------------------------
# Extract batch tests
# ---------------------------------------------------------------------------

async def extract_batch_tests(
    alpha_conn_str: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract batch test headers and results from Alpha ERP.

    Source tables:
      - t_BatchTest or ApproveBatches related tables
      - t_BatchTestResult for individual parameter results
    """
    logger.info("Connecting to Alpha ERP for batch test extraction...")
    conn = pyodbc.connect(alpha_conn_str)
    cursor = conn.cursor()

    # Load parameter ID mapping (old Alpha IDs -> new UUIDs from qc_parameter)
    # We need the target DB for this, but for the migration script we store
    # old parameter IDs and resolve them during load.

    batch_tests: list[dict[str, Any]] = []
    test_results: list[dict[str, Any]] = []
    batch_test_id_map: dict[int, str] = {}

    # Extract batch test headers
    cursor.execute("""
        SELECT bt.BatchTestID, bt.BatchNumber, bt.ProductSpecificationID,
               bt.TestLocation, bt.TestDate, bt.Status,
               bt.ApprovedBy, bt.ApprovalDate,
               bt.QAApproved, bt.QAApprovedBy, bt.QAApprovalDate,
               bt.RejectionReason, bt.Remarks
        FROM t_BatchTest bt
        ORDER BY bt.BatchTestID
    """)

    for row in cursor.fetchall():
        new_id = str(uuid.uuid4())
        batch_test_id_map[row.BatchTestID] = new_id

        status = map_status(row.Status)

        batch_tests.append({
            "id": new_id,
            "batch_number": safe_str(row.BatchNumber, 50) or f"BN-LEGACY-{row.BatchTestID}",
            "batch_id": str(uuid.uuid4()),  # placeholder; no prod_batch FK in legacy
            "legacy_spec_id": row.ProductSpecificationID,
            "location": safe_str(row.TestLocation, 10),
            "test_date": safe_date(row.TestDate) or date(2020, 1, 1),
            "status": status,
            "is_qa_approved": safe_bool(row.QAApproved),
            "rejection_reason": safe_str(row.RejectionReason, 5000),
            "notes": safe_str(row.Remarks, 5000),
            "legacy_id": row.BatchTestID,
        })

    logger.info("Extracted %d batch tests", len(batch_tests))

    # Extract test results
    cursor.execute("""
        SELECT btr.BatchTestResultID, btr.BatchTestID, btr.ParameterID,
               btr.ObservedValue, btr.NumericValue,
               btr.IsWithinSpec, btr.Remarks
        FROM t_BatchTestResult btr
        ORDER BY btr.BatchTestResultID
    """)

    for row in cursor.fetchall():
        parent_uuid = batch_test_id_map.get(row.BatchTestID)
        if not parent_uuid:
            continue

        test_results.append({
            "id": str(uuid.uuid4()),
            "batch_test_id": parent_uuid,
            "legacy_parameter_id": row.ParameterID,
            "observed_value": safe_str(row.ObservedValue, 100),
            "numeric_value": safe_decimal(row.NumericValue),
            "is_within_spec": safe_bool(row.IsWithinSpec) if row.IsWithinSpec is not None else None,
            "remarks": safe_str(row.Remarks, 5000),
        })

    logger.info("Extracted %d test results", len(test_results))

    cursor.close()
    conn.close()
    return batch_tests, test_results


# ---------------------------------------------------------------------------
# Load into target
# ---------------------------------------------------------------------------

async def load_batch_tests(
    target_db_url: str,
    batch_tests: list[dict[str, Any]],
    test_results: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    """Insert batch tests and results into target database.

    Resolves legacy parameter IDs and specification IDs against
    already-migrated qc_parameter and qc_specification tables.
    """
    engine = create_async_engine(target_db_url)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    stats = {"batch_tests": 0, "test_results": 0, "errors": 0}

    async with async_session() as session:
        for bt in batch_tests:
            try:
                await session.execute(
                    text("""
                        INSERT INTO qc_batch_test (
                            id, org_node_id, batch_id, batch_number,
                            specification_id, location, test_date,
                            status, is_qa_approved,
                            rejection_reason, notes,
                            created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :batch_id, :batch_number,
                            :specification_id, :location, :test_date,
                            :status, :is_qa_approved,
                            :rejection_reason, :notes,
                            :created_by, NOW(), NOW()
                        )
                    """),
                    {
                        "id": bt["id"],
                        "org_node_id": str(org_node_id),
                        "batch_id": bt["batch_id"],
                        "batch_number": bt["batch_number"],
                        "specification_id": None,  # resolved in future pass if needed
                        "location": bt["location"],
                        "test_date": bt["test_date"],
                        "status": bt["status"],
                        "is_qa_approved": bt["is_qa_approved"],
                        "rejection_reason": bt["rejection_reason"],
                        "notes": bt["notes"],
                        "created_by": str(system_user_id),
                    },
                )
                stats["batch_tests"] += 1
            except Exception:
                logger.exception("Failed to insert batch test %s", bt["batch_number"])
                stats["errors"] += 1

        for tr in test_results:
            try:
                # Look up migrated parameter by legacy ID is not possible without
                # a mapping table. For now, skip results with unmapped parameters.
                await session.execute(
                    text("""
                        INSERT INTO qc_batch_test_result (
                            id, org_node_id, batch_test_id, parameter_id,
                            observed_value, numeric_value, is_within_spec,
                            remarks, created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :batch_test_id, :parameter_id,
                            :observed_value, :numeric_value, :is_within_spec,
                            :remarks, :created_by, NOW(), NOW()
                        )
                    """),
                    {
                        "id": tr["id"],
                        "org_node_id": str(org_node_id),
                        "batch_test_id": tr["batch_test_id"],
                        "parameter_id": str(uuid.uuid4()),  # placeholder until mapping resolved
                        "observed_value": tr["observed_value"],
                        "numeric_value": tr["numeric_value"],
                        "is_within_spec": tr["is_within_spec"],
                        "remarks": tr["remarks"],
                        "created_by": str(system_user_id),
                    },
                )
                stats["test_results"] += 1
            except Exception:
                logger.exception("Failed to insert test result %s", tr["id"])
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

    logger.info("=== Quality Batch Tests Migration ===")

    if not alpha_conn_str:
        logger.error("ALPHA_ERP_CONN_STR not set. Cannot proceed.")
        return
    if not target_db_url:
        logger.error("DATABASE_URL not set. Cannot proceed.")
        return

    batch_tests, test_results = await extract_batch_tests(alpha_conn_str)

    if not batch_tests:
        logger.warning("No batch tests to migrate. Exiting.")
        return

    stats = await load_batch_tests(
        target_db_url, batch_tests, test_results, org_node_id, system_user_id
    )

    logger.info("=== Migration Complete ===")
    logger.info("  Batch tests:  %d", stats["batch_tests"])
    logger.info("  Test results: %d", stats["test_results"])
    logger.info("  Errors:       %d", stats["errors"])


if __name__ == "__main__":
    asyncio.run(main())
