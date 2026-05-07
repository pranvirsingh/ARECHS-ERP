"""
Tally Bridge — Real-Time REST API
===================================
FastAPI service that pulls live data from TallyPrime and serves it as JSON.

Run:  uvicorn main:app --host 0.0.0.0 --port 9090 --reload
Docs: http://localhost:9090/docs  (auto-generated Swagger UI)

Read endpoints pull live data. Write endpoints push vouchers/masters into Tally.
"""

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from datetime import date, datetime, timedelta
from typing import Optional, List, Dict, Any
import asyncio
import logging

from tally_client import TallyClient
from config import COMPANIES, DEFAULT_COMPANY, SYNC_INTERVAL

# ================================================================
# App setup
# ================================================================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("tally_bridge")

app = FastAPI(
    title="Tally Bridge API",
    description="Real-time REST API for TallyPrime data. Read-only — never modifies Tally.",
    version="1.0.0",
)

# Allow any frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

tally = TallyClient()

# In-memory cache for frequently accessed data
cache: Dict[str, Any] = {}
cache_timestamps: Dict[str, datetime] = {}
CACHE_TTL = 60  # seconds


def get_cached(key: str):
    """Return cached data if still fresh"""
    if key in cache and key in cache_timestamps:
        age = (datetime.now() - cache_timestamps[key]).total_seconds()
        if age < CACHE_TTL:
            return cache[key]
    return None


def set_cache(key: str, data: Any):
    """Store data in cache"""
    cache[key] = data
    cache_timestamps[key] = datetime.now()


def resolve_company(company: Optional[str]) -> str:
    """Resolve company param to key"""
    if company is None:
        return DEFAULT_COMPANY
    company = company.upper()
    if company in COMPANIES:
        return company
    # Try partial match
    for key in COMPANIES:
        if key in company or company in key:
            return key
    raise HTTPException(
        status_code=400,
        detail=f"Unknown company '{company}'. Available: {list(COMPANIES.keys())}",
    )


# ================================================================
# Health & Meta
# ================================================================

@app.get("/", tags=["Meta"])
async def root():
    return {
        "service": "Tally Bridge API",
        "version": "1.0.0",
        "docs": "/docs",
        "companies": COMPANIES,
        "status": "running",
    }


@app.get("/health", tags=["Meta"])
async def health():
    """Check if Tally server is reachable"""
    return tally.health_check()


@app.get("/active-company", tags=["Meta"])
async def active_company():
    """Return the name of Tally's currently-active (gateway-foreground) company.

    Approach: ask Tally for Day Book for a tiny date window (today only) WITHOUT
    specifying SVCURRENTCOMPANY. Tally uses the active gateway company by
    default and echoes its name in a <SVCURRENTCOMPANY> tag at the top of the
    response. We need a BODY/DESC block for Tally to emit the echo at all
    (header-only requests fail with 'DESC not found').
    """
    import urllib.request
    import re
    from datetime import date as _d
    from config import TALLY_URL

    # Jan 1 2025 — falls inside FY24-25 books AND inside FY25-26 typical
    # 'wide' current period (1-Jan-24 to 31-Mar-27). Today's date is outside
    # FY24-25 books and produces an empty response with no SVCURRENTCOMPANY echo.
    xml_body = (
        "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST>"
        "<TYPE>Data</TYPE><ID>Day Book</ID></HEADER>"
        "<BODY><DESC><STATICVARIABLES>"
        "<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>"
        "<SVFROMDATE>20250101</SVFROMDATE><SVTODATE>20250101</SVTODATE>"
        "</STATICVARIABLES></DESC></BODY></ENVELOPE>"
    )
    try:
        from tally_client import tally_post
        raw_bytes = tally_post(TALLY_URL, xml_body, timeout=15)
        if raw_bytes.startswith(b"\xff\xfe"):
            raw = raw_bytes.decode("utf-16-le", errors="replace")
        elif raw_bytes.startswith(b"\xfe\xff"):
            raw = raw_bytes.decode("utf-16-be", errors="replace")
        else:
            raw = raw_bytes.decode("utf-8", errors="replace")
        raw = raw.lstrip("﻿").strip()
        m = re.search(r"<SVCURRENTCOMPANY>([^<]+)</SVCURRENTCOMPANY>", raw)
        active = (m.group(1).strip() if m else "")
        return {
            "active_company": active,
            "response_bytes": len(raw_bytes),
            "head_hex": raw_bytes[:32].hex(),
            "response_head": raw[:500],
        }
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


@app.get("/diag/voucher-count", tags=["Meta"])
async def diag_voucher_count(
    company: str = Query("RMCPL_2526"),
    from_date: str = Query(..., description="YYYY-MM-DD"),
    to_date: str = Query(..., description="YYYY-MM-DD"),
    debug: int = Query(0, description="1 = include raw envelope + raw Tally response"),
):
    """Aggregate voucher count per date in [from_date, to_date].

    Use this to validate bridge completeness: compare per-day count here
    against Tally's own Day Book footer count for the same date. If they
    match, the bridge is seeing every voucher Tally has. Reference:
    dhananjay1405 generateVoucherDatewiseCount in tally_db_loader_src_tally.mts:1450.

    debug=1 returns the raw envelope sent + raw Tally response head/tail
    so we can inspect why parsing returns zero (element-name mismatch,
    wrong response shape, etc.).
    """
    from datetime import datetime as _dt
    try:
        fd = _dt.strptime(from_date, "%Y-%m-%d").date()
        td = _dt.strptime(to_date, "%Y-%m-%d").date()
    except ValueError as e:
        return {"error": f"date parse: {e}"}

    co = resolve_company(company)

    if debug:
        # Single source of truth: same envelope/parser the production code uses.
        # No envelope drift between diag and real path.
        return tally.get_voucher_date_counts_debug(co, fd, td)

    counts = tally.get_voucher_date_counts(co, fd, td)
    return {
        "company": co,
        "from_date": from_date,
        "to_date": to_date,
        "active_days": len(counts),
        "total_vouchers": sum(c for _, c in counts),
        "by_date": [{"date": d.isoformat(), "count": c} for d, c in counts],
    }


@app.get("/diag/switch", tags=["Meta"])
async def diag_switch(company: str = Query("RMCPL_2526")):
    """Test the ChangeCurrentCompany TDL action in isolation.

    Switches Tally's gateway-active company to the named one. This works on
    Windows Server where <SVCURRENTCOMPANY> inside a data envelope sometimes
    fails ('Could not set SVCurrentCompany to X'). Reference: dhananjay1405
    tally-database-loader, setTallyTargetCompany() in src/tally.mts:896.
    """
    from config import COMPANIES
    full = COMPANIES.get(company, company)
    result = tally.set_active_company(full)
    return {
        "company_key": company,
        "company_full": full,
        "switch_ok": result.get("ok"),
        "tally_response_head": result.get("raw") or result.get("error"),
    }


@app.get("/diag/raw", tags=["Meta"])
async def diag_raw(
    company: str = Query("RMCPL_2526"),
    from_date: str = Query("20240401"),
    to_date: str = Query("20250331"),
):
    """Probe the proven export envelope (custom REPORT/FORM/PART/LINE/FIELD
    wrapping <COLLECTION><TYPE>Voucher</TYPE>) — returns response stats so we
    can see exactly what Tally is delivering."""
    import xml.etree.ElementTree as ET
    from config import COMPANIES, TALLY_URL
    from tally_client import (
        tally_post, decode_tally_bytes, build_export_envelope,
        VOUCHER_FIELDS, VOUCHER_FETCH,
    )

    company_full = COMPANIES.get(company, company).replace("&", "&amp;")
    xml_body = build_export_envelope(
        "Voucher",
        VOUCHER_FIELDS,
        fetch_list=VOUCHER_FETCH,
        filters=["NOT $IsOptional"],
        company=company_full,
        from_date=from_date,
        to_date=to_date,
        row_tag="ROW",
    )
    try:
        raw_bytes = tally_post(TALLY_URL, xml_body, timeout=60)
        head_hex = raw_bytes[:32].hex()
        if raw_bytes.startswith(b"\xff\xfe"):
            encoding_used = "utf-16-le"
        elif raw_bytes.startswith(b"\xfe\xff"):
            encoding_used = "utf-16-be"
        else:
            encoding_used = "utf-8"
        text = decode_tally_bytes(raw_bytes)
        row_count = -1
        unique_dates: list = []
        unique_types: list = []
        parse_err = None
        try:
            root = ET.fromstring(text)
            rows = list(root.iter("ROW"))
            row_count = len(rows)
            unique_dates = sorted({(r.findtext("DATE") or "").strip() for r in rows} - {""})[:10]
            unique_types = sorted({(r.findtext("TYPE") or "").strip() for r in rows} - {""})[:20]
        except Exception as pe:
            parse_err = f"{type(pe).__name__}: {pe}"
        return {
            "tally_url": TALLY_URL,
            "company_key": company,
            "company_full": company_full,
            "xml_sent_bytes": len(xml_body),
            "xml_sent_head": xml_body[:300],
            "response_bytes": len(raw_bytes),
            "encoding_used": encoding_used,
            "head_hex": head_hex,
            "response_head": text[:500],
            "response_tail": text[-200:] if len(text) > 200 else "",
            "row_count": row_count,
            "unique_dates_sample": unique_dates,
            "unique_voucher_types": unique_types,
            "parse_error": parse_err,
        }
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


@app.get("/pull", tags=["Pull"])
async def list_pull_tables():
    """List all YAML-config tables available via /pull/{table_name}.

    Reads tally_export_config.json (ported from dhananjay1405/tally-database-loader).
    Covers 19 master + 13 transaction tables = 32 total. Includes line-level
    data: trn_accounting (Voucher.AllLedgerEntries — debit/credit per line),
    trn_inventory (Voucher.AllInventoryEntries — item/qty/rate per line), etc.
    """
    from tally_client import list_export_tables
    tables = list_export_tables()
    return {
        "total": len(tables),
        "by_section": {
            "master": [t for t in tables if t["section"] == "master"],
            "transaction": [t for t in tables if t["section"] == "transaction"],
        },
    }


@app.get("/pull/{table_name}", tags=["Pull"])
async def pull_table(
    table_name: str,
    company: str = Query("RMCPL_2526"),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD, optional"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD, optional"),
):
    """Pull all rows of a YAML-config table from Tally.

    Master tables (mst_*) typically don't need from/to. Transaction tables
    (trn_*) respect SVFROMDATE/SVTODATE. Reference: dhananjay tally.mts:980-1080.
    """
    from datetime import datetime as _dt
    from tally_client import load_export_config
    cfg = load_export_config()
    if table_name not in cfg:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown table '{table_name}'. {len(cfg)} tables in config; see /pull"
        )
    co = resolve_company(company)
    fd = _dt.strptime(from_date, "%Y-%m-%d").date() if from_date else None
    td = _dt.strptime(to_date, "%Y-%m-%d").date() if to_date else None
    rows = tally.pull_table(table_name, co, fd, td)
    return {
        "table_name": table_name,
        "section": cfg[table_name]["section"],
        "collection": cfg[table_name]["collection"],
        "nature": cfg[table_name]["nature"],
        "company": co,
        "from_date": from_date,
        "to_date": to_date,
        "total": len(rows),
        "rows": rows,
    }


@app.get("/diag/pull/{table_name}", tags=["Meta"])
async def diag_pull(
    table_name: str,
    company: str = Query("RMCPL_2526"),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD, optional"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD, optional"),
):
    """Pull table with debug info — raw envelope sent + raw Tally response head/tail.

    Use to inspect why parsing returns 0 rows for a specific YAML table
    (element-name mismatch, wrong response shape, etc.). Same envelope as
    the production /pull/{table_name} path — single source of truth.
    """
    from datetime import datetime as _dt
    co = resolve_company(company)
    fd = _dt.strptime(from_date, "%Y-%m-%d").date() if from_date else None
    td = _dt.strptime(to_date, "%Y-%m-%d").date() if to_date else None
    return tally.pull_table_debug(table_name, co, fd, td)


@app.get("/companies", tags=["Meta"])
async def list_companies():
    """List all configured Tally companies"""
    return {
        "companies": [
            {"key": k, "tally_name": v} for k, v in COMPANIES.items()
        ]
    }


@app.get("/company/{company}/info", tags=["Company"])
async def company_info(company: str):
    """Get company summary — ledger count, stock items, vouchers, etc."""
    co = resolve_company(company)
    cache_key = f"info_{co}"
    cached = get_cached(cache_key)
    if cached:
        return cached

    data = tally.get_company_info(co)
    if "error" in data:
        raise HTTPException(status_code=503, detail=data["error"])

    set_cache(cache_key, data)
    return data


# ================================================================
# Ledgers (Customers, Vendors, All accounts)
# ================================================================

@app.get("/ledgers", tags=["Ledgers"])
async def get_ledgers(
    company: Optional[str] = Query(None, description="RMCPL, SCPL, or RMCPCPL"),
    group: Optional[str] = Query(None, description="Filter by group (e.g., 'Sundry Debtors')"),
):
    """Get all ledgers — customers, vendors, banks, expenses, everything"""
    co = resolve_company(company)
    ledgers = tally.get_ledgers(co, group or "")

    # Group summary
    groups = {}
    for l in ledgers:
        g = l["group"] or "Ungrouped"
        groups[g] = groups.get(g, 0) + 1

    return {
        "company": co,
        "total": len(ledgers),
        "groups_summary": groups,
        "ledgers": ledgers,
    }


@app.get("/customers", tags=["Ledgers"])
async def get_customers(
    company: Optional[str] = Query(None),
):
    """Get customer ledgers (Sundry Debtors) with balances"""
    co = resolve_company(company)
    customers = tally.get_customers(co)

    total_outstanding = sum(c["closing_balance"] for c in customers)
    return {
        "company": co,
        "total_customers": len(customers),
        "total_outstanding": round(total_outstanding, 2),
        "customers": sorted(customers, key=lambda x: abs(x["closing_balance"]), reverse=True),
    }


@app.get("/vendors", tags=["Ledgers"])
async def get_vendors(
    company: Optional[str] = Query(None),
):
    """Get vendor ledgers (Sundry Creditors) with balances"""
    co = resolve_company(company)
    vendors = tally.get_vendors(co)

    total_payable = sum(v["closing_balance"] for v in vendors)
    return {
        "company": co,
        "total_vendors": len(vendors),
        "total_payable": round(total_payable, 2),
        "vendors": sorted(vendors, key=lambda x: abs(x["closing_balance"]), reverse=True),
    }


# ================================================================
# Vouchers (Transactions — the real-time feed)
# ================================================================

@app.get("/vouchers/today", tags=["Vouchers"])
async def today_vouchers(
    company: Optional[str] = Query(None),
):
    """Real-time: all vouchers entered today"""
    co = resolve_company(company)
    vouchers = tally.get_today_vouchers(co)

    total_amount = sum(abs(v["amount"]) for v in vouchers)
    by_type = {}
    for v in vouchers:
        t = v["type"] or "Other"
        by_type[t] = by_type.get(t, 0) + 1

    return {
        "company": co,
        "date": date.today().isoformat(),
        "total_transactions": len(vouchers),
        "total_amount": round(total_amount, 2),
        "by_type": by_type,
        "vouchers": vouchers,
    }


@app.get("/vouchers/recent", tags=["Vouchers"])
async def recent_vouchers(
    company: Optional[str] = Query(None),
    days: int = Query(7, description="Number of days to look back"),
):
    """Vouchers from the last N days"""
    co = resolve_company(company)
    vouchers = tally.get_recent_vouchers(co, days)

    return {
        "company": co,
        "from_date": (date.today() - timedelta(days=days)).isoformat(),
        "to_date": date.today().isoformat(),
        "total": len(vouchers),
        "vouchers": vouchers,
    }


@app.get("/vouchers", tags=["Vouchers"])
async def get_vouchers(
    company: Optional[str] = Query(None),
    type: Optional[str] = Query(None, description="Sales, Purchase, Receipt, Payment, Journal, Contra"),
    from_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    to_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
):
    """
    Get vouchers with filters.
    Example: /vouchers?company=RMCPL&type=Sales&from_date=2026-04-01&to_date=2026-04-07
    """
    co = resolve_company(company)
    vouchers = tally.get_vouchers(co, type or "", from_date, to_date)

    total_amount = sum(abs(v["amount"]) for v in vouchers)
    return {
        "company": co,
        "filters": {"type": type, "from_date": str(from_date), "to_date": str(to_date)},
        "total": len(vouchers),
        "total_amount": round(total_amount, 2),
        "vouchers": vouchers,
    }


@app.get("/vouchers/delta", tags=["Vouchers"])
async def vouchers_delta(
    company: Optional[str] = Query(None),
    voucher_type: str = Query("", description="Empty = all types. Or: Sales, Purchase, Receipt, Payment, Journal, Contra, Debit Note, Credit Note"),
    since_alter_id: int = Query(0, description="Return vouchers AFTER (alter_id, master_id) cursor"),
    since_master_id: int = Query(0, description="Master-id tiebreaker for the cursor (paginates within an alter_id bucket)"),
    limit: int = Query(500, le=2000),
):
    """Incremental delta pull. Cursor is lexicographic (alter_id, master_id).
    voucher_type='' returns ALL kinds. See tally_client.get_vouchers_delta for
    why two cursors are needed (alter_id=0 = never-modified vouchers)."""
    co = resolve_company(company)
    vouchers = tally.get_vouchers_delta(
        co, voucher_type, since_alter_id, limit, since_master_id=since_master_id,
    )

    def mid_int(v):
        try:
            return int(v.get("master_id", "0"))
        except (ValueError, TypeError):
            return 0

    return {
        "company": co,
        "voucher_type": voucher_type or "ALL",
        "since_alter_id": since_alter_id,
        "since_master_id": since_master_id,
        "count": len(vouchers),
        "max_alter_id": max((v["alter_id"] for v in vouchers), default=since_alter_id),
        "max_master_id": max((mid_int(v) for v in vouchers), default=since_master_id),
        "vouchers": vouchers,
    }


@app.get("/vouchers/{master_id}/detail", tags=["Vouchers"])
async def voucher_detail(
    master_id: str,
    company: Optional[str] = Query(None),
):
    """Get full voucher detail including inventory + ledger entries"""
    co = resolve_company(company)
    detail = tally.get_voucher_detail(co, master_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Voucher {master_id} not found in {co}")
    return detail


@app.get("/sales", tags=["Vouchers"])
async def get_sales(
    company: Optional[str] = Query(None),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
):
    """Get sales invoices"""
    co = resolve_company(company)
    sales = tally.get_sales(co, from_date, to_date)

    total = sum(abs(v["amount"]) for v in sales)
    return {
        "company": co,
        "total_invoices": len(sales),
        "total_sales_amount": round(total, 2),
        "invoices": sales,
    }


@app.get("/purchases", tags=["Vouchers"])
async def get_purchases(
    company: Optional[str] = Query(None),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
):
    """Get purchase invoices"""
    co = resolve_company(company)
    purchases = tally.get_purchases(co, from_date, to_date)

    total = sum(abs(v["amount"]) for v in purchases)
    return {
        "company": co,
        "total_invoices": len(purchases),
        "total_purchase_amount": round(total, 2),
        "invoices": purchases,
    }


@app.get("/payments", tags=["Vouchers"])
async def get_payments(
    company: Optional[str] = Query(None),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
):
    """Get payment vouchers (money going out)"""
    co = resolve_company(company)
    payments = tally.get_payments(co, from_date, to_date)

    total = sum(abs(v["amount"]) for v in payments)
    return {
        "company": co,
        "total_payments": len(payments),
        "total_amount": round(total, 2),
        "payments": payments,
    }


@app.get("/receipts", tags=["Vouchers"])
async def get_receipts(
    company: Optional[str] = Query(None),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
):
    """Get receipt vouchers (money coming in)"""
    co = resolve_company(company)
    receipts = tally.get_receipts(co, from_date, to_date)

    total = sum(abs(v["amount"]) for v in receipts)
    return {
        "company": co,
        "total_receipts": len(receipts),
        "total_amount": round(total, 2),
        "receipts": receipts,
    }


# ================================================================
# Inventory / Stock
# ================================================================

@app.get("/stock", tags=["Inventory"])
async def get_stock(
    company: Optional[str] = Query(None),
):
    """Get all stock items with closing quantities and values"""
    co = resolve_company(company)
    items = tally.get_stock_items(co)

    total_value = sum(abs(i["closing_value"]) for i in items)
    return {
        "company": co,
        "total_items": len(items),
        "total_stock_value": round(total_value, 2),
        "items": items,
    }


@app.get("/godowns", tags=["Inventory"])
async def get_godowns(
    company: Optional[str] = Query(None),
):
    """Get list of godowns (warehouses/locations)"""
    co = resolve_company(company)
    godowns = tally.get_godowns(co)
    return {"company": co, "total": len(godowns), "godowns": godowns}


# ================================================================
# Financial Summaries
# ================================================================

@app.get("/outstanding/receivables", tags=["Outstanding"])
async def get_receivables(
    company: Optional[str] = Query(None),
):
    """Who owes you money — outstanding receivables"""
    co = resolve_company(company)
    bills = tally.get_outstanding_receivables(co)

    total = sum(abs(b["amount"]) for b in bills)
    return {
        "company": co,
        "total_bills": len(bills),
        "total_receivable": round(total, 2),
        "bills": bills,
    }


@app.get("/outstanding/payables", tags=["Outstanding"])
async def get_payables(
    company: Optional[str] = Query(None),
):
    """Who you owe money to — outstanding payables"""
    co = resolve_company(company)
    bills = tally.get_outstanding_payables(co)

    total = sum(abs(b["amount"]) for b in bills)
    return {
        "company": co,
        "total_bills": len(bills),
        "total_payable": round(total, 2),
        "bills": bills,
    }


@app.get("/trial-balance", tags=["Financial"])
async def get_trial_balance(
    company: Optional[str] = Query(None),
):
    """Trial balance — all ledgers with non-zero balances"""
    co = resolve_company(company)
    tb = tally.get_trial_balance(co)

    total_debit = sum(l["closing_balance"] for l in tb if l["closing_balance"] > 0)
    total_credit = sum(abs(l["closing_balance"]) for l in tb if l["closing_balance"] < 0)

    return {
        "company": co,
        "total_accounts": len(tb),
        "total_debit": round(total_debit, 2),
        "total_credit": round(total_credit, 2),
        "accounts": tb,
    }


@app.get("/cost-centres", tags=["Financial"])
async def get_cost_centres(
    company: Optional[str] = Query(None),
):
    """Get all cost centres"""
    co = resolve_company(company)
    centres = tally.get_cost_centres(co)
    return {"company": co, "total": len(centres), "cost_centres": centres}


# ================================================================
# WRITE ENDPOINTS — Push data into Tally
# ================================================================

from pydantic import BaseModel, Field


class LedgerEntry(BaseModel):
    ledger: str = Field(..., description="Ledger name (must exist in Tally)")
    amount: float = Field(..., description="Positive = debit, Negative = credit")


class InventoryEntry(BaseModel):
    item: str = Field(..., description="Stock item name (must exist in Tally)")
    quantity: float = 0
    rate: float = 0
    amount: float = 0
    godown: str = "Main Location"


class VoucherCreate(BaseModel):
    company: str = Field("RMCPL", description="RMCPL, SCPL, or RMCPCPL")
    voucher_type: str = Field(..., description="Sales, Purchase, Receipt, Payment, Journal, Contra")
    date: str = Field(..., description="YYYYMMDD format")
    party_ledger: str = Field(..., description="Party name (must exist as ledger in Tally)")
    ledger_entries: List[LedgerEntry] = Field(..., description="Debit/credit entries — must balance to zero")
    voucher_number: str = ""
    narration: str = ""
    inventory_entries: Optional[List[InventoryEntry]] = None

    class Config:
        json_schema_extra = {
            "example": {
                "company": "RMCPL",
                "voucher_type": "Sales",
                "date": "20260407",
                "party_ledger": "Aarti Drugs Limited",
                "ledger_entries": [
                    {"ledger": "Aarti Drugs Limited", "amount": -100000},
                    {"ledger": "Sales Account", "amount": 100000},
                ],
                "narration": "Sales invoice from ERP",
            }
        }


class SalesInvoiceCreate(BaseModel):
    company: str = "RMCPL"
    party: str = Field(..., description="Customer name")
    date: str = Field(..., description="YYYYMMDD")
    amount: float = Field(..., description="Invoice amount")
    sales_ledger: str = "Sales Account"
    narration: str = ""
    voucher_number: str = ""
    inventory_entries: Optional[List[InventoryEntry]] = None


class PurchaseInvoiceCreate(BaseModel):
    company: str = "RMCPL"
    party: str = Field(..., description="Vendor name")
    date: str = Field(..., description="YYYYMMDD")
    amount: float = Field(..., description="Invoice amount")
    purchase_ledger: str = "Purchase Account"
    narration: str = ""
    voucher_number: str = ""
    inventory_entries: Optional[List[InventoryEntry]] = None


class PaymentCreate(BaseModel):
    company: str = "RMCPL"
    party: str = Field(..., description="Who you're paying")
    date: str = Field(..., description="YYYYMMDD")
    amount: float
    bank_ledger: str = Field("Bank Account", description="Bank ledger name in Tally")
    narration: str = ""
    voucher_number: str = ""


class ReceiptCreate(BaseModel):
    company: str = "RMCPL"
    party: str = Field(..., description="Who's paying you")
    date: str = Field(..., description="YYYYMMDD")
    amount: float
    bank_ledger: str = Field("Bank Account", description="Bank ledger name in Tally")
    narration: str = ""
    voucher_number: str = ""


class JournalCreate(BaseModel):
    company: str = "RMCPL"
    date: str = Field(..., description="YYYYMMDD")
    ledger_entries: List[LedgerEntry] = Field(..., description="Must balance to zero")
    narration: str = ""
    voucher_number: str = ""


class LedgerCreate(BaseModel):
    company: str = "RMCPL"
    name: str = Field(..., description="New ledger name")
    group: str = Field(..., description="Parent group: 'Sundry Debtors', 'Sundry Creditors', 'Direct Expenses', etc.")
    opening_balance: float = 0


class StockItemCreate(BaseModel):
    company: str = "RMCPL"
    name: str = Field(..., description="Product name")
    group: str = "Primary"
    unit: str = "Nos"
    opening_qty: float = 0
    opening_rate: float = 0


@app.post("/vouchers/create", tags=["Write — Vouchers"])
async def create_voucher(data: VoucherCreate):
    """
    Create any type of voucher in Tally.
    Ledger entries MUST balance (total debits = total credits).
    """
    co = resolve_company(data.company)

    # Validate entries balance
    total = sum(e.amount for e in data.ledger_entries)
    if abs(total) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"Ledger entries don't balance. Net: {total}. Debits (+) must equal Credits (-).",
        )

    inv = [e.dict() for e in data.inventory_entries] if data.inventory_entries else None
    result = tally.create_voucher(
        co, data.voucher_type, data.date, data.party_ledger,
        [e.dict() for e in data.ledger_entries],
        data.voucher_number, data.narration, inv,
    )
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


@app.post("/sales/create", tags=["Write — Vouchers"])
async def create_sales_invoice(data: SalesInvoiceCreate):
    """Create a sales invoice. Auto-builds debit/credit entries."""
    co = resolve_company(data.company)
    inv = [e.dict() for e in data.inventory_entries] if data.inventory_entries else None
    result = tally.create_sales_invoice(
        co, data.party, data.date, data.amount,
        data.sales_ledger, data.narration, data.voucher_number, inv,
    )
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


@app.post("/purchases/create", tags=["Write — Vouchers"])
async def create_purchase_invoice(data: PurchaseInvoiceCreate):
    """Create a purchase invoice. Auto-builds debit/credit entries."""
    co = resolve_company(data.company)
    inv = [e.dict() for e in data.inventory_entries] if data.inventory_entries else None
    result = tally.create_purchase_invoice(
        co, data.party, data.date, data.amount,
        data.purchase_ledger, data.narration, data.voucher_number, inv,
    )
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


@app.post("/payments/create", tags=["Write — Vouchers"])
async def create_payment(data: PaymentCreate):
    """Create a payment voucher (money going out)."""
    co = resolve_company(data.company)
    result = tally.create_payment(
        co, data.party, data.date, data.amount,
        data.bank_ledger, data.narration, data.voucher_number,
    )
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


@app.post("/receipts/create", tags=["Write — Vouchers"])
async def create_receipt(data: ReceiptCreate):
    """Create a receipt voucher (money coming in)."""
    co = resolve_company(data.company)
    result = tally.create_receipt(
        co, data.party, data.date, data.amount,
        data.bank_ledger, data.narration, data.voucher_number,
    )
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


@app.post("/journals/create", tags=["Write — Vouchers"])
async def create_journal(data: JournalCreate):
    """Create a journal entry (adjustments, provisions, etc.)."""
    co = resolve_company(data.company)

    total = sum(e.amount for e in data.ledger_entries)
    if abs(total) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"Journal entries don't balance. Net: {total}.",
        )

    result = tally.create_journal(
        co, data.date,
        [e.dict() for e in data.ledger_entries],
        data.narration, data.voucher_number,
    )
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


@app.post("/ledgers/create", tags=["Write — Masters"])
async def create_ledger(data: LedgerCreate):
    """Create a new ledger (customer, vendor, bank account, expense head, etc.)"""
    co = resolve_company(data.company)
    result = tally.create_ledger(co, data.name, data.group, data.opening_balance)
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


@app.post("/stock/create", tags=["Write — Masters"])
async def create_stock_item(data: StockItemCreate):
    """Create a new stock item (product) in Tally."""
    co = resolve_company(data.company)
    result = tally.create_stock_item(
        co, data.name, data.group, data.unit,
        data.opening_qty, data.opening_rate,
    )
    if not result["success"]:
        raise HTTPException(status_code=422, detail=result)
    return result


# ================================================================
# Dashboard — combined overview
# ================================================================

@app.get("/dashboard", tags=["Dashboard"])
async def dashboard(
    company: Optional[str] = Query(None),
):
    """
    Single endpoint combining key metrics:
    - Today's transactions
    - Customer outstanding
    - Vendor outstanding
    - Stock value
    - Company stats
    """
    co = resolve_company(company)

    # Run all queries
    info = tally.get_company_info(co)
    today = tally.get_today_vouchers(co)
    customers = tally.get_customers(co)
    vendors = tally.get_vendors(co)
    stock = tally.get_stock_items(co)

    today_amount = sum(abs(v["amount"]) for v in today)
    receivable = sum(c["closing_balance"] for c in customers)
    payable = sum(abs(v["closing_balance"]) for v in vendors if v["closing_balance"] < 0)
    stock_value = sum(abs(i["closing_value"]) for i in stock)

    today_by_type = {}
    for v in today:
        t = v["type"] or "Other"
        today_by_type[t] = today_by_type.get(t, 0) + 1

    return {
        "company": co,
        "timestamp": datetime.now().isoformat(),
        "tally_stats": info,
        "today": {
            "total_transactions": len(today),
            "total_amount": round(today_amount, 2),
            "by_type": today_by_type,
        },
        "outstanding": {
            "total_receivable": round(receivable, 2),
            "total_payable": round(payable, 2),
            "net_position": round(receivable - payable, 2),
        },
        "inventory": {
            "total_items": len(stock),
            "total_value": round(stock_value, 2),
        },
        "top_customers": sorted(customers, key=lambda x: abs(x["closing_balance"]), reverse=True)[:10],
        "top_vendors": sorted(vendors, key=lambda x: abs(x["closing_balance"]), reverse=True)[:10],
    }


# ================================================================
# Startup
# ================================================================

@app.on_event("startup")
async def startup():
    health = tally.health_check()
    logger.info(f"Tally connection: {health['status']}")
    if health["status"] == "healthy":
        logger.info(f"Tally Bridge API ready — Tally at {health['host']}:{health['port']} ({health['latency_ms']}ms)")
    else:
        logger.warning(f"Tally not reachable: {health.get('error', 'unknown')}")
        logger.warning("API will start but Tally endpoints will return errors until connection is restored")


if __name__ == "__main__":
    import uvicorn
    from config import API_HOST, API_PORT
    uvicorn.run(app, host=API_HOST, port=API_PORT)
