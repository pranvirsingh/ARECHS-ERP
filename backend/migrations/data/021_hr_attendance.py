"""
Migrate attendance records from New ERP SQL Server (Tbl_Attendance)
to ARECHS PostgreSQL hr_attendance table.

Source: New ERP on 27.107.115.66, database 'scpl', table Tbl_Attendance
Links to hr_employee via employee_code (UserId in legacy).
"""
import asyncio
import logging
import uuid
from datetime import datetime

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


async def _get_employee_map(db: AsyncSession) -> dict[str, uuid.UUID]:
    """Build employee_code -> id mapping for FK resolution."""
    from app.modules.hr.models import HrEmployee

    result = await db.execute(select(HrEmployee.employee_code, HrEmployee.id))
    return {code: eid for code, eid in result.all() if code}


async def _get_or_create_status(db: AsyncSession, name: str, code: str) -> uuid.UUID:
    """Get or create an attendance status record."""
    from app.modules.hr.models import HrAttendanceStatus

    existing = await db.scalar(
        select(HrAttendanceStatus).where(HrAttendanceStatus.code == code)
    )
    if existing:
        return existing.id

    status = HrAttendanceStatus(name=name, code=code)
    db.add(status)
    await db.flush()
    return status.id


STATUS_MAP = {
    "P": ("Present", "P"),
    "A": ("Absent", "A"),
    "H": ("Half Day", "HD"),
    "L": ("Leave", "L"),
    "WO": ("Weekly Off", "WO"),
    "HO": ("Holiday", "HO"),
}


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run attendance migration from New ERP Tbl_Attendance."""
    from app.modules.hr.models import HrAttendance

    conn = get_legacy_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            EmployeeId, AttendanceDate, PunchIn, PunchOut,
            Status, Remarks
        FROM Tbl_Attendance
        ORDER BY AttendanceDate, EmployeeId
    """)

    rows = cursor.fetchall()
    migrated = 0
    skipped_no_emp = 0

    async with async_session() as db:
        employee_map = await _get_employee_map(db)

        # Pre-create status records
        status_id_map: dict[str, uuid.UUID] = {}
        for code, (name, short_code) in STATUS_MAP.items():
            status_id_map[code] = await _get_or_create_status(db, name, short_code)
        await db.flush()

        batch: list[HrAttendance] = []

        for row in rows:
            emp_code = str(row.EmployeeId) if row.EmployeeId else None
            if not emp_code or emp_code not in employee_map:
                skipped_no_emp += 1
                continue

            legacy_status = (row.Status or "P").strip().upper()
            status_id = status_id_map.get(legacy_status, status_id_map.get("P"))

            att = HrAttendance(
                employee_id=employee_map[emp_code],
                attendance_date=row.AttendanceDate,
                punch_in=row.PunchIn,
                punch_out=row.PunchOut,
                status_id=status_id,
                source="migration",
                remarks=row.Remarks,
                org_node_id=org_node_id,
                created_by=created_by,
            )
            batch.append(att)
            migrated += 1

            if len(batch) >= 500:
                db.add_all(batch)
                await db.flush()
                batch.clear()

        if batch:
            db.add_all(batch)

        await db.commit()

    cursor.close()
    conn.close()
    logger.info(
        "Attendance migration complete: %d migrated, %d skipped (no employee match)",
        migrated, skipped_no_emp,
    )
    return {"migrated": migrated, "skipped_no_employee": skipped_no_emp, "source": "new_erp.Tbl_Attendance"}


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
