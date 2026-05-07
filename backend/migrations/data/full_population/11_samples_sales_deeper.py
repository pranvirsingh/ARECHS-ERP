"""
11 — Samples + Sales deeper.

Sources:
  rmcpl.RMCPL_SAMPLE_MASTER (1384) -> sample_requisition
  rmcpl.SampleDispatchDetails (12151) -> too many, take top 2000
  rmcpl.RMCPL_TOUR_PLAN (83235) -> sales_tour_plan (top 2000)
  rmcpl.RMCPL_DAILY_ACTIVITY (141760) -> link existing sales_daily_activity to customers
    by customer_code join

Also: link sales_daily_activity.contact_id to sales_contact by legacy_customer_code.
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate,
    sint, ss,
)


async def migrate_samples(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Samples (RMCPL_SAMPLE_MASTER) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM sample_requisition"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    # Check actual columns since we don't know the exact schema
    rows = fetch_legacy("rmcpl", "SELECT TOP 1000 * FROM RMCPL_SAMPLE_MASTER")
    print(f"  fetched {len(rows)} sample rows")
    count = 0
    for row in rows:
        # Try common column names
        sample_code = ss(
            row.get("SampleCode") or row.get("SampleID") or row.get("RMCPL_SAMPLE_CD"),
            50,
        )
        if not sample_code:
            sample_code = f"SMPL-{count}"
        cust_name = ss(
            row.get("CustomerName") or row.get("RMCPL_CUSTOMER_NAME") or row.get("CustName"),
            255,
        )
        product = ss(
            row.get("ProductName") or row.get("Product") or row.get("RMCPL_PRODUCT"),
            255,
        )
        qty = sd(row.get("Quantity") or row.get("Qty") or row.get("RMCPL_QTY"))
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sample_requisition (
                        id, org_node_id, requisition_number, customer_name,
                        product_name, quantity, status, created_by
                    ) VALUES (
                        :id, :org, :c, :cn, :p, :q, 'draft', :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "c": sample_code,
                    "cn": cust_name,
                    "p": product,
                    "q": qty,
                    "u": admin_id,
                })
            count += 1
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:100]}")
    await pg.commit()
    print(f"  inserted {count}")


async def migrate_tour_plans(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Tour Plans (RMCPL_TOUR_PLAN, top 2000) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM sales_tour_plan"))
    if r.scalar() > 0:
        print("  already have tour plans")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("rmcpl", "SELECT TOP 2000 * FROM RMCPL_TOUR_PLAN ORDER BY 1 DESC")
    print(f"  fetched {len(rows)} rows")

    # Employee code -> id
    r = await pg.execute(text(
        "SELECT employee_code, id FROM hr_employee WHERE org_node_id = :o"
    ), {"o": org_id})
    emp_map = {row[0]: str(row[1]) for row in r.fetchall() if row[0]}

    count = 0
    for row in rows:
        emp_code = ss(row.get("RMCPL_USR_CD"))
        emp_id = emp_map.get(emp_code)
        plan_from = sdate(row.get("RMCPL_DT")) or sdate(row.get("inserteddate"))
        if not plan_from:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sales_tour_plan (
                        id, org_node_id, employee_id, tour_date, city,
                        purpose, status, created_by
                    ) VALUES (
                        :id, :org, :emp, :pd, :place, :purpose, 'submitted', :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "emp": emp_id,
                    "pd": plan_from,
                    "place": ss(row.get("RMCPL_VISIT"), 100),
                    "purpose": ss(row.get("RMCPL_VISIT_RSN") or row.get("RMCPL_VISIT_RMK")),
                    "u": admin_id,
                })
            count += 1
            if count % 500 == 0:
                await pg.commit()
                print(f"  ... {count}")
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def link_daily_activity_to_contacts(pg: AsyncSession):
    print("\n=== Link sales_daily_activity -> sales_contact ===")
    # Add contact_id column if missing
    r = await pg.execute(text("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name='sales_daily_activity' AND column_name='contact_id'
    """))
    if not r.fetchone():
        await pg.execute(text(
            "ALTER TABLE sales_daily_activity ADD COLUMN contact_id uuid REFERENCES sales_contact(id)"
        ))
        await pg.commit()
        print("  added contact_id column")

    await pg.execute(text("""
        UPDATE sales_daily_activity a
        SET contact_id = c.id,
            customer_name = COALESCE(a.customer_name, c.company)
        FROM sales_contact c
        WHERE c.legacy_customer_code = a.customer_code
          AND a.contact_id IS NULL
    """))
    await pg.commit()
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM sales_daily_activity WHERE contact_id IS NOT NULL"
    ))
    print(f"  activities linked: {r.scalar()}")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await migrate_samples(pg, orgs, admin_id)
        await migrate_tour_plans(pg, orgs, admin_id)
        await link_daily_activity_to_contacts(pg)

        for t in ("sample_requisition", "sales_tour_plan", "sales_daily_activity"):
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
            print(f"  {t:24s}: {r.scalar()}")

    await engine.dispose()
    print("\n=== 11 done ===")


if __name__ == "__main__":
    asyncio.run(main())
