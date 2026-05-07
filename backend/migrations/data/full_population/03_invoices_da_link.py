"""
03 — Re-import ops_invoice from rmcpl.INVOICE with DA linkage.

Source: rmcpl.INVOICE (47467 rows). DaNo column holds the DispatchId that maps to
ops_dispatch_advice.legacy_dispatch_id. We keep the TOP 5000 most recent invoices
to stay in the same time window as the already-loaded DAs.

After insert, runs Tally reconciliation (link_tally_to_records style) against the
ops_invoice table to mark in_tally=true for rows that appear in Tally day_book as
Sales vouchers. Writes tally_link rows where the match succeeds.
"""
import asyncio
import json
import uuid
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate,
    sint, ss,
)

LIMIT = 5000


async def reimport_invoices(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Re-import ops_invoice with DA linkage ===")
    org_id = orgs["RMCPL"]

    # Load DA legacy_id -> new_id map
    r = await pg.execute(text(
        "SELECT legacy_dispatch_id, id FROM ops_dispatch_advice WHERE legacy_dispatch_id IS NOT NULL"
    ))
    da_map = {row[0]: str(row[1]) for row in r.fetchall()}
    print(f"  loaded {len(da_map)} DA legacy_id -> id mappings")

    # Clear existing ops_invoice (the old ones have 0 DA linkage)
    r = await pg.execute(text("SELECT COUNT(*) FROM ops_invoice"))
    existing = r.scalar()
    print(f"  existing ops_invoice rows: {existing}")
    if existing > 0:
        await pg.execute(text("DELETE FROM ops_invoice"))
        await pg.commit()
        print("  cleared existing")

    rows = fetch_legacy("rmcpl", f"""
        SELECT TOP {LIMIT} iid, DaNo, INVOICE_NO, YearCode,
               INVOICE_DATE, INVOICE_CUSTCODE, INVOICE_TOTAL, INVOICE_TYPE,
               INVOICE_NARRATION, inserteddate
        FROM INVOICE
        WHERE INVOICE_NO IS NOT NULL
        ORDER BY iid DESC
    """)
    print(f"  fetched {len(rows)} invoice rows")

    inserted = 0
    linked = 0
    for row in rows:
        invoice_no = ss(row.get("INVOICE_NO"), 100)
        if not invoice_no:
            continue
        da_legacy = sint(row.get("DaNo"))
        da_id = da_map.get(da_legacy) if da_legacy else None
        if da_id:
            linked += 1

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO ops_invoice (
                        id, org_node_id, dispatch_advice_id, invoice_number,
                        invoice_date, total_amount, status, created_by, in_tally
                    ) VALUES (
                        :id, :org, :da, :num,
                        :dt, :amt, 'issued', :u, false
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "da": da_id,
                    "num": invoice_no,
                    "dt": sdate(row.get("INVOICE_DATE")) or sdate(row.get("inserteddate")),
                    "amt": sd(row.get("INVOICE_TOTAL")),
                    "u": admin_id,
                })
            inserted += 1
            if inserted % 500 == 0:
                await pg.commit()
                print(f"  ... {inserted} ({linked} linked to DA)")
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {inserted} invoices, {linked} linked to DAs")


async def reconcile_invoices_with_tally(pg: AsyncSession):
    """Walk all day_book vouchers and match Sales vouchers to ops_invoice.invoice_number.

    For every Tally voucher that should match an invoice:
      - If ARECHS row found -> create tally_link + set in_tally=true
      - If not found -> emit warning (Tally has it, ARECHS doesn't)

    Then mark every ops_invoice without a tally_link as in_tally=false (default).
    """
    print("\n=== Reconcile ops_invoice with Tally day_book ===")

    r = await pg.execute(text("""
        SELECT id, org_node_id, payload::text FROM tally_xml_export WHERE report_type='day_book'
    """))
    exports = r.fetchall()
    print(f"  walking {len(exports)} day_book exports")

    total_tally_sales = 0
    matched = 0
    tally_missing_in_arechs = []

    for exp_id, org_id, payload_text in exports:
        if not payload_text:
            continue
        payload = json.loads(payload_text)
        vouchers = _extract_vouchers(payload)
        for v in vouchers:
            vchtype = (v.get("vchtype") or "").strip()
            if not vchtype.startswith("Sales"):
                continue
            total_tally_sales += 1
            key = v.get("reference") or v.get("voucher_number")
            if not key:
                continue

            # Two-step match: first invoice_number direct; fall back to
            # reference -> ops_dispatch_advice.manual_id -> ops_invoice via
            # dispatch_advice_id. In Tally, REFERENCE holds the DA number.
            r = await pg.execute(text("""
                SELECT id FROM ops_invoice
                WHERE org_node_id = :org AND invoice_number = :inv
                LIMIT 1
            """), {"org": str(org_id), "inv": key})
            inv_match = r.fetchone()
            match_method = "invoice_no_exact"

            if not inv_match:
                r = await pg.execute(text("""
                    SELECT i.id FROM ops_invoice i
                    JOIN ops_dispatch_advice d ON d.id = i.dispatch_advice_id
                    WHERE d.org_node_id = :org AND d.manual_id = :key
                    LIMIT 1
                """), {"org": str(org_id), "key": key})
                inv_match = r.fetchone()
                if inv_match:
                    match_method = "via_da_manual_id"

            # If still unmatched, check if the REFERENCE resolves to an ops_dispatch_advice
            # with NO invoice. If so, CREATE an invoice from the Tally voucher
            # (Tally is truth - every Tally voucher must exist in ARECHS).
            if not inv_match:
                r = await pg.execute(text("""
                    SELECT d.id FROM ops_dispatch_advice d
                    WHERE d.org_node_id = :org AND d.manual_id = :key
                    LIMIT 1
                """), {"org": str(org_id), "key": key})
                da_row = r.fetchone()
                if da_row:
                    new_invoice_id = uuid.uuid4()
                    amt = _parse_amount(v.get("amount"))
                    await pg.execute(text("""
                        INSERT INTO ops_invoice (
                            id, org_node_id, dispatch_advice_id, invoice_number,
                            invoice_date, total_amount, status, created_by, in_tally
                        ) VALUES (
                            :id, :org, :da, :num, :dt, :amt, 'issued',
                            (SELECT id FROM "user" WHERE email='admin@rmc.in' LIMIT 1), true
                        )
                    """), {
                        "id": str(new_invoice_id),
                        "org": str(org_id),
                        "da": str(da_row[0]),
                        "num": v.get("voucher_number"),
                        "dt": _parse_tally_date(v.get("date")),
                        "amt": amt,
                    })
                    inv_match = (new_invoice_id,)
                    match_method = "created_from_tally"

            if inv_match:
                # Upsert tally_link
                await pg.execute(text("""
                    INSERT INTO tally_link (
                        id, org_node_id, arechs_table, arechs_id, tally_export_id,
                        tally_voucher_type, tally_voucher_number, tally_date,
                        tally_amount, tally_party_ledger, tally_narration,
                        match_method, match_confidence
                    ) VALUES (
                        :id, :org, 'ops_invoice', :rid, :eid,
                        :vt, :vn, :vd, :va,
                        :party, :narr, :mm, 'high'
                    )
                    ON CONFLICT DO NOTHING
                """), {
                    "mm": match_method,
                    "id": str(uuid.uuid4()),
                    "org": str(org_id),
                    "rid": str(inv_match[0]),
                    "eid": str(exp_id),
                    "vt": v.get("vchtype"),
                    "vn": v.get("voucher_number"),
                    "vd": _parse_tally_date(v.get("date")),
                    "va": str(_parse_amount(v.get("amount")) or ""),
                    "party": v.get("party_ledger"),
                    "narr": v.get("narration"),
                })
                await pg.execute(text(
                    "UPDATE ops_invoice SET in_tally = true WHERE id = :id"
                ), {"id": str(inv_match[0])})
                matched += 1
                continue

            # Not found in ops_invoice — try DA (already handled by earlier linker but
            # for completeness flag as potential Tally-only record)
            tally_missing_in_arechs.append({
                "voucher": v.get("voucher_number"),
                "reference": v.get("reference"),
                "party": v.get("party_ledger"),
                "amount": v.get("amount"),
                "date": v.get("date"),
            })

    await pg.commit()
    print(f"  Tally sales vouchers walked: {total_tally_sales}")
    print(f"  Matched to ops_invoice:      {matched}")
    print(f"  In Tally but not in ARECHS:  {len(tally_missing_in_arechs)} (flagged)")
    if tally_missing_in_arechs[:3]:
        print("  Sample missing:")
        for m in tally_missing_in_arechs[:3]:
            print(f"    - {m['voucher']} / {m['reference']} / {m['party']}")

    # Arechs invoices not in Tally
    r = await pg.execute(text("SELECT COUNT(*) FROM ops_invoice WHERE in_tally = false"))
    print(f"  ARECHS invoices without Tally link: {r.scalar()}")


def _extract_vouchers(payload):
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
                nv = _normalize(vv)
                if nv:
                    vouchers.append(nv)
        else:
            nv = _normalize(v)
            if nv:
                vouchers.append(nv)
    return vouchers


def _normalize(v):
    if not isinstance(v, dict):
        return None
    attrs = v.get("@attrs", {}) if isinstance(v.get("@attrs"), dict) else {}
    return {
        "vchtype": attrs.get("VCHTYPE") or _text(v.get("VOUCHERTYPENAME")),
        "voucher_number": _text(v.get("VOUCHERNUMBER")),
        "date": _text(v.get("DATE")),
        "party_ledger": _text(v.get("PARTYLEDGERNAME")) or _text(v.get("PARTYNAME")),
        "narration": _text(v.get("NARRATION")),
        "amount": _text(v.get("AMOUNT")) or _text(v.get("BILLAMOUNT")),
        "reference": _text(v.get("REFERENCE")),
    }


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


def _parse_tally_date(s):
    if not s:
        return None
    from datetime import datetime
    try:
        return datetime.strptime(s[:8], "%Y%m%d").date()
    except Exception:
        return None


def _parse_amount(s):
    if s is None:
        return None
    try:
        return abs(Decimal(str(s).replace(",", "").strip()))
    except Exception:
        return None


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await reimport_invoices(pg, orgs, admin_id)
        await reconcile_invoices_with_tally(pg)

        # Final stats
        r = await pg.execute(text("""
            SELECT
                (SELECT COUNT(*) FROM ops_invoice) AS invoices,
                (SELECT COUNT(*) FROM ops_invoice WHERE dispatch_advice_id IS NOT NULL) AS linked_to_da,
                (SELECT COUNT(*) FROM ops_invoice WHERE in_tally) AS in_tally,
                (SELECT COUNT(*) FROM tally_link WHERE arechs_table='ops_invoice') AS tally_links
        """))
        stats = r.fetchone()
        print(f"\n  invoices: {stats[0]}, linked to DA: {stats[1]}, in Tally: {stats[2]}, tally_links: {stats[3]}")

    await engine.dispose()
    print("\n=== 03 done ===")


if __name__ == "__main__":
    asyncio.run(main())
