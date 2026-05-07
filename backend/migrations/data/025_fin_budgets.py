"""
Migrate budgets from New ERP SQL Server (sp_budget_detail / budget tables)
to ARECHS PostgreSQL fin_budget + fin_budget_line tables.

Each budget header gets 12 monthly budget lines.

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


MONTH_COLUMNS = [
    "Apr", "May", "Jun", "Jul", "Aug", "Sep",
    "Oct", "Nov", "Dec", "Jan", "Feb", "Mar",
]

# Maps financial year month columns to calendar months (Apr=4, May=5, ..., Mar=3)
MONTH_NUMBERS = [4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3]


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run budget migration from New ERP."""
    from app.modules.finance.models import FinBudget, FinBudgetLine, FinExpenseHead

    conn = get_legacy_connection()
    cursor = conn.cursor()

    # Fetch budget headers with monthly breakdown
    cursor.execute("""
        SELECT
            b.Id, b.BudgetName, b.FinancialYear, b.DepartmentId,
            b.ExpenseHeadId, b.TotalAmount, b.Status,
            b.AuthorityId, b.ApprovedDate,
            b.Apr, b.May, b.Jun, b.Jul, b.Aug, b.Sep,
            b.Oct, b.Nov, b.Dec, b.Jan, b.Feb, b.Mar
        FROM Budget_Master b
        ORDER BY b.FinancialYear, b.BudgetName
    """)

    rows = cursor.fetchall()
    migrated = 0
    lines_created = 0

    async with async_session() as db:
        # Build expense head legacy -> new ID mapping
        # Budget's ExpenseHeadId should match fin_expense_head
        expense_heads = (await db.scalars(
            select(FinExpenseHead).where(FinExpenseHead.org_node_id == org_node_id)
        )).all()
        # We cannot map legacy IDs without the original, so expense_head_id stays None
        # unless a code-based lookup is possible

        for row in rows:
            total = Decimal(str(row.TotalAmount)) if row.TotalAmount else Decimal("0")
            fy = (row.FinancialYear or "").strip()

            status_raw = (row.Status or "draft").strip().lower()
            if status_raw not in ("draft", "submitted", "approved", "rejected"):
                status_raw = "draft"

            budget = FinBudget(
                name=(row.BudgetName or f"Budget {fy}").strip(),
                financial_year=fy,
                total_amount=total,
                status=status_raw,
                approved_at=row.ApprovedDate,
                is_active=True,
                org_node_id=org_node_id,
                created_by=created_by,
            )
            db.add(budget)
            await db.flush()

            # Create 12 monthly budget lines
            for i, col_name in enumerate(MONTH_COLUMNS):
                amount_val = getattr(row, col_name, None)
                allocated = Decimal(str(amount_val)) if amount_val else Decimal("0")

                line = FinBudgetLine(
                    budget_id=budget.id,
                    month=MONTH_NUMBERS[i],
                    allocated_amount=allocated,
                    spent_amount=Decimal("0"),
                    variance=allocated,
                )
                db.add(line)
                lines_created += 1

            migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info(
        "Budget migration complete: %d budgets, %d monthly lines",
        migrated, lines_created,
    )
    return {
        "budgets_migrated": migrated,
        "lines_created": lines_created,
        "source": "new_erp.Budget_Master",
    }


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
