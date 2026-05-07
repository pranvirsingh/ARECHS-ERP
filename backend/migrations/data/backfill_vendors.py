"""
Backfill proc_vendor from legacy sources and wire proc_purchase_order.vendor_id
+ proc_bill_approval.vendor_id to real vendor records.

Fixes the "orphaned vendors" situation:
  - proc_vendor had 1 placeholder row ("Legacy Vendor (Unmapped)")
  - 947 POs all pointed to that placeholder
  - 1866 bill_approvals stored VendorName as free text with no FK

After this script:
  - One proc_vendor row per distinct VendorName seen in ProcurementFMS.t_OLdPOFMS
    or ProcurementFMS.t_OLdBillApprovalFMS
  - proc_purchase_order.vendor_id updated by joining on PONumber
  - proc_bill_approval.vendor_id populated if the column exists (added via ALTER)

Run: PYTHONPATH=. python migrations/data/backfill_vendors.py
"""
import asyncio
import uuid

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def clean_name(v):
    if v is None:
        return None
    s = str(v).strip()
    return s[:255] if s else None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def ensure_bill_vendor_id(pg):
    """Add proc_bill_approval.vendor_id column if missing (non-destructive)."""
    r = await pg.execute(text("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name='proc_bill_approval' AND column_name='vendor_id'
    """))
    if r.fetchone():
        return
    print("  Adding proc_bill_approval.vendor_id column...")
    await pg.execute(text(
        "ALTER TABLE proc_bill_approval ADD COLUMN vendor_id uuid REFERENCES proc_vendor(id)"
    ))
    await pg.commit()


async def collect_vendor_names():
    """Pull distinct VendorName values from legacy PO + BillApproval tables."""
    names: dict[str, dict] = {}

    conn = mssql_conn("ProcurementFMS")
    c = conn.cursor(as_dict=True)

    c.execute("""
        SELECT DISTINCT VendorName, VendorMailID, IsApprovedVendor
        FROM t_OLdPOFMS WHERE VendorName IS NOT NULL AND LEN(LTRIM(RTRIM(VendorName))) > 0
    """)
    for row in c.fetchall():
        nm = clean_name(row.get("VendorName"))
        if not nm:
            continue
        if nm not in names:
            names[nm] = {
                "email": clean_name(row.get("VendorMailID")),
                "approved": bool(row.get("IsApprovedVendor")),
            }

    c.execute("""
        SELECT DISTINCT VendorName
        FROM t_OLdBillApprovalFMS WHERE VendorName IS NOT NULL AND LEN(LTRIM(RTRIM(VendorName))) > 0
    """)
    for row in c.fetchall():
        nm = clean_name(row.get("VendorName"))
        if nm and nm not in names:
            names[nm] = {"email": None, "approved": False}

    conn.close()
    return names


async def upsert_vendors(pg, names):
    """Insert one proc_vendor row per vendor name. Return {name: id}."""
    # Find any existing vendor rows so we don't duplicate.
    r = await pg.execute(text("""
        SELECT id, company_name FROM proc_vendor WHERE org_node_id = :org
    """), {"org": str(RMCPL_ORG_ID)})
    existing = {row[1]: row[0] for row in r.fetchall()}

    created = 0
    for nm, info in names.items():
        if nm in existing:
            continue
        vid = uuid.uuid4()
        await pg.execute(text("""
            INSERT INTO proc_vendor (
                id, org_node_id, company_name, email,
                approval_status, is_active, created_by
            ) VALUES (
                :id, :org, :nm, :email,
                :st, true, :user
            )
        """), {
            "id": str(vid),
            "org": str(RMCPL_ORG_ID),
            "nm": nm,
            "email": info.get("email"),
            "st": "approved" if info.get("approved") else "pending",
            "user": str(ADMIN_USER_ID),
        })
        existing[nm] = vid
        created += 1
    await pg.commit()
    print(f"  Created {created} new vendor rows (total {len(existing)})")
    return existing


async def wire_pos(pg, name_to_id):
    """Update proc_purchase_order.vendor_id by joining on PONumber -> VendorName."""
    print("\n=== Wiring POs -> vendor_id ===")

    conn = mssql_conn("ProcurementFMS")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT PONumber, VendorName FROM t_OLdPOFMS WHERE VendorName IS NOT NULL")
    legacy = {}
    for row in c.fetchall():
        pn = clean_name(row.get("PONumber"))
        nm = clean_name(row.get("VendorName"))
        if pn and nm:
            legacy[pn] = nm
    conn.close()
    print(f"  Loaded {len(legacy)} PO->vendor mappings from legacy")

    r = await pg.execute(text(
        "SELECT id, po_number FROM proc_purchase_order WHERE org_node_id = :org"
    ), {"org": str(RMCPL_ORG_ID)})
    pos = r.fetchall()
    updated = 0
    missing = 0
    for po_id, po_num in pos:
        if not po_num:
            missing += 1
            continue
        nm = legacy.get(po_num.strip())
        if not nm:
            missing += 1
            continue
        vid = name_to_id.get(nm)
        if not vid:
            missing += 1
            continue
        await pg.execute(text(
            "UPDATE proc_purchase_order SET vendor_id = :vid WHERE id = :id"
        ), {"vid": str(vid), "id": str(po_id)})
        updated += 1
    await pg.commit()
    print(f"  Updated {updated} POs ({missing} had no matching vendor)")


async def wire_bills(pg, name_to_id):
    """Update proc_bill_approval.vendor_id by matching vendor_name."""
    print("\n=== Wiring bill approvals -> vendor_id ===")
    r = await pg.execute(text(
        "SELECT id, vendor_name FROM proc_bill_approval WHERE org_node_id = :org"
    ), {"org": str(RMCPL_ORG_ID)})
    bills = r.fetchall()
    updated = 0
    missing = 0
    for bill_id, vname in bills:
        if not vname:
            missing += 1
            continue
        vid = name_to_id.get(clean_name(vname))
        if not vid:
            missing += 1
            continue
        await pg.execute(text(
            "UPDATE proc_bill_approval SET vendor_id = :vid WHERE id = :id"
        ), {"vid": str(vid), "id": str(bill_id)})
        updated += 1
    await pg.commit()
    print(f"  Updated {updated} bills ({missing} had no matching vendor)")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await ensure_bill_vendor_id(pg)

        print("\n=== Collecting distinct vendor names from legacy ===")
        names = await collect_vendor_names()
        print(f"  Found {len(names)} distinct vendors")

        print("\n=== Upserting proc_vendor rows ===")
        name_to_id = await upsert_vendors(pg, names)

        await wire_pos(pg, name_to_id)
        await wire_bills(pg, name_to_id)

        # Summary
        r = await pg.execute(text("SELECT COUNT(*) FROM proc_vendor WHERE org_node_id = :org"),
                             {"org": str(RMCPL_ORG_ID)})
        print(f"\nFinal proc_vendor count (RMCPL): {r.scalar()}")
        r = await pg.execute(text(
            "SELECT COUNT(*) FROM proc_purchase_order WHERE vendor_id IN (SELECT id FROM proc_vendor WHERE company_name != 'Legacy Vendor (Unmapped)')"
        ))
        print(f"POs with real vendor_id: {r.scalar()}")
        r = await pg.execute(text(
            "SELECT COUNT(*) FROM proc_bill_approval WHERE vendor_id IS NOT NULL"
        ))
        print(f"Bills with vendor_id: {r.scalar()}")
    await engine.dispose()
    print("\n=== Vendor backfill complete ===")


if __name__ == "__main__":
    asyncio.run(main())
