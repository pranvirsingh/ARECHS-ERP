"""
15 — Extract Tally party ledgers as the authoritative customer/vendor list.

Tally is the source of truth. For each company:
  1. Walk all day_book vouchers (per org_node)
  2. Collect distinct PARTYLEDGERNAME values
  3. Classify by voucher type:
        Sales* vouchers     -> customer (Sundry Debtors)
        Purchase* vouchers  -> vendor (Sundry Creditors)
        Payment/Receipt     -> could be either
  4. Report: distinct parties per company, then attempt to match them to
     existing sales_contact / proc_vendor rows by name (fuzzy).

GAP: day_book only captures parties with activity in the export window. A
proper ledger master export from Tally (TYPE=Collection, List of Ledgers
filtered by Sundry Debtors / Sundry Creditors parent) is still needed for
the full canonical list. This script shows what we have and flags the delta.
"""
import asyncio
import json
from collections import defaultdict

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import pg_engine, pg_sessionmaker


def _text(node):
    if node is None:
        return None
    if isinstance(node, str):
        return node.strip() or None
    if isinstance(node, dict):
        t = node.get("#text")
        if t:
            return str(t).strip() or None
    return None


def extract_vouchers(payload):
    vouchers = []
    env = payload.get("ENVELOPE", {})
    body = env.get("BODY", {})
    data = body.get("DATA", {})
    tm = data.get("TALLYMESSAGE", [])
    if isinstance(tm, dict):
        tm = [tm]
    for msg in tm:
        if not isinstance(msg, dict):
            continue
        v = msg.get("VOUCHER")
        if not v:
            continue
        if isinstance(v, list):
            for vv in v:
                n = _norm(vv)
                if n:
                    vouchers.append(n)
        else:
            n = _norm(v)
            if n:
                vouchers.append(n)
    return vouchers


def _norm(v):
    if not isinstance(v, dict):
        return None
    attrs = v.get("@attrs", {}) if isinstance(v.get("@attrs"), dict) else {}
    return {
        "vchtype": attrs.get("VCHTYPE") or _text(v.get("VOUCHERTYPENAME")),
        "party": _text(v.get("PARTYLEDGERNAME")) or _text(v.get("PARTYNAME")),
    }


async def extract_tally_parties(pg: AsyncSession):
    """For each org, return {customers: set, vendors: set, unknown: set}."""
    r = await pg.execute(text("""
        SELECT e.id, o.code, e.payload::text
        FROM tally_xml_export e JOIN org_node o ON o.id = e.org_node_id
        WHERE e.report_type='day_book'
    """))
    orgs = defaultdict(lambda: {"customers": set(), "vendors": set(), "unknown": set()})
    for exp_id, code, payload_text in r.fetchall():
        if not payload_text:
            continue
        payload = json.loads(payload_text)
        for v in extract_vouchers(payload):
            party = v.get("party")
            if not party:
                continue
            vch = (v.get("vchtype") or "").lower()
            if vch.startswith("sales") or vch.startswith("receipt"):
                orgs[code]["customers"].add(party)
            elif vch.startswith("purchase") or vch.startswith("payment"):
                orgs[code]["vendors"].add(party)
            else:
                orgs[code]["unknown"].add(party)
    return orgs


async def reconcile_parties(pg: AsyncSession, code: str, tally_customers: set, tally_vendors: set):
    r = await pg.execute(text(
        "SELECT id FROM org_node WHERE code = :c"
    ), {"c": code})
    org_row = r.fetchone()
    if not org_row:
        return {"matched_customers": 0, "missing_customers": 0,
                "matched_vendors": 0, "missing_vendors": 0}
    org_id = str(org_row[0])

    # Load ARECHS customers (shared master scope: RMCPL+SCPL for non-CETL)
    if code in ("RMCPL", "SCPL"):
        r = await pg.execute(text("""
            SELECT lower(company) FROM sales_contact
            WHERE contact_type='customer' AND company IS NOT NULL
              AND org_node_id IN (SELECT id FROM org_node WHERE code IN ('RMCPL','SCPL'))
        """))
    else:
        r = await pg.execute(text("""
            SELECT lower(company) FROM sales_contact
            WHERE contact_type='customer' AND company IS NOT NULL AND org_node_id = :o
        """), {"o": org_id})
    arechs_customers = {row[0] for row in r.fetchall() if row[0]}

    if code in ("RMCPL", "SCPL"):
        r = await pg.execute(text("""
            SELECT lower(company_name) FROM proc_vendor
            WHERE org_node_id IN (SELECT id FROM org_node WHERE code IN ('RMCPL','SCPL'))
        """))
    else:
        r = await pg.execute(text("""
            SELECT lower(company_name) FROM proc_vendor WHERE org_node_id = :o
        """), {"o": org_id})
    arechs_vendors = {row[0] for row in r.fetchall() if row[0]}

    def norm(s: str) -> str:
        # Normalize for fuzzy match: lowercase, strip punctuation, collapse whitespace
        import re
        s = s.lower()
        s = re.sub(r"[^\w\s]", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s

    arechs_cust_normed = {norm(c) for c in arechs_customers}
    arechs_vend_normed = {norm(v) for v in arechs_vendors}

    matched_c, missing_c = 0, []
    for p in tally_customers:
        if norm(p) in arechs_cust_normed:
            matched_c += 1
        else:
            missing_c.append(p)

    matched_v, missing_v = 0, []
    for p in tally_vendors:
        if norm(p) in arechs_vend_normed:
            matched_v += 1
        else:
            missing_v.append(p)

    return {
        "tally_customers_total": len(tally_customers),
        "tally_vendors_total": len(tally_vendors),
        "matched_customers": matched_c,
        "missing_customers": missing_c,
        "matched_vendors": matched_v,
        "missing_vendors": missing_v,
    }


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        print("\n=== Extract Tally parties from day_book ===")
        orgs = await extract_tally_parties(pg)
        for code, buckets in orgs.items():
            print(f"\n  {code}")
            print(f"    distinct customer parties: {len(buckets['customers'])}")
            print(f"    distinct vendor parties:   {len(buckets['vendors'])}")
            print(f"    unknown-type parties:      {len(buckets['unknown'])}")
            if buckets["customers"]:
                print(f"    sample customers: {list(buckets['customers'])[:3]}")
            if buckets["vendors"]:
                print(f"    sample vendors:   {list(buckets['vendors'])[:3]}")

        print("\n=== Reconcile against ARECHS masters ===")
        for code, buckets in orgs.items():
            r = await reconcile_parties(pg, code, buckets["customers"], buckets["vendors"])
            print(f"\n  {code}")
            print(f"    CUSTOMERS: {r['matched_customers']}/{r['tally_customers_total']} matched to ARECHS")
            if r["missing_customers"]:
                print(f"    missing from ARECHS ({len(r['missing_customers'])}):")
                for m in r["missing_customers"][:5]:
                    print(f"      - {m}")
            print(f"    VENDORS:   {r['matched_vendors']}/{r['tally_vendors_total']} matched to ARECHS")
            if r["missing_vendors"]:
                print(f"    missing from ARECHS ({len(r['missing_vendors'])}):")
                for m in r["missing_vendors"][:5]:
                    print(f"      - {m}")

    await engine.dispose()
    print("\n=== 15 done ===")
    print("\nNOTE: day_book only captures parties with activity in the export window.")
    print("A proper Tally Ledger master export (Sundry Debtors/Creditors groups)")
    print("is still needed for the FULL canonical customer/vendor list per company.")


if __name__ == "__main__":
    asyncio.run(main())
