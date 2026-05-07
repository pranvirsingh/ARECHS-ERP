"""
05 — Populate HR module from SmartOfficedb.

Sources:
  SmartOfficedb.Employees (2837 rows)
  SmartOfficedb.Departments (46)
  SmartOfficedb.Designations (37)
  SmartOfficedb.LeaveTypes (5)
  SmartOfficedb.PRoll_SalaryHeads (25)
  SmartOfficedb.Holidays (1)
  SmartOfficedb.AttendanceLogs (915919 — sample TOP 5000 most recent)
  SmartOfficedb.EmployeesLeavesBalance (26821)

SmartOfficedb is the Matrix Cosec biometric + payroll database. All records
go under RMCPL org. Real SCPL HR data lives in scpl_new2 (handled separately).
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sbool,
    sd, sdate, sint, ss,
)


async def seed_leave_types(pg: AsyncSession, orgs: dict, admin_id: str):
    """hr_leave_type is GLOBAL (no org_node_id column)."""
    print("\n=== Leave Types ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_leave_type"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    rows = fetch_legacy("SmartOfficedb", "SELECT * FROM LeaveTypes")
    count = 0
    seen_codes = set()
    for row in rows:
        name = ss(row.get("LeaveTypeName") or row.get("LeaveTypeFName"), 100)
        code = ss(row.get("LeaveTypeCode") or row.get("LeaveTypeSName"), 10)
        if not name:
            continue
        if not code:
            code = name[:10].upper().replace(" ", "")[:10]
        if code in seen_codes:
            code = (code + str(count))[:10]
        seen_codes.add(code)
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_leave_type (id, name, code, is_paid, is_carry_forward, max_carry_forward_days, is_active)
                    VALUES (:id, :n, :c, true, false, 0, true)
                """), {"id": str(uuid.uuid4()), "n": name, "c": code})
            count += 1
        except Exception as e:
            print(f"    err {name}: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def seed_salary_heads(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Salary Heads ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_salary_head"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("SmartOfficedb", "SELECT * FROM PRoll_SalaryHeads")
    count = 0
    for row in rows:
        name = ss(row.get("SalaryHeadName") or row.get("SalaryHead") or row.get("HeadName"), 255)
        if not name:
            continue
        # Heuristic: anything starting with Prof/PF/ESI/TDS is a deduction
        txn_type = "D" if any(x in name.lower() for x in ("pf", "esi", "tds", "tax", "prof", "loan", "advance", "deduct")) else "E"
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_salary_head (
                        id, name, transaction_type, calculation_type, is_statutory,
                        is_active, sort_order, org_node_id, created_by
                    )
                    VALUES (:id, :n, :t, 'fixed', false, true, :so, :org, :u)
                """), {
                    "id": str(uuid.uuid4()), "n": name, "t": txn_type,
                    "so": count, "org": org_id, "u": admin_id,
                })
            count += 1
        except Exception as e:
            print(f"    err {name}: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def seed_holidays(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Holidays ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_holiday"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("SmartOfficedb", "SELECT * FROM Holidays")
    count = 0
    for row in rows:
        name = ss(row.get("HolidayName") or row.get("Name"), 255) or "Holiday"
        hdate = sdate(row.get("HolidayDate") or row.get("Date"))
        if not hdate:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_holiday (id, name, holiday_date, is_optional, org_node_id, created_by)
                    VALUES (:id, :n, :d, false, :org, :u)
                """), {"id": str(uuid.uuid4()), "n": name, "d": hdate, "org": org_id, "u": admin_id})
            count += 1
        except Exception as e:
            print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def seed_employees(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Employees (SmartOfficedb.Employees) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_employee"))
    existing = r.scalar()
    if existing > 500:
        print(f"  already have {existing} employees, skipping")
        return
    org_id = orgs["RMCPL"]

    # Load department + designation maps (by name)
    r = await pg.execute(text(
        "SELECT name, id FROM adm_department WHERE org_node_id = :org"
    ), {"org": org_id})
    dept_map = {row[0].lower(): str(row[1]) for row in r.fetchall()}

    r = await pg.execute(text(
        "SELECT name, id FROM adm_designation WHERE org_node_id = :org"
    ), {"org": org_id})
    desg_map = {row[0].lower(): str(row[1]) for row in r.fetchall()}

    # Load legacy department lookup (id -> name)
    dept_rows = fetch_legacy("SmartOfficedb", "SELECT DepartmentId, DepartmentFName FROM Departments")
    legacy_dept = {sint(r.get("DepartmentId")): ss(r.get("DepartmentFName")) for r in dept_rows}

    rows = fetch_legacy("SmartOfficedb", """
        SELECT EmployeeId, EmployeeName, EmployeeCode, DepartmentId, Designation,
               DOJ, DOR, DOB, Email, ContactNo, OfficialMobile, Status, RecordStatus,
               Gender, PANNo, UIDNo, ResidentialAddress, Grade
        FROM Employees
        WHERE EmployeeName IS NOT NULL AND EmployeeName != ''
    """)
    print(f"  fetched {len(rows)} employees")

    inserted = 0
    for row in rows:
        name = ss(row.get("EmployeeName"), 255)
        if not name:
            continue

        legacy_id = sint(row.get("EmployeeId"))
        code = ss(row.get("EmployeeCode"), 50)
        email = ss(row.get("Email"), 255)
        dept_id_legacy = sint(row.get("DepartmentId"))
        dept_name = legacy_dept.get(dept_id_legacy)
        dept_uuid = dept_map.get(dept_name.lower()) if dept_name else None

        desg_name = ss(row.get("Designation"))
        desg_uuid = desg_map.get(desg_name.lower()) if desg_name else None

        status_legacy = (ss(row.get("Status")) or "").lower()
        rec_status = (ss(row.get("RecordStatus")) or "").lower()
        if rec_status == "active":
            emp_status = "active"
        elif rec_status == "inactive" or status_legacy in ("resigned", "terminated", "left"):
            emp_status = "inactive"
        else:
            emp_status = "active"

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_employee (
                        id, org_node_id, full_name, employee_code, gender,
                        date_of_birth, date_of_joining, date_of_leaving,
                        email_official, phone, mobile_official,
                        address_line1, pan, aadhar_no,
                        department_id, designation_id,
                        employee_type, employee_status,
                        legacy_employee_id, created_by
                    ) VALUES (
                        :id, :org, :name, :code, :gender,
                        :dob, :doj, :dor,
                        :email, :phone, :mobile,
                        :addr, :pan, :uid,
                        :dept, :desg,
                        'permanent', :stat,
                        :legacy, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "name": name,
                    "code": code,
                    "gender": ss(row.get("Gender"), 20),
                    "dob": sdate(row.get("DOB")),
                    "doj": sdate(row.get("DOJ")),
                    "dor": sdate(row.get("DOR")),
                    "email": email,
                    "phone": ss(row.get("ContactNo"), 20),
                    "mobile": ss(row.get("OfficialMobile"), 20),
                    "addr": ss(row.get("ResidentialAddress"), 500),
                    "pan": ss(row.get("PANNo"), 20),
                    "uid": ss(row.get("UIDNo"), 20),
                    "dept": dept_uuid,
                    "desg": desg_uuid,
                    "stat": emp_status,
                    "legacy": legacy_id,
                    "u": admin_id,
                })
            inserted += 1
            if inserted % 500 == 0:
                await pg.commit()
                print(f"  ... {inserted}")
        except Exception as e:
            if inserted < 3:
                print(f"    err {name}: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {inserted} employees")


async def sample_attendance(pg: AsyncSession, orgs: dict):
    print("\n=== Attendance (sample TOP 2000 most recent) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_attendance"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    org_id = orgs["RMCPL"]

    # Employee legacy_id -> id
    r = await pg.execute(text(
        "SELECT legacy_employee_id, id FROM hr_employee WHERE legacy_employee_id IS NOT NULL"
    ))
    emp_map = {row[0]: str(row[1]) for row in r.fetchall()}
    print(f"  emp_map: {len(emp_map)}")

    rows = fetch_legacy("SmartOfficedb", """
        SELECT TOP 2000 EmployeeId, AttendanceDate, InTime, OutTime, Present, IsOnLeave, Holiday
        FROM AttendanceLogs ORDER BY AttendanceDate DESC
    """)
    print(f"  fetched {len(rows)} attendance rows")

    count = 0
    for row in rows:
        emp_legacy = sint(row.get("EmployeeId"))
        emp_id = emp_map.get(emp_legacy)
        if not emp_id:
            continue
        att_date = sdate(row.get("AttendanceDate"))
        if not att_date:
            continue
        # Combine date + time string into timestamps where possible
        from datetime import datetime, time
        punch_in = None
        punch_out = None
        in_raw = row.get("InTime")
        out_raw = row.get("OutTime")
        if in_raw:
            try:
                if isinstance(in_raw, str) and ":" in in_raw:
                    h, m = map(int, in_raw.split(":")[:2])
                    punch_in = datetime.combine(att_date, time(h, m))
                elif isinstance(in_raw, time):
                    punch_in = datetime.combine(att_date, in_raw)
            except Exception:
                pass
        if out_raw:
            try:
                if isinstance(out_raw, str) and ":" in out_raw:
                    h, m = map(int, out_raw.split(":")[:2])
                    punch_out = datetime.combine(att_date, time(h, m))
                elif isinstance(out_raw, time):
                    punch_out = datetime.combine(att_date, out_raw)
            except Exception:
                pass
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
                    "d": att_date,
                    "in": punch_in,
                    "out": punch_out,
                })
            count += 1
            if count % 500 == 0:
                await pg.commit()
                print(f"  ... {count}")
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {count} attendance rows")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await seed_leave_types(pg, orgs, admin_id)
        await seed_salary_heads(pg, orgs, admin_id)
        await seed_holidays(pg, orgs, admin_id)
        await seed_employees(pg, orgs, admin_id)
        await sample_attendance(pg, orgs)

        # Summary
        for t in ("hr_employee", "hr_attendance", "hr_leave_type", "hr_salary_head", "hr_holiday"):
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
            print(f"  {t:22s}: {r.scalar()}")

    await engine.dispose()
    print("\n=== 05 done ===")


if __name__ == "__main__":
    asyncio.run(main())
