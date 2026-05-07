"""
Survey row counts per source for the tables most affected by the
"alpha/old ERP" legacy migration vs ARECHS-native vs Tally-sourced data.

Read-only. Run from .66:
    docker compose exec backend python scripts/survey_legacy_data.py

Output is a fixed-width table per group:
    LEGACY  -> rows with a legacy_* id set (came from old/alpha ERP migration)
    TALLY   -> rows with created_from_tally = true OR has tally_link row
    ARECHS  -> rows with neither (created in ARECHS UI by users)

Used to plan the scoped delete the user has authorized.
"""
from __future__ import annotations

import asyncio
from textwrap import dedent

from sqlalchemy import text

from app.core.database import async_session  # type: ignore


# Table -> name of the legacy ID column. Some tables don't have one; for those
# we count by absence of created_from_tally / tally_link.
LEGACY_COLUMN = {
    "ops_dispatch_advice": "legacy_dispatch_id",
    "ops_invoice": "legacy_invoice_id",
    "ops_da_line_item": "legacy_da_id",
    "prod_batch": "legacy_batch_id",
    "sales_contact": "legacy_customer_code",
    "sales_daily_activity": "legacy_id",
    "sales_tour_plan": "legacy_id",
    "proc_vendor": "legacy_vendor_id",
    "fin_expense_request": "legacy_id",
    "inv_inward": "legacy_id",
    "hr_employee": "legacy_employee_id",
    "qc_batch_test": "legacy_id",
    "fin_voucher": "legacy_voucher_id",
    "proc_purchase_order": "legacy_po_id",
    "proc_bill_approval": "legacy_bill_id",
}


async def main() -> None:
    async with async_session() as db:
        # Discover which legacy columns actually exist in this DB
        col_check = await db.execute(text(dedent("""
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND column_name LIKE 'legacy_%'
            ORDER BY table_name, column_name
        """)))
        actual_columns: dict[str, list[str]] = {}
        for row in col_check.all():
            actual_columns.setdefault(row.table_name, []).append(row.column_name)

        print(f"{'TABLE':38s} {'LEGACY':>10s} {'FROM_TALLY':>12s} {'ARECHS_NATIVE':>14s} {'TOTAL':>10s}")
        print("-" * 90)

        targets = sorted(set(LEGACY_COLUMN) | set(actual_columns.keys()))
        for table in targets:
            legacy_col = LEGACY_COLUMN.get(table)
            cols = actual_columns.get(table, [])
            if legacy_col is None and cols:
                legacy_col = cols[0]
            if legacy_col is None:
                continue
            if legacy_col not in cols:
                # Column we expected isn't actually there
                continue

            # Tally-sourced: prefer created_from_tally column, else tally_link
            has_tally_flag = await db.scalar(text(dedent("""
                SELECT 1 FROM information_schema.columns
                WHERE table_schema='public' AND table_name=:t
                  AND column_name='created_from_tally'
            """)), {"t": table})

            try:
                total = await db.scalar(text(f"SELECT COUNT(*) FROM {table}"))
                legacy = await db.scalar(text(f"SELECT COUNT(*) FROM {table} WHERE {legacy_col} IS NOT NULL"))
                if has_tally_flag:
                    from_tally = await db.scalar(text(f"SELECT COUNT(*) FROM {table} WHERE created_from_tally = true"))
                else:
                    from_tally = await db.scalar(text(dedent(f"""
                        SELECT COUNT(DISTINCT t.id)
                        FROM {table} t
                        JOIN tally_link tl ON tl.arechs_table = :t AND tl.arechs_id = t.id
                    """)), {"t": table})
                native = (total or 0) - (legacy or 0) - (from_tally or 0)
                print(f"{table:38s} {legacy:>10d} {from_tally:>12d} {native:>14d} {total:>10d}")
            except Exception as e:
                print(f"{table:38s} ERROR: {e}")

        print()
        print("Legend:")
        print("  LEGACY        = rows with the legacy_* column set (came from old/alpha ERP migration)")
        print("  FROM_TALLY    = created_from_tally=true OR has a row in tally_link")
        print("  ARECHS_NATIVE = neither (created in ARECHS UI by users)")
        print()
        print("These 3 buckets may overlap slightly if a row has both a legacy id AND")
        print("a tally_link (i.e., legacy migrated row that later got matched to Tally).")


if __name__ == "__main__":
    asyncio.run(main())
