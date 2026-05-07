"""
Migrate leave types and designation-wise leave quotas from New ERP SQL Server.

Source tables:
  - Tbl_Leave_Type -> hr_leave_type
  - Tbl_Designation_Wise_Leave -> hr_designation_leave_quota

Source: New ERP on 27.107.115.66, database 'scpl'
"""
import asyncio
import logging
import uuid

import pyodbc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session

logger = logging.getLogger(__name__)


def get_legacy_connection():
    conn_str = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={settings.NEW_ERP_HOST};"
        f"DATABASE={settings.NEW_ERP_DB};"
        f"UID={settings.OLD_ERP_USER};"
        f"PWD={settings.OLD_ERP_PASSWORD};"
        f"TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str)


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run leave type + designation quota migration."""
    from app.modules.hr.models import HrDesignationLeaveQuota, HrLeaveType

    conn = get_legacy_connection()
    cursor = conn.cursor()

    # Step 1: Migrate leave types
    cursor.execute("""
        SELECT
            Id, LeaveTypeName, LeaveTypeCode, IsPaid,
            IsCarryForward, MaxCarryForwardDays, IsActive
        FROM Tbl_Leave_Type
        ORDER BY LeaveTypeName
    """)

    leave_type_rows = cursor.fetchall()
    legacy_lt_map: dict[str, uuid.UUID] = {}  # legacy Id -> new UUID
    types_migrated = 0

    async with async_session() as db:
        for row in leave_type_rows:
            # Check for duplicate code
            code = (row.LeaveTypeCode or "").strip().upper()
            existing = await db.scalar(
                select(HrLeaveType).where(HrLeaveType.code == code)
            ) if code else None

            if existing:
                legacy_lt_map[str(row.Id)] = existing.id
                continue

            lt = HrLeaveType(
                name=(row.LeaveTypeName or "Unknown").strip(),
                code=code or f"LT{row.Id}",
                is_paid=bool(row.IsPaid) if row.IsPaid is not None else True,
                is_carry_forward=bool(row.IsCarryForward) if row.IsCarryForward is not None else False,
                max_carry_forward_days=row.MaxCarryForwardDays or 0,
                is_active=bool(row.IsActive) if row.IsActive is not None else True,
            )
            db.add(lt)
            await db.flush()
            legacy_lt_map[str(row.Id)] = lt.id
            types_migrated += 1

        # Step 2: Migrate designation-wise leave quotas
        cursor.execute("""
            SELECT
                DesignationId, LeaveTypeId, Year, EntitledDays
            FROM Tbl_Designation_Wise_Leave
            ORDER BY Year, DesignationId
        """)

        quota_rows = cursor.fetchall()
        quotas_migrated = 0
        quotas_skipped = 0

        for row in quota_rows:
            lt_legacy_id = str(row.LeaveTypeId) if row.LeaveTypeId else None
            if not lt_legacy_id or lt_legacy_id not in legacy_lt_map:
                quotas_skipped += 1
                continue

            # DesignationId maps to adm_designation; store as-is UUID placeholder
            # In production, this should be resolved against adm_designation table
            designation_id_raw = row.DesignationId
            try:
                designation_uuid = uuid.UUID(str(designation_id_raw))
            except (ValueError, AttributeError):
                quotas_skipped += 1
                continue

            quota = HrDesignationLeaveQuota(
                designation_id=designation_uuid,
                leave_type_id=legacy_lt_map[lt_legacy_id],
                year=row.Year or 2026,
                entitled_days=row.EntitledDays or 0,
                org_node_id=org_node_id,
            )
            db.add(quota)
            quotas_migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info(
        "Leave type migration complete: %d types, %d quotas (%d skipped)",
        types_migrated, quotas_migrated, quotas_skipped,
    )
    return {
        "types_migrated": types_migrated,
        "quotas_migrated": quotas_migrated,
        "quotas_skipped": quotas_skipped,
        "source": "new_erp.Tbl_Leave_Type + Tbl_Designation_Wise_Leave",
    }


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
