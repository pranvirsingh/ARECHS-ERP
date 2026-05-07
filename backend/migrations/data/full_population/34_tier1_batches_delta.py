"""Tier 1d: Migrate remaining production batches (delta).

Source: ERP.t_Productions (32K total, ~5K loaded)
Target: prod_batch

Only inserts rows where PRODN_ID is NOT already in prod_batch.legacy_prodn_id.
"""
import asyncio
import uuid

from _common import fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate, ss, sint
from sqlalchemy import text

BATCH_SIZE = 500


async def run():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)

    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)
        org_id = orgs.get("RMCPL") or list(orgs.values())[0]

        # Get already-loaded legacy IDs
        r = await pg.execute(text(
            "SELECT legacy_prodn_id FROM prod_batch WHERE legacy_prodn_id IS NOT NULL"
        ))
        existing_ids = {row[0] for row in r.fetchall()}
        print(f"Already loaded: {len(existing_ids)} batches")

        # Fetch all from legacy
        print("Fetching batches from ERP.t_Productions...")
        rows = fetch_legacy("ERP", """
            SELECT PRODN_ID, BATCH_NO, PRODUCT_NAME, PRODUCT_RECIPE_ID,
                   PRODN_QNTY, ACTUAL_PRODUCED, PRODN_DATE,
                   REQ_STATUS, isBatchCreated, RECORD_INSERT_DATE
            FROM t_Productions
            ORDER BY PRODN_ID
        """)
        print(f"Fetched {len(rows)} total batches")

        new_rows = [r for r in rows if int(r["PRODN_ID"]) not in existing_ids]
        print(f"Delta: {len(new_rows)} new batches")

        if not new_rows:
            print("Nothing to do.")
            await engine.dispose()
            return

        inserted = 0
        errors = 0
        for row in new_rows:
            prodn_id = int(row["PRODN_ID"])
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO prod_batch (
                            id, org_node_id, batch_no, product_name,
                            planned_qty, actual_produced, production_date,
                            req_status, is_batch_created_in_qc,
                            status, legacy_prodn_id,
                            created_by, created_at
                        ) VALUES (
                            :id, :org, :bno, :pname,
                            :planned, :actual, :pdate,
                            :req_st, :is_batch,
                            :status, :legacy_id,
                            :created_by, :cat
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "bno": ss(row.get("BATCH_NO"), 100),
                        "pname": ss(row.get("PRODUCT_NAME"), 255),
                        "planned": sd(row.get("PRODN_QNTY")),
                        "actual": sd(row.get("ACTUAL_PRODUCED")),
                        "pdate": sdate(row.get("PRODN_DATE")),
                        "req_st": ss(row.get("REQ_STATUS"), 50),
                        "is_batch": row.get("isBatchCreated") == 1 or row.get("isBatchCreated") == True,
                        "status": "completed" if sd(row.get("ACTUAL_PRODUCED")) else "planned",
                        "legacy_id": prodn_id,
                        "created_by": admin_id,
                        "cat": row.get("RECORD_INSERT_DATE"),
                    })
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(new_rows)} ({errors} errors)")
            except Exception as e:
                errors += 1
                if errors <= 3:
                    print(f"  ERR batch {prodn_id}: {e}")

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {errors} errors")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
