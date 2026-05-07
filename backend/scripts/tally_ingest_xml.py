"""
Ingest a Tally XML export (Masters, Day Book, or "All Masters & Vouchers").

For closed-book FY companies that the bridge can't reach. User exports from
Tally Prime UI: Gateway -> Y:Data -> Export -> select "Both" (Masters + Vouchers)
or "All Masters" + "Day Book" separately. Drops file(s) on .66, runs this script.

Usage:
  docker compose exec backend python scripts/tally_ingest_xml.py \
      --xml /app/tally_imports/rmcpl_2425_all.xml \
      --company RMCPL_2425

What it does (idempotent):
  1. Saves raw XML in tally_xml_export (lossless backup).
  2. Parses VOUCHER  -> ops_invoice + tally_link (master_id dedup).
  3. Parses LEDGER   -> sales_contact (Sundry Debtors), proc_vendor (Sundry Creditors).
  4. Parses STOCKITEM-> inv_stock_item.
  5. Other tags (GROUP, COSTCENTRE, UNIT, VOUCHERTYPE) preserved in raw XML for later.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import sys
import uuid
import xml.etree.ElementTree as ET
from datetime import date, datetime
from decimal import Decimal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tally_ingest_xml")


# Tally XML embeds illegal XML 1.0 control chars in CSTFORMISSUETYPE etc.
_ILLEGAL_RAW = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")
_ILLEGAL_REF = re.compile(r"&#(?:[0-8]|1[12]|1[4-9]|2[0-9]|3[01]);")


def _strip_illegal(raw: str) -> str:
    raw = _ILLEGAL_RAW.sub("", raw)
    raw = _ILLEGAL_REF.sub("", raw)
    return raw


def _ftext(elem, tag: str) -> str:
    v = elem.findtext(tag)
    return (v or "").strip()


def _pdate_yyyymmdd(s: str | None) -> date | None:
    if not s or len(s) != 8:
        return None
    try:
        return datetime.strptime(s, "%Y%m%d").date()
    except Exception:
        return None


def _famount(elem, tag: str = "AMOUNT") -> float:
    raw = _ftext(elem, tag) or "0"
    raw = raw.replace(",", "").replace("(", "-").replace(")", "").strip()
    raw = raw.replace(" Cr", "").replace(" Dr", "")
    try:
        return float(raw)
    except Exception:
        return 0.0


def _dec(v: float | None, default: str = "0") -> Decimal:
    try:
        return Decimal(str(v if v is not None else default))
    except Exception:
        return Decimal(default)


async def ingest(xml_path: str, company_key: str) -> None:
    from sqlalchemy import select

    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.core.models.tally_xml import TallyLink, TallyXmlExport
    from app.modules.inventory.models import InvStockItem
    from app.modules.operations.models import OpsInvoice
    from app.modules.procurement.models import Vendor
    from app.modules.sales.models import SalesContact

    log.info("Reading %s", xml_path)
    # Tally Prime exports XML as UTF-16 by default (with BOM). Detect BOM to
    # pick the right encoding. Fall back to UTF-8.
    with open(xml_path, "rb") as f:
        rawb = f.read()
    log.info("Raw file bytes: %d", len(rawb))
    if rawb.startswith(b"\xff\xfe"):
        encoding = "utf-16-le"; rawb = rawb[2:]
    elif rawb.startswith(b"\xfe\xff"):
        encoding = "utf-16-be"; rawb = rawb[2:]
    elif rawb.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8"; rawb = rawb[3:]
    else:
        # Heuristic: if half the bytes are 0x00 it's UTF-16
        zero_ratio = rawb[:4096].count(b"\x00") / max(1, len(rawb[:4096]))
        encoding = "utf-16-le" if zero_ratio > 0.3 else "utf-8"
    log.info("Detected encoding: %s", encoding)
    raw = rawb.decode(encoding, errors="replace")
    raw = _strip_illegal(raw)
    log.info("Decoded length: %d chars", len(raw))

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        log.error("XML parse failed: %s", e)
        sys.exit(2)

    vouchers = list(root.iter("VOUCHER"))
    ledgers  = list(root.iter("LEDGER"))
    stocks   = list(root.iter("STOCKITEM"))
    groups   = list(root.iter("GROUP"))
    log.info("Counts: VOUCHER=%d LEDGER=%d STOCKITEM=%d GROUP=%d",
             len(vouchers), len(ledgers), len(stocks), len(groups))

    # Build group parent chain so we can classify ledgers whose immediate
    # PARENT is e.g. "Domestic Customers" but rolls up to "Sundry Debtors".
    # Maps group_name -> primary_root (Sundry Debtors, Sundry Creditors, ...).
    group_parent = {}  # name -> immediate parent
    for g in groups:
        gname = (g.findtext("NAME") or g.get("NAME") or "").strip()
        gparent = (g.findtext("PARENT") or "").strip()
        if gname:
            group_parent[gname] = gparent

    def _root_of(name: str) -> str:
        """Walk parent chain; return top-level group name (or empty if cycle/missing)."""
        seen = set()
        cur = name
        while cur and cur not in seen:
            seen.add(cur)
            par = group_parent.get(cur, "")
            if not par:
                return cur
            cur = par
        return cur or ""

    async with async_session() as db:
        nodes = (await db.execute(select(OrgNode))).scalars().all()
        node = None
        for n in nodes:
            keys = list(n.tally_company_keys or [])
            if not keys and n.tally_company_key:
                keys = [n.tally_company_key]
            if company_key in keys:
                node = n
                break
        if node is None:
            log.error("No org_node has tally_company_key=%s", company_key)
            sys.exit(3)
        log.info("Tagging for org_node %s (%s)", node.name, node.id)

        # 1. Save raw XML for fidelity
        export = TallyXmlExport(
            id=uuid.uuid4(),
            org_node_id=node.id,
            report_type="all_masters_and_vouchers",
            export_date=date.today(),
            source_filename=os.path.basename(xml_path),
            payload={"voucher_count": len(vouchers), "ledger_count": len(ledgers), "stock_count": len(stocks)},
            raw_xml=raw,
        )
        db.add(export)
        await db.flush()
        log.info("Stored raw XML in tally_xml_export id=%s", export.id)

        # 2. Vouchers
        v_inserted = v_skipped = v_errors = 0
        for v in vouchers:
            try:
                mid = _ftext(v, "MASTERID")
                if not mid:
                    v_skipped += 1
                    continue
                existing = (await db.execute(
                    select(TallyLink).where(
                        TallyLink.tally_master_id == mid,
                        TallyLink.org_node_id == node.id,
                    ).limit(1)
                )).scalar_one_or_none()
                if existing is not None:
                    v_skipped += 1
                    continue

                vtype = _ftext(v, "VOUCHERTYPENAME")
                vnum = _ftext(v, "VOUCHERNUMBER")
                vdate = _pdate_yyyymmdd(_ftext(v, "DATE"))
                amt = _famount(v)
                party = _ftext(v, "PARTYLEDGERNAME")
                narration = _ftext(v, "NARRATION")
                reference = _ftext(v, "REFERENCE")
                alter_id = int((_ftext(v, "ALTERID") or "0") or 0)
                is_cancelled = _ftext(v, "ISCANCELLED").lower() in ("yes", "true", "1")

                async with db.begin_nested():
                    inv = OpsInvoice(
                        id=uuid.uuid4(),
                        org_node_id=node.id,
                        dispatch_advice_id=None,
                        invoice_number=(vnum or f"TALLY-{mid[:12]}"),
                        invoice_date=vdate or date.today(),
                        total_amount=_dec(amt),
                        status="cancelled" if is_cancelled else "active",
                        in_tally=True,
                        created_from_tally=True,
                    )
                    db.add(inv)
                    await db.flush()
                    db.add(TallyLink(
                        id=uuid.uuid4(),
                        org_node_id=node.id,
                        tally_export_id=export.id,
                        arechs_table="ops_invoice",
                        arechs_id=inv.id,
                        tally_voucher_type=vtype,
                        tally_voucher_number=(vnum or None),
                        tally_date=vdate,
                        tally_amount=f"{amt:.2f}",
                        tally_party_ledger=(party or None),
                        tally_narration=(narration or None),
                        tally_master_id=mid,
                        tally_alter_id=alter_id,
                        tally_reference=(reference or None),
                        tally_is_cancelled=is_cancelled,
                        voucher_data={
                            "type": vtype, "voucher_number": vnum,
                            "date": vdate.isoformat() if vdate else "",
                            "amount": amt, "party": party, "narration": narration,
                            "reference": reference, "alter_id": alter_id,
                            "is_cancelled": is_cancelled, "master_id": mid,
                        },
                        match_method="tally_xml_import",
                        match_confidence="low",
                    ))
                v_inserted += 1
            except Exception:
                v_errors += 1
                log.exception("Failed voucher %s", _ftext(v, "MASTERID"))

        # 3. Ledgers -> sales_contact (Sundry Debtors) or proc_vendor (Sundry Creditors)
        l_contacts = l_vendors = l_skipped = l_errors = 0
        for l in ledgers:
            try:
                lname = _ftext(l, "NAME") or l.get("NAME") or ""
                lname = lname.strip()
                if not lname:
                    l_skipped += 1
                    continue
                parent_imm = _ftext(l, "PARENT")
                parent_root = _root_of(parent_imm).lower()
                parent = (parent_imm + " " + parent_root).lower()
                gst = _ftext(l, "PARTYGSTIN") or _ftext(l, "GSTIN")
                pan = _ftext(l, "INCOMETAXNUMBER") or _ftext(l, "PAN")
                addr = _ftext(l, "ADDRESS") or _ftext(l, "MAILINGNAME")
                state = _ftext(l, "LEDSTATENAME") or _ftext(l, "STATENAME")
                country = _ftext(l, "COUNTRYNAME")
                phone = _ftext(l, "LEDGERPHONE") or _ftext(l, "PHONE")
                email = _ftext(l, "EMAIL")

                if "sundry debtor" in parent or "customer" in parent:
                    # sales_contact
                    existing = (await db.execute(
                        select(SalesContact).where(
                            SalesContact.org_node_id == node.id,
                            SalesContact.full_name == lname,
                        ).limit(1)
                    )).scalar_one_or_none()
                    if existing is not None:
                        l_skipped += 1
                        continue
                    async with db.begin_nested():
                        db.add(SalesContact(
                            id=uuid.uuid4(),
                            org_node_id=node.id,
                            first_name=lname[:100],
                            last_name=None,
                            full_name=lname[:255],
                            email=(email[:255] if email else None),
                            phone=(phone[:50] if phone else None),
                            company=lname[:255],
                            contact_type="customer",
                            address=addr or None,
                            state=(state[:100] if state else None),
                            country=(country[:100] if country else None),
                        ))
                    l_contacts += 1

                elif "sundry creditor" in parent or "supplier" in parent or "vendor" in parent:
                    existing = (await db.execute(
                        select(Vendor).where(
                            Vendor.org_node_id == node.id,
                            Vendor.tally_ledger_name == lname,
                        ).limit(1)
                    )).scalar_one_or_none()
                    if existing is not None:
                        l_skipped += 1
                        continue
                    async with db.begin_nested():
                        db.add(Vendor(
                            id=uuid.uuid4(),
                            org_node_id=node.id,
                            company_name=lname[:255],
                            tally_ledger_name=lname[:255],
                            address=addr or None,
                            phone=(phone[:50] if phone else None),
                            email=(email[:255] if email else None),
                            gstin=(gst[:20] if gst else None),
                            pan=(pan[:20] if pan else None),
                            state=(state[:100] if state else None),
                            country=(country[:100] if country else None),
                            is_active=True,
                        ))
                    l_vendors += 1
                else:
                    # GL/expense/bank/income ledger — skip canonical mapping; raw XML preserved.
                    l_skipped += 1
            except Exception:
                l_errors += 1
                log.exception("Failed ledger")

        # 4. Stock items -> inv_stock_item
        s_inserted = s_skipped = s_errors = 0
        for s in stocks:
            try:
                sname = _ftext(s, "NAME") or s.get("NAME") or ""
                sname = sname.strip()
                if not sname:
                    s_skipped += 1
                    continue
                existing = (await db.execute(
                    select(InvStockItem).where(
                        InvStockItem.org_node_id == node.id,
                        InvStockItem.tally_name == sname,
                    ).limit(1)
                )).scalar_one_or_none()
                if existing is not None:
                    s_skipped += 1
                    continue
                base_unit = _ftext(s, "BASEUNITS") or _ftext(s, "BASEUNIT")
                hsn = _ftext(s, "GSTAPPLICABLEDATE") or _ftext(s, "HSNCODE")
                category = _ftext(s, "CATEGORY")
                stock_group = _ftext(s, "PARENT")
                opening_qty = _famount(s, "OPENINGBALANCE")
                opening_val = _famount(s, "OPENINGVALUE")

                async with db.begin_nested():
                    db.add(InvStockItem(
                        id=uuid.uuid4(),
                        org_node_id=node.id,
                        tally_name=sname[:255],
                        item_name=sname[:255],
                        category=(category[:100] if category else None),
                        stock_group=(stock_group[:255] if stock_group else None),
                        base_unit=(base_unit[:20] if base_unit else None),
                        hsn_code=(hsn[:20] if hsn else None),
                        opening_balance=_dec(opening_qty),
                        opening_value=_dec(opening_val),
                        is_synced=True,
                        is_active=True,
                        last_synced_from_tally=datetime.now(),
                    ))
                s_inserted += 1
            except Exception:
                s_errors += 1
                log.exception("Failed stock item")

        await db.commit()
        log.info(
            "Done. Vouchers: ins=%d skip=%d err=%d | Ledgers: contacts=%d vendors=%d skip=%d err=%d | Stock: ins=%d skip=%d err=%d",
            v_inserted, v_skipped, v_errors,
            l_contacts, l_vendors, l_skipped, l_errors,
            s_inserted, s_skipped, s_errors,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--xml", required=True, help="Path inside container, e.g. /app/tally_imports/rmcpl_2425.xml")
    p.add_argument("--company", required=True, help="Tally company key, e.g. RMCPL_2425")
    args = p.parse_args()
    asyncio.run(ingest(args.xml, args.company))


if __name__ == "__main__":
    main()
