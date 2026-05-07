"""
Migrate employees from New ERP SQL Server (Tbl_Account_Head where UserId IS NOT NULL)
to ARECHS PostgreSQL hr_employee table.

Source: New ERP on 27.107.115.66, database 'scpl', table Tbl_Account_Head
Fields mapped from ApiCollection.cs EmployeeRoot + Tbl_Account_Head columns.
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


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run employee migration from New ERP Tbl_Account_Head."""
    from app.modules.hr.models import HrEmployee

    conn = get_legacy_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            Id, PartyName, Gender, DOB, DOJ, DOC,
            MobileNo1, MobileNo2, PhoneNo, EmailIdofficial, EmailIdPersonal,
            AddressLine1, AddressLine2, Pincode,
            Pan, Tan, AadharNo, EmployeeMachineID,
            Salary, NetPay, CTC,
            UserId, DivisionId, DepartmentId, DesignationId, LocationId,
            IsTDSApplicable, TDSSection, TDSRate,
            IsActive
        FROM Tbl_Account_Head
        WHERE UserId IS NOT NULL AND IsDeleted = 0
        ORDER BY Tbl_Id
    """)

    rows = cursor.fetchall()
    migrated = 0
    skipped = 0

    async with async_session() as db:
        for row in rows:
            # Check for duplicate employee_code
            existing = await db.scalar(
                select(HrEmployee).where(
                    HrEmployee.employee_code == str(row.UserId)
                )
            )
            if existing:
                skipped += 1
                continue

            emp = HrEmployee(
                employee_code=str(row.UserId) if row.UserId else None,
                full_name=row.PartyName or "Unknown",
                gender=row.Gender,
                date_of_birth=row.DOB,
                date_of_joining=row.DOJ,
                date_of_confirmation=row.DOC,
                mobile_official=row.MobileNo1,
                mobile_personal=row.MobileNo2,
                phone=row.PhoneNo,
                email_official=row.EmailIdofficial,
                email_personal=row.EmailIdPersonal,
                address_line1=row.AddressLine1,
                address_line2=row.AddressLine2,
                pincode=row.Pincode,
                pan=row.Pan,
                tan=row.Tan,
                aadhar_no=row.AadharNo,
                biometric_machine_id=row.EmployeeMachineID,
                is_tds_applicable=bool(row.IsTDSApplicable),
                tds_section=row.TDSSection,
                tds_rate=row.TDSRate,
                ctc=row.CTC,
                net_pay=row.NetPay,
                employee_status="ACTIVE" if row.IsActive else "INACTIVE",
                org_node_id=org_node_id,
                created_by=created_by,
                extra={"legacy_id": str(row.Id), "legacy_system": "new_erp"},
            )
            db.add(emp)
            migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info("Employee migration complete: %d migrated, %d skipped (duplicates)", migrated, skipped)
    return {"migrated": migrated, "skipped": skipped, "source": "new_erp.Tbl_Account_Head"}


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
