"""Phase 4 finance baseline data.

Creates baseline rows in ``fin_financial_year``. No external source data
is required - this simply ensures FY 2025-26 exists.
"""

import asyncio
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def seed_financial_year(pg):
    r = await pg.execute(text("SELECT COUNT(*) FROM fin_financial_year"))
    existing = r.fetchone()[0]
    if existing:
        print(f"  fin_financial_year already has {existing} rows - skipping")
        return

    try:
        async with pg.begin_nested():
            await pg.execute(
                text(
                    """
                    INSERT INTO fin_financial_year (
                        id, org_node_id, name, start_date, end_date,
                        is_closed, created_by
                    ) VALUES (
                        :id, :org, :name, :start_date, :end_date,
                        :is_closed, :created_by
                    )
                    """
                ),
                {
                    "id": uuid.uuid4(),
                    "org": RMCPL_ORG_ID,
                    "name": "FY 2025-26",
                    "start_date": date(2025, 4, 1),
                    "end_date": date(2026, 3, 31),
                    "is_closed": False,
                    "created_by": ADMIN_USER_ID,
                },
            )
        await pg.commit()
        print("  inserted FY 2025-26")
    except Exception as exc:
        print(f"  insert failed: {exc}")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await seed_financial_year(pg)
    await engine.dispose()
    print("\n=== migrate_phase4_finance complete ===")


if __name__ == "__main__":
    asyncio.run(main())
