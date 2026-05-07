"""
Clean Tally XML files (strip illegal control-char entities Tally emits)
and show a quick summary + sample vouchers for each company.

Usage:
    python3 clean_and_inspect.py
"""

import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path("/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/Tally DataDump")
COMPANIES = ["cetl", "rmcpl", "scpl"]
CLEAN_DIR_NAME = "_clean"

# Numeric entity refs for illegal XML 1.0 control chars
ILLEGAL_REF = re.compile(r"&#(1?[0-9]|3[01]);")
# Raw control bytes (< 32 except tab/LF/CR)
RAW_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

def _replace_ref(match: re.Match) -> str:
    n = int(match.group(1))
    return match.group(0) if n in (9, 10, 13) else ""

def clean_xml(text: str) -> str:
    text = ILLEGAL_REF.sub(_replace_ref, text)
    text = RAW_CTRL.sub("", text)
    return text

def summarize_vouchers(root: ET.Element, label: str) -> None:
    vouchers = root.findall(".//VOUCHER")
    print(f"  {label:24s}  {len(vouchers):5d} vouchers")
    for v in vouchers[:5]:
        vtype = v.get("VCHTYPE", "?")
        date = v.findtext("DATE", "?")
        vnum = v.findtext("VOUCHERNUMBER", "") or "-"
        party = v.findtext("PARTYLEDGERNAME", "") or "-"
        narr = (v.findtext("NARRATION", "") or "").strip().replace("\n", " ")[:50]
        amt = ""
        for entry in v.findall(".//ALLLEDGERENTRIES.LIST"):
            a = entry.findtext("AMOUNT")
            if a:
                amt = a
                break
        print(f"    {date}  {vtype:12s}  {vnum:10s}  {party[:25]:25s}  {amt:>14s}  {narr}")

def summarize_display_report(root: ET.Element, label: str) -> None:
    """For trial_balance, sales_register, stock_summary etc. which use DSPACCNAME/DSPACCINFO."""
    names = root.findall(".//DSPACCNAME/DSPDISPNAME")
    periods = root.findall(".//DSPPERIOD")
    rows = max(len(names), len(periods))
    print(f"  {label:24s}  {rows:5d} rows")

    # Trial balance / stock summary style (named accounts with amounts)
    name_els = root.findall(".//DSPACCNAME")
    info_els = root.findall(".//DSPACCINFO") + root.findall(".//DSPSTKINFO")
    for i, n in enumerate(name_els[:8]):
        disp = n.findtext("DSPDISPNAME", "").strip()
        if not disp:
            continue
        info = info_els[i] if i < len(info_els) else None
        dr = cr = qty = ""
        if info is not None:
            dr = (info.findtext(".//DSPCLDRAMTA") or "").strip()
            cr = (info.findtext(".//DSPCLCRAMTA") or "").strip()
            qty = (info.findtext(".//DSPCLQTY") or "").strip()
        extras = []
        if dr: extras.append(f"Dr {dr}")
        if cr: extras.append(f"Cr {cr}")
        if qty: extras.append(f"Qty {qty}")
        print(f"    {disp[:40]:40s}  {' | '.join(extras)}")

def summarize(company: str, xml_path: Path, out_dir: Path) -> None:
    if not xml_path.exists():
        print(f"  [skip] {xml_path.name} not found")
        return

    raw = xml_path.read_text(encoding="utf-8", errors="replace")
    cleaned = clean_xml(raw)

    out_file = out_dir / xml_path.name
    out_file.write_text(cleaned, encoding="utf-8")

    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError as e:
        print(f"  [parse-fail] {xml_path.name}: {e}")
        return

    # Detect report type by looking for VOUCHER tags vs DSP* tags
    if root.find(".//VOUCHER") is not None:
        summarize_vouchers(root, xml_path.name)
    else:
        summarize_display_report(root, xml_path.name)

def main() -> None:
    for co in COMPANIES:
        co_dir = BASE / co
        clean_dir = co_dir / CLEAN_DIR_NAME
        clean_dir.mkdir(exist_ok=True)

        print(f"\n=== {co.upper()} ===")
        for xml_name in [
            "day_book.xml",
            "sales_register.xml",
            "purchase_register.xml",
            "receipts_register.xml",
            "trial_balance.xml",
            "stock_summary.xml",
        ]:
            summarize(co, co_dir / xml_name, clean_dir)

        print(f"  cleaned copies -> {clean_dir}")

if __name__ == "__main__":
    main()
