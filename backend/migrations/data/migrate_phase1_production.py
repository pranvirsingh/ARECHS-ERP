"""
Phase 1 Production data migration.

Migrates:
  t_ProductionRawMaterials -> prod_batch_raw_material  (match batch by batch_no)
  Mst_SOP                  -> prod_sop  (plant_type='polymer')
  Mst_MSSOP                -> prod_sop  (plant_type='ms_plant')

Uses prod_reactor.legacy_reactor_id to resolve reactor FKs.
Uses prod_batch.legacy_prodn_id to resolve batch FKs.

Usage: PYTHONPATH=. python migrations/data/migrate_phase1_production.py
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


async def load_batch_map(pg):
    """Return {legacy_prodn_id(int): batch_id(str)}."""
    result = await pg.execute(text(
        "SELECT legacy_prodn_id, id FROM prod_batch "
        "WHERE legacy_prodn_id IS NOT NULL"
    ))
    m = {int(row[0]): str(row[1]) for row in result.fetchall()}
    print(f"  Loaded {len(m)} batches from batch_map")
    return m


async def load_batch_by_no(pg):
    """Return {batch_no(str): batch_id(str)}."""
    result = await pg.execute(text("SELECT batch_no, id FROM prod_batch"))
    m = {}
    for row in result.fetchall():
        key = str(row[0]).strip() if row[0] else None
        if key:
            m[key] = str(row[1])
    print(f"  Loaded {len(m)} batches by batch_no")
    return m


async def load_reactor_map(pg):
    """Return {legacy_reactor_id(int): reactor_id(str)}."""
    result = await pg.execute(text(
        "SELECT legacy_reactor_id, id FROM prod_reactor "
        "WHERE legacy_reactor_id IS NOT NULL"
    ))
    m = {int(row[0]): str(row[1]) for row in result.fetchall()}
    print(f"  Loaded {len(m)} reactors from reactor_map")
    return m


async def migrate_raw_materials(pg, batch_by_no):
    print("\n=== Migrating t_ProductionRawMaterials -> prod_batch_raw_material ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM prod_batch_raw_material"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    db = resolve("t_ProductionRawMaterials", "ERP")
    conn = mssql_conn(db)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 5000 * FROM t_ProductionRawMaterials")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {db}.t_ProductionRawMaterials")

    count = 0
    errors = 0
    for row in rows:
        batch_no = ss(row.get("BATCH_NO") or row.get("BatchNo") or row.get("BATCHNO"))
        batch_id = batch_by_no.get(batch_no) if batch_no else None
        if not batch_id:
            continue

        rm_name = ss(
            row.get("RAW_MATERIAL_NAME") or row.get("RawMaterialName") or row.get("RAWMATERIALNAME"),
            255,
        )
        qty = sd(row.get("QUANTITY") or row.get("Quantity") or row.get("QTY"))
        if not rm_name or qty is None:
            continue

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO prod_batch_raw_material (
                        id, org_node_id, batch_id,
                        raw_material_name, product_name,
                        raw_material_id, quantity, unit,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :batch,
                        :rm, :pn,
                        :rmid, :qty, :unit,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "batch": batch_id,
                    "rm": rm_name,
                    "pn": ss(row.get("PRODUCT_NAME") or row.get("ProductName"), 255),
                    "rmid": ss(row.get("RAW_MATERIAL_ID") or row.get("RawMaterialID"), 50),
                    "qty": qty,
                    "unit": ss(row.get("UNIT") or row.get("Unit"), 20),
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
    print(f"  Done: {count} raw materials ({errors} errors)")


async def _migrate_sops(pg, table_name, plant_type, reactor_map):
    db = resolve(table_name, "ERP")
    conn = mssql_conn(db)
    cur = conn.cursor(as_dict=True)
    cur.execute(f"SELECT TOP 5000 * FROM {table_name}")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {db}.{table_name} (plant={plant_type})")

    count = 0
    errors = 0
    for row in rows:
        reactor_legacy = row.get("REACTOR_ID") or row.get("ReactorId") or row.get("ReactorID")
        reactor_id = None
        if reactor_legacy is not None:
            try:
                reactor_id = reactor_map.get(int(reactor_legacy))
            except (ValueError, TypeError):
                reactor_id = None
        if not reactor_id:
            continue

        sop_name = ss(
            row.get("SOP_NAME") or row.get("SOPName") or row.get("SOPNAME") or row.get("NAME"),
            255,
        ) or f"SOP-{row.get('SOP_ID') or uuid.uuid4().hex[:8]}"

        legacy_sop_id_raw = row.get("SOP_ID") or row.get("SOPId") or row.get("SOPID")
        legacy_sop_id = None
        if legacy_sop_id_raw is not None:
            try:
                legacy_sop_id = int(legacy_sop_id_raw)
            except (ValueError, TypeError):
                legacy_sop_id = None

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO prod_sop (
                        id, org_node_id, reactor_id,
                        product_id, product_name,
                        sop_name, description, plant_type,
                        is_active, legacy_sop_id,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :reactor,
                        :pid, :pname,
                        :sopn, :desc, :plant,
                        :active, :legacy,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "reactor": reactor_id,
                    "pid": ss(row.get("PRODUCT_ID") or row.get("ProductId") or row.get("ProductID"), 50),
                    "pname": ss(row.get("PRODUCT_NAME") or row.get("ProductName"), 255),
                    "sopn": sop_name,
                    "desc": ss(row.get("DESCRIPTION") or row.get("Description")),
                    "plant": plant_type,
                    "active": True,
                    "legacy": legacy_sop_id,
                    "cb": str(ADMIN_USER_ID),
                    "ca": datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)} ({plant_type})...")
        except Exception:
            errors += 1
    await pg.commit()
    conn.close()
    print(f"  Done: {count} {plant_type} SOPs ({errors} errors)")


async def migrate_sops(pg, reactor_map):
    print("\n=== Migrating Mst_SOP + Mst_MSSOP -> prod_sop ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM prod_sop"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return
    await _migrate_sops(pg, "Mst_SOP", "polymer", reactor_map)
    await _migrate_sops(pg, "Mst_MSSOP", "ms_plant", reactor_map)


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await load_batch_map(pg)  # validates map is loadable even if unused below
        batch_by_no = await load_batch_by_no(pg)
        reactor_map = await load_reactor_map(pg)
        await migrate_raw_materials(pg, batch_by_no)
        await migrate_sops(pg, reactor_map)
    await engine.dispose()
    print("\n=== phase1 production migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
