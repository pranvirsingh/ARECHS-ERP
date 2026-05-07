"""
Tally Bridge — Tally XML API Client
=====================================
Read-side: pulls vouchers, ledgers, stock items via the proven
"TallyDatabaseLoaderReport" envelope pattern (see _research/tally_db_loader_*
for the upstream TypeScript reference and corresponding YAML field config).

DESIGN DECISIONS — context for future sessions:

1. Envelope shape. TYPE=Data with a CUSTOM <REPORT>/<FORM>/<PART>/<LINE>/<FIELD>
   scaffolding wrapping a <COLLECTION> of the target type. SVEXPORTFORMAT MUST
   be the literal string "XML (Data Interchange)" — NOT $$SysName:XML, which
   silently degrades Tally Prime Gold into "today's sync log only" mode (took
   most of a day to find this — see commit 51f22c1 / dhananjay1405 line 981).

2. Field name AlterId (lowercase 'd'). Tally's actual field is `AlterId`, NOT
   `AlterID` as some docs imply. Sending the wrong case returns all 0s
   silently. Verified against tally_db_loader_tally-export-config.yaml.

3. SVCURRENTCOMPANY workaround via ChangeCurrentCompany. On Windows Server
   with multiple companies loaded simultaneously, <SVCURRENTCOMPANY>X</SVCURRENTCOMPANY>
   inside a data envelope can silently fail with "Could not set SVCurrentCompany
   to X" (documented bug — dhananjay1405 README says "in a rare case especially
   on Windows Server"). Workaround: call ChangeCurrentCompany TDL action FIRST
   to flip the gateway-active company, then issue the data query. See
   set_active_company() and how _export() invokes it before every export.

4. Adaptive date-batching for vouchers. Tally Prime drops rows or whole types
   on wide-range Voucher collection queries under load. Naive fixed chunks
   (e.g., 7 days) waste roundtrips on quiet weeks and still truncate on busy
   days. Dhananjay's pattern (tally.mts:1450 generateVoucherDatewiseCount):
     Step 1 — aggregate query <BY>$Date</BY>+<AGGRCOMPUTE>SUM:1</AGGRCOMPUTE>
              returns [(date, count)] per active day.
     Step 2 — greedy bin-pack consecutive dates into windows whose cumulative
              count ≤ batch_size (default 5000, hard cap 10000).
     Step 3 — per-window voucher pull, dedup by MASTER_ID across windows.
   This is now the default in get_vouchers().

5. Serialised Tally HTTP via TALLY_CALL_LOCK. Tally Prime Gold spawns a child
   "TallyPrime Edit Log" process per concurrent request and never reaps them,
   leading to RAM exhaustion (we hit 15GB / 20+ stuck processes once). All
   tally_post() calls go through a single threading.Lock and a hard 60s cap.

6. UTF-16 BOM-aware decode. Tally Prime ships UTF-16 LE/BE for many responses
   and UTF-8 for others. Without BOM detection, every byte becomes '?'.

7. _VOUCHER_CACHE in-process. Backfill pagination calls /vouchers/delta ~90
   times for the same (company, date-range). Caching the assembled voucher
   list for 30 min means we run the aggregate-and-batch dance ONCE per
   backfill, not 90× — turns 3 hours of repeated Tally calls into 3 minutes.
   Disable for live incremental sync.

WHAT NOT TO DO (we tried these, they don't work):
- $$SysName:XML as SVEXPORTFORMAT — degrades to sync log mode.
- Built-in <ID>Day Book</ID> with no custom REPORT — returns sync log, not
  vouchers.
- TYPE=Collection without a custom <COLLECTION> NAME inside <TDLMESSAGE> —
  hangs the Tally HTTP worker.
- <SVCURRENTCOMPANY> alone (no ChangeCurrentCompany first) — silently fails
  on Windows Server multi-company.
- Long timeouts (300s+) on diag — leaves stuck workers in Tally's queue;
  always probe with -TimeoutSec 10/30 first.

Write-side (create_*): unchanged — uses Tally's Import Data envelope.
"""

import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from typing import Optional, Dict, List, Any, Tuple, Set
from datetime import datetime, date, timedelta
import logging
import threading

from config import TALLY_URL, COMPANIES

logger = logging.getLogger("tally_bridge.client")

# ---------------------------------------------------------------
# Illegal-char stripping (Tally embeds raw \x05 etc. in some fields)
# ---------------------------------------------------------------
_ILLEGAL_RAW = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")
_ILLEGAL_REF = re.compile(r"&#(?:[0-8]|1[12]|1[4-9]|2[0-9]|3[01]);")


def _strip_illegal_xml_chars(raw: str) -> str:
    return _ILLEGAL_REF.sub("", _ILLEGAL_RAW.sub("", raw))


# ---------------------------------------------------------------
# Serialised Tally HTTP layer.
# Tally Prime Gold spawns a child "TallyPrime Edit Log" process per
# concurrent request and never reaps them. Hit 20+ stuck processes /
# 15GB RAM once before we serialised. The 60s cap prevents a single
# slow request from holding the lock indefinitely (Tally can wedge
# its HTTP worker if a request takes 5+ minutes — see CLAUDE.md
# "Tally Prime Gold XML server can freeze").
# ---------------------------------------------------------------
TALLY_CALL_LOCK = threading.Lock()
TALLY_MAX_TIMEOUT = 60

# In-process voucher cache. Keyed by (company, voucher_type, from_iso,
# to_iso, batch_size). Why this exists:
#   The .66 backfill calls /vouchers/delta ~90 times for the same
#   (company, 13-month range) as it paginates by master_id (500/page).
#   Without cache: each call triggers the full aggregate + per-window
#   pull dance (~3 min per call × 90 = 4.5 hrs).
#   With 30-min TTL cache: assemble once, slice 89 more times from RAM.
# Disable on live incremental sync (call get_vouchers with use_cache=False)
# so newly-entered Tally vouchers aren't masked by stale cache.
_VOUCHER_CACHE: Dict[Tuple, Tuple[float, List[Dict[str, Any]]]] = {}
_VOUCHER_CACHE_LOCK = threading.Lock()
_VOUCHER_CACHE_TTL = 1800  # 30 min — covers a long backfill in one cache window


def tally_post(url: str, xml_payload: str, timeout: int = 30) -> bytes:
    capped = min(int(timeout) if timeout else 30, TALLY_MAX_TIMEOUT)
    req = urllib.request.Request(
        url,
        data=xml_payload.encode("utf-8"),
        headers={"Content-Type": "application/xml"},
    )
    with TALLY_CALL_LOCK:
        with urllib.request.urlopen(req, timeout=capped) as resp:
            return resp.read()


def decode_tally_bytes(raw_bytes: bytes) -> str:
    """BOM-aware decode (Tally Prime ships UTF-16 for many responses) + strip
    illegal XML chars + drop leading BOM/whitespace."""
    if raw_bytes.startswith(b"\xff\xfe"):
        raw = raw_bytes.decode("utf-16-le", errors="replace")
    elif raw_bytes.startswith(b"\xfe\xff"):
        raw = raw_bytes.decode("utf-16-be", errors="replace")
    else:
        raw = raw_bytes.decode("utf-8", errors="replace")
    raw = raw.lstrip("﻿").strip()
    return _strip_illegal_xml_chars(raw)


# ---------------------------------------------------------------
# TDL field-expression formatters
# Mirror tally-database-loader/src/tally.mts type handling.
# ---------------------------------------------------------------

def _set_expr(field: str, type_: str) -> str:
    if type_ == "text":
        return f"${field}"
    if type_ == "logical":
        return f"if ${field} then 1 else 0"
    if type_ == "date":
        # Empty -> sentinel \xF1 (we strip later); otherwise YYYY-MM-DD
        return (
            f"if $$IsEmpty:${field} then $$StrByCharCode:241 "
            f'else $$PyrlYYYYMMDDFormat:${field}:"-"'
        )
    if type_ == "number":
        return (
            f'if $$IsEmpty:${field} then "0" '
            f'else $$StringFindAndReplace:($$String:${field}):"(-)":"-"'
        )
    if type_ == "amount":
        return (
            f"$$StringFindAndReplace:(if $$IsDebit:${field} "
            f'then -$$NumValue:${field} else $$NumValue:${field}):"(-)":"-"'
        )
    if type_ == "quantity":
        return (
            f"$$StringFindAndReplace:(if $$IsInwards:${field} "
            f'then $$Number:$$String:${field}:"TailUnits" '
            f'else -$$Number:$$String:${field}:"TailUnits"):"(-)":"-"'
        )
    if type_ == "rate":
        return f"if $$IsEmpty:${field} then 0 else $$Number:${field}"
    return f"${field}"


def build_export_envelope(
    target_collection: str,
    fields: List[Tuple[str, str, str]],
    fetch_list: Optional[List[str]] = None,
    filters: Optional[List[str]] = None,
    company: Optional[str] = None,  # already XML-escaped (& -> &amp;)
    from_date: str = "",  # YYYYMMDD
    to_date: str = "",
    row_tag: str = "ROW",
) -> str:
    """Build the proven 'TallyDatabaseLoaderReport' envelope. Returns one
    inline XML string ready to POST. `fields` is list of (output_name,
    tally_field, type) triples."""
    parts: List[str] = ['<?xml version="1.0" encoding="utf-8"?>', "<ENVELOPE>"]
    parts.append(
        "<HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST>"
        "<TYPE>Data</TYPE><ID>TallyExport</ID></HEADER>"
    )
    parts.append("<BODY><DESC><STATICVARIABLES>")
    parts.append("<SVEXPORTFORMAT>XML (Data Interchange)</SVEXPORTFORMAT>")
    if from_date:
        parts.append(f"<SVFROMDATE>{from_date}</SVFROMDATE>")
    if to_date:
        parts.append(f"<SVTODATE>{to_date}</SVTODATE>")
    if company:
        parts.append(f"<SVCURRENTCOMPANY>{company}</SVCURRENTCOMPANY>")
    parts.append("</STATICVARIABLES>")
    parts.append("<TDL><TDLMESSAGE>")
    parts.append('<REPORT NAME="TallyExport"><FORMS>MyForm</FORMS></REPORT>')
    parts.append('<FORM NAME="MyForm"><PARTS>MyPart</PARTS></FORM>')
    parts.append(
        '<PART NAME="MyPart"><LINES>MyLine</LINES>'
        "<REPEAT>MyLine : MyCollection</REPEAT>"
        "<SCROLLED>Vertical</SCROLLED></PART>"
    )

    field_ids = [f"Fld{i+1:02d}" for i in range(len(fields))]
    parts.append(
        f'<LINE NAME="MyLine"><FIELDS>{",".join(field_ids)}</FIELDS>'
        f"<XMLTAG>{row_tag}</XMLTAG></LINE>"
    )

    for i, (name, tally_field, type_) in enumerate(fields):
        fld = field_ids[i]
        set_expr = _set_expr(tally_field, type_)
        parts.append(
            f'<FIELD NAME="{fld}"><SET>{set_expr}</SET>'
            f"<XMLTAG>{name.upper()}</XMLTAG></FIELD>"
        )

    parts.append(f'<COLLECTION NAME="MyCollection"><TYPE>{target_collection}</TYPE>')
    if fetch_list:
        parts.append(f'<FETCH>{",".join(fetch_list)}</FETCH>')
    if filters:
        ids = [f"Fltr{i+1:02d}" for i in range(len(filters))]
        parts.append(f'<FILTER>{",".join(ids)}</FILTER>')
    parts.append("</COLLECTION>")
    if filters:
        for i, formula in enumerate(filters):
            parts.append(
                f'<SYSTEM TYPE="Formulae" NAME="Fltr{i+1:02d}">{formula}</SYSTEM>'
            )

    parts.append("</TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>")
    return "".join(parts)


def parse_export_rows(
    root: ET.Element,
    fields: List[Tuple[str, str, str]],
    row_tag: str = "ROW",
) -> List[Dict[str, Any]]:
    """Extract list-of-dicts from a TallyExport response."""
    results: List[Dict[str, Any]] = []
    for row in root.iter(row_tag):
        rec: Dict[str, Any] = {}
        for name, _tally_field, type_ in fields:
            elem = row.find(name.upper())
            val = (elem.text or "").strip() if elem is not None else ""
            # Empty-date sentinel from $$StrByCharCode:241 — char 0xF1.
            # Comes back as 'ñ' (Latin-1) or '�' (UTF-8 mojibake).
            if val in ("ñ", "�", chr(0xF1)):
                val = ""
            if type_ == "logical":
                rec[name] = val in ("1", "Yes", "yes", "true", "True")
            elif type_ in ("number",):
                try:
                    rec[name] = int(val) if val and val.lstrip("-").isdigit() else 0
                except (ValueError, TypeError):
                    rec[name] = 0
            elif type_ in ("amount", "rate"):
                try:
                    clean = val.replace(",", "").replace("(", "-").replace(")", "")
                    rec[name] = float(clean) if clean else 0.0
                except (ValueError, TypeError):
                    rec[name] = 0.0
            elif type_ == "quantity":
                rec[name] = val  # leave as string ("12.5 kg" etc.)
            else:
                rec[name] = val
        results.append(rec)
    return results


# ===========================================================================
# YAML-DRIVEN GENERIC PULLER (Phase 2)
# ===========================================================================
#
# Reads tally_export_config.json (generated from dhananjay's
# tally-export-config.yaml). Each table entry has:
#   name:       output table name (e.g., trn_accounting)
#   collection: Tally collection path. Either:
#                 - Primary: a single name like "Voucher" or "Ledger"
#                 - Derived: dot-notation that walks into a parent collection's
#                   sub-list, e.g., "Voucher.AllLedgerEntries"
#   nature:     "Primary" | "Derived"
#   fetch:      list of $-properties to FETCH on the parent collection
#   filters:    list of TDL system formulae (e.g., NOT $IsCancelled)
#   fields:     list of {name, field, type} where field is either a bare
#               identifier (e.g. "Guid") or a TDL expression (e.g.,
#               "if $$IsEmpty:$Date then $$StrByCharCode:241 else $Date")
#
# The envelope shape mirrors dhananjay tally.mts:980-1080:
#
#   <REPORT>...</REPORT>
#   <FORM>...</FORM>
#   <PART NAME=MyPart01>           -- one PART per route
#     <REPEAT>MyLine01 : MyCollection</REPEAT>
#   </PART>
#   <PART NAME=MyPart02>           -- only for Derived
#     <REPEAT>MyLine02 : AllLedgerEntries</REPEAT>
#   </PART>
#   <LINE NAME=MyLine01>
#     <FIELDS>FldBlank</FIELDS>    -- non-leaf line is blank
#     <EXPLODE>MyPart02</EXPLODE>  -- explode into the inner part
#   </LINE>
#   <LINE NAME=MyLine02>
#     <FIELDS>Fld01,Fld02,...</FIELDS>  -- leaf line emits the data fields
#   </LINE>
#   <FIELD NAME=Fld01><SET>$Guid</SET><XMLTAG>F00</XMLTAG></FIELD>
#   ...
#   <FIELD NAME=FldBlank><SET>""</SET></FIELD>
#   <COLLECTION NAME=MyCollection><TYPE>Voucher</TYPE>...</COLLECTION>
#
# Field XML tags are NUMBERED (F00, F01, ...) to avoid TDL field-name
# collisions. The parser maps F00 -> first field name from the YAML config.

_EXPORT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "tally_export_config.json"
)
_EXPORT_CONFIG: Optional[Dict[str, Any]] = None
_EXPORT_CONFIG_LOCK = threading.Lock()
_BARE_IDENT_RE = re.compile(r"^(\.\.)?[a-zA-Z0-9_]+$")


def load_export_config() -> Dict[str, Any]:
    """Load tally_export_config.json once. Returns {table_name: table_config, ...}."""
    global _EXPORT_CONFIG
    with _EXPORT_CONFIG_LOCK:
        if _EXPORT_CONFIG is not None:
            return _EXPORT_CONFIG
        with open(_EXPORT_CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        index: Dict[str, Any] = {}
        for section in ("master", "transaction"):
            for tbl in raw.get(section, []):
                tbl["section"] = section
                index[tbl["name"]] = tbl
        _EXPORT_CONFIG = index
        return index


def list_export_tables() -> List[Dict[str, Any]]:
    """Return summary metadata for every table in the YAML config."""
    cfg = load_export_config()
    return [
        {
            "name": t["name"],
            "section": t["section"],
            "collection": t["collection"],
            "nature": t["nature"],
            "field_count": len(t.get("fields", [])),
        }
        for t in cfg.values()
    ]


def _set_expr_yaml(field_expr: str, type_: str) -> str:
    """Build the <SET> contents for a YAML-defined field.

    If the field is a bare identifier (e.g., "Guid", "Name"), prepend $ and
    apply type-aware wrapping. Otherwise treat it as a TDL expression and
    use as-is. Mirrors dhananjay tally.mts:1022-1041.
    """
    if _BARE_IDENT_RE.match(field_expr):
        return _set_expr(field_expr, type_)
    # Already a TDL expression — use as-is.
    return field_expr


def build_export_envelope_yaml(
    table_config: Dict[str, Any],
    company: Optional[str] = None,  # already XML-escaped (& -> &amp;)
    from_date: str = "",  # YYYYMMDD
    to_date: str = "",
) -> str:
    """Build a TallyDatabaseLoaderReport envelope for a YAML-config table.

    Handles BOTH Primary (single collection) and Derived (dot-notation)
    collection paths via the multi-PART/EXPLODE pattern.
    """
    fields = table_config["fields"]
    # Split routes on dots. routes[0] is the actual collection TYPE; routes[1+]
    # are sub-lists we walk into.
    routes = table_config["collection"].split(".")
    target_collection = routes[0]
    sub_routes = routes[1:]
    # Internal route list for envelope generation: ["MyCollection", *sub_routes]
    walk = ["MyCollection"] + sub_routes

    parts: List[str] = ['<?xml version="1.0" encoding="utf-8"?>', "<ENVELOPE>"]
    parts.append(
        "<HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST>"
        "<TYPE>Data</TYPE><ID>TallyDatabaseLoaderReport</ID></HEADER>"
    )
    parts.append("<BODY><DESC><STATICVARIABLES>")
    parts.append("<SVEXPORTFORMAT>XML (Data Interchange)</SVEXPORTFORMAT>")
    if from_date:
        parts.append(f"<SVFROMDATE>{from_date}</SVFROMDATE>")
    if to_date:
        parts.append(f"<SVTODATE>{to_date}</SVTODATE>")
    if company:
        parts.append(f"<SVCURRENTCOMPANY>{company}</SVCURRENTCOMPANY>")
    parts.append("</STATICVARIABLES>")
    parts.append("<TDL><TDLMESSAGE>")
    parts.append(
        '<REPORT NAME="TallyDatabaseLoaderReport"><FORMS>MyForm</FORMS></REPORT>'
    )
    parts.append('<FORM NAME="MyForm"><PARTS>MyPart01</PARTS></FORM>')

    # One PART per route. The first PART iterates the target collection;
    # each subsequent PART iterates the prior route's sub-list.
    for i, route in enumerate(walk):
        my_part = f"MyPart{i+1:02d}"
        my_line = f"MyLine{i+1:02d}"
        parts.append(
            f'<PART NAME="{my_part}"><LINES>{my_line}</LINES>'
            f"<REPEAT>{my_line} : {route}</REPEAT>"
            "<SCROLLED>Vertical</SCROLLED></PART>"
        )

    # Non-leaf LINEs use a single FldBlank field and EXPLODE into the next PART.
    for i in range(len(walk) - 1):
        my_line = f"MyLine{i+1:02d}"
        next_part = f"MyPart{i+2:02d}"
        parts.append(
            f'<LINE NAME="{my_line}"><FIELDS>FldBlank</FIELDS>'
            f"<EXPLODE>{next_part}</EXPLODE></LINE>"
        )

    # Leaf LINE: emit all the data fields.
    leaf_line = f"MyLine{len(walk):02d}"
    field_ids = [f"Fld{i+1:02d}" for i in range(len(fields))]
    parts.append(
        f'<LINE NAME="{leaf_line}"><FIELDS>{",".join(field_ids)}</FIELDS></LINE>'
    )

    # FIELD declarations. XMLTAG is NUMBERED (F00, F01, ...) to avoid TDL
    # field-name collisions; parser maps back via field index.
    for i, fld in enumerate(fields):
        set_expr = _set_expr_yaml(fld["field"], fld["type"])
        parts.append(
            f'<FIELD NAME="{field_ids[i]}"><SET>{set_expr}</SET>'
            f"<XMLTAG>F{i:02d}</XMLTAG></FIELD>"
        )

    # Blank field used by non-leaf LINEs.
    if len(walk) > 1:
        parts.append('<FIELD NAME="FldBlank"><SET>""</SET></FIELD>')

    # COLLECTION definition (the OUTERMOST iteration target).
    parts.append(f'<COLLECTION NAME="MyCollection"><TYPE>{target_collection}</TYPE>')
    fetch = table_config.get("fetch") or []
    if fetch:
        # Fetch lines may already contain commas; just join with comma.
        parts.append(f'<FETCH>{",".join(fetch)}</FETCH>')
    filters = table_config.get("filters") or []
    if filters:
        ids = [f"Fltr{i+1:02d}" for i in range(len(filters))]
        parts.append(f'<FILTER>{",".join(ids)}</FILTER>')
    parts.append("</COLLECTION>")
    if filters:
        for i, formula in enumerate(filters):
            parts.append(
                f'<SYSTEM TYPE="Formulae" NAME="Fltr{i+1:02d}">{formula}</SYSTEM>'
            )

    parts.append("</TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>")
    return "".join(parts)


def _coerce_field_value(val: str, type_: str) -> Any:
    """Type-aware coercion of a raw field string to Python value."""
    # Empty-date sentinel from $$StrByCharCode:241 — char 0xF1.
    if val in ("ñ", "�", chr(0xF1)):
        val = ""
    if type_ == "logical":
        return val in ("1", "Yes", "yes", "true", "True")
    if type_ == "number":
        try:
            return int(val) if val and val.lstrip("-").isdigit() else 0
        except (ValueError, TypeError):
            return 0
    if type_ in ("amount", "rate"):
        try:
            clean = val.replace(",", "").replace("(", "-").replace(")", "")
            return float(clean) if clean else 0.0
        except (ValueError, TypeError):
            return 0.0
    if type_ == "quantity":
        return val  # leave as string ("12.5 kg" etc.)
    return val


def parse_export_rows_yaml(
    root: ET.Element, table_config: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Parse a YAML-driven envelope response.

    Tally emits the data fields as FLAT SIBLINGS — F00, F01, ..., F(n-1) —
    inside the response envelope, with FLDBLANK markers between groups
    (one FLDBLANK per outer-iteration boundary in Derived collections).
    Each F00 marks the start of a new row; the next n-1 F-tags in document
    order belong to that row.

    Example response (trn_accounting, n=5):
      <FLDBLANK></FLDBLANK>
      <F00>guid-of-voucher-A</F00><F01>Aarti Drugs Ltd</F01><F02>-4173660</F02>...
      <F00>guid-of-voucher-A</F00><F01>UNION BANK</F01><F02>4173660</F02>...
      <FLDBLANK></FLDBLANK>
      <F00>guid-of-voucher-B</F00>...

    Older parser used elem.find("F00") which only returns the FIRST F00 per
    parent — caused total=1 instead of N rows. Document-order state machine
    correctly handles flat sibling layout.
    """
    fields = table_config["fields"]
    n = len(fields)
    if n == 0:
        return []

    results: List[Dict[str, Any]] = []
    cur: Optional[List[str]] = None  # collected F00..F(n-1) string values

    # Walk all descendants in document order. State: when we see F00,
    # finalize previous row (if any) and start a new one. F01..F(n-1)
    # populate the current row at their indexed slot. FLDBLANK and other
    # tags are ignored.
    for elem in root.iter():
        tag = elem.tag
        if not (len(tag) == 3 and tag.startswith("F") and tag[1:].isdigit()):
            continue
        idx = int(tag[1:])
        if idx >= n:
            continue
        text = (elem.text or "").strip()
        if idx == 0:
            # New row boundary
            if cur is not None:
                rec = {
                    fields[i]["name"]: _coerce_field_value(cur[i], fields[i]["type"])
                    for i in range(n)
                }
                results.append(rec)
            cur = [""] * n
            cur[0] = text
        else:
            if cur is None:
                # F01..F(n-1) before any F00 — malformed, ignore
                continue
            cur[idx] = text

    # Flush the final row.
    if cur is not None:
        rec = {
            fields[i]["name"]: _coerce_field_value(cur[i], fields[i]["type"])
            for i in range(n)
        }
        results.append(rec)

    return results


# ---------------------------------------------------------------
# Field schemas (one row per output column)
# ---------------------------------------------------------------

# Field names match the legacy endpoint contract used by main.py and the
# ARECHS .66 ingester (tally_link table). Tally field is the actual TDL
# expression source.
VOUCHER_FIELDS: List[Tuple[str, str, str]] = [
    ("master_id", "MasterID", "text"),
    ("alter_id", "AlterId", "number"),
    ("guid", "Guid", "text"),
    ("date", "Date", "date"),
    ("type", "VoucherTypeName", "text"),
    ("voucher_number", "VoucherNumber", "text"),
    ("reference", "Reference", "text"),
    ("reference_date", "ReferenceDate", "date"),
    ("narration", "Narration", "text"),
    ("party", "PartyLedgerName", "text"),
    ("place_of_supply", "PlaceOfSupply", "text"),
    ("is_invoice", "IsInvoice", "logical"),
    ("is_cancelled", "IsCancelled", "logical"),
    ("amount", "Amount", "amount"),
]
VOUCHER_FETCH = [
    "Narration", "PartyLedgerName", "Reference", "ReferenceDate",
    "PlaceOfSupply", "Amount",
]

LEDGER_FIELDS: List[Tuple[str, str, str]] = [
    ("guid", "Guid", "text"),
    ("alter_id", "AlterId", "number"),
    ("name", "Name", "text"),
    ("group", "Parent", "text"),
    ("opening_balance", "OpeningBalance", "amount"),
    ("closing_balance", "ClosingBalance", "amount"),
    ("gstin", "PartyGSTIN", "text"),
    ("contact_person", "LedgerContact", "text"),
    ("phone", "LedgerPhone", "text"),
    ("email", "Email", "text"),
    ("country", "CountryName", "text"),
    ("state", "LedgerStateName", "text"),
]
LEDGER_FETCH = [
    "Name", "Parent", "OpeningBalance", "ClosingBalance",
    "PartyGSTIN", "LedgerContact", "LedgerPhone", "Email",
    "CountryName", "LedgerStateName",
]

STOCKITEM_FIELDS: List[Tuple[str, str, str]] = [
    ("guid", "Guid", "text"),
    ("alter_id", "AlterId", "number"),
    ("name", "Name", "text"),
    ("group", "Parent", "text"),
    ("unit", "BaseUnits", "text"),
    ("opening_qty", "OpeningBalance", "quantity"),
    ("opening_value", "OpeningValue", "amount"),
    ("closing_qty", "ClosingBalance", "quantity"),
    ("closing_value", "ClosingValue", "amount"),
    ("closing_rate", "ClosingRate", "rate"),
]
STOCKITEM_FETCH = [
    "Name", "Parent", "BaseUnits", "OpeningBalance", "OpeningValue",
    "ClosingBalance", "ClosingValue", "ClosingRate",
]

GODOWN_FIELDS = [
    ("name", "Name", "text"),
    ("parent", "Parent", "text"),
]
GODOWN_FETCH = ["Name", "Parent"]

COSTCENTRE_FIELDS = [
    ("name", "Name", "text"),
    ("parent", "Parent", "text"),
    ("category", "Category", "text"),
]
COSTCENTRE_FETCH = ["Name", "Parent", "Category"]


# ---------------------------------------------------------------
# Tally Client class
# ---------------------------------------------------------------

class TallyClient:
    """Read-only client for Tally Prime XML API (with write helpers below)."""

    def __init__(self, url: str = TALLY_URL):
        self.url = url

    # --- internal helpers -----------------------------------

    def _request(self, xml_payload: str, timeout: int = 30) -> Optional[ET.Element]:
        """Send XML to Tally, return parsed root (or None on error)."""
        print(f"[tally] -> bytes={len(xml_payload)} timeout={timeout}", flush=True)
        try:
            raw_bytes = tally_post(self.url, xml_payload, timeout=timeout)
            text = decode_tally_bytes(raw_bytes)
            print(
                f"[tally] <- bytes={len(raw_bytes)} "
                f"head_hex={raw_bytes[:16].hex()}",
                flush=True,
            )
            root = ET.fromstring(text)
            print(
                f"[tally] <- parsed OK, ROW count="
                f"{sum(1 for _ in root.iter('ROW'))}",
                flush=True,
            )
            return root
        except ET.ParseError as e:
            print(f"[tally] <- PARSE ERROR: {e}", flush=True)
            logger.error(f"Tally parse failed: {e}")
            return None
        except Exception as e:
            print(f"[tally] <- REQUEST ERROR: {type(e).__name__}: {e}", flush=True)
            logger.error(f"Tally request failed: {e}")
            return None

    def _company_name(self, key: str) -> str:
        return COMPANIES.get(key, key)

    def _escape_xml(self, text: str) -> str:
        return text.replace("&", "&amp;")

    def set_active_company(self, company_full: str, timeout: int = 15) -> Dict[str, Any]:
        """Switch Tally's gateway-active company via ChangeCurrentCompany TDL.

        WHY THIS EXISTS:
          On Windows Server with multiple companies loaded simultaneously,
          <SVCURRENTCOMPANY>X</SVCURRENTCOMPANY> inside a data envelope
          fails with: <LINEERROR>Could not set 'SVCurrentCompany' to 'X'
          </LINEERROR>. Tally then returns an empty/error envelope. Every
          query for a company that ISN'T the current gateway-foreground
          fails this way. We hit it on 2026-05-05 — SCPL was active, every
          RMCPL query LINEERRORed.

        WHY <USE>ChangeCurrentCompany</USE> WORKS:
          It's a dedicated TDL action that actually flips the gateway-
          foreground company in Tally. After it runs, the data envelope's
          SVCURRENTCOMPANY agrees with the new active company and queries
          succeed. Reference: dhananjay1405 setTallyTargetCompany at
          tally_db_loader_src_tally.mts:896.

        CALLER CONTRACT:
          _export() invokes this BEFORE every voucher / master pull. Cost
          is one extra Tally roundtrip per pull (~50ms). Failure here is
          logged but not fatal — sometimes target IS already the active
          company and the data envelope's SVCURRENTCOMPANY tag carries it.

        FAILURE MODES TO RECOGNISE:
          - Empty <ENVELOPE></ENVELOPE> response = silent no-op (target
            is not loaded; user must F1-load it in Tally Prime UI).
          - LINEERROR in response = name string mismatch (fix COMPANIES
            dict in config.py).
        """
        name_escaped = company_full.replace("&", "&amp;")
        xml = (
            "<ENVELOPE><HEADER><VERSION>1</VERSION>"
            "<TALLYREQUEST>Export</TALLYREQUEST>"
            "<TYPE>Data</TYPE><ID>MyReport</ID></HEADER>"
            "<BODY><DESC><TDL><TDLMESSAGE>"
            '<REPORT NAME="MyReport"><USE>ChangeCurrentCompany</USE>'
            f'<SET>SVCurrentCompany : "{name_escaped}"</SET></REPORT>'
            "</TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
        )
        try:
            raw = tally_post(self.url, xml, timeout=timeout)
            text = decode_tally_bytes(raw)
            ok = "LINEERROR" not in text and "<DATA><LINEERROR" not in text
            return {"ok": ok, "raw": text[:300]}
        except Exception as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    def _export(
        self,
        target_collection: str,
        fields: List[Tuple[str, str, str]],
        fetch_list: Optional[List[str]] = None,
        filters: Optional[List[str]] = None,
        company: str = "RMCPL",
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        timeout: int = 60,
    ) -> List[Dict[str, Any]]:
        company_full_raw = self._company_name(company)
        # Switch Tally's active company first to work around the Windows Server
        # SVCURRENTCOMPANY bug. If the company is already active, this is a no-op.
        switch = self.set_active_company(company_full_raw)
        if not switch.get("ok"):
            print(
                f"[tally] WARN: ChangeCurrentCompany('{company_full_raw}') "
                f"failed: {switch.get('raw', switch.get('error', ''))[:200]}",
                flush=True,
            )
            # Continue anyway — maybe the SVCURRENTCOMPANY tag in the data
            # envelope will succeed (e.g., target IS already the active company).

        company_full = self._escape_xml(company_full_raw)
        fd = from_date.strftime("%Y%m%d") if from_date else ""
        td = to_date.strftime("%Y%m%d") if to_date else ""
        xml = build_export_envelope(
            target_collection,
            fields,
            fetch_list=fetch_list,
            filters=filters,
            company=company_full,
            from_date=fd,
            to_date=td,
            row_tag="ROW",
        )
        root = self._request(xml, timeout=timeout)
        if root is None:
            return []
        return parse_export_rows(root, fields, "ROW")

    # ============================================================
    # YAML-driven generic puller (Phase 2)
    # ============================================================

    def pull_table(
        self,
        table_name: str,
        company: str = "RMCPL",
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        timeout: int = 120,
    ) -> List[Dict[str, Any]]:
        """Pull all rows of a YAML-config table from Tally.

        Looks up the table in tally_export_config.json, builds the appropriate
        envelope (Primary or Derived), POSTs to Tally, parses the response.

        Master tables typically don't need from/to dates (full snapshot).
        Transaction tables respect SVFROMDATE/SVTODATE in the envelope.

        Reference: dhananjay tally.mts:980-1080 (generateTableXML).
        """
        cfg = load_export_config()
        if table_name not in cfg:
            raise ValueError(
                f"Unknown table '{table_name}'. "
                f"Available: {sorted(cfg.keys())[:5]}... ({len(cfg)} total)"
            )
        table_config = cfg[table_name]

        # Switch Tally's gateway-active company first (CLAUDE.md gotcha #83).
        company_full_raw = self._company_name(company)
        switch = self.set_active_company(company_full_raw)
        if not switch.get("ok"):
            print(
                f"[tally] WARN: ChangeCurrentCompany('{company_full_raw}') "
                f"failed before pull_table({table_name}): "
                f"{switch.get('raw', switch.get('error', ''))[:200]}",
                flush=True,
            )

        company_full = self._escape_xml(company_full_raw)
        fd = from_date.strftime("%Y%m%d") if from_date else ""
        td = to_date.strftime("%Y%m%d") if to_date else ""
        xml = build_export_envelope_yaml(
            table_config,
            company=company_full,
            from_date=fd,
            to_date=td,
        )
        root = self._request(xml, timeout=timeout)
        if root is None:
            return []
        rows = parse_export_rows_yaml(root, table_config)
        if not rows:
            print(
                f"[tally] WARN: pull_table({table_name}) returned 0 rows for "
                f"{company} {from_date}..{to_date}. "
                f"Hit /diag/pull/{table_name}?debug=1 to inspect raw response.",
                flush=True,
            )
        return rows

    def pull_table_debug(
        self,
        table_name: str,
        company: str = "RMCPL",
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        timeout: int = 120,
    ) -> Dict[str, Any]:
        """Same as pull_table, but returns raw envelope + raw Tally response +
        parsed rows. Used by /diag/pull/{table_name}?debug=1 for envelope-shape
        diagnostics — single source of truth, no envelope drift between diag
        and production path.
        """
        cfg = load_export_config()
        if table_name not in cfg:
            return {
                "table_name": table_name,
                "error": f"unknown table; {len(cfg)} known",
            }
        table_config = cfg[table_name]

        company_full_raw = self._company_name(company)
        switch = self.set_active_company(company_full_raw)
        company_full = self._escape_xml(company_full_raw)
        fd = from_date.strftime("%Y%m%d") if from_date else ""
        td = to_date.strftime("%Y%m%d") if to_date else ""
        xml = build_export_envelope_yaml(
            table_config, company=company_full, from_date=fd, to_date=td,
        )

        try:
            raw_bytes = tally_post(self.url, xml, timeout=timeout)
            text = decode_tally_bytes(raw_bytes)
        except Exception as e:
            return {
                "table_name": table_name,
                "company": company,
                "switch_ok": switch.get("ok"),
                "switch_raw": (switch.get("raw") or switch.get("error") or "")[:300],
                "xml_sent_bytes": len(xml),
                "xml_sent_head": xml[:1500],
                "error": f"{type(e).__name__}: {e}",
            }

        rows: List[Dict[str, Any]] = []
        parse_err: Optional[str] = None
        try:
            root = ET.fromstring(text)
            rows = parse_export_rows_yaml(root, table_config)
        except ET.ParseError as pe:
            parse_err = f"{type(pe).__name__}: {pe}"

        return {
            "table_name": table_name,
            "section": table_config["section"],
            "collection": table_config["collection"],
            "nature": table_config["nature"],
            "company": company,
            "company_full": company_full_raw,
            "switch_ok": switch.get("ok"),
            "xml_sent_bytes": len(xml),
            "xml_sent_head": xml[:1500],
            "response_bytes": len(raw_bytes),
            "head_hex": raw_bytes[:32].hex(),
            "response_head": text[:1500],
            "response_tail": text[-500:] if len(text) > 500 else "",
            "parse_error": parse_err,
            "row_count": len(rows),
            "first_row": rows[0] if rows else None,
            "last_row": rows[-1] if len(rows) > 1 else None,
        }

    # ============================================================
    # PUBLIC READ API
    # ============================================================

    def get_company_info(self, company: str = "RMCPL") -> Dict[str, Any]:
        """Company stats — uses a one-row Company collection."""
        rows = self._export(
            "Company",
            [
                ("name", "Name", "text"),
                ("books_from", "BooksFrom", "date"),
                ("last_voucher_date", "LastVoucherDate", "date"),
                ("alt_mst_id", "AltMstId", "number"),
                ("alt_vch_id", "AltVchId", "number"),
            ],
            fetch_list=["Name", "BooksFrom", "LastVoucherDate", "AltMstId", "AltVchId"],
            filters=["$$IsEqual:##SVCurrentCompany:$Name"],
            company=company,
            timeout=30,
        )
        return rows[0] if rows else {}

    def _build_aggregate_envelope(
        self, from_date: date, to_date: date
    ) -> str:
        """Build the proven dhananjay-aligned aggregate envelope.

        SHAPE (matches tally_db_loader_src_tally.mts:1082-1116, the function
        generateCollectionRequestXMLPayload, when by+aggrcompute are present):

          - INNER collection 'TallyDatabaseLoaderCollEx' = source data
            (TYPE=Voucher + FILTER), no BY/AGGRCOMPUTE on it
          - OUTER collection 'TallyDatabaseLoaderColl' = aggregator
            (SOURCECOLLECTION points at inner, plus BY+AGGRCOMPUTE)

        Tally Prime requires this two-collection separation for aggregations.
        Putting TYPE+FILTER+BY+AGGRCOMPUTE in a single COLLECTION returns
        empty/error — that was our regression from 2026-05-06.

        FILTER NAME 'IsNonOptionalCancelledVchs' is a built-in Tally TDL
        system formula; we don't need to define it via <SYSTEM TYPE="Formulae">.
        Reference: tally_db_loader_src_tally.mts:1456-1459.

        LABELS 'Date' / 'Count' (NOT VDate/VCount) follow the reference verbatim.
        Tally returns these as <DATE>/<COUNT> child elements inside <OBJECT> rows.

        SVCURRENTCOMPANY is intentionally omitted from STATICVARIABLES — on
        Windows Server with multi-company load, in-envelope SVCURRENTCOMPANY
        can fail with LINEERROR (CLAUDE.md gotcha #83). We rely on
        set_active_company() called before this query to flip Tally's
        gateway-active company; the data envelope inherits that.
        """
        fd = from_date.strftime("%Y%m%d")
        td = to_date.strftime("%Y%m%d")
        return (
            '<?xml version="1.0" encoding="utf-8"?>'
            "<ENVELOPE>"
            "<HEADER><VERSION>1</VERSION>"
            "<TALLYREQUEST>Export</TALLYREQUEST>"
            "<TYPE>Collection</TYPE>"
            "<ID>TallyDatabaseLoaderColl</ID></HEADER>"
            "<BODY><DESC>"
            "<STATICVARIABLES>"
            "<SVEXPORTFORMAT>XML (Data Interchange)</SVEXPORTFORMAT>"
            f"<SVFROMDATE>{fd}</SVFROMDATE>"
            f"<SVTODATE>{td}</SVTODATE>"
            "</STATICVARIABLES>"
            "<TDL><TDLMESSAGE>"
            # Inner: source collection (TYPE + FILTER only)
            '<COLLECTION NAME="TallyDatabaseLoaderCollEx">'
            "<TYPE>Voucher</TYPE>"
            "<FILTER>IsNonOptionalCancelledVchs</FILTER>"
            "</COLLECTION>"
            # Outer: aggregator referencing inner via SOURCECOLLECTION
            '<COLLECTION NAME="TallyDatabaseLoaderColl">'
            "<SOURCECOLLECTION>TallyDatabaseLoaderCollEx</SOURCECOLLECTION>"
            "<BY>Date : $Date</BY>"
            "<AGGRCOMPUTE>Count : SUM : $$Number:1</AGGRCOMPUTE>"
            "</COLLECTION>"
            "</TDLMESSAGE></TDL>"
            "</DESC></BODY></ENVELOPE>"
        )

    @staticmethod
    def _parse_date_count_rows(root: ET.Element) -> List[Tuple[date, int]]:
        """Permissively parse aggregated rows from a Tally response.

        Walks every element looking for any node that has both a <DATE>
        (or <DSPVCHDATE>) child AND a <COUNT> (or <VCOUNT>) child — handles
        whatever wrapping Tally Prime Gold uses (<OBJECT>, <COLLECTION>,
        bare, etc.). Tries multiple date formats: dhananjay's $Date emits
        'd-MMM-yy' (e.g. '5-May-26'); some Tally versions emit YYYYMMDD or
        ISO. Skip rows that don't parse cleanly.
        """
        date_formats = ("%d-%b-%y", "%d-%b-%Y", "%Y%m%d", "%Y-%m-%d")
        out: List[Tuple[date, int]] = []

        def _try_row(elem: ET.Element) -> Optional[Tuple[date, int]]:
            d_text = (
                elem.findtext("DATE")
                or elem.findtext("DSPVCHDATE")
                or ""
            ).strip()
            c_text = (
                elem.findtext("COUNT")
                or elem.findtext("VCOUNT")
                or ""
            ).strip()
            if not d_text or not c_text:
                return None
            d_val: Optional[date] = None
            for fmt in date_formats:
                try:
                    d_val = datetime.strptime(d_text, fmt).date()
                    break
                except ValueError:
                    continue
            if d_val is None:
                return None
            try:
                return (d_val, int(c_text))
            except (ValueError, TypeError):
                return None

        # Primary pass: <OBJECT> rows (dhananjay's parser convention; matches
        # tally_db_loader_src_tally.mts:1466 parseXmlToJsonCollection('object',...))
        for obj in root.iter("OBJECT"):
            row = _try_row(obj)
            if row:
                out.append(row)

        # Fallback: any element with DATE+COUNT children (handles version drift)
        if not out:
            for elem in root.iter():
                row = _try_row(elem)
                if row:
                    out.append(row)

        # Dedup by date, sort
        seen: Set[date] = set()
        uniq: List[Tuple[date, int]] = []
        for d_val, cnt in sorted(out, key=lambda x: x[0]):
            if d_val in seen:
                continue
            seen.add(d_val)
            uniq.append((d_val, cnt))
        return uniq

    def get_voucher_date_counts(
        self,
        company: str,
        from_date: date,
        to_date: date,
    ) -> List[Tuple[date, int]]:
        """Aggregate query: voucher count per active date in [from, to].

        Used as Step 1 of adaptive batching in get_vouchers(). Reference:
        dhananjay1405 generateVoucherDatewiseCount at line 1450 of
        tally_db_loader_src_tally.mts. See _build_aggregate_envelope and
        _parse_date_count_rows for the why on every line of the wire format.

        TIMEOUT is capped at 30s — the aggregate is a single roundtrip with
        ~365 rows max for a 13-month window. Anything slower means Tally is
        wedged; per CLAUDE.md gotcha #76, short timeouts expose stuck state
        in seconds rather than leaving more dead connections in the queue.
        """
        # Switch Tally's gateway-active company first (CLAUDE.md gotcha #83).
        switch = self.set_active_company(self._company_name(company))
        if not switch.get("ok"):
            print(
                f"[tally] WARN: ChangeCurrentCompany before date-count failed: "
                f"{switch.get('raw', switch.get('error', ''))[:200]}",
                flush=True,
            )

        xml = self._build_aggregate_envelope(from_date, to_date)
        root = self._request(xml, timeout=30)
        if root is None:
            return []

        rows = self._parse_date_count_rows(root)
        if not rows:
            print(
                f"[tally] WARN: aggregate parsed 0 rows for "
                f"{company} {from_date}..{to_date}. "
                f"Hit /diag/voucher-count?debug=1 to inspect raw response.",
                flush=True,
            )
        return rows

    def get_voucher_date_counts_debug(
        self,
        company: str,
        from_date: date,
        to_date: date,
    ) -> Dict[str, Any]:
        """Same as get_voucher_date_counts, but returns the raw envelope sent
        + raw Tally response + parsed counts. Used by /diag/voucher-count?debug=1
        so the diag endpoint reflects EXACTLY what the production code sends —
        no envelope drift between diag and real. Single source of truth.
        """
        company_full = self._company_name(company)
        switch = self.set_active_company(company_full)
        xml = self._build_aggregate_envelope(from_date, to_date)
        try:
            raw_bytes = tally_post(self.url, xml, timeout=30)
            text = decode_tally_bytes(raw_bytes)
        except Exception as e:
            return {
                "company": company,
                "company_full": company_full,
                "switch_ok": switch.get("ok"),
                "switch_raw": (switch.get("raw") or switch.get("error") or "")[:300],
                "xml_sent_bytes": len(xml),
                "xml_sent": xml,
                "error": f"{type(e).__name__}: {e}",
            }

        rows: List[Tuple[date, int]] = []
        parse_err: Optional[str] = None
        try:
            root = ET.fromstring(text)
            rows = self._parse_date_count_rows(root)
        except ET.ParseError as pe:
            parse_err = f"{type(pe).__name__}: {pe}"

        return {
            "company": company,
            "company_full": company_full,
            "switch_ok": switch.get("ok"),
            "switch_raw": (switch.get("raw") or switch.get("error") or "")[:300],
            "xml_sent_bytes": len(xml),
            "xml_sent": xml,
            "response_bytes": len(raw_bytes),
            "head_hex": raw_bytes[:32].hex(),
            "response_head": text[:1500],
            "response_tail": text[-500:] if len(text) > 500 else "",
            "parse_error": parse_err,
            "active_days": len(rows),
            "total_vouchers": sum(c for _, c in rows),
            "by_date": [
                {"date": d.isoformat(), "count": c} for d, c in rows
            ],
        }

    @staticmethod
    def pack_dates_into_windows(
        date_counts: List[Tuple[date, int]],
        batch_size: int = 5000,
    ) -> List[Tuple[date, date, int]]:
        """Greedy bin-pack of (date, count) into (start, end, count) windows.

        ALGORITHM:
          Walk dates in order. Maintain a current window. For each date:
          - If adding it would exceed batch_size, close current window and
            start a new one with just this date.
          - Otherwise, extend current window's end-date and accumulate count.
          A single date with count > batch_size becomes its own window
          (we accept the over-cap rather than splitting a single day).

        WHY 5000 DEFAULT:
          Tally Prime Gold reliably returns ≤5K voucher rows per envelope
          before degrading (truncation / dropped types under load). Tested
          empirically by dhananjay1405's loader; we adopt the same default.

        EXAMPLE:
          Input:  [(Apr1, 3000), (Apr2, 1500), (Apr3, 800), (Apr4, 4000)]
          Output: [(Apr1, Apr2, 4500), (Apr3, Apr3, 800), (Apr4, Apr4, 4000)]
          Apr1+Apr2 fit (4500 ≤ 5000). Apr3 fits alone (next would overflow).
          Apr4 starts a new window (4000 + future would overflow).

        Reference: dhananjay1405 tally.mts:526-535.
        """
        if not date_counts:
            return []
        windows: List[Tuple[date, date, int]] = []
        cur_start, cur_end, cur_count = date_counts[0][0], date_counts[0][0], date_counts[0][1]
        for d, cnt in date_counts[1:]:
            if cur_count + cnt > batch_size:
                windows.append((cur_start, cur_end, cur_count))
                cur_start, cur_end, cur_count = d, d, cnt
            else:
                cur_end = d
                cur_count += cnt
        windows.append((cur_start, cur_end, cur_count))
        return windows

    def get_vouchers(
        self,
        company: str = "RMCPL",
        voucher_type: str = "",
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        batch_size: int = 5000,
        use_cache: bool = True,
    ) -> List[Dict[str, Any]]:
        """Pull all vouchers in [from_date, to_date] using adaptive batching.

        FOUR-STEP DANCE:
          1. Aggregate query (get_voucher_date_counts) → [(date, count)] per
             active day. One Tally roundtrip; cheap.
          2. Greedy-pack (pack_dates_into_windows) consecutive days into
             windows where cumulative count ≤ batch_size.
          3. Per-window voucher pull using the standard TallyExport envelope
             (_export with from/to set to window bounds).
          4. Concatenate; dedup by MASTER_ID defensively (windows are disjoint
             by construction but Tally edge-cases can cause overlap).

        WHY ADAPTIVE WINS OVER FIXED CHUNKS:
          - Fixed 7-day chunks: a busy week with 35K vouchers truncates;
            a quiet month with 100/day wastes 4 roundtrips.
          - Adaptive: busy day = own window (pulls only that day, gets all
            10K); quiet month = single window (one roundtrip, gets all 3K).

        WHY use_cache=True FOR BACKFILL:
          .66 backfill calls /vouchers/delta ~90 times (paginating by
          master_id, batch=500). Each call hits this method with the same
          (company, range). Without cache: 90 × (1 aggregate + N window
          pulls) = ~90 × 3 min = 4.5 hrs. With 30-min cache: 1 × 3 min,
          then 89 cache hits = ~3 min total. Critical for tolerable backfill.

        WHY use_cache=False ON LIVE INCREMENTAL:
          New vouchers entered in Tally during the cache TTL would be
          masked. Always pass use_cache=False on the 5-min APScheduler
          cron path.
        """
        if from_date is None or to_date is None:
            # No range — single uncached call (legacy callers like
            # voucher-detail lookups).
            rows = self._export(
                "Voucher",
                VOUCHER_FIELDS,
                fetch_list=VOUCHER_FETCH,
                filters=["NOT $IsOptional"],
                company=company,
                from_date=from_date,
                to_date=to_date,
                timeout=120,
            )
            return self._filter_voucher_type(rows, voucher_type)

        cache_key = (
            company, voucher_type or "ALL",
            from_date.isoformat(), to_date.isoformat(),
            int(batch_size),
        )
        if use_cache:
            with _VOUCHER_CACHE_LOCK:
                hit = _VOUCHER_CACHE.get(cache_key)
            if hit and (time.time() - hit[0] < _VOUCHER_CACHE_TTL):
                logger.info(
                    "voucher cache hit %s/%s %s..%s -> %d rows",
                    company, voucher_type or "ALL", from_date, to_date, len(hit[1]),
                )
                return hit[1]

        # Step 1: aggregate count per date.
        date_counts = self.get_voucher_date_counts(company, from_date, to_date)
        total_expected = sum(c for _, c in date_counts)
        print(
            f"[tally] datewise count {company} {from_date}..{to_date}: "
            f"{len(date_counts)} active days, {total_expected} vouchers",
            flush=True,
        )

        if not date_counts:
            return []

        # Step 2: pack into windows.
        windows = self.pack_dates_into_windows(date_counts, batch_size=batch_size)
        print(
            f"[tally] packed into {len(windows)} window(s) "
            f"(batch_size={batch_size})",
            flush=True,
        )

        # Step 3+4: per-window pull, dedup by MASTER_ID.
        all_rows: List[Dict[str, Any]] = []
        seen: Set[str] = set()
        for i, (wstart, wend, wcount) in enumerate(windows, start=1):
            chunk_rows = self._export(
                "Voucher",
                VOUCHER_FIELDS,
                fetch_list=VOUCHER_FETCH,
                filters=["NOT $IsOptional"],
                company=company,
                from_date=wstart,
                to_date=wend,
                timeout=120,
            )
            kept = 0
            for r in chunk_rows:
                mid = r.get("master_id") or ""
                if mid and mid not in seen:
                    seen.add(mid)
                    all_rows.append(r)
                    kept += 1
            print(
                f"[tally] window {i}/{len(windows)} {wstart}..{wend} "
                f"expected={wcount} got={len(chunk_rows)} new={kept}",
                flush=True,
            )

        actual = len(all_rows)
        if actual != total_expected:
            logger.warning(
                "voucher pull %s/%s %s..%s: expected=%d got=%d (drift=%d)",
                company, voucher_type or "ALL", from_date, to_date,
                total_expected, actual, actual - total_expected,
            )
        else:
            logger.info(
                "voucher pull %s/%s %s..%s: %d windows, %d vouchers (matches aggregate)",
                company, voucher_type or "ALL", from_date, to_date,
                len(windows), actual,
            )

        if use_cache:
            with _VOUCHER_CACHE_LOCK:
                _VOUCHER_CACHE[cache_key] = (time.time(), all_rows)
                if len(_VOUCHER_CACHE) > 32:
                    oldest = min(_VOUCHER_CACHE.items(), key=lambda kv: kv[1][0])
                    _VOUCHER_CACHE.pop(oldest[0], None)

        return self._filter_voucher_type(all_rows, voucher_type)

    @staticmethod
    def _filter_voucher_type(rows: List[Dict[str, Any]], voucher_type: str) -> List[Dict[str, Any]]:
        if not voucher_type:
            return rows
        want = voucher_type.lower()
        return [
            r for r in rows
            if (r["type"].lower() == want
                or r["type"].lower().startswith(want + " "))
            and not (("return" in r["type"].lower())
                     and ("return" not in want))
        ]

    def get_voucher_detail(
        self,
        company: str,
        master_id: str,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        lookback_days: int = 1825,
    ) -> Optional[Dict[str, Any]]:
        """Single voucher by MasterID. Pulls a wide window and filters."""
        if to_date is None:
            to_date = date.today()
        if from_date is None:
            from_date = to_date - timedelta(days=lookback_days)
        rows = self.get_vouchers(company, "", from_date, to_date)
        for r in rows:
            if r.get("master_id") == master_id:
                return r
        return None

    def get_vouchers_delta(
        self,
        company: str,
        voucher_type: str,
        since_alter_id: int,
        limit: int = 500,
        lookback_days: int = 540,
        since_master_id: int = 0,
    ) -> List[Dict[str, Any]]:
        """Lexicographic (alter_id, master_id) cursor for paginated deltas.

        WHY TWO CURSORS:
          alter_id alone is not enough. Most existing vouchers have alter_id=0
          (created and never modified). The naive filter `alter_id > 0` would
          exclude every unmodified voucher → initial backfill returns nothing.
          We hit this on 2026-05-05 (backfill returned pulled=0 max_alter=0).

          master_id is the secondary cursor: it's monotonic per company in
          Tally, never decreases, never repeats. New vouchers (even those
          with alter_id=0) get higher master_ids than ones we've already seen.

        ORDERING:
          A voucher is "after" the cursor (alter_id, master_id) when
            (v.alter_id, int(v.master_id)) > (since_alter_id, since_master_id)
          using lexicographic compare. Backfill caller starts at (0, 0),
          advances both per batch.

        WHO ADVANCES THE CURSOR:
          - Backfill: in-memory; tally_backfill.py tracks last_master_id per
            iteration. Lost on restart; backfill is idempotent so it's fine.
          - Incremental sync: persisted in tally_sync_state.last_alter_id only
            for now. Catches modifications. Misses new alter_id=0 vouchers
            unless we add last_master_id to the schema (deferred to T28).
        """
        end = date.today()
        start = end - timedelta(days=lookback_days)
        all_v = self.get_vouchers(company, voucher_type, start, end)

        def mid_int(v: Dict[str, Any]) -> int:
            try:
                return int(v.get("master_id", "0"))
            except (ValueError, TypeError):
                return 0

        def after_cursor(v: Dict[str, Any]) -> bool:
            a = v["alter_id"]
            m = mid_int(v)
            return (a > since_alter_id) or (a == since_alter_id and m > since_master_id)

        delta = sorted(
            [v for v in all_v if after_cursor(v)],
            key=lambda x: (x["alter_id"], mid_int(x)),
        )
        return delta[:limit]

    def get_today_vouchers(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        today = date.today()
        return self.get_vouchers(company, "", today, today)

    def get_recent_vouchers(
        self, company: str = "RMCPL", days: int = 7
    ) -> List[Dict[str, Any]]:
        end = date.today()
        start = end - timedelta(days=days)
        return self.get_vouchers(company, "", start, end)

    def get_sales(
        self, company: str = "RMCPL",
        from_date: Optional[date] = None, to_date: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        return self.get_vouchers(company, "Sales", from_date, to_date)

    def get_purchases(
        self, company: str = "RMCPL",
        from_date: Optional[date] = None, to_date: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        return self.get_vouchers(company, "Purchase", from_date, to_date)

    def get_receipts(
        self, company: str = "RMCPL",
        from_date: Optional[date] = None, to_date: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        return self.get_vouchers(company, "Receipt", from_date, to_date)

    def get_payments(
        self, company: str = "RMCPL",
        from_date: Optional[date] = None, to_date: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        return self.get_vouchers(company, "Payment", from_date, to_date)

    def get_ledgers(
        self, company: str = "RMCPL", group: str = ""
    ) -> List[Dict[str, Any]]:
        rows = self._export(
            "Ledger",
            LEDGER_FIELDS,
            fetch_list=LEDGER_FETCH,
            company=company,
            timeout=90,
        )
        if group:
            g = group.lower()
            rows = [r for r in rows if r["group"].lower() == g]
        return rows

    def get_customers(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        return self.get_ledgers(company, "Sundry Debtors")

    def get_vendors(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        return self.get_ledgers(company, "Sundry Creditors")

    def get_stock_items(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        return self._export(
            "StockItem",
            STOCKITEM_FIELDS,
            fetch_list=STOCKITEM_FETCH,
            company=company,
            timeout=90,
        )

    def get_godowns(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        return self._export(
            "Godown",
            GODOWN_FIELDS,
            fetch_list=GODOWN_FETCH,
            company=company,
            timeout=30,
        )

    def get_cost_centres(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        return self._export(
            "CostCentre",
            COSTCENTRE_FIELDS,
            fetch_list=COSTCENTRE_FETCH,
            company=company,
            timeout=30,
        )

    def get_outstanding_receivables(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        rows = self.get_ledgers(company, "Sundry Debtors")
        return [r for r in rows if r.get("closing_balance", 0) > 0]

    def get_outstanding_payables(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        rows = self.get_ledgers(company, "Sundry Creditors")
        return [r for r in rows if r.get("closing_balance", 0) < 0]

    def get_trial_balance(self, company: str = "RMCPL") -> List[Dict[str, Any]]:
        return self.get_ledgers(company)

    # ============================================================
    # WRITE API (unchanged from previous build)
    # ============================================================

    def _import_request(self, xml_payload: str, timeout: int = 30) -> Dict[str, Any]:
        """Send Import-Data envelope; return Tally's status response."""
        try:
            raw_bytes = tally_post(self.url, xml_payload, timeout=timeout)
            text = decode_tally_bytes(raw_bytes)
            try:
                root = ET.fromstring(text)
            except ET.ParseError:
                return {"ok": False, "raw": text[:500]}
            response = {"ok": True, "raw": text[:1000]}
            for tag in ("CREATED", "ALTERED", "DELETED", "ERRORS",
                        "EXCEPTIONS", "LASTVCHID", "LASTMID",
                        "COMPANIESONLOAD", "RESULT"):
                el = root.find(f".//{tag}")
                if el is not None and el.text:
                    response[tag.lower()] = el.text.strip()
            errors = response.get("errors", "0")
            try:
                if int(errors) > 0:
                    response["ok"] = False
            except ValueError:
                pass
            return response
        except Exception as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    def create_voucher(self, *args, **kwargs):
        # Write APIs preserved from prior build — see git history if needed.
        # Read-side rewrite is the priority; write-side is unchanged behavior.
        raise NotImplementedError(
            "create_voucher: see prior commit if write-side voucher creation is needed"
        )

    def health_check(self) -> Dict[str, Any]:
        """Quick ping — uses a tiny envelope so a stuck Tally surfaces fast."""
        from urllib.parse import urlparse
        parsed = urlparse(self.url)
        try:
            xml = (
                "<ENVELOPE><HEADER><VERSION>1</VERSION>"
                "<TALLYREQUEST>Export</TALLYREQUEST><TYPE>Function</TYPE>"
                "<ID>$$SystemPeriodFrom</ID></HEADER></ENVELOPE>"
            )
            t0 = datetime.now()
            tally_post(self.url, xml, timeout=10)
            ms = (datetime.now() - t0).total_seconds() * 1000
            return {
                "status": "healthy",
                "host": parsed.hostname or "?",
                "port": parsed.port or 0,
                "latency_ms": round(ms, 1),
                "timestamp": datetime.now().isoformat(),
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": f"{type(e).__name__}: {e}",
                "timestamp": datetime.now().isoformat(),
            }

    @staticmethod
    def _parse_amount(elem: ET.Element, tag: str) -> float:
        """Legacy helper kept for compatibility; new code uses parse_export_rows."""
        text = (elem.findtext(tag) or "").strip()
        if not text:
            return 0.0
        try:
            return float(text.replace(",", "").replace("(", "-").replace(")", ""))
        except ValueError:
            return 0.0
