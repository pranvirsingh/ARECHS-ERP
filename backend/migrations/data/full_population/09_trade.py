"""
09 — Trade module population.

Sources:
  ERP.t_POImport (14) -> trade_import_shipment
  ERP.t_POImportDetails (14) -> trade_import_shipment_detail (if applicable)
  ERP.t_ImportMaterialMst (63) + t_ImportSupplierMst (41): reference data

The existing 500 trade_export_shipment rows were synthesized from DA data;
keep those.
"""
import asyncio
import uuid
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sbool,
    sd, sdate, sint, ss,
)


async def migrate_import_shipments(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Import Shipments (ERP.t_POImport) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM trade_import_shipment"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("ERP", """
        SELECT POImportID, PONumber, PODate, VendorName, Product,
               VendorSalesContactNumber, SalesContractDate, Quantity, Value,
               PaymentTermID, INCOTerms, HighSeasSale
        FROM t_POImport ORDER BY POImportID DESC
    """)
    count = 0
    for row in rows:
        pn = ss(row.get("PONumber"), 50)
        if not pn:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO trade_import_shipment (
                        id, org_node_id, po_number, po_date, vendor_name,
                        product_description, vendor_sales_contact,
                        quantity, quantity_unit, value, currency,
                        payment_term, incoterm, high_seas_sale,
                        sales_contract_date, status, current_step, created_by
                    ) VALUES (
                        :id, :org, :pn, :pd, :vn,
                        :prod, :vsc,
                        :qty, 'MT', :val, 'USD',
                        :pt, :inco, :hss,
                        :scd, 'draft', 1, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "pn": pn,
                    "pd": sdate(row.get("PODate")) or sdate("2025-04-01"),
                    "vn": ss(row.get("VendorName"), 255) or "Unknown Vendor",
                    "prod": ss(row.get("Product"), 500) or "Unknown Product",
                    "vsc": ss(row.get("VendorSalesContactNumber"), 100),
                    "qty": sd(row.get("Quantity")) or Decimal("0"),
                    "val": sd(row.get("Value")) or Decimal("0"),
                    "pt": str(sint(row.get("PaymentTermID")) or ""),
                    "inco": ss(row.get("INCOTerms"), 20),
                    "hss": sbool(row.get("HighSeasSale")),
                    "scd": sdate(row.get("SalesContractDate")),
                    "u": admin_id,
                })
            count += 1
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:100]}")
    await pg.commit()
    print(f"  inserted {count}")


async def seed_forex_rates(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Forex Rates (seed common pairs) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM trade_forex_rate"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    from datetime import date
    seeds = [
        ("USD", "INR", Decimal("83.20")),
        ("EUR", "INR", Decimal("90.10")),
        ("GBP", "INR", Decimal("105.30")),
        ("CNY", "INR", Decimal("11.50")),
        ("AED", "INR", Decimal("22.65")),
    ]
    for from_ccy, to_ccy, rate in seeds:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO trade_forex_rate (
                        id, org_node_id, currency_from, currency_to, buying_rate,
                        selling_rate, rate_date, source, created_by
                    ) VALUES (
                        :id, :org, :f, :t, :r, :r, :d, 'manual', :u
                    )
                """), {
                    "id": str(uuid.uuid4()), "org": org_id,
                    "f": from_ccy, "t": to_ccy, "r": rate,
                    "d": date.today(), "u": admin_id,
                })
        except Exception as e:
            print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {len(seeds)}")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await migrate_import_shipments(pg, orgs, admin_id)
        await seed_forex_rates(pg, orgs, admin_id)

        for t in ("trade_import_shipment", "trade_export_shipment", "trade_forex_rate"):
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
            print(f"  {t:25s}: {r.scalar()}")

    await engine.dispose()
    print("\n=== 09 done ===")


if __name__ == "__main__":
    asyncio.run(main())
