"""
13 — Re-attribute records to the correct org using the company alias list.

Rule (from memory project_arechs_company_aliases):
  - DispatchForm ILIKE '%Rishabh%' → RMCPL
  - DispatchForm ILIKE '%Siddharth%' OR '%Carbochem%' → SCPL
  - DispatchForm ILIKE '%CETL%' OR '%Chemical Export%' → CETL (but careful, matches
    ABC Chemical Exports which is unrelated)
  - Fallback by DA number prefix: RM-→RMCPL, SJ-/SS-→SCPL

Moves:
  1. ops_dispatch_advice rows with SCPL markers → SCPL org_node
  2. ops_invoice linked to those DAs (via dispatch_advice_id) → SCPL org_node
  3. prod_batch rows linked to those DAs → SCPL (if any batch→DA link exists)
  4. ops_da_line_item, ops_da_factory_approval, ops_da_dispatch_detail
     (these are child tables; they inherit via FK to ops_dispatch_advice
     but also have their own org_node_id so we update them too)

Cleanup:
  5. Remove the bogus CETL customers ("ABC Chemical Exports Pvt.Ltd") that were
     incorrectly tagged during migrate_cetl.py's over-broad LIKE filter.
  6. Remove self-referential customers where company name matches the org's own
     alias (e.g. "RMCPL" as a customer of RMCPL).
"""
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import lookup_orgs, pg_engine, pg_sessionmaker

# Canonical SQL fragments per org (verified against legacy DispatchForm values)
SCPL_FORM_CLAUSE = """(
    dispatch_form ILIKE '%siddharth%' OR
    dispatch_form ILIKE '%carbochem%' OR
    da_number LIKE 'SJ-%' OR
    da_number LIKE 'SS-%'
)"""

RMCPL_FORM_CLAUSE = """(
    dispatch_form ILIKE '%rishabh metals%' OR
    dispatch_form ILIKE '%RMCPL%' OR
    (da_number LIKE 'RM-%' AND dispatch_form NOT ILIKE '%rmc performance%')
)"""

CETL_FORM_CLAUSE = """(
    dispatch_form ILIKE '%CETL%' OR
    (dispatch_form ILIKE '%chemical export%' AND dispatch_form NOT ILIKE '%ABC%')
)"""


async def reattribute_das(pg: AsyncSession, orgs: dict):
    print("\n=== Re-attribute ops_dispatch_advice to correct org ===")

    # Count each bucket BEFORE
    r = await pg.execute(text(f"""
        SELECT
            (SELECT COUNT(*) FROM ops_dispatch_advice WHERE {SCPL_FORM_CLAUSE}) scpl_target,
            (SELECT COUNT(*) FROM ops_dispatch_advice WHERE {CETL_FORM_CLAUSE}) cetl_target,
            (SELECT COUNT(*) FROM ops_dispatch_advice WHERE org_node_id = :scpl) scpl_current,
            (SELECT COUNT(*) FROM ops_dispatch_advice WHERE org_node_id = :cetl) cetl_current
    """), {"scpl": orgs["SCPL"], "cetl": orgs["CETL"]})
    row = r.fetchone()
    print(f"  SCPL: {row[2]} current -> {row[0]} target")
    print(f"  CETL: {row[3]} current -> {row[1]} target")

    # Collect IDs to move to SCPL
    r = await pg.execute(text(f"""
        SELECT id FROM ops_dispatch_advice
        WHERE {SCPL_FORM_CLAUSE} AND org_node_id != :scpl
    """), {"scpl": orgs["SCPL"]})
    scpl_ids = [str(row[0]) for row in r.fetchall()]
    print(f"  Moving {len(scpl_ids)} DAs to SCPL")

    if scpl_ids:
        # Move DAs
        await pg.execute(text("""
            UPDATE ops_dispatch_advice SET org_node_id = :scpl WHERE id = ANY(:ids)
        """), {"scpl": orgs["SCPL"], "ids": scpl_ids})

        # Move child tables
        for tbl in ("ops_da_line_item", "ops_da_factory_approval",
                    "ops_da_dispatch_detail", "ops_da_document",
                    "ops_dispatch_schedule", "ops_gate_pass", "ops_transport_log"):
            r = await pg.execute(text(
                "SELECT 1 FROM information_schema.columns WHERE table_name = :t AND column_name = 'org_node_id'"
            ), {"t": tbl})
            if not r.fetchone():
                continue
            r = await pg.execute(text(f"""
                UPDATE {tbl} SET org_node_id = :scpl
                WHERE dispatch_advice_id = ANY(:ids) AND org_node_id != :scpl
            """), {"scpl": orgs["SCPL"], "ids": scpl_ids})
            # sqlalchemy result reports rowcount for UPDATE
            print(f"    {tbl}: updated {r.rowcount} rows")

        # Move invoices
        r = await pg.execute(text("""
            UPDATE ops_invoice SET org_node_id = :scpl
            WHERE dispatch_advice_id = ANY(:ids) AND org_node_id != :scpl
        """), {"scpl": orgs["SCPL"], "ids": scpl_ids})
        print(f"    ops_invoice: updated {r.rowcount} rows")

    await pg.commit()

    # Verify
    r = await pg.execute(text("""
        SELECT org_node_id, COUNT(*) FROM ops_dispatch_advice GROUP BY org_node_id
    """))
    print("\n  After move — DA distribution:")
    for org_id, count in r.fetchall():
        code = next((c for c, i in orgs.items() if i == str(org_id)), str(org_id))
        print(f"    {code}: {count}")


async def cleanup_bogus_cetl_customers(pg: AsyncSession, orgs: dict):
    """migrate_cetl.py did `LIKE '%Chemical Export%'` which matched
    'ABC Chemical Exports Pvt.Ltd' — that's an unrelated customer, not CETL.
    Move those rows back to RMCPL."""
    print("\n=== Cleanup: bogus CETL customers (ABC Chemical Exports) ===")
    r = await pg.execute(text("""
        UPDATE sales_contact SET org_node_id = :rmcpl
        WHERE org_node_id = :cetl
          AND company ILIKE '%ABC Chemical Exports%'
        RETURNING company
    """), {"rmcpl": orgs["RMCPL"], "cetl": orgs["CETL"]})
    moved = r.fetchall()
    await pg.commit()
    print(f"  moved {len(moved)} customer rows from CETL to RMCPL")


async def dedupe_self_referential(pg: AsyncSession, orgs: dict):
    """A company should not be a customer of itself. Mark these rows as
    inactive with a note — don't delete in case they represent inter-company
    transfers or credit-notes."""
    print("\n=== Flag self-referential customers (company as its own customer) ===")

    # Look for: sales_contact rows where company name matches the ORG's own alias
    # and org_node_id is that same org.
    # Use a CTE with both pattern matching and ORG context.
    r = await pg.execute(text("""
        UPDATE sales_contact c SET is_active = false,
            follow_up_done = true
        FROM org_node o
        WHERE c.org_node_id = o.id
          AND c.contact_type = 'customer'
          AND c.is_active = true
          AND (
            (o.code = 'RMCPL' AND (c.company ILIKE '%rishabh metals%' OR c.company ILIKE 'RMCPL%'))
            OR (o.code = 'SCPL' AND (c.company ILIKE '%siddharth%carbochem%' OR c.company = 'SCPL'))
            OR (o.code = 'CETL' AND (c.company ILIKE 'CETL%' OR c.company ILIKE '%chemical export%trading%'))
          )
        RETURNING c.company, o.code
    """))
    rows = r.fetchall()
    for comp, code in rows:
        print(f"    flagged inactive: {code} / {comp[:60]}")
    await pg.commit()
    print(f"  deactivated {len(rows)} self-referential customers")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        print(f"Orgs: {orgs}")

        await reattribute_das(pg, orgs)
        await cleanup_bogus_cetl_customers(pg, orgs)
        await dedupe_self_referential(pg, orgs)

        # Final summary
        print("\n=== Final per-org distribution ===")
        r = await pg.execute(text("""
            SELECT o.code,
              (SELECT COUNT(*) FROM ops_dispatch_advice WHERE org_node_id = o.id) das,
              (SELECT COUNT(*) FROM ops_invoice WHERE org_node_id = o.id) invs,
              (SELECT COUNT(*) FROM sales_contact WHERE org_node_id = o.id AND is_active) customers,
              (SELECT COUNT(*) FROM proc_vendor WHERE org_node_id = o.id) vendors
            FROM org_node o WHERE o.node_type='company' ORDER BY o.sort_order
        """))
        for row in r.fetchall():
            print(f"  {row[0]:6s}: DAs={row[1]:5d}  Invoices={row[2]:5d}  Customers={row[3]:5d}  Vendors={row[4]:5d}")

    await engine.dispose()
    print("\n=== 13 done ===")


if __name__ == "__main__":
    asyncio.run(main())
