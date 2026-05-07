"""Tier 1b: Migrate tour plans (83K rows, currently 0 in ARECHS).

Source: rmcpl.RMCPL_TOUR_PLAN
Target: sales_tour_plan

Columns from legacy:
  RMCPL_TOUR_CD, RMCPL_USR_CD, RMCPL_COMP_CD, RMCPL_DT, RMCPL_VISIT,
  RMCPL_VISIT_RSN, RMCPL_VISIT_RMK, RMCPL_PROP_ACTION, RMCPL_CHANGE_RSN,
  RMCPL_APPROVE, inserteddate, Leave, ApprovalDate
"""
import asyncio
import uuid
from datetime import date

from _common import fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, ss, sdate
from sqlalchemy import text

BATCH_SIZE = 1000


async def run():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)

    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)
        org_id = orgs.get("RMCPL") or list(orgs.values())[0]

        # Check if already populated
        r = await pg.execute(text("SELECT COUNT(*) FROM sales_tour_plan"))
        existing = r.scalar()
        if existing > 0:
            print(f"SKIP: sales_tour_plan already has {existing} rows")
            await engine.dispose()
            return

        # Check target columns
        r = await pg.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='sales_tour_plan' ORDER BY ordinal_position"
        ))
        cols = [row[0] for row in r.fetchall()]
        print(f"Target columns: {cols}")

        # Fetch all tour plans
        print("Fetching tour plans from rmcpl...")
        rows = fetch_legacy("rmcpl", """
            SELECT RMCPL_TOUR_CD, RMCPL_USR_CD, RMCPL_COMP_CD, RMCPL_DT,
                   RMCPL_VISIT, RMCPL_VISIT_RSN, RMCPL_VISIT_RMK,
                   RMCPL_PROP_ACTION, RMCPL_CHANGE_RSN, RMCPL_APPROVE,
                   inserteddate, Leave, ApprovalDate
            FROM RMCPL_TOUR_PLAN
            ORDER BY RMCPL_TOUR_CD
        """)
        print(f"Fetched {len(rows)} tour plans")

        # Build employee code -> hr_employee.id lookup
        r = await pg.execute(text(
            "SELECT legacy_employee_id, created_by FROM hr_employee WHERE legacy_employee_id IS NOT NULL"
        ))
        # legacy_employee_id is text, RMCPL_USR_CD is Decimal
        emp_map = {}
        for row in r.fetchall():
            emp_map[str(row[0])] = str(row[1])  # map to created_by (user_id)

        inserted = 0
        errors = 0
        for row in rows:
            tour_date = sdate(row.get("RMCPL_DT"))
            if not tour_date:
                continue

            user_cd = str(int(row["RMCPL_USR_CD"])) if row.get("RMCPL_USR_CD") else None
            visit_type = ss(row.get("RMCPL_VISIT"), 30)
            approval = ss(row.get("RMCPL_APPROVE"), 5)

            if approval and approval.lower() in ("y", "yes", "approved"):
                status = "approved"
            elif approval and approval.lower() in ("n", "no", "rejected"):
                status = "rejected"
            else:
                status = "pending"

            # Real columns: org_node_id, employee_id, employee_name, tour_date,
            # customer_name, customer_code, city, purpose, mode_of_activity,
            # status, approved_by, approved_date, actual_outcome,
            # deviation_reason, next_follow_up_date, created_by
            cust_cd = str(int(row["RMCPL_COMP_CD"])) if row.get("RMCPL_COMP_CD") else None

            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO sales_tour_plan (
                            id, org_node_id, tour_date,
                            customer_code, purpose, mode_of_activity,
                            actual_outcome, deviation_reason,
                            status,
                            created_by, created_at
                        ) VALUES (
                            :id, :org, :dt,
                            :ccode, :purpose, :mode,
                            :outcome, :deviation,
                            :status,
                            :created_by, :cat
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "dt": tour_date,
                        "ccode": cust_cd,
                        "purpose": ss(row.get("RMCPL_VISIT_RSN"), 5000),
                        "mode": visit_type,
                        "outcome": ss(row.get("RMCPL_VISIT_RMK"), 8000),
                        "deviation": ss(row.get("RMCPL_CHANGE_RSN"), 8000),
                        "status": status,
                        "created_by": emp_map.get(user_cd, admin_id),
                        "cat": row.get("inserteddate"),
                    })
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(rows)} ({errors} errors)")
            except Exception as e:
                errors += 1
                if errors <= 5:
                    print(f"  ERR tour {row.get('RMCPL_TOUR_CD')}: {e}")

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {errors} errors")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
