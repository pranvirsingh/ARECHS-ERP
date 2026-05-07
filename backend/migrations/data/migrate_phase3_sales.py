"""Phase 3 sales data migration.

Migrates RMCPL_DAILY_ACTIVITY rows from the legacy SQL Server ``rmcpl``
database into ``sales_daily_activity`` on Postgres.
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


COLUMN_CANDIDATES = {
    "activity_date": ["RMCPL_ENTRYDATE", "ACTIVITY_DATE"],
    "customer_code": ["RMCPL_CUST_CD", "CUSTOMER_CODE", "CUST_ID"],
    "mode_of_activity": ["RMCPL_MODE", "MODE_OF_ACTIVITY", "ACTIVITY_MODE"],
    "activity_purpose": ["RMCPL_OUTCOME", "ACTIVITY_PURPOSE", "PURPOSE"],
    "discussion_details": ["RMCPL_DETAILED", "DISCUSSION", "ACTIVITY_DETAILS", "DESCRIPTION"],
}


def resolve_columns(cursor):
    cursor.execute(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_NAME='RMCPL_DAILY_ACTIVITY'"
    )
    present = {(row.get("COLUMN_NAME") if isinstance(row, dict) else row[0]).upper() for row in cursor.fetchall()}
    resolved = {}
    for target, candidates in COLUMN_CANDIDATES.items():
        for c in candidates:
            if c.upper() in present:
                resolved[target] = c
                break
    return resolved


def build_select(resolved):
    order_col = resolved.get("activity_date", "ACTIVITY_DATE")
    cols = list(resolved.values())
    if not cols:
        return None
    col_sql = ", ".join(cols)
    return (
        f"SELECT TOP 2000 {col_sql} FROM RMCPL_DAILY_ACTIVITY "
        f"ORDER BY {order_col} DESC"
    )


async def migrate_daily_activity(pg):
    r = await pg.execute(text("SELECT COUNT(*) FROM sales_daily_activity"))
    existing = r.fetchone()[0]
    if existing:
        print(f"  sales_daily_activity already has {existing} rows - skipping")
        return

    conn = mssql_conn("rmcpl")
    try:
        cursor = conn.cursor(as_dict=True)
        resolved = resolve_columns(cursor)
        if not resolved:
            print("  RMCPL_DAILY_ACTIVITY columns could not be resolved - skipping")
            return
        sql = build_select(resolved)
        if not sql:
            print("  no columns resolved - skipping")
            return
        cursor.execute(sql)
        rows = cursor.fetchall()
    finally:
        conn.close()

    print(f"  fetched {len(rows)} rows from RMCPL_DAILY_ACTIVITY")

    inserted = 0
    failed = 0
    for row in rows:
        try:
            async with pg.begin_nested():
                params = {
                    "id": uuid.uuid4(),
                    "org": RMCPL_ORG_ID,
                    "activity_date": sdate(row.get(resolved.get("activity_date")))
                    or date.today(),
                    "customer_code": ss(str(row.get(resolved.get("customer_code"))) if row.get(resolved.get("customer_code")) is not None else None, 50),
                    "mode_of_activity": ss(
                        row.get(resolved.get("mode_of_activity")), 100
                    ),
                    "activity_purpose": ss(
                        row.get(resolved.get("activity_purpose")), 255
                    ),
                    "discussion_details": ss(
                        row.get(resolved.get("discussion_details"))
                    ),
                    "discard_follow_up": False,
                    "created_by": ADMIN_USER_ID,
                }
                await pg.execute(
                    text(
                        """
                        INSERT INTO sales_daily_activity (
                            id, org_node_id, activity_date,
                            customer_code, mode_of_activity, activity_purpose,
                            discussion_details, discard_follow_up,
                            created_by
                        ) VALUES (
                            :id, :org, :activity_date,
                            :customer_code, :mode_of_activity, :activity_purpose,
                            :discussion_details, :discard_follow_up,
                            :created_by
                        )
                        """
                    ),
                    params,
                )
                inserted += 1
        except Exception as exc:
            failed += 1
            if failed <= 5:
                print(f"  insert failed: {exc}")

    await pg.commit()
    print(f"  inserted {inserted} rows, {failed} failures")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_daily_activity(pg)
    await engine.dispose()
    print("\n=== migrate_phase3_sales complete ===")


if __name__ == "__main__":
    asyncio.run(main())
