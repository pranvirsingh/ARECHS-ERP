"""Tier 1f: Migrate DA batch details (85K rows).

Source: rmcpl.Rmcpl_DispatchedDA_BatchDETAILS
Target: ops_da_line_item

Links each batch detail to its DA via DispatchId -> ops_dispatch_advice.legacy_dispatch_id.
"""
import asyncio
import uuid

from _common import fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, ss, sint
from sqlalchemy import text

BATCH_SIZE = 1000


async def run():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)

    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)
        org_id = orgs.get("RMCPL") or list(orgs.values())[0]

        r = await pg.execute(text("SELECT COUNT(*) FROM ops_da_line_item"))
        if r.scalar() > 0:
            print("SKIP: ops_da_line_item already has data")
            await engine.dispose()
            return

        # Build DA map: legacy_dispatch_id (int) -> UUID
        r = await pg.execute(text(
            "SELECT legacy_dispatch_id, id FROM ops_dispatch_advice WHERE legacy_dispatch_id IS NOT NULL"
        ))
        da_map = {row[0]: str(row[1]) for row in r.fetchall()}
        print(f"DA map: {len(da_map)} entries")

        print("Fetching DA batch details (85K rows)...")
        rows = fetch_legacy("rmcpl", """
            SELECT NewDispatchDetailsID, DispatchedId, DispatchId, BatchID,
                   BagFrom, BagTo, PackSize, SubTotal, Ins_Date
            FROM Rmcpl_DispatchedDA_BatchDETAILS
            ORDER BY DispatchId, NewDispatchDetailsID
        """)
        print(f"Fetched {len(rows)} rows")

        # Track line numbers per DA
        da_line_nums = {}
        inserted = 0
        skipped = 0
        errors = 0

        for row in rows:
            dispatch_id = int(row["DispatchId"])
            da_uuid = da_map.get(dispatch_id)
            if not da_uuid:
                skipped += 1
                continue

            # Assign sequential line number per DA
            da_line_nums[dispatch_id] = da_line_nums.get(dispatch_id, 0) + 1

            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO ops_da_line_item (
                            id, org_node_id, dispatch_advice_id, line_number,
                            product_id, packing, quantity,
                            created_by, created_at
                        ) VALUES (
                            :id, :org, :da_id, :line,
                            :pid, :pack, :qty,
                            :cb, :cat
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "da_id": da_uuid,
                        "line": da_line_nums[dispatch_id],
                        "pid": str(int(row["BatchID"])) if row.get("BatchID") else None,
                        "pack": ss(row.get("PackSize"), 255),
                        "qty": sd(row.get("SubTotal")),
                        "cb": admin_id,
                        "cat": row.get("Ins_Date"),
                    })
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(rows)} ({skipped} skipped, {errors} errors)")
            except Exception as e:
                errors += 1
                if errors <= 3:
                    print(f"  ERR detail {row.get('NewDispatchDetailsID')}: {e}")

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {skipped} skipped (no DA match), {errors} errors")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
