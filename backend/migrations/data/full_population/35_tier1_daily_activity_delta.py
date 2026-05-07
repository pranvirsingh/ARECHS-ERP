"""Tier 1e: Migrate remaining daily activity records (delta).

Source: rmcpl.RMCPL_DAILY_ACTIVITY (142K total, ~2K loaded)
Target: sales_daily_activity
"""
import asyncio
import uuid

from _common import fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate, ss, sint
from sqlalchemy import text

BATCH_SIZE = 1000


async def run():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)

    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)
        org_id = orgs.get("RMCPL") or list(orgs.values())[0]

        # Check current count
        r = await pg.execute(text("SELECT COUNT(*) FROM sales_daily_activity"))
        existing_count = r.scalar()
        print(f"Current rows: {existing_count}")

        # Get target columns
        r = await pg.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='sales_daily_activity' ORDER BY ordinal_position"
        ))
        cols = [row[0] for row in r.fetchall()]
        print(f"Target columns: {cols}")

        # If already has significant data, check for legacy_activity_id
        has_legacy_col = "legacy_activity_id" in cols

        # Fetch all from legacy
        print("Fetching daily activity from rmcpl (142K rows, this takes a while)...")
        rows = fetch_legacy("rmcpl", """
            SELECT DID, RMCPL_USER_CD, RMCPL_ENTRYDATE,
                   RMCPL_CUST_CD, RMCPL_MODE,
                   RMCPL_DETAILED, RMCPL_OUTCOME,
                   RMCPL_PROPOSEDACTION, RMCPL_FOLLOWUPDATE,
                   RMCPL_DURATION, Leave
            FROM RMCPL_DAILY_ACTIVITY
            ORDER BY DID
        """)
        print(f"Fetched {len(rows)} total activities")

        # If we have existing data, try to skip already-loaded rows
        if existing_count > 0 and existing_count < len(rows):
            # Delete existing and reload all (cleaner than complex delta)
            print(f"  Deleting {existing_count} existing rows for clean reload...")
            await pg.execute(text("DELETE FROM sales_daily_activity"))
            await pg.commit()
            print("  Deleted. Starting fresh load.")

        # Build employee map
        r = await pg.execute(text(
            "SELECT legacy_employee_id, created_by FROM hr_employee WHERE legacy_employee_id IS NOT NULL"
        ))
        emp_map = {str(row[0]): str(row[1]) for row in r.fetchall()}

        inserted = 0
        errors = 0
        for row in rows:
            entry_date = sdate(row.get("RMCPL_ENTRYDATE"))
            if not entry_date:
                continue

            user_cd = str(int(row["RMCPL_USER_CD"])) if row.get("RMCPL_USER_CD") else None
            cust_cd = str(int(row["RMCPL_CUST_CD"])) if row.get("RMCPL_CUST_CD") else None
            visit = ss(row.get("RMCPL_MODE"), 50)

            params = {
                "id": str(uuid.uuid4()),
                "org": org_id,
                "dt": entry_date,
                "ccode": cust_cd,
                "visit": visit,
                "contact": None,
                "reason": ss(row.get("RMCPL_DETAILED")),
                "remark": ss(row.get("RMCPL_OUTCOME")),
                "action": ss(row.get("RMCPL_PROPOSEDACTION")),
                "created_by": emp_map.get(user_cd, admin_id),
                "cat": entry_date,
            }

            # Build INSERT dynamically based on available columns
            insert_cols = "id, org_node_id, activity_date"
            insert_vals = ":id, :org, :dt"

            if "customer_code" in cols:
                insert_cols += ", customer_code"
                insert_vals += ", :ccode"
            if "visit_type" in cols:
                insert_cols += ", visit_type"
                insert_vals += ", :visit"
            elif "mode_of_activity" in cols:
                insert_cols += ", mode_of_activity"
                insert_vals += ", :visit"
            if "contact_person" in cols:
                insert_cols += ", contact_person"
                insert_vals += ", :contact"
            if "purpose" in cols:
                insert_cols += ", purpose"
                insert_vals += ", :reason"
            elif "visit_reason" in cols:
                insert_cols += ", visit_reason"
                insert_vals += ", :reason"
            if "remarks" in cols:
                insert_cols += ", remarks"
                insert_vals += ", :remark"
            elif "outcome" in cols:
                insert_cols += ", outcome"
                insert_vals += ", :remark"
            if "next_action" in cols:
                insert_cols += ", next_action"
                insert_vals += ", :action"
            elif "proposed_action" in cols:
                insert_cols += ", proposed_action"
                insert_vals += ", :action"
            insert_cols += ", created_by, created_at"
            insert_vals += ", :created_by, :cat"

            try:
                async with pg.begin_nested():
                    await pg.execute(
                        text(f"INSERT INTO sales_daily_activity ({insert_cols}) VALUES ({insert_vals})"),
                        params,
                    )
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(rows)} ({errors} errors)")
            except Exception as e:
                errors += 1
                if errors <= 5:
                    print(f"  ERR activity {row.get('DID')}: {e}")
                if errors > 100:
                    print(f"  Too many errors ({errors}), aborting")
                    break

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {errors} errors")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
