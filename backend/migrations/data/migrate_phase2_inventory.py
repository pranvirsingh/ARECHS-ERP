"""
Phase 2 Inventory data migration.

Seeds inv_stock_item with DISTINCT raw materials pulled from
ERP.Mst_RawMaterialBatchSpec. This is a bootstrap; Tally sync will
later enrich these rows.

Usage: PYTHONPATH=. python migrations/data/migrate_phase2_inventory.py
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from migrations.data._resolver import resolve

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


async def migrate_stock_items(pg):
    print("\n=== Migrating Mst_RawMaterialBatchSpec -> inv_stock_item ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM inv_stock_item"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    db = resolve("Mst_RawMaterial", "ERP")
    conn = mssql_conn(db)
    cur = conn.cursor(as_dict=True)
    cur.execute("""
        SELECT TOP 5000 RAW_MATERIAL_ID AS RawMaterialID,
               RAW_MATERIAL_NAME AS RawMaterialName,
               NULL AS Unit
        FROM Mst_RawMaterial
        WHERE RAW_MATERIAL_NAME IS NOT NULL
        ORDER BY RAW_MATERIAL_ID
    """)
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} distinct raw materials from {db}.Mst_RawMaterialBatchSpec")

    count = 0
    errors = 0
    seen_codes = set()
    for row in rows:
        name = ss(row.get("RawMaterialName"), 255)
        if not name:
            continue
        code = ss(row.get("RawMaterialID"), 50)
        if code and code in seen_codes:
            code = f"{code}-{uuid.uuid4().hex[:4]}"
        if code:
            seen_codes.add(code)

        unit = ss(row.get("Unit"), 20)
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO inv_stock_item (
                        id, org_node_id,
                        item_code, item_name, category,
                        base_unit,
                        opening_balance, opening_value, current_stock,
                        is_synced, is_active,
                        created_by, created_at
                    ) VALUES (
                        :id, :org,
                        :code, :name, :cat,
                        :unit,
                        0, 0, 0,
                        false, true,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "code": code,
                    "name": name,
                    "cat": "raw_material",
                    "unit": unit,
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
    conn.close()
    print(f"  Done: {count} stock items ({errors} errors)")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_stock_items(pg)
    await engine.dispose()
    print("\n=== phase2 inventory migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
