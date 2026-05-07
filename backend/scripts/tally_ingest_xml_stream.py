"""
Streaming ingester for large Tally Day Book XML exports (UTF-16, hundreds of MB).

Processes VOUCHER elements one at a time without loading the full XML tree into
memory. Use this for the closed-book FY24-25 daybook exports — they're too large
for the original tally_ingest_xml.py which builds the full ElementTree.

Usage (inside backend container):
  python scripts/tally_ingest_xml_stream.py \
      --xml /app/tally_imports/RMCPL_2425_daybook.xml \
      --company RMCPL_2425

What it does:
  - Decodes UTF-16-LE/BE with BOM detection.
  - Strips Tally's illegal control chars (raw + numeric refs) before feeding parser.
  - Streams the file in 4 MB chunks via XMLPullParser; processes VOUCHER on `end`.
  - For each VOUCHER: dedup on tally_master_id, then create ops_invoice + tally_link
    with full XML payload (including ALLINVENTORYENTRIES.LIST, LEDGERENTRIES.LIST)
    serialized to the voucher_data JSONB column.
  - Commits in 500-voucher batches so memory stays bounded.
  - Idempotent — re-runs skip what's already there.
"""
from __future__ import annotations

import argparse
import asyncio
import codecs
import logging
import re
import sys
import uuid
import xml.etree.ElementTree as ET
from datetime import date, datetime
from decimal import Decimal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tally_ingest_xml_stream")


_ILLEGAL_RAW = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")
_ILLEGAL_REF = re.compile(r"&#(?:[0-8]|1[12]|1[4-9]|2[0-9]|3[01]);")


def _clean(s: str) -> str:
    return _ILLEGAL_RAW.sub("", _ILLEGAL_REF.sub("", s))


def _decode_stream(path: str):
    """Yield UTF-8 byte chunks from a Tally XML file (BOM-aware)."""
    with open(path, "rb") as f:
        head = f.read(4)
        if head.startswith(b"\xff\xfe"):
            encoding = "utf-16-le"; f.seek(2)
        elif head.startswith(b"\xfe\xff"):
            encoding = "utf-16-be"; f.seek(2)
        elif head.startswith(b"\xef\xbb\xbf"):
            encoding = "utf-8"; f.seek(3)
        else:
            sample = head + f.read(1024)
            zero_ratio = sample.count(b"\x00") / max(1, len(sample))
            encoding = "utf-16-le" if zero_ratio > 0.3 else "utf-8"
            f.seek(0)
        log.info("Detected encoding: %s", encoding)

        decoder = codecs.getincrementaldecoder(encoding)()
        while True:
            chunk = f.read(1 << 22)  # 4 MB
            if not chunk:
                tail = decoder.decode(b"", final=True)
                if tail:
                    yield _clean(tail).encode("utf-8")
                return
            text = decoder.decode(chunk)
            yield _clean(text).encode("utf-8")


def _ftext(elem, tag: str) -> str:
    v = elem.findtext(tag)
    return (v or "").strip()


def _pdate_yyyymmdd(s):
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


def _dec(v) -> Decimal:
    try:
        return Decimal(str(v if v is not None else 0))
    except Exception:
        return Decimal(0)


def _voucher_to_payload(v: ET.Element) -> dict:
    """Serialize a VOUCHER element + all its children to a JSON-able dict.
    Preserves inventory entries, ledger entries, bill references."""
    def to_dict(el):
        d = {"_tag": el.tag}
        if el.attrib:
            d["_attrib"] = dict(el.attrib)
        if el.text and el.text.strip():
            d["_text"] = el.text.strip()
        children = list(el)
        if children:
            d["_children"] = [to_dict(c) for c in children]
        return d
    return to_dict(v)


async def ingest(xml_path: str, company_key: str) -> None:
    from sqlalchemy import select

    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.core.models.tally_xml import TallyLink, TallyXmlExport
    from app.modules.operations.models import OpsInvoice

    log.info("Streaming %s as %s", xml_path, company_key)

    async with async_session() as db:
        # Resolve org_node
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
            sys.exit(2)
        log.info("Tagging for org_node %s (%s)", node.name, node.id)

        # Stamp the file in tally_xml_export (no raw_xml — too big to store)
        import os
        export = TallyXmlExport(
            id=uuid.uuid4(),
            org_node_id=node.id,
            report_type="day_book_stream",
            export_date=date.today(),
            source_filename=os.path.basename(xml_path),
            payload={"streamed": True},
        )
        db.add(export)
        await db.flush()
        export_id = export.id

        # Stream parse
        parser = ET.XMLPullParser(events=("end",))
        v_ins = v_skip = v_err = 0
        seen = 0
        BATCH = 500

        for chunk in _decode_stream(xml_path):
            parser.feed(chunk)
            for ev, elem in parser.read_events():
                if elem.tag != "VOUCHER":
                    if elem.tag in ("LEDGER", "STOCKITEM", "GROUP"):
                        # Free memory for masters we're not handling here.
                        elem.clear()
                    continue
                seen += 1
                try:
                    mid = _ftext(elem, "MASTERID")
                    if not mid:
                        v_skip += 1
                        elem.clear()
                        continue

                    existing = (await db.execute(
                        select(TallyLink.id).where(
                            TallyLink.tally_master_id == mid,
                            TallyLink.org_node_id == node.id,
                        ).limit(1)
                    )).scalar_one_or_none()
                    if existing is not None:
                        v_skip += 1
                        elem.clear()
                        continue

                    vtype = _ftext(elem, "VOUCHERTYPENAME")
                    vnum = _ftext(elem, "VOUCHERNUMBER")
                    vdate = _pdate_yyyymmdd(_ftext(elem, "DATE"))
                    amt = _famount(elem)
                    party = _ftext(elem, "PARTYLEDGERNAME")
                    narration = _ftext(elem, "NARRATION")
                    reference = _ftext(elem, "REFERENCE")
                    alter_id = int((_ftext(elem, "ALTERID") or "0") or 0)
                    is_cancelled = _ftext(elem, "ISCANCELLED").lower() in ("yes", "true", "1")

                    payload = _voucher_to_payload(elem)

                    async with db.begin_nested():
                        inv = OpsInvoice(
                            id=uuid.uuid4(), org_node_id=node.id,
                            dispatch_advice_id=None,
                            invoice_number=(vnum or f"TALLY-{mid[:12]}"),
                            invoice_date=vdate or date.today(),
                            total_amount=_dec(amt),
                            status="cancelled" if is_cancelled else "active",
                            in_tally=True, created_from_tally=True,
                        )
                        db.add(inv); await db.flush()
                        db.add(TallyLink(
                            id=uuid.uuid4(), org_node_id=node.id,
                            tally_export_id=export_id,
                            arechs_table="ops_invoice", arechs_id=inv.id,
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
                            voucher_data=payload,
                            match_method="tally_xml_stream",
                            match_confidence="low",
                        ))
                    v_ins += 1
                except Exception:
                    v_err += 1
                    log.exception("Voucher %s failed", _ftext(elem, "MASTERID"))
                finally:
                    elem.clear()

                if v_ins and v_ins % BATCH == 0:
                    await db.commit()
                    log.info("Progress: seen=%d ins=%d skip=%d err=%d", seen, v_ins, v_skip, v_err)

        await db.commit()
        log.info("Done. seen=%d ins=%d skip=%d err=%d", seen, v_ins, v_skip, v_err)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--xml", required=True)
    p.add_argument("--company", required=True)
    args = p.parse_args()
    asyncio.run(ingest(args.xml, args.company))


if __name__ == "__main__":
    main()
