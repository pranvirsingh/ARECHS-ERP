"""
Migrate salary head configuration from New ERP SQL Server (Tbl_Salary_Head)
to ARECHS PostgreSQL hr_salary_head table.

Also migrates per-employee salary head amounts from Tbl_Employee_Wise_Salary_Head
into hr_employee_salary_head.

Source: New ERP on 27.107.115.66, database 'scpl'
"""
import asyncio
import logging
import uuid
from decimal import Decimal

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


TRANSACTION_TYPE_MAP = {
    "C": "Credit",
    "D": "Debit",
    "Credit": "Credit",
    "Debit": "Debit",
}

STATUTORY_CODES = {"PF", "ESI", "TDS", "PT", "PROFESSIONAL_TAX"}


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run salary head + employee salary head migration."""
    from app.modules.hr.models import HrEmployee, HrEmployeeSalaryHead, HrSalaryHead

    conn = get_legacy_connection()
    cursor = conn.cursor()

    # Step 1: Migrate salary head definitions
    cursor.execute("""
        SELECT
            Id, SalaryHeadName, SalaryHeadCode, TransactionType,
            CalculationType, BasePercent, Formula, SortOrder, IsActive
        FROM Tbl_Salary_Head
        ORDER BY SortOrder
    """)

    head_rows = cursor.fetchall()
    legacy_head_map: dict[str, uuid.UUID] = {}  # legacy Id -> new UUID
    heads_migrated = 0

    async with async_session() as db:
        for row in head_rows:
            code = (row.SalaryHeadCode or "").strip().upper()
            txn_type = TRANSACTION_TYPE_MAP.get(
                (row.TransactionType or "Credit").strip(), "Credit"
            )
            calc_type = (row.CalculationType or "fixed").strip().lower()
            if calc_type not in ("fixed", "percent_of_basic", "formula"):
                calc_type = "fixed"

            head = HrSalaryHead(
                name=(row.SalaryHeadName or "Unknown").strip(),
                code=code or None,
                transaction_type=txn_type,
                is_statutory=code in STATUTORY_CODES,
                calculation_type=calc_type,
                base_percent=Decimal(str(row.BasePercent)) if row.BasePercent else None,
                formula=row.Formula,
                is_active=bool(row.IsActive) if row.IsActive is not None else True,
                sort_order=row.SortOrder or 0,
                org_node_id=org_node_id,
                created_by=created_by,
            )
            db.add(head)
            await db.flush()
            legacy_head_map[str(row.Id)] = head.id
            heads_migrated += 1

        # Step 2: Migrate per-employee salary head amounts
        cursor.execute("""
            SELECT
                EmployeeId, SalaryHeadId, Amount, FinalAmount,
                EffectiveFrom, EffectiveTo
            FROM Tbl_Employee_Wise_Salary_Head
            ORDER BY EmployeeId
        """)

        emp_head_rows = cursor.fetchall()

        # Build employee_code -> id mapping
        result = await db.execute(select(HrEmployee.employee_code, HrEmployee.id))
        employee_map = {code: eid for code, eid in result.all() if code}

        emp_heads_migrated = 0
        emp_heads_skipped = 0

        for row in emp_head_rows:
            emp_code = str(row.EmployeeId) if row.EmployeeId else None
            head_legacy_id = str(row.SalaryHeadId) if row.SalaryHeadId else None

            if not emp_code or emp_code not in employee_map:
                emp_heads_skipped += 1
                continue
            if not head_legacy_id or head_legacy_id not in legacy_head_map:
                emp_heads_skipped += 1
                continue

            esh = HrEmployeeSalaryHead(
                employee_id=employee_map[emp_code],
                salary_head_id=legacy_head_map[head_legacy_id],
                amount=Decimal(str(row.Amount)) if row.Amount else Decimal("0"),
                final_amount=Decimal(str(row.FinalAmount)) if row.FinalAmount else None,
                effective_from=row.EffectiveFrom,
                effective_to=row.EffectiveTo,
            )
            db.add(esh)
            emp_heads_migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info(
        "Salary head migration complete: %d heads, %d employee assignments (%d skipped)",
        heads_migrated, emp_heads_migrated, emp_heads_skipped,
    )
    return {
        "heads_migrated": heads_migrated,
        "employee_heads_migrated": emp_heads_migrated,
        "employee_heads_skipped": emp_heads_skipped,
        "source": "new_erp.Tbl_Salary_Head + Tbl_Employee_Wise_Salary_Head",
    }


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
