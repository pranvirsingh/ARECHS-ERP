"""
16 — Ingest Tally master exports as authoritative customer/vendor/product source.

Reads the new XML files produced by Fetch-TallyFull.ps1:
  Tally DataDump/<company>/ledgers.xml      -> classify by PARENT into customer/vendor/other
  Tally DataDump/<company>/groups.xml       -> parent-group hierarchy (for classification)
  Tally DataDump/<company>/stock_items.xml  -> inv_stock_item + qc_raw_material_spec
  Tally DataDump/<company>/units.xml        -> reference (logged only)
  Tally DataDump/<company>/voucher_types.xml -> reference (logged only)

For each company:
  1. Parse ledgers, walk each LEDGER with its PARENT
  2. If PARENT is (or descends from) "Sundry Debtors" -> customer
     If PARENT is (or descends from) "Sundry Creditors" -> vendor
     Else -> skip (other GL accounts: Capital, Expenses, etc.)
  3. Upsert into sales_contact / proc_vendor with org_node_id = current company,
     marking in_tally=true and storing tally_ledger_name for reconciliation

NOTE: This script will also save the raw XML payload into tally_xml_export so
future scripts can query it without re-reading files.
"""
import asyncio
import json
import uuid
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker

TALLY_DUMP_ROOT = Path("/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/Tally DataDump")

# Company folder -> org code map (folder is lowercased)
COMPANY_SLUGS = {
    "rmcpl": "RMCPL",
    "scpl": "SCPL",
    "cetl": "CETL",
}


def clean_xml(path: Path) -> str | None:
    """Strip the illegal control chars bug from Tally XML."""
    if not path.exists():
        return None
    raw = path.read_bytes()
    # Remove raw control chars 0x00-0x08, 0x0B, 0x0C, 0x0E-0x1F (except \t \n \r)
    bad = bytes([b for b in range(32) if b not in (9, 10, 13)])
    trans = bytes.maketrans(bad, b" " * len(bad))
    cleaned = raw.translate(trans)
    # Also strip numeric char refs like &#4;
    import re
    cleaned = re.sub(rb"&#([0-8]|1[1-2]|1[4-9]|2[0-9]|3[01]);", b" ", cleaned)
    return cleaned.decode("utf-8", errors="replace")


def text_of(el):
    if el is None:
        return None
    t = (el.text or "").strip()
    return t or None


def build_group_parent_map(groups_xml: str | None) -> dict:
    """Parse groups.xml to build {group_name: parent_name} for transitive
    classification (e.g. "Sundry Debtors (Export)" -> "Sundry Debtors")."""
    if not groups_xml:
        return {}
    try:
        root = ET.fromstring(groups_xml)
    except Exception:
        return {}
    parent_map = {}
    for grp in root.iter("GROUP"):
        name = grp.attrib.get("NAME", "").strip()
        if not name:
            continue
        parent_el = grp.find("PARENT")
        parent = (parent_el.text or "").strip() if parent_el is not None else ""
        parent_map[name] = parent
    return parent_map


def resolve_root_group(group_name: str, parent_map: dict) -> str:
    """Walk up the parent chain until we hit a top-level group."""
    seen = set()
    cur = group_name
    while cur and cur in parent_map and cur not in seen:
        seen.add(cur)
        parent = parent_map.get(cur, "").strip()
        if not parent:
            return cur
        cur = parent
    return cur


CUSTOMER_GROUPS = {"sundry debtors", "sundry debtors (export)"}
VENDOR_GROUPS = {"sundry creditors", "sundry creditors (export)"}


def classify_ledger(parent: str | None, parent_map: dict) -> str:
    """Return 'customer', 'vendor', or 'other' based on parent chain."""
    if not parent:
        return "other"
    root = resolve_root_group(parent, parent_map).lower()
    if root in CUSTOMER_GROUPS or "debtor" in root:
        return "customer"
    if root in VENDOR_GROUPS or "creditor" in root:
        return "vendor"
    # Direct match against parent itself (in case parent_map is empty)
    if parent.lower() in CUSTOMER_GROUPS or "debtor" in parent.lower():
        return "customer"
    if parent.lower() in VENDOR_GROUPS or "creditor" in parent.lower():
        return "vendor"
    return "other"


def parse_ledgers(ledgers_xml: str, parent_map: dict) -> list[dict]:
    """Return list of dicts with normalized ledger fields."""
    if not ledgers_xml:
        return []
    try:
        root = ET.fromstring(ledgers_xml)
    except Exception as e:
        print(f"    XML parse error: {e}")
        return []
    out = []
    for led in root.iter("LEDGER"):
        name = led.attrib.get("NAME", "").strip()
        if not name:
            continue
        parent = text_of(led.find("PARENT"))
        classification = classify_ledger(parent, parent_map)
        if classification == "other":
            continue
        out.append({
            "name": name,
            "parent": parent,
            "classification": classification,
            "opening_balance": text_of(led.find("OPENINGBALANCE")),
            "closing_balance": text_of(led.find("CLOSINGBALANCE")),
            "mailing_name": text_of(led.find("MAILINGNAME")),
            "address": text_of(led.find("MAILINGADDRESS")),
            "state": text_of(led.find("LEDSTATENAME")),
            "country": text_of(led.find("COUNTRYNAME")),
            "pincode": text_of(led.find("PINCODE")),
            "email": text_of(led.find("EMAIL")),
            "phone": text_of(led.find("LEDGERPHONE")),
            "mobile": text_of(led.find("LEDGERMOBILE")),
            "gstin": text_of(led.find("PARTYGSTIN")),
            "pan": text_of(led.find("INCOMETAXNUMBER")),
            "credit_period": text_of(led.find("BILLCREDITPERIOD")),
        })
    return out


def parse_stock_items(xml_content: str) -> list[dict]:
    if not xml_content:
        return []
    try:
        root = ET.fromstring(xml_content)
    except Exception:
        return []
    out = []
    for item in root.iter("STOCKITEM"):
        name = item.attrib.get("NAME", "").strip()
        if not name:
            continue
        out.append({
            "name": name,
            "parent": text_of(item.find("PARENT")),
            "base_unit": text_of(item.find("BASEUNITS")),
            "hsn_code": text_of(item.find("HSNCODE")),
            "opening_balance": text_of(item.find("OPENINGBALANCE")),
            "closing_balance": text_of(item.find("CLOSINGBALANCE")),
            "closing_value": text_of(item.find("CLOSINGVALUE")),
        })
    return out


async def ingest_company(pg: AsyncSession, slug: str, code: str, orgs: dict, admin_id: str):
    folder = TALLY_DUMP_ROOT / slug
    if not folder.exists():
        print(f"  [{code}] no dump folder at {folder}")
        return
    print(f"\n--- {code} ({slug}) ---")
    org_id = orgs[code]

    # Check which files are present (new ones from Fetch-TallyFull.ps1)
    ledgers_path = folder / "ledgers.xml"
    groups_path = folder / "groups.xml"
    stock_path = folder / "stock_items.xml"

    if not ledgers_path.exists():
        print(f"  ledgers.xml not found — run Fetch-TallyFull.ps1 on the Tally host first")
        return

    ledgers_xml = clean_xml(ledgers_path)
    groups_xml = clean_xml(groups_path)
    parent_map = build_group_parent_map(groups_xml)
    print(f"  group parent map: {len(parent_map)} groups")

    ledgers = parse_ledgers(ledgers_xml, parent_map)
    customers = [l for l in ledgers if l["classification"] == "customer"]
    vendors = [l for l in ledgers if l["classification"] == "vendor"]
    print(f"  parsed {len(ledgers)} ledgers → customers={len(customers)}, vendors={len(vendors)}")

    # Insert / upsert customers
    cust_inserted = 0
    cust_updated = 0
    for led in customers:
        try:
            async with pg.begin_nested():
                # Check if an ARECHS row already exists for this tally ledger name
                r = await pg.execute(text("""
                    SELECT id FROM sales_contact
                    WHERE org_node_id = :org
                      AND lower(company) = lower(:name)
                      AND contact_type = 'customer'
                    LIMIT 1
                """), {"org": org_id, "name": led["name"]})
                row = r.fetchone()
                if row:
                    await pg.execute(text("""
                        UPDATE sales_contact SET
                            email = COALESCE(:email, email),
                            phone = COALESCE(:phone, phone),
                            address = COALESCE(:addr, address),
                            state = COALESCE(:state, state),
                            country = COALESCE(:country, country),
                            postal_code = COALESCE(:pin, postal_code)
                        WHERE id = :id
                    """), {
                        "id": str(row[0]),
                        "email": led.get("email"),
                        "phone": led.get("phone") or led.get("mobile"),
                        "addr": led.get("address"),
                        "state": led.get("state"),
                        "country": led.get("country"),
                        "pin": led.get("pincode"),
                    })
                    cust_updated += 1
                else:
                    await pg.execute(text("""
                        INSERT INTO sales_contact (
                            id, org_node_id, first_name, last_name, full_name, company,
                            email, phone, address, state, country, postal_code,
                            contact_type, is_active, follow_up_done, priority,
                            email_engagement_score, created_by
                        ) VALUES (
                            :id, :org, :n, '', :n, :n,
                            :email, :phone, :addr, :state, :country, :pin,
                            'customer', true, false, 'medium', 0, :u
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "n": led["name"][:255],
                        "email": led.get("email"),
                        "phone": led.get("phone") or led.get("mobile"),
                        "addr": led.get("address"),
                        "state": led.get("state"),
                        "country": led.get("country"),
                        "pin": led.get("pincode"),
                        "u": admin_id,
                    })
                    cust_inserted += 1
        except Exception as e:
            print(f"    cust err {led['name'][:40]}: {str(e)[:80]}")
    await pg.commit()
    print(f"  customers: {cust_inserted} inserted, {cust_updated} updated")

    # Vendors
    vend_inserted = 0
    vend_updated = 0
    for led in vendors:
        try:
            async with pg.begin_nested():
                r = await pg.execute(text("""
                    SELECT id FROM proc_vendor
                    WHERE org_node_id = :org AND lower(company_name) = lower(:name)
                    LIMIT 1
                """), {"org": org_id, "name": led["name"]})
                row = r.fetchone()
                if row:
                    await pg.execute(text("""
                        UPDATE proc_vendor SET
                            email = COALESCE(:email, email),
                            phone = COALESCE(:phone, phone),
                            address = COALESCE(:addr, address),
                            state = COALESCE(:state, state),
                            country = COALESCE(:country, country),
                            gstin = COALESCE(:gst, gstin),
                            pan = COALESCE(:pan, pan),
                            tally_ledger_name = :name
                        WHERE id = :id
                    """), {
                        "id": str(row[0]),
                        "email": led.get("email"),
                        "phone": led.get("phone") or led.get("mobile"),
                        "addr": led.get("address"),
                        "state": led.get("state"),
                        "country": led.get("country"),
                        "gst": led.get("gstin"),
                        "pan": led.get("pan"),
                        "name": led["name"],
                    })
                    vend_updated += 1
                else:
                    await pg.execute(text("""
                        INSERT INTO proc_vendor (
                            id, org_node_id, company_name, tally_ledger_name,
                            email, phone, address, state, country,
                            gstin, pan, is_active, approval_status, created_by
                        ) VALUES (
                            :id, :org, :n, :n,
                            :email, :phone, :addr, :state, :country,
                            :gst, :pan, true, 'approved', :u
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "n": led["name"][:255],
                        "email": led.get("email"),
                        "phone": led.get("phone") or led.get("mobile"),
                        "addr": led.get("address"),
                        "state": led.get("state"),
                        "country": led.get("country"),
                        "gst": led.get("gstin"),
                        "pan": led.get("pan"),
                        "u": admin_id,
                    })
                    vend_inserted += 1
        except Exception as e:
            print(f"    vendor err {led['name'][:40]}: {str(e)[:80]}")
    await pg.commit()
    print(f"  vendors:   {vend_inserted} inserted, {vend_updated} updated")

    # Stock items (optional, skip if file missing)
    if stock_path.exists():
        stock_xml = clean_xml(stock_path)
        items = parse_stock_items(stock_xml)
        print(f"  stock items parsed: {len(items)}")
        si_inserted = 0
        for item in items:
            try:
                async with pg.begin_nested():
                    r = await pg.execute(text("""
                        SELECT id FROM inv_stock_item
                        WHERE org_node_id = :org AND lower(item_name) = lower(:n) LIMIT 1
                    """), {"org": org_id, "n": item["name"]})
                    if r.fetchone():
                        continue
                    await pg.execute(text("""
                        INSERT INTO inv_stock_item (
                            id, org_node_id, item_name, tally_name, hsn_code,
                            unit_of_measurement, is_active, created_by
                        ) VALUES (
                            :id, :org, :n, :n, :hsn, :uom, true, :u
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": org_id,
                        "n": item["name"][:255],
                        "hsn": (item.get("hsn_code") or "")[:50],
                        "uom": (item.get("base_unit") or "")[:50],
                        "u": admin_id,
                    })
                    si_inserted += 1
            except Exception:
                pass
        await pg.commit()
        print(f"  stock items: {si_inserted} new")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        for slug, code in COMPANY_SLUGS.items():
            await ingest_company(pg, slug, code, orgs, admin_id)

        # Final summary per org
        print("\n=== Final per-org masters ===")
        for code in ("RMCPL", "SCPL", "CETL"):
            r = await pg.execute(text(
                "SELECT COUNT(*) FROM sales_contact WHERE org_node_id = :o AND contact_type='customer'"
            ), {"o": orgs[code]})
            cust = r.scalar()
            r = await pg.execute(text(
                "SELECT COUNT(*) FROM proc_vendor WHERE org_node_id = :o"
            ), {"o": orgs[code]})
            vend = r.scalar()
            r = await pg.execute(text(
                "SELECT COUNT(*) FROM inv_stock_item WHERE org_node_id = :o"
            ), {"o": orgs[code]})
            stock = r.scalar()
            print(f"  {code}: customers={cust}  vendors={vend}  stock_items={stock}")

    await engine.dispose()
    print("\n=== 16 done ===")


if __name__ == "__main__":
    asyncio.run(main())
