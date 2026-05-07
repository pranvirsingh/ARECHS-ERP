"""
02 — Re-import customers + vendors with legacy keys so downstream joins resolve.

- Customers: drop existing RMCPL sales_contact rows that have no legacy_customer_code,
  reimport from rmcpl.RMCPL_CUSTOMER_MASTER with RMCPL_CUST_CD saved in
  sales_contact.legacy_customer_code.
- Vendors: replace the 502 partial list with ERP.t_VendorMst (4124 rows).
  Keep the ones wired earlier via PO VendorName by matching on company name.
- Also backfill ops_dispatch_advice.dispatch_to_name from the join.

Safe to re-run: each step first checks if the target is already "healthy".
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sbool,
    sint, ss,
)


async def reimport_customers(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Customers (RMCPL_CUSTOMER_MASTER) ===")
    org_id = orgs["RMCPL"]

    r = await pg.execute(text(
        "SELECT COUNT(*) FROM sales_contact WHERE org_node_id = :org AND legacy_customer_code IS NOT NULL"
    ), {"org": org_id})
    existing_with_code = r.scalar()
    if existing_with_code > 5000:
        print(f"  already have {existing_with_code} customers with legacy codes, skipping")
        return

    # Clean existing RMCPL sales_contacts that came from the previous half-migration
    await pg.execute(text("""
        DELETE FROM sales_contact
        WHERE org_node_id = :org
          AND legacy_customer_code IS NULL
          AND contact_type = 'customer'
    """), {"org": org_id})
    await pg.commit()

    rows = fetch_legacy("rmcpl", """
        SELECT RMCPL_CUST_CD, RMCPL_CUSTOMER_NAME,
               RMCPL_FACT_EMAIL, RMCPL_FACT_PHONE1,
               RMCPL_FACT_ADDRESS, RMCPL_FACT_CITY,
               RMCPL_FACT_COUNTRY, RMCPL_FACT_PINCODE,
               RMCPL_OFF_EMAIL, RMCPL_OFF_PHONE1
        FROM RMCPL_CUSTOMER_MASTER
        WHERE RMCPL_CUSTOMER_NAME IS NOT NULL
    """)
    print(f"  fetched {len(rows)} rows from legacy")
    inserted = 0
    for row in rows:
        code = ss(row.get("RMCPL_CUST_CD"), 50)
        name = ss(row.get("RMCPL_CUSTOMER_NAME"), 255)
        if not name or not code:
            continue

        email = ss(row.get("RMCPL_FACT_EMAIL") or row.get("RMCPL_OFF_EMAIL"), 255)
        phone = ss(row.get("RMCPL_FACT_PHONE1") or row.get("RMCPL_OFF_PHONE1"), 50)
        addr = ss(row.get("RMCPL_FACT_ADDRESS"))
        city = ss(row.get("RMCPL_FACT_CITY"), 100)
        country = ss(row.get("RMCPL_FACT_COUNTRY"), 100)
        pin = ss(row.get("RMCPL_FACT_PINCODE"), 20)

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sales_contact (
                        id, org_node_id, first_name, last_name, full_name, company,
                        email, phone, address, city, country, postal_code,
                        contact_type, is_active, follow_up_done, priority,
                        email_engagement_score, legacy_customer_code, created_by
                    ) VALUES (
                        :id, :org, :fn, '', :full, :comp,
                        :email, :phone, :addr, :city, :country, :pin,
                        'customer', true, false, 'medium', 0, :code, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "fn": name[:100],
                    "full": name,
                    "comp": name,
                    "email": email,
                    "phone": phone,
                    "addr": addr,
                    "city": city,
                    "country": country,
                    "pin": pin,
                    "code": code,
                    "u": admin_id,
                })
            inserted += 1
            if inserted % 500 == 0:
                await pg.commit()
                print(f"  ... {inserted}")
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {inserted} customer contacts")


async def reimport_vendors(pg: AsyncSession, orgs: dict, admin_id: str):
    """ERP.t_VendorMst is the SCPL vendor master (CompanyName='SCPL' = buyer);
    VendorName is the actual supplier. 3540 distinct supplier names go under SCPL.
    The existing 502 rows came from ProcurementFMS (RMCPL POs) and stay under RMCPL.
    """
    print("\n=== Vendors (ERP.t_VendorMst for SCPL) ===")
    org_id = orgs["SCPL"]

    r = await pg.execute(text(
        "SELECT COUNT(*) FROM proc_vendor WHERE org_node_id = :org"
    ), {"org": org_id})
    existing = r.scalar()
    if existing > 1000:
        print(f"  already have {existing} SCPL vendors, skipping")
        return

    rows = fetch_legacy("ERP", """
        SELECT VendorID, VendorName, BusinessType, GSTINTAXID, PANNumber,
               ContactPerson, EmailID, ContactNumber, Address, State, Country,
               VendorCategory, ApprovalStatus, IsActivity, IsEvaludationDone
        FROM t_VendorMst
        WHERE VendorName IS NOT NULL
    """)
    print(f"  fetched {len(rows)} rows from ERP.t_VendorMst")

    # Load existing SCPL vendors so we don't dupe by name
    r = await pg.execute(text(
        "SELECT id, company_name FROM proc_vendor WHERE org_node_id = :org"
    ), {"org": org_id})
    by_name = {row[1]: row[0] for row in r.fetchall() if row[1]}

    inserted = 0
    updated = 0
    for row in rows:
        vid_legacy = sint(row.get("VendorID"))
        name = ss(row.get("VendorName"), 255)
        if not name:
            continue

        params = {
            "name": name,
            "org": org_id,
            "contact": ss(row.get("ContactPerson"), 255),
            "email": ss(row.get("EmailID"), 255),
            "phone": ss(row.get("ContactNumber"), 50),
            "addr": ss(row.get("Address")),
            "state": ss(row.get("State"), 100),
            "country": ss(row.get("Country"), 100),
            "gst": ss(row.get("GSTINTAXID"), 50),
            "pan": ss(row.get("PANNumber"), 20),
            "btype": ss(row.get("BusinessType"), 100),
            "cat": ss(row.get("VendorCategory"), 100),
            "status": (ss(row.get("ApprovalStatus"), 50) or "pending").lower(),
            "active": sbool(row.get("IsActivity") if row.get("IsActivity") is not None else True),
            "legacy": vid_legacy,
            "u": admin_id,
        }

        try:
            if name in by_name:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        UPDATE proc_vendor SET
                            contact_name = COALESCE(:contact, contact_name),
                            email = COALESCE(:email, email),
                            phone = COALESCE(:phone, phone),
                            address = COALESCE(:addr, address),
                            state = COALESCE(:state, state),
                            country = COALESCE(:country, country),
                            gstin = COALESCE(:gst, gstin),
                            pan = COALESCE(:pan, pan),
                            business_type = COALESCE(:btype, business_type),
                            vendor_category = COALESCE(:cat, vendor_category),
                            approval_status = COALESCE(:status, approval_status),
                            legacy_vendor_id = :legacy
                        WHERE id = :id
                    """), {**params, "id": str(by_name[name])})
                updated += 1
            else:
                new_id = uuid.uuid4()
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO proc_vendor (
                            id, org_node_id, company_name, contact_name, email, phone,
                            address, state, country, gstin, pan, business_type,
                            vendor_category, approval_status, is_active, legacy_vendor_id, created_by
                        ) VALUES (
                            :id, :org, :name, :contact, :email, :phone,
                            :addr, :state, :country, :gst, :pan, :btype,
                            :cat, :status, :active, :legacy, :u
                        )
                    """), {**params, "id": str(new_id)})
                by_name[name] = new_id
                inserted += 1
        except Exception as e:
            if inserted + updated < 3:
                print(f"    err: {str(e)[:100]}")

        if (inserted + updated) % 500 == 0:
            await pg.commit()
            print(f"  ... {inserted} new, {updated} updated")

    await pg.commit()
    print(f"  inserted {inserted} new, updated {updated} existing")


async def backfill_da_customer_name(pg: AsyncSession):
    """Populate ops_dispatch_advice.dispatch_to_name via join on dispatch_to_customer_code."""
    print("\n=== Backfill ops_dispatch_advice.dispatch_to_name ===")
    r = await pg.execute(text("""
        UPDATE ops_dispatch_advice d
        SET dispatch_to_name = c.company
        FROM sales_contact c
        WHERE c.legacy_customer_code = d.dispatch_to_customer_code
          AND c.contact_type = 'customer'
          AND d.dispatch_to_name IS NULL
    """))
    await pg.commit()
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM ops_dispatch_advice WHERE dispatch_to_name IS NOT NULL"
    ))
    populated = r.scalar()
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM ops_dispatch_advice WHERE dispatch_to_name IS NULL AND dispatch_to_customer_code IS NOT NULL"
    ))
    missing = r.scalar()
    print(f"  {populated} DAs with customer name; {missing} DAs with unresolved codes")


async def backfill_invoice_to_name(pg: AsyncSession):
    """Also populate invoice_to_name."""
    print("\n=== Backfill ops_dispatch_advice.invoice_to_name ===")
    await pg.execute(text("""
        UPDATE ops_dispatch_advice d
        SET invoice_to_name = c.company
        FROM sales_contact c
        WHERE c.legacy_customer_code = d.invoice_to_customer_code
          AND c.contact_type = 'customer'
          AND d.invoice_to_name IS NULL
    """))
    await pg.commit()


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await reimport_customers(pg, orgs, admin_id)
        await reimport_vendors(pg, orgs, admin_id)
        await backfill_da_customer_name(pg)
        await backfill_invoice_to_name(pg)

        # Summary
        r = await pg.execute(text("SELECT COUNT(*) FROM sales_contact WHERE org_node_id = :o"),
                             {"o": orgs["RMCPL"]})
        print(f"\n  sales_contact (RMCPL): {r.scalar()}")
        r = await pg.execute(text("SELECT COUNT(*) FROM proc_vendor WHERE org_node_id = :o"),
                             {"o": orgs["RMCPL"]})
        print(f"  proc_vendor (RMCPL):   {r.scalar()}")

    await engine.dispose()
    print("\n=== 02 done ===")


if __name__ == "__main__":
    asyncio.run(main())
