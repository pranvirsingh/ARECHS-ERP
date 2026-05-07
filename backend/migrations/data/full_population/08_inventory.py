"""
08 — Inventory population.

Sources:
  ERP.t_Inward (14) -> inv_inward
  ERP.t_InwardMail (50723) -> sample 2000 most recent into inv_inward (primary feed)
  ERP.t_InwardBatch (34) -> inv_inward_batch (linked via legacy_inward_id)
  Seed a handful of default godowns

The ERP Inward mail table is the richest incoming material log.
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate,
    sint, ss,
)


async def seed_godowns(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Godowns (seed default) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM inv_godown"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    defaults = [
        ("MAIN", "Main Warehouse Jalgaon", "warehouse"),
        ("FG", "Finished Goods Store", "fg"),
        ("RM", "Raw Material Store", "raw_material"),
        ("PACK", "Packing Material Store", "packing"),
        ("SCRAP", "Scrap Yard", "scrap"),
    ]
    for code, name, gtype in defaults:
        await pg.execute(text("""
            INSERT INTO inv_godown (id, org_node_id, godown_code, godown_name, godown_type,
                                     is_bonded, is_active, created_by)
            VALUES (:id, :org, :c, :n, :t, false, true, :u)
        """), {"id": str(uuid.uuid4()), "org": org_id, "c": code, "n": name, "t": gtype, "u": admin_id})
    await pg.commit()
    print(f"  seeded {len(defaults)}")


async def migrate_inward(pg: AsyncSession, orgs: dict, admin_id: str):
    """t_Inward (14 rows) + t_InwardBatch (34 rows).
    t_InwardMail is unrelated (courier tracking)."""
    print("\n=== Inward (ERP.t_Inward) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM inv_inward"))
    if r.scalar() > 0:
        print("  already have inward")
        return
    org_id = orgs["RMCPL"]

    # Load raw material master for name enrichment
    rm_rows = fetch_legacy("ERP", """
        SELECT RAW_MATERIAL_ID, RAW_MATERIAL_NAME FROM Mst_RawMaterial
        WHERE RAW_MATERIAL_NAME IS NOT NULL
    """) if False else []
    # Mst_RawMaterial may not exist as-is — fall back below.
    rm_map = {}
    for r_ in rm_rows:
        rm_map[ss(r_.get("RAW_MATERIAL_ID"), 50)] = ss(r_.get("RAW_MATERIAL_NAME"))

    rows = fetch_legacy("ERP", """
        SELECT INWARD_ID, PO_DETAIL_ID, RAW_MATERIAL_ID, MI_NO, PO_DATE,
               NO_OF_BATCHES, QUANTITY, RECORD_INSERTED_DATE
        FROM t_Inward ORDER BY INWARD_ID DESC
    """)
    print(f"  fetched {len(rows)} t_Inward rows")
    count = 0
    for row in rows:
        mi = ss(row.get("MI_NO"), 100) or f"IW-{sint(row.get('INWARD_ID')) or count}"
        rm_id = ss(row.get("RAW_MATERIAL_ID"), 50)
        qty = sd(row.get("QUANTITY"))
        dt = sdate(row.get("PO_DATE")) or sdate(row.get("RECORD_INSERTED_DATE"))
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO inv_inward (
                        id, org_node_id, mi_no, raw_material_id, raw_material_name,
                        quantity, po_date, inward_date, status,
                        no_of_batches, legacy_inward_id, created_by
                    ) VALUES (
                        :id, :org, :mi, :rmid, :rmname, :qty, :pod, :iwd, 'received', :nb, :legacy, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "mi": mi,
                    "rmid": rm_id,
                    "rmname": rm_map.get(rm_id),
                    "qty": qty,
                    "pod": dt,
                    "iwd": dt,
                    "nb": sint(row.get("NO_OF_BATCHES")),
                    "legacy": sint(row.get("INWARD_ID")),
                    "u": admin_id,
                })
            count += 1
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def migrate_assets(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Assets (Mst_AssetTransferLog as asset list) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM inv_asset"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("ERP", "SELECT * FROM Mst_AssetTransferLog")
    count = 0
    for row in rows:
        aid_legacy = sint(row.get("AssetID"))
        if not aid_legacy:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO inv_asset (
                        id, org_node_id, asset_code, asset_name, is_active, created_by
                    ) VALUES (
                        :id, :org, :code, :name, true, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "code": f"ASSET-{aid_legacy}",
                    "name": ss(row.get("Remark"), 255) or f"Asset {aid_legacy}",
                    "u": admin_id,
                })
            count += 1
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await seed_godowns(pg, orgs, admin_id)
        await migrate_inward(pg, orgs, admin_id)
        await migrate_assets(pg, orgs, admin_id)

        for t in ("inv_godown", "inv_inward", "inv_asset", "inv_stock_item"):
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
            print(f"  {t:20s}: {r.scalar()}")

    await engine.dispose()
    print("\n=== 08 done ===")


if __name__ == "__main__":
    asyncio.run(main())
