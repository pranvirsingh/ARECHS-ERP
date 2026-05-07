"""
04 — Backfill prod_batch linkage.

Existing state: 5000 prod_batch rows with legacy_prodn_id but no recipe/product/reactor/sop linkage.

Sources:
  ERP.t_Productions (32325 rows): BATCH_NO, PRODUCT_RECIPE_ID, PRODN_QNTY,
    ACTUAL_PRODUCED, PRODN_DATE, PRODUCT_NAME — join by BATCH_NO
  prod_recipe.legacy_recipe_id -> ERP.t_Productions.PRODUCT_RECIPE_ID

We update in-place: SET product_name, product_id, recipe_id, actual_produced.
Reactor linkage isn't available in t_Productions (it's in recipes),
so we resolve reactor from recipe in a second pass.
"""
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import fetch_legacy, pg_engine, pg_sessionmaker, sd, sdate, sint, ss


async def backfill_from_productions(pg: AsyncSession):
    print("\n=== Backfill prod_batch from ERP.t_Productions ===")

    # Load batches to fill
    r = await pg.execute(text("""
        SELECT id, batch_no, legacy_prodn_id FROM prod_batch
        WHERE product_name IS NULL OR product_name = ''
    """))
    batches = r.fetchall()
    print(f"  {len(batches)} batches need backfill")

    # Load legacy productions by BATCH_NO
    rows = fetch_legacy("ERP", """
        SELECT BATCH_NO, PRODUCT_NAME, PRODUCT_RECIPE_ID, PRODN_QNTY,
               ACTUAL_PRODUCED, PRODN_DATE, REQ_STATUS
        FROM t_Productions
    """)
    print(f"  fetched {len(rows)} legacy productions")
    legacy = {}
    for row in rows:
        key = ss(row.get("BATCH_NO"), 100)
        if key and key not in legacy:
            legacy[key] = row

    # Load recipe map
    r = await pg.execute(text(
        "SELECT legacy_recipe_id, id FROM prod_recipe WHERE legacy_recipe_id IS NOT NULL"
    ))
    recipe_map = {row[0]: str(row[1]) for row in r.fetchall()}
    print(f"  recipe_map size: {len(recipe_map)}")

    updated = 0
    matched_recipe = 0
    for batch_id, batch_no, prodn_id in batches:
        src = legacy.get(batch_no)
        if not src:
            continue
        rid_legacy = sint(src.get("PRODUCT_RECIPE_ID"))
        recipe_uuid = recipe_map.get(rid_legacy) if rid_legacy else None
        if recipe_uuid:
            matched_recipe += 1
        pname = ss(src.get("PRODUCT_NAME"), 255)
        await pg.execute(text("""
            UPDATE prod_batch SET
                product_name = COALESCE(:pname, product_name),
                product_id = COALESCE(cast(:rid_legacy as text), product_id),
                recipe_id = COALESCE(:rid, recipe_id),
                planned_qty = COALESCE(:planned, planned_qty),
                actual_produced = COALESCE(:actual, actual_produced),
                production_date = COALESCE(:pd, production_date),
                req_status = COALESCE(:req, req_status)
            WHERE id = :id
        """), {
            "id": str(batch_id),
            "pname": pname,
            "rid_legacy": str(rid_legacy) if rid_legacy is not None else None,
            "rid": recipe_uuid,
            "planned": sd(src.get("PRODN_QNTY")),
            "actual": sd(src.get("ACTUAL_PRODUCED")),
            "pd": sdate(src.get("PRODN_DATE")),
            "req": ss(src.get("REQ_STATUS"), 50),
        })
        updated += 1
        if updated % 500 == 0:
            await pg.commit()
            print(f"  ... {updated} ({matched_recipe} with recipe)")
    await pg.commit()
    print(f"  updated {updated} batches, {matched_recipe} matched to a recipe")


async def resolve_reactor_from_recipe(pg: AsyncSession):
    """prod_recipe doesn't have reactor_id directly, but if we see a pattern,
    we can assign a default reactor per product. Skipped for now — reactor
    linkage needs more data."""
    print("\n=== Reactor resolution: skipped (no recipe→reactor map in legacy) ===")


async def backfill_from_batchnoi(pg: AsyncSession):
    """t_Productions is a thin log. The real batch master is MST_BatchNoI
    (11243 rows) with FPID pointing to MST_FPCode which has product_name.

    Match by BatchNo (same format) to populate fp_id + product_name +
    dispatched_qty + shelf_life_date.
    """
    print("\n=== Enrich prod_batch from ERP.MST_BatchNoI + MST_FPCode ===")

    # Load FPID -> product_name map from rmcpl.MST_FPCodeSamples (prod_fp_code too)
    r = await pg.execute(text(
        "SELECT fp_code, product_name FROM prod_fp_code WHERE product_name IS NOT NULL"
    ))
    fp_map = {row[0]: row[1] for row in r.fetchall()}
    print(f"  loaded {len(fp_map)} fp_code -> product_name entries")

    rows = fetch_legacy("ERP", """
        SELECT BatchNo, FPID, Qty, DispatchedQty, DateOfMfg, ShelfLifeDate,
               IsQAApproved, ApprOrReject, Location
        FROM MST_BatchNoI
        WHERE BatchNo IS NOT NULL
    """)
    print(f"  fetched {len(rows)} MST_BatchNoI rows")
    bn_map = {}
    for row in rows:
        bn = ss(row.get("BatchNo"), 100)
        if bn and bn not in bn_map:
            bn_map[bn] = row

    r = await pg.execute(text("SELECT id, batch_no FROM prod_batch"))
    batches = r.fetchall()
    enriched = 0
    with_product = 0
    for batch_id, batch_no in batches:
        src = bn_map.get(batch_no)
        if not src:
            continue
        fpid = str(sint(src.get("FPID")) or "")
        pname = fp_map.get(fpid) if fpid else None
        if pname:
            with_product += 1
        await pg.execute(text("""
            UPDATE prod_batch SET
                fp_id = COALESCE(NULLIF(:fpid,''), fp_id),
                product_name = COALESCE(NULLIF(fp_id, ''),
                                         (CASE WHEN :pname IS NOT NULL AND (product_name IS NULL OR product_name='') THEN :pname ELSE product_name END)),
                dispatched_qty = COALESCE(:dispatched, dispatched_qty),
                date_of_mfg = COALESCE(:mfg, date_of_mfg),
                shelf_life_date = COALESCE(:shelf, shelf_life_date),
                qa_approved = COALESCE(:qa, qa_approved),
                appr_or_reject = COALESCE(:ar, appr_or_reject),
                location = COALESCE(:loc, location)
            WHERE id = :id
        """), {
            "id": str(batch_id),
            "fpid": fpid,
            "pname": pname,
            "dispatched": sd(src.get("DispatchedQty")),
            "mfg": sdate(src.get("DateOfMfg")),
            "shelf": sdate(src.get("ShelfLifeDate")),
            "qa": bool(src.get("IsQAApproved")),
            "ar": ss(src.get("ApprOrReject"), 30),
            "loc": ss(src.get("Location"), 255),
        })
        enriched += 1
        if enriched % 500 == 0:
            await pg.commit()
    await pg.commit()
    print(f"  enriched {enriched} batches, {with_product} got product_name via FPID")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        await backfill_from_productions(pg)
        await backfill_from_batchnoi(pg)
        await resolve_reactor_from_recipe(pg)

        r = await pg.execute(text("""
            SELECT
                (SELECT COUNT(*) FROM prod_batch WHERE product_name IS NOT NULL AND product_name != '') AS with_name,
                (SELECT COUNT(*) FROM prod_batch WHERE recipe_id IS NOT NULL) AS with_recipe,
                (SELECT COUNT(*) FROM prod_batch WHERE actual_produced IS NOT NULL) AS with_actual,
                (SELECT COUNT(*) FROM prod_batch) AS total
        """))
        stats = r.fetchone()
        print(f"\n  batches: {stats[3]} | with name: {stats[0]} | with recipe: {stats[1]} | with actual: {stats[2]}")

    await engine.dispose()
    print("\n=== 04 done ===")


if __name__ == "__main__":
    asyncio.run(main())
