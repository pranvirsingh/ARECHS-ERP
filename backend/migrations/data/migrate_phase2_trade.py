"""
Phase 2 Trade data migration.

This migration has no external (SQL Server) source. It derives
trade_export_shipment rows from existing ops_dispatch_advice records
in Postgres where the DA is flagged as an export.

Usage: PYTHONPATH=. python migrations/data/migrate_phase2_trade.py
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql  # noqa: F401 (kept per template)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from migrations.data._resolver import resolve  # noqa: F401 (kept per template)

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


def sbool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, Decimal)):
        return bool(int(v))
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes", "y")
    return False


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def migrate_export_shipments(pg):
    print("\n=== Deriving trade_export_shipment from ops_dispatch_advice ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM trade_export_shipment"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    result = await pg.execute(text("""
        SELECT id, da_number, da_date,
               dispatch_to_name, dispatch_to_country,
               invoice_type, total_value
        FROM ops_dispatch_advice
        WHERE (UPPER(COALESCE(invoice_type, '')) LIKE '%EXPORT%')
           OR (COALESCE(dispatch_to_country, '') NOT IN ('', 'INDIA'))
        LIMIT 500
    """))
    rows = result.fetchall()
    print(f"  Found {len(rows)} export-flagged DAs")

    count = 0
    errors = 0
    seen_numbers = set()
    for row in rows:
        da_id, da_num, da_dt, buyer, country, inv_type, total = row

        export_num = ss(da_num, 50) or f"EXP-{uuid.uuid4().hex[:10].upper()}"
        if export_num in seen_numbers:
            export_num = f"{export_num}-{uuid.uuid4().hex[:4]}"
        seen_numbers.add(export_num)

        buyer_name = ss(buyer, 255) or "Unknown"
        value = sd(total) or Decimal("0")

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO trade_export_shipment (
                        id, org_node_id,
                        export_number, export_date,
                        buyer_name, buyer_country,
                        product_description, quantity, quantity_unit,
                        value, currency, status,
                        created_by, created_at
                    ) VALUES (
                        :id, :org,
                        :num, :dt,
                        :buyer, :country,
                        :desc, :qty, :unit,
                        :val, :ccy, :status,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "num": export_num,
                    "dt": da_dt or date.today(),
                    "buyer": buyer_name,
                    "country": ss(country, 100),
                    "desc": "Migrated from DA",
                    "qty": Decimal("0"),
                    "unit": "KG",
                    "val": value,
                    "ccy": "USD",
                    "status": "draft",
                    "cb": str(ADMIN_USER_ID),
                    "ca": datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)}...")
        except Exception:
            errors += 1
    await pg.commit()
    print(f"  Done: {count} export shipments ({errors} errors)")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_export_shipments(pg)
    await engine.dispose()
    print("\n=== phase2 trade migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
