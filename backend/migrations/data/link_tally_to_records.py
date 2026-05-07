"""
Link Tally day_book vouchers to ARECHS records (invoices, bill approvals).

Day Book is the source of truth for voucher-level data in Tally. This script:
  1. Loads all tally_xml_export rows where report_type = 'day_book'
  2. Walks ENVELOPE > BODY > DATA > TALLYMESSAGE > VOUCHER
  3. Filters by VCHTYPE (Sales, Purchase) and matches the voucher reference
     or voucher_number against ARECHS invoice_number
  4. Inserts a tally_link row with match_method + confidence

Note: the parsed XML dict wraps text nodes as {"#text": "value"}. We handle
that here so callers don't have to.
"""
import asyncio
import json
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"

SALES_VCHTYPES = ("Sales",)
PURCHASE_VCHTYPES = ("Purchase",)


def text_val(node):
    """Extract a scalar string value from a parsed XML node."""
    if node is None:
        return None
    if isinstance(node, str):
        return node.strip() or None
    if isinstance(node, dict):
        t = node.get("#text")
        if t:
            return str(t).strip() or None
    return None


def extract_vouchers(payload: dict) -> list[dict]:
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
                norm = _normalize(vv)
                if norm:
                    vouchers.append(norm)
        else:
            norm = _normalize(v)
            if norm:
                vouchers.append(norm)
    return vouchers


def _normalize(v):
    if not isinstance(v, dict):
        return None
    attrs = v.get("@attrs", {}) if isinstance(v.get("@attrs"), dict) else {}
    return {
        "vchtype": attrs.get("VCHTYPE") or text_val(v.get("VOUCHERTYPENAME")),
        "voucher_number": text_val(v.get("VOUCHERNUMBER")),
        "date": text_val(v.get("DATE")),
        "party_ledger": text_val(v.get("PARTYLEDGERNAME"))
        or text_val(v.get("PARTYNAME")),
        "narration": text_val(v.get("NARRATION")),
        "amount": text_val(v.get("AMOUNT")) or text_val(v.get("BILLAMOUNT")),
        "reference": text_val(v.get("REFERENCE")),
    }


def parse_tally_date(s):
    if not s:
        return None
    try:
        return datetime.strptime(s[:8], "%Y%m%d").date()
    except Exception:
        return None


def parse_amount(s):
    if s is None:
        return None
    try:
        return abs(Decimal(str(s).replace(",", "").strip()))
    except Exception:
        return None


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as pg:
        r = await pg.execute(
            text(
                """
                SELECT id, org_node_id, payload::text
                FROM tally_xml_export
                WHERE report_type = 'day_book'
                """
            )
        )
        exports = r.fetchall()
        print(f"Found {len(exports)} day_book exports")

        total_vouchers = 0
        total_sales = 0
        total_purchase = 0
        total_matched = 0

        for exp_id, org_id, payload_text in exports:
            if not payload_text:
                continue
            payload = json.loads(payload_text)
            vouchers = extract_vouchers(payload)
            total_vouchers += len(vouchers)

            for v in vouchers:
                vchtype = (v.get("vchtype") or "").strip()
                is_sales = any(vchtype.startswith(t) for t in SALES_VCHTYPES)
                is_purchase = any(vchtype.startswith(t) for t in PURCHASE_VCHTYPES)

                if is_sales:
                    total_sales += 1
                elif is_purchase:
                    total_purchase += 1
                else:
                    continue

                key = v.get("reference") or v.get("voucher_number")
                if not key:
                    continue

                match = None
                method = None
                conf = None
                target_table = None

                if is_sales:
                    # 1. Try matching Tally reference (e.g. "RM-090-2627") to
                    #    ops_dispatch_advice.manual_id (highest-value link,
                    #    since it links the whole DA workflow not just an invoice)
                    r = await pg.execute(
                        text("""
                            SELECT id FROM ops_dispatch_advice
                            WHERE manual_id = :key
                            LIMIT 1
                        """),
                        {"key": key},
                    )
                    match = r.fetchone()
                    if match:
                        target_table = "ops_dispatch_advice"
                        method = "da_manual_id_exact"
                        conf = "high"

                    # 2. Fall back to ops_invoice.invoice_number
                    if not match:
                        r = await pg.execute(
                            text("""
                                SELECT id FROM ops_invoice
                                WHERE org_node_id = :org AND invoice_number = :inv
                                LIMIT 1
                            """),
                            {"org": str(org_id), "inv": key},
                        )
                        match = r.fetchone()
                        if match:
                            target_table = "ops_invoice"
                            method = "invoice_no_exact"
                            conf = "high"

                else:  # purchase
                    r = await pg.execute(
                        text("""
                            SELECT id FROM proc_bill_approval
                            WHERE org_node_id = :org AND invoice_number = :inv
                            LIMIT 1
                        """),
                        {"org": str(org_id), "inv": key},
                    )
                    match = r.fetchone()
                    if match:
                        target_table = "proc_bill_approval"
                        method = "invoice_no_exact"
                        conf = "high"

                if not match:
                    continue

                await pg.execute(
                    text(
                        """
                        INSERT INTO tally_link (
                            id, org_node_id, arechs_table, arechs_id, tally_export_id,
                            tally_voucher_type, tally_voucher_number, tally_date,
                            tally_amount, tally_party_ledger, tally_narration,
                            match_method, match_confidence
                        ) VALUES (
                            :id, :org, :tbl, :rid, :eid,
                            :vt, :vn, :vd, :va,
                            :party, :narr, :method, :conf
                        )
                        ON CONFLICT DO NOTHING
                        """
                    ),
                    {
                        "id": str(uuid.uuid4()),
                        "org": str(org_id),
                        "tbl": target_table,
                        "rid": str(match[0]),
                        "eid": str(exp_id),
                        "vt": v.get("vchtype"),
                        "vn": v.get("voucher_number"),
                        "vd": parse_tally_date(v.get("date")),
                        "va": str(parse_amount(v.get("amount")))
                        if v.get("amount")
                        else None,
                        "party": v.get("party_ledger"),
                        "narr": v.get("narration"),
                        "method": method,
                        "conf": conf,
                    },
                )
                total_matched += 1

        await pg.commit()
        print(f"\nTotal vouchers walked: {total_vouchers}")
        print(f"  Sales vouchers: {total_sales}")
        print(f"  Purchase vouchers: {total_purchase}")
        print(f"Total matched to ARECHS records: {total_matched}")

    await engine.dispose()
    print("\n=== Tally linkage complete ===")


if __name__ == "__main__":
    asyncio.run(main())
