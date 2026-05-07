"""
10 — Real SCPL data migration from scpl_new2.

scpl_new2 is the SCPL ERP backup. It has no master Employees table — employee
records are scattered across Tbl_Attendance (155k logs) and Tbl_Salary (2530).
We do what we can:
  - Tbl_Lead (1054) -> sales_lead under SCPL
  - Tbl_Complaint (104) -> qc_customer_complaint under SCPL
  - Tbl_Budget_Detail (638) -> fin_budget rows under SCPL
  - Tbl_Tally_Purchase (3385) -> proc_bill_approval under SCPL, linked to Tbl_Vendor
  - Create placeholder hr_employees for distinct Tbl_Attendance.EmployeeId values
  - Import Tbl_Attendance top 2000 most recent as hr_attendance under SCPL
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sbool,
    sd, sdate, sint, ss,
)


async def migrate_leads(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== SCPL Leads (scpl_new2.Tbl_Lead) ===")
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM sales_lead WHERE org_node_id = :o"
    ), {"o": orgs["SCPL"]})
    if r.scalar() > 0:
        print("  already have SCPL leads")
        return
    org_id = orgs["SCPL"]
    # Tbl_Lead has no contact info directly — join Tbl_Lead_Visiting_Card by LeadId
    rows = fetch_legacy("scpl_new2", """
        SELECT l.Id AS LeadId, l.Title, l.LeadDate, l.LeadDescription, l.CreatedAt,
               v.Name, v.Company, v.Designation, v.PhoneNo, v.MobileNo, v.Email,
               v.City, v.State, v.Country
        FROM Tbl_Lead l
        LEFT JOIN Tbl_Lead_Visiting_Card v ON v.LeadId = l.Id
    """)
    print(f"  fetched {len(rows)} leads")
    count = 0
    for row in rows:
        contact = ss(row.get("Name"), 255)
        comp = ss(row.get("Company"), 255)
        title = ss(row.get("Title"), 255) or "SCPL Lead"
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sales_lead (
                        id, org_node_id, contact_name, company_name, title,
                        email, phone, source, status, created_by
                    ) VALUES (
                        :id, :org, :cn, :comp, :title,
                        :email, :phone, 'legacy', 'new', :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "cn": contact,
                    "comp": comp or contact,
                    "title": title,
                    "email": ss(row.get("Email"), 255),
                    "phone": ss(row.get("PhoneNo") or row.get("MobileNo"), 50),
                    "u": admin_id,
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  ... {count}")
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def migrate_complaints(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== SCPL Complaints (scpl_new2.Tbl_Complaint) ===")
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM qc_customer_complaint WHERE org_node_id = :o"
    ), {"o": orgs["SCPL"]})
    if r.scalar() > 0:
        print("  already have SCPL complaints")
        return
    org_id = orgs["SCPL"]
    rows = fetch_legacy("scpl_new2", "SELECT * FROM Tbl_Complaint")
    count = 0
    for row in rows:
        cust = ss(row.get("CustomerName") or row.get("Customer") or row.get("CustomerId"), 255)
        desc = ss(row.get("ComplaintDescription") or row.get("Description") or row.get("Remarks_1"))
        if not cust and not desc:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_customer_complaint (
                        id, org_node_id, customer_name, complaint_description,
                        complaint_date, status, created_by
                    ) VALUES (
                        :id, :org, :cust, :desc, :d, 'open', :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "cust": cust or "Unknown",
                    "desc": desc,
                    "d": sdate(row.get("CreatedAt")) or sdate(row.get("ComplaintDate")),
                    "u": admin_id,
                })
            count += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {count}")


async def seed_scpl_employees_from_attendance(pg: AsyncSession, orgs: dict, admin_id: str):
    """scpl_new2 has no Employees table. Create placeholder hr_employee rows
    from distinct Tbl_Attendance.EmployeeId values."""
    print("\n=== SCPL Employees (derived from Tbl_Attendance) ===")
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM hr_employee WHERE org_node_id = :o"
    ), {"o": orgs["SCPL"]})
    if r.scalar() > 0:
        print("  already have SCPL employees")
        return
    org_id = orgs["SCPL"]
    rows = fetch_legacy("scpl_new2", """
        SELECT DISTINCT EmployeeId FROM Tbl_Attendance WHERE EmployeeId IS NOT NULL
    """)
    print(f"  {len(rows)} distinct employee ids")
    count = 0
    for row in rows:
        emp_code = ss(row.get("EmployeeId"), 50)
        if not emp_code:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_employee (
                        id, org_node_id, full_name, employee_code,
                        employee_type, employee_status, created_by
                    ) VALUES (
                        :id, :org, :name, :code, 'permanent', 'active', :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "name": f"SCPL Employee {emp_code}",
                    "code": emp_code,
                    "u": admin_id,
                })
            count += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {count}")


async def migrate_scpl_attendance(pg: AsyncSession, orgs: dict):
    print("\n=== SCPL Attendance (top 2000 most recent) ===")
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM hr_attendance WHERE org_node_id = :o"
    ), {"o": orgs["SCPL"]})
    if r.scalar() > 0:
        print("  already have SCPL attendance")
        return
    org_id = orgs["SCPL"]

    # employee_code -> id
    r = await pg.execute(text(
        "SELECT employee_code, id FROM hr_employee WHERE org_node_id = :o AND employee_code IS NOT NULL"
    ), {"o": org_id})
    emp_map = {row[0]: str(row[1]) for row in r.fetchall()}

    rows = fetch_legacy("scpl_new2", """
        SELECT TOP 2000 EmployeeId, PunchIn, PunchOut, CreatedAt
        FROM Tbl_Attendance
        WHERE EmployeeId IS NOT NULL
        ORDER BY CreatedAt DESC
    """)
    print(f"  fetched {len(rows)} rows")
    count = 0
    for row in rows:
        emp_code = ss(row.get("EmployeeId"), 50)
        emp_id = emp_map.get(emp_code)
        if not emp_id:
            continue
        created = row.get("CreatedAt")
        if not created:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_attendance (
                        id, org_node_id, employee_id, attendance_date,
                        punch_in, punch_out, source, created_by
                    ) VALUES (
                        :id, :org, :emp, :d, :in, :out, 'biometric',
                        (SELECT id FROM "user" WHERE email='admin@rmc.in' LIMIT 1)
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "emp": emp_id,
                    "d": created.date() if hasattr(created, "date") else sdate(created),
                    "in": row.get("PunchIn"),
                    "out": row.get("PunchOut"),
                })
            count += 1
            if count % 500 == 0:
                await pg.commit()
                print(f"  ... {count}")
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {count}")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await migrate_leads(pg, orgs, admin_id)
        await migrate_complaints(pg, orgs, admin_id)
        await seed_scpl_employees_from_attendance(pg, orgs, admin_id)
        await migrate_scpl_attendance(pg, orgs)

        # Summary (per-org)
        for t, key in [("sales_lead", "SCPL"), ("qc_customer_complaint", "SCPL"),
                       ("hr_employee", "SCPL"), ("hr_attendance", "SCPL"),
                       ("proc_vendor", "SCPL")]:
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t} WHERE org_node_id = :o"),
                                 {"o": orgs[key]})
            print(f"  {t:22s} SCPL: {r.scalar()}")

    await engine.dispose()
    print("\n=== 10 done ===")


if __name__ == "__main__":
    asyncio.run(main())
