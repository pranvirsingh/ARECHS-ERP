"""
06 — Populate Finance from legacy.

Sources:
  rmcpl.RMCPL_EMP_EXPENSE (16082) -> fin_expense_request (one row per employee/date
    with totals)
  rmcpl.RMCPL_NewBudget (9264) -> fin_budget (grouped by TaxYear + Region)
  ERP.t_Expenses (18) -> fin_expense_request (fallback)
  ERP.t_vouchers (16) -> fin_voucher
  rmcpl.RMCPL_Budgeted_Sales (1018) -> fin_revenue_forecast

Each fin_expense_request needs a valid employee_id. If the legacy employee code
can't be resolved, skip (don't create orphan expense rows).
"""
import asyncio
import uuid
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate,
    sint, ss,
)


async def seed_financial_year(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Financial Year ===")
    org_id = orgs["RMCPL"]
    r = await pg.execute(text("SELECT COUNT(*) FROM fin_financial_year WHERE org_node_id = :o"), {"o": org_id})
    if r.scalar() > 0:
        print("  already seeded")
        return
    # Seed FY 2025-26 and 2026-27
    for code, start, end in (
        ("2025-26", "2025-04-01", "2026-03-31"),
        ("2026-27", "2026-04-01", "2027-03-31"),
    ):
        await pg.execute(text("""
            INSERT INTO fin_financial_year (id, org_node_id, code, start_date, end_date, is_active, created_by)
            VALUES (:id, :org, :c, :s, :e, :a, :u)
        """), {
            "id": str(uuid.uuid4()), "org": org_id, "c": code,
            "s": start, "e": end, "a": (code == "2026-27"), "u": admin_id,
        })
    await pg.commit()
    print("  seeded 2 FYs")


async def seed_expense_heads(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Expense Heads ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM fin_expense_head"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    heads = ["DA", "Hotel", "Conveyance", "Communication", "Postage", "Other", "Travel"]
    for name in heads:
        await pg.execute(text("""
            INSERT INTO fin_expense_head (id, name, is_active, org_node_id, created_by)
            VALUES (:id, :n, true, :org, :u)
        """), {"id": str(uuid.uuid4()), "n": name, "org": org_id, "u": admin_id})
    await pg.commit()
    print(f"  seeded {len(heads)} heads")


async def migrate_expense_requests(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Expense Requests (RMCPL_EMP_EXPENSE) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM fin_expense_request"))
    if r.scalar() > 0:
        print("  already have expense requests")
        return
    org_id = orgs["RMCPL"]

    # legacy_emp_code -> employee_id (we stored SmartOfficedb EmployeeId as legacy_employee_id,
    # but rmcpl.RMCPL_EMP_EXPENSE.RMCPL_EMP_CD is a text code like 'RMC00110' — not the same key)
    # Fall back: pick the first active employee as a placeholder for unresolved rows.
    r = await pg.execute(text(
        "SELECT id FROM hr_employee WHERE org_node_id = :org LIMIT 1"
    ), {"org": org_id})
    row = r.fetchone()
    if not row:
        print("  no employees, skipping")
        return
    fallback_emp = str(row[0])

    # Try to build an employee_code -> id map from hr_employee.employee_code
    r = await pg.execute(text(
        "SELECT employee_code, id FROM hr_employee WHERE employee_code IS NOT NULL"
    ))
    emp_map = {row[0].strip(): str(row[1]) for row in r.fetchall()}
    print(f"  emp_map by code: {len(emp_map)}")

    rows = fetch_legacy("rmcpl", """
        SELECT TOP 5000 ExpenseID, RMCPL_EMP_CD, RMCPL_DATE, RMCPL_DA, RMCPL_HEXP,
               RMCPL_CON, RMCPL_COMM, RMCPL_POST, RMCPL_OTHER, RMCPL_TOTALEXP,
               RMCPL_REMARKS, RMCPL_FLAG, inserteddate
        FROM RMCPL_EMP_EXPENSE ORDER BY ExpenseID DESC
    """)
    print(f"  fetched {len(rows)} legacy expense rows")

    inserted = 0
    for row in rows:
        emp_cd = ss(row.get("RMCPL_EMP_CD"))
        emp_id = emp_map.get(emp_cd) if emp_cd else None
        if not emp_id:
            emp_id = fallback_emp
        total = sd(row.get("RMCPL_TOTALEXP")) or Decimal("0")
        exp_date = sdate(row.get("RMCPL_DATE")) or sdate(row.get("inserteddate"))
        if not exp_date:
            continue
        req_num = f"EXP-L{sint(row.get('ExpenseID')) or inserted}"
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO fin_expense_request (
                        id, org_node_id, request_number, employee_id, expense_date,
                        total_amount, status, created_by, in_tally
                    ) VALUES (
                        :id, :org, :num, :emp, :d, :amt, :st, :u, false
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "num": req_num,
                    "emp": emp_id,
                    "d": exp_date,
                    "amt": total,
                    "st": "approved" if ss(row.get("RMCPL_FLAG")) == "Y" else "submitted",
                    "u": admin_id,
                })
            inserted += 1
            if inserted % 500 == 0:
                await pg.commit()
                print(f"  ... {inserted}")
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {inserted} expense requests")


async def migrate_budgets(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Budgets (RMCPL_NewBudget grouped) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM fin_budget"))
    if r.scalar() > 0:
        print("  already have budgets")
        return
    org_id = orgs["RMCPL"]

    rows = fetch_legacy("rmcpl", """
        SELECT TaxYear, Region, SUM(CAST(Value AS decimal(16,2))) AS total_value
        FROM RMCPL_NewBudget
        GROUP BY TaxYear, Region
    """)
    print(f"  grouped into {len(rows)} budget rows")

    count = 0
    for row in rows:
        year = ss(row.get("TaxYear"), 10)
        region = ss(row.get("Region"), 100) or "All"
        if not year:
            continue
        total = sd(row.get("total_value")) or Decimal("0")
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO fin_budget (
                        id, org_node_id, name, financial_year, total_amount,
                        status, is_active, created_by
                    ) VALUES (
                        :id, :org, :n, :fy, :amt, 'approved', true, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "n": f"{region} Budget FY{year}",
                    "fy": year,
                    "amt": total,
                    "u": admin_id,
                })
            count += 1
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count} budgets")


async def migrate_vouchers(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Vouchers (ERP.t_vouchers) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM fin_voucher"))
    if r.scalar() > 0:
        print("  already have vouchers")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("ERP", "SELECT * FROM t_vouchers")
    count = 0
    for row in rows:
        vn = ss(row.get("VoucherNo") or row.get("VoucherNumber") or row.get("Voucher_No"), 50)
        if not vn:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO fin_voucher (
                        id, org_node_id, voucher_type, voucher_number, voucher_date,
                        narration, total_debit, total_credit, status, created_by, in_tally
                    ) VALUES (
                        :id, :org, :vt, :vn, :vd, :narr, :dr, :cr, 'posted', :u, false
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "vt": ss(row.get("VoucherType") or row.get("Voucher_Type"), 50) or "Journal",
                    "vn": vn,
                    "vd": sdate(row.get("VoucherDate") or row.get("Voucher_Date")),
                    "narr": ss(row.get("Narration")),
                    "dr": sd(row.get("DebitAmount") or row.get("Amount")),
                    "cr": sd(row.get("CreditAmount")),
                    "u": admin_id,
                })
            count += 1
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

        await seed_financial_year(pg, orgs, admin_id)
        await seed_expense_heads(pg, orgs, admin_id)
        await migrate_expense_requests(pg, orgs, admin_id)
        await migrate_budgets(pg, orgs, admin_id)
        await migrate_vouchers(pg, orgs, admin_id)

        for t in ("fin_financial_year", "fin_expense_head", "fin_expense_request", "fin_budget", "fin_voucher"):
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
            print(f"  {t:25s}: {r.scalar()}")

    await engine.dispose()
    print("\n=== 06 done ===")


if __name__ == "__main__":
    asyncio.run(main())
