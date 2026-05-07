"""
Independent diagnostic: scan a Tally Day Book XML file end-to-end and report
total <VOUCHER> count, min/max DATE, and per-month distribution.

Bypasses the ingester entirely. Use it to confirm whether the source XML
really contains the date range we think it does, or whether the ingester
stopped early.

Usage:
    docker compose exec backend python scripts/tally_xml_dates_scan.py \\
        --xml /app/tally_imports/RMCPL_2425_daybook.xml
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path


def detect_encoding(path: Path) -> str:
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith(b"\xff\xfe"):
        return "utf-16-le"
    if head.startswith(b"\xfe\xff"):
        return "utf-16-be"
    return "utf-8"


def scan(xml_path: Path) -> None:
    enc = detect_encoding(xml_path)
    size = xml_path.stat().st_size
    print(f"File:     {xml_path}")
    print(f"Bytes:    {size:,}")
    print(f"Encoding: {enc}")

    voucher_open_re = re.compile(r"<VOUCHER\b[^>]*>")
    # Voucher's primary transaction date (DATE attribute on <VOUCHER ...> tag) — authoritative
    voucher_date_attr_re = re.compile(r'<VOUCHER\b[^>]*\bDATE="(\d{8})"')
    # Any <DATE>YYYYMMDD</DATE> inside the body — includes embedded bill refs, allocations, etc
    inner_date_re = re.compile(r"<DATE>(\d{8})</DATE>")

    voucher_count = 0
    voucher_date_count = 0
    inner_date_count = 0
    voucher_months: Counter[str] = Counter()
    inner_months: Counter[str] = Counter()
    min_date = None
    max_date = None
    bytes_read = 0
    last_progress_pct = -1

    chunk_bytes = 4 * 1024 * 1024  # 4 MB chunks
    leftover = ""

    with open(xml_path, "r", encoding=enc, errors="replace") as f:
        while True:
            chunk = f.read(chunk_bytes)
            if not chunk:
                break
            bytes_read += len(chunk.encode(enc, errors="replace"))
            buf = leftover + chunk
            tail_keep = 256
            scan_part = buf[:-tail_keep] if len(buf) > tail_keep else buf
            leftover = buf[-tail_keep:] if len(buf) > tail_keep else ""

            voucher_count += len(voucher_open_re.findall(scan_part))

            for m in voucher_date_attr_re.finditer(scan_part):
                d = m.group(1)
                voucher_date_count += 1
                voucher_months[d[:6]] += 1
                if min_date is None or d < min_date:
                    min_date = d
                if max_date is None or d > max_date:
                    max_date = d

            for m in inner_date_re.finditer(scan_part):
                d = m.group(1)
                inner_date_count += 1
                inner_months[d[:6]] += 1

            pct = int(bytes_read * 100 / size)
            if pct >= last_progress_pct + 5:
                print(f"  ...{pct}%  vouchers={voucher_count:,}  voucher_dates={voucher_date_count:,}  inner_dates={inner_date_count:,}", flush=True)
                last_progress_pct = pct

    if leftover:
        voucher_count += len(voucher_open_re.findall(leftover))
        for m in voucher_date_attr_re.finditer(leftover):
            d = m.group(1)
            voucher_date_count += 1
            voucher_months[d[:6]] += 1
            if min_date is None or d < min_date:
                min_date = d
            if max_date is None or d > max_date:
                max_date = d
        for m in inner_date_re.finditer(leftover):
            d = m.group(1)
            inner_date_count += 1
            inner_months[d[:6]] += 1

    print()
    print("=" * 60)
    print("RESULTS  (voucher transaction dates only — DATE= attribute on <VOUCHER>)")
    print("=" * 60)
    print(f"Total <VOUCHER ...> open tags:       {voucher_count:,}")
    print(f"Voucher transaction dates extracted: {voucher_date_count:,}")
    print(f"Inner <DATE> refs (bill allocations etc, ignored): {inner_date_count:,}")
    print(f"Min voucher transaction date:        {min_date}")
    print(f"Max voucher transaction date:        {max_date}")
    print()
    print("Per-month distribution of voucher transaction dates:")
    for month in sorted(voucher_months):
        cnt = voucher_months[month]
        bar = "#" * min(60, cnt // 50 + 1)
        print(f"  {month}: {cnt:>8,}  {bar}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", required=True, help="Path inside container, e.g. /app/tally_imports/RMCPL_2425_daybook.xml")
    args = ap.parse_args()
    p = Path(args.xml)
    if not p.exists():
        print(f"NOT FOUND: {p}", file=sys.stderr)
        sys.exit(1)
    scan(p)
