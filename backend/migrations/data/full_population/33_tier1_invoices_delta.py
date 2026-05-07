"""Tier 1c: Migrate remaining invoices (delta).

Source: rmcpl.INVOICE (47K total, ~5K loaded)
Target: ops_invoice

Links invoices to DAs via DaNo -> ops_dispatch_advice.legacy_dispatch_id.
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

        # Get existing invoice numbers to skip
        r = await pg.execute(text("SELECT invoice_number FROM ops_invoice"))
        existing = {row[0] for row in r.fetchall()}
        print(f"Already loaded: {len(existing)} invoices")

        # Build DA linkage map: legacy_dispatch_id -> ops_dispatch_advice.id
        r = await pg.execute(text(
            "SELECT legacy_dispatch_id, id FROM ops_dispatch_advice WHERE legacy_dispatch_id IS NOT NULL"
        ))
        da_map = {row[0]: str(row[1]) for row in r.fetchall()}
        print(f"DA map: {len(da_map)} entries")

        # Fetch all invoices
        print("Fetching invoices from rmcpl.INVOICE...")
        rows = fetch_legacy("rmcpl", """
            SELECT INVOICE_NO, INVOICE_DATE, INVOICE_TOTAL, DaNo,
                   INVOICE_CUSTCODE, INVOICE_TYPE, inserteddate
            FROM INVOICE
            ORDER BY iid
        """)
        print(f"Fetched {len(rows)} total invoices")

        new_rows = [r for r in rows if ss(r.get("INVOICE_NO"), 100) and ss(r["INVOICE_NO"], 100) not in existing]
        print(f"Delta: {len(new_rows)} new invoices")

        if not new_rows:
            print("Nothing to do.")
            await engine.dispose()
            return

        inserted = 0
        linked = 0
        errors = 0
        for row in new_rows:
            inv_no = ss(row["INVOICE_NO"], 100)
            da_legacy = sint(row.get("DaNo"))
            da_id = da_map.get(da_legacy) if da_legacy else None
            if da_id:
                linked += 1

            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO ops_invoice (
                            id, org_node_id, dispatch_advice_id, invoice_number,
                            invoice_date, total_amount, status, created_by, in_tally
                        ) VALUES (
                            :id, :org, :da, :num, :dt, :amt, 'issued', :u, false
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "da": da_id,
                        "num": inv_no,
                        "dt": sdate(row.get("INVOICE_DATE")) or sdate(row.get("inserteddate")),
                        "amt": sd(row.get("INVOICE_TOTAL")),
                        "u": admin_id,
                    })
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(new_rows)} ({linked} linked)")
            except Exception as e:
                errors += 1
                if errors <= 3:
                    print(f"  ERR invoice {inv_no}: {e}")

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {linked} linked to DAs, {errors} errors")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
