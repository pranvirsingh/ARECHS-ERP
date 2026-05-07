"""Phase 4 HR data migration.

Migrates employees from the legacy SmartOfficedb SQL Server database into
the ``hr_employee`` table.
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


CANDIDATE_TABLES = ["Candidates", "Employees", "Users"]

COLUMN_CANDIDATES = {
    "first_name": ["FirstName", "Name"],
    "last_name": ["LastName"],
    "email": ["Email"],
    "phone": ["Phone", "Mobile"],
    "date_of_joining": ["DOJ", "DateOfJoining", "JoinDate"],
}


def resolve_table_and_columns(cursor):
    for tbl in CANDIDATE_TABLES:
        cursor.execute(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=%s",
            (tbl,),
        )
        rows = cursor.fetchall()
        if not rows:
            continue
        present = {row.get("COLUMN_NAME") if isinstance(row, dict) else row[0] for row in rows}
        present_upper = {c.upper(): c for c in present}
        resolved = {}
        for target, candidates in COLUMN_CANDIDATES.items():
            for c in candidates:
                if c.upper() in present_upper:
                    resolved[target] = present_upper[c.upper()]
                    break
        if resolved:
            return tbl, resolved
    return None, {}


def build_select(tbl, resolved):
    cols = list(resolved.values())
    if not cols:
        return None
    col_sql = ", ".join(f"[{c}]" for c in cols)
    return f"SELECT TOP 500 {col_sql} FROM [{tbl}]"


async def migrate_employees(pg):
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_employee"))
    existing = r.fetchone()[0]
    if existing:
        print(f"  hr_employee already has {existing} rows - skipping")
        return

    conn = mssql_conn("SmartOfficedb")
    try:
        cursor = conn.cursor(as_dict=True)
        tbl, resolved = resolve_table_and_columns(cursor)
        if not tbl:
            print("  no suitable employee table found in SmartOfficedb - skipping")
            return
        print(f"  using source table: {tbl}")
        sql = build_select(tbl, resolved)
        cursor.execute(sql)
        rows = cursor.fetchall()
    finally:
        conn.close()

    print(f"  fetched {len(rows)} rows from {tbl}")

    inserted = 0
    failed = 0
    for i, row in enumerate(rows):
        try:
            async with pg.begin_nested():
                first = ss(row.get(resolved.get("first_name")), 128) or ""
                last = ss(row.get(resolved.get("last_name")), 128) or ""
                full_name = (first + " " + last).strip() or f"Employee {1000 + i}"
                params = {
                    "id": uuid.uuid4(),
                    "org": RMCPL_ORG_ID,
                    "employee_code": f"EMP-{1000 + i}",
                    "first_name": first or None,
                    "last_name": last or None,
                    "full_name": full_name,
                    "email": ss(row.get(resolved.get("email")), 255),
                    "phone": ss(row.get(resolved.get("phone")), 64),
                    "date_of_joining": sdate(row.get(resolved.get("date_of_joining"))),
                    "is_tds_applicable": False,
                    "created_by": ADMIN_USER_ID,
                }
                await pg.execute(
                    text(
                        """
                        INSERT INTO hr_employee (
                            id, org_node_id, employee_code, first_name, last_name,
                            full_name, email, phone, date_of_joining,
                            is_tds_applicable, created_by
                        ) VALUES (
                            :id, :org, :employee_code, :first_name, :last_name,
                            :full_name, :email, :phone, :date_of_joining,
                            :is_tds_applicable, :created_by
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
        await migrate_employees(pg)
    await engine.dispose()
    print("\n=== migrate_phase4_hr complete ===")


if __name__ == "__main__":
    asyncio.run(main())
