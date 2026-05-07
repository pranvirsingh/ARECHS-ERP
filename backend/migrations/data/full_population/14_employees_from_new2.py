"""
14 — Re-import employees from the NEW ERP backups only.

Previous run used SmartOfficedb.Employees (2837 biometric history rows) and
scpl_new2.Tbl_Attendance distinct IDs (704 placeholders). The real active
headcount is much smaller — the user confirmed those numbers are absurd.

Correct sources:
  - RMCPL: rmcpl_new2.RMCPL_EMP_MASTER (157 active)
  - SCPL : ERP_new2.Mst_Employees (146 active)  [ERP_new2.t_VendorMst.CompanyName='SCPL' confirms this is the SCPL ERP]
  - CETL : empty (legacy has no CETL employees — acknowledged)

Steps:
  1. Delete hr_attendance (FKed to employees we're replacing)
  2. Delete hr_employee rows (all orgs)
  3. Re-insert from the two correct sources
  4. Skip attendance reimport for now (separate follow-up)
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sdate,
    sint, ss,
)


async def cleanup(pg: AsyncSession):
    print("\n=== Cleanup: delete existing hr_attendance + hr_employee ===")
    r = await pg.execute(text("DELETE FROM hr_attendance"))
    print(f"  deleted {r.rowcount} attendance rows")
    # Also clear any dependent rows before employees
    for tbl in ("hr_employee_checklist", "hr_employee_salary_head", "hr_leave_balance",
                "hr_leave_request", "hr_travel_request", "hr_travel_plan",
                "hr_travel_expense", "hr_payslip", "hr_evaluation", "hr_loan",
                "hr_loan_repayment", "hr_resignation", "hr_complaint", "hr_complaint_action",
                "hr_job_interview", "hr_hiring_request_history"):
        try:
            r = await pg.execute(text(f"DELETE FROM {tbl}"))
            if r.rowcount > 0:
                print(f"  deleted {r.rowcount} from {tbl}")
        except Exception:
            pass
    r = await pg.execute(text("DELETE FROM hr_employee"))
    print(f"  deleted {r.rowcount} employees")
    await pg.commit()


async def seed_rmcpl_employees(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== RMCPL employees (rmcpl_new2.RMCPL_EMP_MASTER) ===")
    org_id = orgs["RMCPL"]

    # Designation code -> id (we already loaded rmcpl RMCPL_DESIGNATION_MASTER names)
    r = await pg.execute(text(
        "SELECT lower(name), id FROM adm_designation WHERE org_node_id = :o"
    ), {"o": org_id})
    desg_map = {row[0]: str(row[1]) for row in r.fetchall()}

    # Load legacy designation code -> name
    desg_rows = fetch_legacy("rmcpl_new2", """
        SELECT RMCPL_DESG_CD, RMCPL_DESG_NAME FROM RMCPL_DESIGNATION_MASTER
    """)
    legacy_desg = {sint(r.get("RMCPL_DESG_CD")): ss(r.get("RMCPL_DESG_NAME")) for r in desg_rows}

    rows = fetch_legacy("rmcpl_new2", """
        SELECT RMCPL_EMP_CD, RMCPL_EMP_NAME, RMCPL_EMAIL, RMCPL_MOBILE, RMCPL_R_PHONE,
               DOB, RMCPL_DOJ, RMCPL_DOC, RMCPL_DOT,
               RMCPL_ADDRESS1, RMCPL_CITY, RMCPL_COUNTRY, RMCPL_PINCODE,
               RMCPL_DESG_CD, RMCPL_DIVISION_CD, RMCPL_ACTIVE, EmpStatus
        FROM RMCPL_EMP_MASTER
        WHERE (RMCPL_ACTIVE = 'Y' OR RMCPL_ACTIVE = 'y')
    """)
    print(f"  fetched {len(rows)} active employees")

    inserted = 0
    for row in rows:
        emp_code = ss(row.get("RMCPL_EMP_CD"), 50)
        name = ss(row.get("RMCPL_EMP_NAME"), 255)
        if not name:
            continue

        desg_legacy = sint(row.get("RMCPL_DESG_CD"))
        desg_name = legacy_desg.get(desg_legacy)
        desg_id = desg_map.get(desg_name.lower()) if desg_name else None

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_employee (
                        id, org_node_id, full_name, employee_code,
                        date_of_birth, date_of_joining, date_of_confirmation, date_of_leaving,
                        email_official, mobile_official, phone,
                        address_line1, pincode,
                        designation_id, employee_type, employee_status,
                        legacy_employee_id, created_by
                    ) VALUES (
                        :id, :org, :name, :code,
                        :dob, :doj, :doc, :dol,
                        :email, :mobile, :phone,
                        :addr, :pin,
                        :desg, 'permanent', :stat,
                        :legacy, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "name": name,
                    "code": emp_code,
                    "dob": sdate(row.get("DOB")),
                    "doj": sdate(row.get("RMCPL_DOJ")),
                    "doc": sdate(row.get("RMCPL_DOC")),
                    "dol": sdate(row.get("RMCPL_DOT")),
                    "email": ss(row.get("RMCPL_EMAIL"), 255),
                    "mobile": ss(row.get("RMCPL_MOBILE"), 20),
                    "phone": ss(row.get("RMCPL_R_PHONE"), 20),
                    "addr": ss(row.get("RMCPL_ADDRESS1"), 500),
                    "pin": ss(row.get("RMCPL_PINCODE"), 10),
                    "desg": desg_id,
                    "stat": "inactive" if ss(row.get("EmpStatus")) in ("Left", "L", "T") else "active",
                    "legacy": sint(row.get("RMCPL_EMP_CD")),
                    "u": admin_id,
                })
            inserted += 1
        except Exception as e:
            if inserted < 3:
                print(f"    err {name}: {str(e)[:100]}")
    await pg.commit()
    print(f"  inserted {inserted}")


async def seed_scpl_employees(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== SCPL employees (ERP_new2.Mst_Employees) ===")
    org_id = orgs["SCPL"]

    rows = fetch_legacy("ERP_new2", """
        SELECT EMP_ID, EMP_CODE, EMP_TITLE, EMP_FIRST_NAME, EMP_MIDDLE_NAME, EMP_LAST_NAME,
               EMP_USER_ID, EMP_ACTIVE, EMP_DIVISION_ID,
               EMP_TEMP_ADDRESS1, EMP_TEMP_CITY, EMP_TEMP_COUNTRY, EMP_TEMP_PINCODE,
               EMP_RES_PHONE, EMP_MOBILE, EMP_DATE_BIRTH, EMP_DATE_JOINING, EMP_DATE_CONFIRMATION
        FROM Mst_Employees
        WHERE EMP_ACTIVE IN ('Y', 'y', 'True')
    """)
    print(f"  fetched {len(rows)} active employees")

    inserted = 0
    for row in rows:
        first = ss(row.get("EMP_FIRST_NAME"))
        middle = ss(row.get("EMP_MIDDLE_NAME"))
        last = ss(row.get("EMP_LAST_NAME"))
        name = " ".join(x for x in (first, middle, last) if x).strip()
        if not name:
            continue
        emp_code = ss(row.get("EMP_CODE"), 50)

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_employee (
                        id, org_node_id, full_name, employee_code,
                        date_of_birth, date_of_joining, date_of_confirmation,
                        mobile_official, phone,
                        address_line1, pincode,
                        employee_type, employee_status,
                        legacy_employee_id, created_by
                    ) VALUES (
                        :id, :org, :name, :code,
                        :dob, :doj, :doc,
                        :mobile, :phone,
                        :addr, :pin,
                        'permanent', 'active',
                        :legacy, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "name": name,
                    "code": emp_code,
                    "dob": sdate(row.get("EMP_DATE_BIRTH")),
                    "doj": sdate(row.get("EMP_DATE_JOINING")),
                    "doc": sdate(row.get("EMP_DATE_CONFIRMATION")),
                    "mobile": ss(row.get("EMP_MOBILE"), 20),
                    "phone": ss(row.get("EMP_RES_PHONE"), 20),
                    "addr": ss(row.get("EMP_TEMP_ADDRESS1"), 500),
                    "pin": ss(row.get("EMP_TEMP_PINCODE"), 10),
                    "legacy": sint(row.get("EMP_ID")),
                    "u": admin_id,
                })
            inserted += 1
        except Exception as e:
            if inserted < 3:
                print(f"    err {name}: {str(e)[:100]}")
    await pg.commit()
    print(f"  inserted {inserted}")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await cleanup(pg)
        await seed_rmcpl_employees(pg, orgs, admin_id)
        await seed_scpl_employees(pg, orgs, admin_id)

        print("\n=== Final per-org counts ===")
        for code in ("RMCPL", "SCPL", "CETL"):
            r = await pg.execute(text(
                "SELECT COUNT(*) FROM hr_employee WHERE org_node_id = :o"
            ), {"o": orgs[code]})
            print(f"  {code}: {r.scalar()}")

    await engine.dispose()
    print("\n=== 14 done ===")


if __name__ == "__main__":
    asyncio.run(main())
