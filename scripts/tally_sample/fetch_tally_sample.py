"""
Tally small-sample downloader.

Fetches a curated, small slice of data from a Tally Prime XML endpoint:
  - List of companies
  - Ledger master (all ledgers, usually small)
  - Stock item master
  - Group master
  - Trial balance snapshot (as of TO_DATE)
  - Day book (vouchers) for the configured date range

Each report is saved as XML under ./out/<company_slug>/<report>.xml

Usage:
  python3 fetch_tally_sample.py \
      --host 203.115.112.60 --port 19097 \
      --company "RMCPL" \
      --from 20260301 --to 20260331

Dates are in YYYYMMDD format (Tally's native format).
"""

import argparse
import os
import re
import sys
from pathlib import Path
from urllib import request, error

# Reports to fetch. (report_name, filename, needs_date_range)
REPORTS = [
    ("List of Companies",   "companies.xml",      False),
    ("List of Groups",      "groups.xml",         False),
    ("List of Ledgers",     "ledgers.xml",        False),
    ("List of Stock Items", "stock_items.xml",    False),
    ("Trial Balance",       "trial_balance.xml",  True),
    ("Day Book",            "day_book.xml",       True),
    ("Sales Register",      "sales_register.xml", True),
    ("Purchase Register",   "purchase_register.xml", True),
]


def build_envelope(report_name: str, company: str, date_from: str | None, date_to: str | None) -> str:
    """Build a Tally XML export request envelope."""
    svcompany = f"<SVCURRENTCOMPANY>{company}</SVCURRENTCOMPANY>" if company else ""
    date_block = ""
    if date_from and date_to:
        date_block = f"<SVFROMDATE>{date_from}</SVFROMDATE><SVTODATE>{date_to}</SVTODATE>"

    return f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>{report_name}</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
        {svcompany}
        {date_block}
      </STATICVARIABLES>
    </DESC>
  </BODY>
</ENVELOPE>"""


def post_tally(host: str, port: int, payload: str, timeout: int = 60) -> bytes:
    url = f"http://{host}:{port}"
    req = request.Request(
        url,
        data=payload.encode("utf-8"),
        headers={"Content-Type": "text/xml; charset=utf-8"},
        method="POST",
    )
    with request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def slugify(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_") or "default"


def main() -> int:
    parser = argparse.ArgumentParser(description="Download a small Tally sample.")
    parser.add_argument("--host", required=True, help="Tally server host/IP")
    parser.add_argument("--port", type=int, default=9000, help="Tally XML port (default 9000)")
    parser.add_argument("--company", default="", help="Company name as shown in Tally. Empty = active company")
    parser.add_argument("--from", dest="date_from", default="", help="YYYYMMDD")
    parser.add_argument("--to", dest="date_to", default="", help="YYYYMMDD")
    parser.add_argument("--out", default="out", help="Output folder")
    args = parser.parse_args()

    out_dir = Path(args.out) / slugify(args.company or "default")
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Target: http://{args.host}:{args.port}")
    print(f"Company: {args.company or '(active)'}")
    print(f"Date range: {args.date_from or '-'} -> {args.date_to or '-'}")
    print(f"Output: {out_dir.resolve()}")
    print()

    ok, fail = 0, 0
    for report_name, filename, needs_dates in REPORTS:
        df = args.date_from if needs_dates else None
        dt = args.date_to if needs_dates else None
        if needs_dates and (not df or not dt):
            print(f"SKIP {report_name}: needs --from/--to")
            continue

        payload = build_envelope(report_name, args.company, df, dt)
        try:
            body = post_tally(args.host, args.port, payload)
            out_file = out_dir / filename
            out_file.write_bytes(body)
            size_kb = len(body) / 1024
            print(f"OK   {report_name:22s}  {size_kb:>8.1f} KB  -> {out_file}")
            ok += 1
        except error.URLError as e:
            print(f"FAIL {report_name:22s}  {e}")
            fail += 1
        except Exception as e:
            print(f"FAIL {report_name:22s}  {e}")
            fail += 1

    print()
    print(f"Done. {ok} ok, {fail} fail.")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
