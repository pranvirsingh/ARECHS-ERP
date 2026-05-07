"""Tier 1g: Migrate employee expenses (16K rows).

Source: rmcpl.RMCPL_EMP_EXPENSE
Target: fin_expense_request

Columns: DA, Hotel, Conveyance, Communication, Postage, Other -> total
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

        r = await pg.execute(text("SELECT COUNT(*) FROM fin_expense_request"))
        if r.scalar() > 0:
            print("SKIP: fin_expense_request already has data")
            await engine.dispose()
            return

        # Build employee map
        r = await pg.execute(text(
            "SELECT legacy_employee_id, id, created_by FROM hr_employee WHERE legacy_employee_id IS NOT NULL"
        ))
        emp_map = {}
        for row in r.fetchall():
            emp_map[str(row[0])] = {"emp_id": str(row[1]), "user_id": str(row[2]) if row[2] else admin_id}

        print("Fetching expenses from rmcpl (16K rows)...")
        rows = fetch_legacy("rmcpl", """
            SELECT ExpenseID, RMCPL_EMP_CD, RMCPL_DATE,
                   RMCPL_DA, RMCPL_HEXP, RMCPL_CON, RMCPL_COMM,
                   RMCPL_POST, RMCPL_OTHER, RMCPL_TOTALEXP,
                   RMCPL_REMARKS, RMCPL_FLAG, inserteddate
            FROM RMCPL_EMP_EXPENSE
            ORDER BY ExpenseID
        """)
        print(f"Fetched {len(rows)} expenses")

        inserted = 0
        errors = 0
        for row in rows:
            emp_cd = str(int(row["RMCPL_EMP_CD"])) if row.get("RMCPL_EMP_CD") else None
            emp_info = emp_map.get(emp_cd, {})
            emp_id = emp_info.get("emp_id")
            user_id = emp_info.get("user_id", admin_id)

            expense_date = sdate(row.get("RMCPL_DATE"))
            total = sd(row.get("RMCPL_TOTALEXP"))

            flag = ss(row.get("RMCPL_FLAG"), 2)
            if flag and flag.upper() == "Y":
                status = "approved"
            else:
                status = "submitted"

            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO fin_expense_request (
                            id, org_node_id, request_number, employee_id,
                            expense_date, purpose, total_amount,
                            status, in_tally,
                            created_by, created_at
                        ) VALUES (
                            :id, :org, :rnum, :emp,
                            :dt, :purpose, :total,
                            :status, false,
                            :cb, :cat
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "rnum": f"EXP-{int(row['ExpenseID'])}",
                        "emp": emp_id,
                        "dt": expense_date,
                        "purpose": ss(row.get("RMCPL_REMARKS")),
                        "total": total,
                        "status": status,
                        "cb": user_id,
                        "cat": row.get("inserteddate"),
                    })
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(rows)} ({errors} errors)")
            except Exception as e:
                errors += 1
                if errors <= 3:
                    print(f"  ERR expense {row.get('ExpenseID')}: {e}")

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {errors} errors")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
