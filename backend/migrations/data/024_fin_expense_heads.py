"""
Migrate expense heads from New ERP SQL Server (Panel/ExpensesHead, ExpensesHeadSetup)
to ARECHS PostgreSQL fin_expense_head table.

Supports hierarchical parent-child structure via parent_id self-reference.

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
    """Run expense head migration from New ERP."""
    from app.modules.finance.models import FinExpenseHead

    conn = get_legacy_connection()
    cursor = conn.cursor()

    # Fetch all expense heads with hierarchy
    cursor.execute("""
        SELECT
            Id, ExpenseHeadName, ExpenseHeadCode,
            ParentId, TallyLedgerName, IsActive
        FROM ExpensesHead
        ORDER BY ParentId, ExpenseHeadName
    """)

    rows = cursor.fetchall()
    legacy_id_map: dict[str, uuid.UUID] = {}  # legacy Id -> new UUID
    migrated = 0

    async with async_session() as db:
        # First pass: create all heads without parent_id
        for row in rows:
            code = (row.ExpenseHeadCode or "").strip()
            existing = await db.scalar(
                select(FinExpenseHead).where(
                    FinExpenseHead.code == code,
                    FinExpenseHead.org_node_id == org_node_id,
                )
            ) if code else None

            if existing:
                legacy_id_map[str(row.Id)] = existing.id
                continue

            head = FinExpenseHead(
                name=(row.ExpenseHeadName or "Unknown").strip(),
                code=code or None,
                tally_ledger_name=(row.TallyLedgerName or "").strip() or None,
                is_active=bool(row.IsActive) if row.IsActive is not None else True,
                org_node_id=org_node_id,
                created_by=created_by,
            )
            db.add(head)
            await db.flush()
            legacy_id_map[str(row.Id)] = head.id
            migrated += 1

        # Second pass: link parent_ids
        parents_linked = 0
        for row in rows:
            if row.ParentId:
                parent_legacy_id = str(row.ParentId)
                child_legacy_id = str(row.Id)
                if parent_legacy_id in legacy_id_map and child_legacy_id in legacy_id_map:
                    child = await db.get(FinExpenseHead, legacy_id_map[child_legacy_id])
                    if child and child.parent_id is None:
                        child.parent_id = legacy_id_map[parent_legacy_id]
                        parents_linked += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info(
        "Expense head migration complete: %d migrated, %d parent links set",
        migrated, parents_linked,
    )
    return {
        "migrated": migrated,
        "parents_linked": parents_linked,
        "source": "new_erp.ExpensesHead",
    }


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
