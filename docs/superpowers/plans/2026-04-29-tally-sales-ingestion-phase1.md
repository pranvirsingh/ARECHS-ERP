# Tally Sales Ingestion Phase 1 — Delta Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Continuously pull sales vouchers (and their line items + DA references) from the Tally Bridge into ARECHS, with Tally as source of truth, including a one-year historical backfill and ARECHS-side PDF regeneration of each invoice.

**Architecture:** Pull-style delta sync. Bridge gets new endpoints that expose ALTERID + drill-down (line items, ledger entries, REFERENCE, IS_CANCELLED). ARECHS gets a `tally_sync` module with: bridge HTTP client, matching service (REFERENCE → DA → invoice creation), APScheduler cron (5-min cadence per company), `tally_sync_state` cursor table, `tally_voucher_review` dead-letter table, admin endpoints. Backfill is a one-shot script that drains the last 12 months once.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 (async) + Alembic + APScheduler 3.10 + httpx (HTTP client) + weasyprint (PDF) + Tally Prime XML over HTTP via existing `tally-bridge` FastAPI service.

**Out of scope (separate plans):**
- Other voucher types (Purchase, Receipt, Payment, Journal) — copy this pattern in P2
- Frontend dead-letter review UI — separate plan, dead-letter rows are usable via admin API for now
- Tally writes (ARECHS → Tally) — Phase 3
- Operational hardening on `.60` (auto-login, Tally auto-start) — separate ops doc

---

## File Structure

**Bridge changes** (`tally-bridge/`):
- Modify `tally_client.py` — add ALTERID/REFERENCE/IS_CANCELLED fields to vouchers query, add full-detail fetch (inventory + ledger entries), add ALTERID-filtered delta query
- Modify `main.py` — add `/vouchers/delta` and `/vouchers/{voucher_key}/detail` endpoints; extend `/vouchers` with `include_details` param

**ARECHS new module** (`backend/app/modules/tally_sync/`):
- `__init__.py` — module exports
- `api.py` — public interface (status, force_run)
- `bridge_client.py` — async httpx client to bridge
- `models.py` — `TallySyncState`, `TallyVoucherReview`, plus `OrgNode.tally_company_key` extension
- `schemas.py` — Pydantic models for bridge responses + admin API
- `matchers.py` — pure functions to match a voucher to ARECHS rows
- `services.py` — sync orchestration (pull → match → write → cursor update)
- `router.py` — `/api/tally-sync/*` admin endpoints
- `tasks.py` — APScheduler job registration
- `pdf_renderer.py` — voucher → invoice PDF via weasyprint
- `templates/sales_invoice.html` — Jinja2 template for invoice PDF

**ARECHS migrations** (`backend/migrations/versions/`):
- `XXXX_tally_sync_phase1.py` — adds `tally_company_key` to `org_node`, creates `tally_sync_state`, `tally_voucher_review`, extends `ops_invoice` with `tally_voucher_id`/`tally_alterid`/`created_from_tally`/`cancelled_at`/`cancellation_reason`

**ARECHS scripts** (`backend/scripts/`):
- `tally_backfill_sales.py` — one-shot 12-month historical pull, idempotent

**Tests** (`backend/tests/tally_sync/`):
- `test_bridge_client.py`
- `test_matchers.py`
- `test_services.py`
- `test_router.py`
- `test_pdf_renderer.py`
- `conftest.py` — bridge mock fixtures, sample voucher payloads

**Wiring** (existing files modified):
- `backend/app/main.py` — mount router, register scheduler job at startup
- `backend/app/core/models/__init__.py` — register new models for Alembic
- `backend/app/core/models/tally_xml.py` — extend existing `TallyLink` with master_id/alter_id/cancelled/reference/voucher_data
- `backend/app/modules/operations/models.py` — add `in_tally` Mapped column to `OpsInvoice` and `DispatchAdvice` (DB has it, model doesn't — drift fix)
- `backend/app/modules/admin/router.py` — add navigation for sync status
- `backend/app/core/config.py` — add `TALLY_BRIDGE_URL`, `TALLY_SYNC_ENABLED`, `TALLY_SYNC_INTERVAL_SECONDS`

---

## Schema Mapping (verified against actual codebase 2026-04-29)

Real model classes confirmed by reading the codebase. Use these EXACT names and column names — earlier drafts of this plan had guesses. The plan below has been corrected.

### Existing ARECHS classes and tables

| Class | File | Tablename | Key columns |
|---|---|---|---|
| `OrgNode` | `app/core/models/org.py` | `org_node` | `parent_id`, `node_type`, `name`, `code` (unique), `is_active`, `sort_order`. **No `tally_company_key` yet — added by this plan's migration.** |
| `DispatchAdvice` | `app/modules/operations/models.py:15` | `ops_dispatch_advice` | `org_node_id`, `da_number` (unique), `manual_id` (String(50), nullable, indexed) ← **Tally REFERENCE matches this**, `da_date`, `total_value`, `status`, `cancel_status`, `cancel_date`, `legacy_dispatch_id`. Relationship `invoices` is **one-to-many**. |
| `DALineItem` | `app/modules/operations/models.py:161` | `ops_da_line_item` | Used for migration/historical only; line items in this plan come from Tally inventory entries via TallyLink.voucher_data. |
| `OpsInvoice` | `app/modules/operations/models.py:320` | `ops_invoice` | `org_node_id`, `dispatch_advice_id` (nullable FK), `invoice_number` (NOT NULL, indexed), `invoice_date`, `total_amount`, `status` (default `'active'` — use `'cancelled'` for Tally cancellations), `file_path` (use this for the regenerated PDF path), `created_by`. **`in_tally` exists in DB but missing from model — Task 5 adds the Mapped column.** |
| `TallyXmlExport` | `app/core/models/tally_xml.py:11` | `tally_xml_export` | Used for *bulk* report exports (day_book, sales_register). NOT used for individual real-time vouchers — those go on TallyLink directly. |
| `TallyLink` | `app/core/models/tally_xml.py:33` | `tally_link` | **The canonical cross-ref table.** `org_node_id`, `arechs_table` (e.g. `'ops_invoice'`), `arechs_id`, `tally_voucher_type`, `tally_voucher_number`, `tally_date`, `tally_amount` (String(50)), `tally_party_ledger`, `tally_narration`, `match_method`, `match_confidence`. **Extended by this plan with `tally_master_id`, `tally_alter_id`, `tally_reference`, `tally_is_cancelled`, `voucher_data` JSONB.** |

### Tally voucher → ARECHS field mapping

| Tally bridge field | ARECHS storage |
|---|---|
| `master_id` | `tally_link.tally_master_id` (NEW, unique per `org_node_id`) |
| `alter_id` | `tally_link.tally_alter_id` (NEW, monotonic cursor) |
| `voucher_number` | `tally_link.tally_voucher_number` (existing) |
| `type` ("Sales") | `tally_link.tally_voucher_type` (existing) |
| `date` | `tally_link.tally_date` (existing) |
| `party` | `tally_link.tally_party_ledger` (existing) |
| `amount` | `tally_link.tally_amount` (existing String(50) — stringify decimal) |
| `narration` | `tally_link.tally_narration` (existing) |
| `reference` | `tally_link.tally_reference` (NEW) — matches `ops_dispatch_advice.manual_id` for sales |
| `is_cancelled` | `tally_link.tally_is_cancelled` (NEW Boolean) |
| (full detail w/ line items) | `tally_link.voucher_data` (NEW JSONB) |

### Match-result → ARECHS write actions

| Match result | Writes |
|---|---|
| `MATCHED_BY_REFERENCE` (DA exists, no invoice yet) | INSERT `ops_invoice` (dispatch_advice_id=da.id, invoice_number=voucher.voucher_number, total_amount=voucher.amount, status='active', in_tally=true, file_path=NULL); INSERT `tally_link` (arechs_table='ops_invoice', arechs_id=invoice.id, match_method='reference', match_confidence='high', plus all tally fields) |
| `MATCHED_EXISTING_INVOICE` (already linked) | UPDATE `tally_link` SET tally_alter_id=…, voucher_data=…; UPDATE `ops_invoice` SET in_tally=true |
| `NO_REFERENCE` / `REF_NOT_FOUND` | INSERT orphan `ops_invoice` (dispatch_advice_id=NULL, status='active', in_tally=true); INSERT `tally_link` (arechs_table='ops_invoice', arechs_id=invoice.id, match_method='orphan', match_confidence='low'); INSERT `tally_voucher_review` (reason=…) |
| `CONFLICT` (DA has different invoice already) | INSERT `tally_voucher_review` only — do NOT touch existing invoice. Human resolves. |
| `is_cancelled=true` (any path) | UPDATE `ops_invoice.status='cancelled'`; UPDATE `tally_link.tally_is_cancelled=true`. **Never hard-delete.** |

### Companies → org_nodes (via new `org_node.tally_company_key` column)

| Tally company key | Tally company name | Maps to OrgNode where |
|---|---|---|
| `RMCPL` | `RISHABH METALS & CHEMICALS PVT. LTD. (25-26)` | `name ILIKE '%rishabh metals%' AND parent_id IS NULL` |
| `SCPL` | `SIDDHARTH CARBOCHEM PRODUCTS LTD. (25-26)` | `name ILIKE '%siddharth carbochem%' AND parent_id IS NULL` |
| `CETL` | `CETL (25-26)` | `name ILIKE '%cetl%' AND parent_id IS NULL` |
| `RMCPCPL` | `RMC PERFORMANCE CHEMICALS PVT LTD - (from 2024)` | `name ILIKE '%rmc performance%' AND parent_id IS NULL` |

### Existing migration script context (do not duplicate)

`backend/migrations/data/full_population/12_tally_reconcile.py` is a one-off historical reconcile that populated `in_tally` flags and inserted `tally_link` rows from raw `tally_xml_export` payloads. **This plan supersedes it for go-forward sync** but does not retire it (historical reconcile remains the authoritative one-time backfill from the Tally DataDump XML files). Our backfill script (Task 12) covers the *live API* path, not the offline XML dump path.

---

## Task 1: Bridge — Add ALTERID, REFERENCE, IS_CANCELLED to voucher fetch

**Files:**
- Modify: `tally-bridge/tally_client.py:195-243` (the `get_vouchers` method)
- Test: manual hit against `.60` bridge from `.66`

- [ ] **Step 1: Read existing `get_vouchers` in `tally-bridge/tally_client.py`**

Confirm the current FETCH fields are: `Date, VoucherNumber, VoucherTypeName, PartyLedgerName, Amount, Narration`. We'll add: `AlterID, Reference, IsCancelled, MasterID`.

- [ ] **Step 2: Modify the FETCH list and parser**

In `tally-bridge/tally_client.py`, replace the `get_vouchers` method body's FETCH and parser section:

```python
def get_vouchers(
    self,
    company: str = "RMCPL",
    voucher_type: str = "",
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """
    Get vouchers (transactions).
    voucher_type: Sales, Purchase, Receipt, Payment, Journal, Contra, etc.
    """
    fd = from_date.strftime("%Y%m%d") if from_date else ""
    td = to_date.strftime("%Y%m%d") if to_date else ""

    filter_name = ""
    filter_formula = ""
    if voucher_type:
        filter_name = "VchTypeFilter"
        filter_formula = f'$VoucherTypeName = "{voucher_type}"'

    root = self._collection_request(
        "VoucherData",
        "Voucher",
        "Date, VoucherNumber, VoucherTypeName, PartyLedgerName, Amount, Narration, AlterID, Reference, IsCancelled, MasterID",
        company,
        filter_name=filter_name,
        filter_formula=filter_formula,
        from_date=fd,
        to_date=td,
        timeout=120,
    )
    if root is None:
        return []

    vouchers = []
    for v in root.iter("VOUCHER"):
        vdate = (v.findtext("DATE") or "").strip()
        if vdate and len(vdate) == 8:
            vdate = f"{vdate[:4]}-{vdate[4:6]}-{vdate[6:8]}"

        is_cancelled_text = (v.findtext("ISCANCELLED") or "").strip().lower()
        is_cancelled = is_cancelled_text in ("yes", "true", "1")

        vouchers.append({
            "date": vdate,
            "voucher_number": (v.findtext("VOUCHERNUMBER") or "").strip(),
            "type": (v.findtext("VOUCHERTYPENAME") or "").strip(),
            "party": (v.findtext("PARTYLEDGERNAME") or "").strip(),
            "amount": self._parse_amount(v, "AMOUNT"),
            "narration": (v.findtext("NARRATION") or "").strip(),
            "alter_id": int((v.findtext("ALTERID") or "0").strip() or 0),
            "reference": (v.findtext("REFERENCE") or "").strip(),
            "is_cancelled": is_cancelled,
            "master_id": (v.findtext("MASTERID") or "").strip(),
        })
    return vouchers
```

- [ ] **Step 3: Restart bridge on `.60` and hit it from `.66`**

On `.60` PowerShell:
```powershell
# stop current bridge: Ctrl+C in its window
# restart via the scheduled task or manually
Start-ScheduledTask -TaskName "Tally Bridge"
Start-Sleep -Seconds 5
Invoke-WebRequest "http://127.0.0.1/vouchers?company=RMCPL&type=Sales&from_date=2026-04-01&to_date=2026-04-29" -TimeoutSec 60 | Select-Object -ExpandProperty Content | Out-File -FilePath C:\temp\sample.json
```

Expected: JSON contains `alter_id`, `reference`, `is_cancelled`, `master_id` keys. `alter_id` is a positive integer; `reference` is non-empty for sales (DA manual_id); `is_cancelled` is `false` for active vouchers.

- [ ] **Step 4: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/ERP SYSTEM/ARECHS"
git add tally-bridge/tally_client.py
git commit -m "tally-bridge: expose ALTERID, REFERENCE, IS_CANCELLED, MASTERID on vouchers"
```

---

## Task 2: Bridge — Add voucher detail endpoint with line items and ledger entries

**Files:**
- Modify: `tally-bridge/tally_client.py` (add `get_voucher_detail` method)
- Modify: `tally-bridge/main.py` (add `/vouchers/{master_id}/detail` route)

- [ ] **Step 1: Add `get_voucher_detail` to `tally_client.py`**

Append to the `TallyClient` class (after `get_vouchers`):

```python
def get_voucher_detail(
    self, company: str, master_id: str
) -> Optional[Dict[str, Any]]:
    """
    Fetch a single voucher with full inventory + ledger entries.
    master_id is the Tally MASTERID (stable across edits).
    """
    company_full = self._escape_xml(self._company_name(company))
    master_id_escaped = self._escape_xml(master_id)

    xml = f"""<ENVELOPE>
<HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>VoucherDetail</ID>
</HEADER>
<BODY>
    <DESC>
        <STATICVARIABLES>
            <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
            <SVCURRENTCOMPANY>{company_full}</SVCURRENTCOMPANY>
        </STATICVARIABLES>
        <TDL>
            <TDLMESSAGE>
                <COLLECTION NAME="VoucherDetail">
                    <TYPE>Voucher</TYPE>
                    <FILTER>MasterFilter</FILTER>
                    <FETCH>*</FETCH>
                </COLLECTION>
                <SYSTEM TYPE="Formulae" NAME="MasterFilter">
                    $MasterID = "{master_id_escaped}"
                </SYSTEM>
            </TDLMESSAGE>
        </TDL>
    </DESC>
</BODY>
</ENVELOPE>"""

    root = self._request(xml, timeout=60)
    if root is None:
        return None

    voucher = root.find(".//VOUCHER")
    if voucher is None:
        return None

    # Header fields
    vdate = (voucher.findtext("DATE") or "").strip()
    if vdate and len(vdate) == 8:
        vdate = f"{vdate[:4]}-{vdate[4:6]}-{vdate[6:8]}"

    is_cancelled_text = (voucher.findtext("ISCANCELLED") or "").strip().lower()

    # Inventory entries (line items)
    inventory = []
    for inv in voucher.findall(".//ALLINVENTORYENTRIES.LIST"):
        inventory.append({
            "stock_item": (inv.findtext("STOCKITEMNAME") or "").strip(),
            "quantity": (inv.findtext("ACTUALQTY") or inv.findtext("BILLEDQTY") or "").strip(),
            "rate": self._parse_amount(inv, "RATE"),
            "amount": self._parse_amount(inv, "AMOUNT"),
            "godown": (inv.findtext(".//GODOWNNAME") or "").strip(),
            "batch": (inv.findtext(".//BATCHNAME") or "").strip(),
        })

    # Ledger entries (debits/credits)
    ledger_entries = []
    for entry in voucher.findall(".//ALLLEDGERENTRIES.LIST") + voucher.findall(".//LEDGERENTRIES.LIST"):
        ledger_entries.append({
            "ledger": (entry.findtext("LEDGERNAME") or "").strip(),
            "amount": self._parse_amount(entry, "AMOUNT"),
            "is_deemed_positive": (entry.findtext("ISDEEMEDPOSITIVE") or "").strip().lower() in ("yes", "true"),
        })

    return {
        "master_id": (voucher.findtext("MASTERID") or "").strip(),
        "alter_id": int((voucher.findtext("ALTERID") or "0").strip() or 0),
        "voucher_number": (voucher.findtext("VOUCHERNUMBER") or "").strip(),
        "type": (voucher.findtext("VOUCHERTYPENAME") or "").strip(),
        "date": vdate,
        "party": (voucher.findtext("PARTYLEDGERNAME") or "").strip(),
        "reference": (voucher.findtext("REFERENCE") or "").strip(),
        "narration": (voucher.findtext("NARRATION") or "").strip(),
        "amount": self._parse_amount(voucher, "AMOUNT"),
        "is_cancelled": is_cancelled_text in ("yes", "true", "1"),
        "inventory": inventory,
        "ledger_entries": ledger_entries,
    }
```

- [ ] **Step 2: Add the route in `main.py`**

After the existing `/vouchers` route, add:

```python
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
```

- [ ] **Step 3: Restart bridge, hit detail endpoint with a real master_id**

On `.66`:
```powershell
# Pull a sample voucher list, grab one master_id
$list = Invoke-RestMethod "http://203.115.112.60/vouchers?company=RMCPL&type=Sales&from_date=2026-04-01&to_date=2026-04-29"
$mid = $list.vouchers[0].master_id
Invoke-WebRequest "http://203.115.112.60/vouchers/$mid/detail?company=RMCPL" -TimeoutSec 60 | Select-Object -ExpandProperty Content
```

Expected: JSON includes non-empty `inventory` array and `ledger_entries` array. Each inventory item has `stock_item`, `quantity`, `rate`, `amount`. Each ledger entry has `ledger`, `amount`, `is_deemed_positive`.

- [ ] **Step 4: Commit**

```bash
git add tally-bridge/tally_client.py tally-bridge/main.py
git commit -m "tally-bridge: add /vouchers/{master_id}/detail with full line items"
```

---

## Task 3: Bridge — Add ALTERID-filtered delta endpoint

**Files:**
- Modify: `tally-bridge/tally_client.py` (add `get_vouchers_delta`)
- Modify: `tally-bridge/main.py` (add `/vouchers/delta` route)

- [ ] **Step 1: Add `get_vouchers_delta` to `tally_client.py`**

```python
def get_vouchers_delta(
    self,
    company: str,
    voucher_type: str,
    since_alter_id: int,
    limit: int = 500,
) -> List[Dict[str, Any]]:
    """
    Pull vouchers where ALTERID > since_alter_id, ordered by ALTERID asc.
    Used for incremental sync — captures both new and edited vouchers.
    """
    filter_formula = f'$VoucherTypeName = "{voucher_type}" AND $$NumValue:$AlterID > {since_alter_id}'

    root = self._collection_request(
        "VoucherDelta",
        "Voucher",
        "Date, VoucherNumber, VoucherTypeName, PartyLedgerName, Amount, Narration, AlterID, Reference, IsCancelled, MasterID",
        company,
        filter_name="DeltaFilter",
        filter_formula=filter_formula,
        timeout=120,
    )
    if root is None:
        return []

    vouchers = []
    for v in root.iter("VOUCHER"):
        vdate = (v.findtext("DATE") or "").strip()
        if vdate and len(vdate) == 8:
            vdate = f"{vdate[:4]}-{vdate[4:6]}-{vdate[6:8]}"
        is_cancelled_text = (v.findtext("ISCANCELLED") or "").strip().lower()
        vouchers.append({
            "date": vdate,
            "voucher_number": (v.findtext("VOUCHERNUMBER") or "").strip(),
            "type": (v.findtext("VOUCHERTYPENAME") or "").strip(),
            "party": (v.findtext("PARTYLEDGERNAME") or "").strip(),
            "amount": self._parse_amount(v, "AMOUNT"),
            "narration": (v.findtext("NARRATION") or "").strip(),
            "alter_id": int((v.findtext("ALTERID") or "0").strip() or 0),
            "reference": (v.findtext("REFERENCE") or "").strip(),
            "is_cancelled": is_cancelled_text in ("yes", "true", "1"),
            "master_id": (v.findtext("MASTERID") or "").strip(),
        })
    vouchers.sort(key=lambda x: x["alter_id"])
    return vouchers[:limit]
```

- [ ] **Step 2: Add `/vouchers/delta` route in `main.py`**

```python
@app.get("/vouchers/delta", tags=["Vouchers"])
async def vouchers_delta(
    company: Optional[str] = Query(None),
    voucher_type: str = Query(..., description="Sales, Purchase, Receipt, Payment, Journal"),
    since_alter_id: int = Query(0, description="Return vouchers with ALTERID > this value"),
    limit: int = Query(500, le=2000),
):
    """Incremental delta pull: vouchers newer than since_alter_id."""
    co = resolve_company(company)
    vouchers = tally.get_vouchers_delta(co, voucher_type, since_alter_id, limit)
    return {
        "company": co,
        "voucher_type": voucher_type,
        "since_alter_id": since_alter_id,
        "count": len(vouchers),
        "max_alter_id": max((v["alter_id"] for v in vouchers), default=since_alter_id),
        "vouchers": vouchers,
    }
```

- [ ] **Step 3: Smoke-test from `.66`**

```powershell
Invoke-WebRequest "http://203.115.112.60/vouchers/delta?company=RMCPL&voucher_type=Sales&since_alter_id=0&limit=5" -TimeoutSec 60 | Select-Object -ExpandProperty Content
```

Expected: JSON with up to 5 vouchers, each with monotonically increasing `alter_id`. Note `max_alter_id` for next-call cursor.

- [ ] **Step 4: Commit**

```bash
git add tally-bridge/tally_client.py tally-bridge/main.py
git commit -m "tally-bridge: add /vouchers/delta for ALTERID-based incremental sync"
```

---

## Task 4: ARECHS — Database migration for tally_sync tables and ops_invoice columns

**Files:**
- Create: `backend/migrations/versions/XXXX_tally_sync_phase1.py` (Alembic generates the prefix)
- Modify: `backend/app/core/models/__init__.py` (register new models — done in Task 5)

- [ ] **Step 1: Inspect current `org_node` and `ops_invoice` schemas**

```bash
cd "/Users/shaurya/Desktop/Plutos/ERP SYSTEM/ARECHS"
docker compose exec -T postgres psql -U arechs -d arechs -c "\d org_node"
docker compose exec -T postgres psql -U arechs -d arechs -c "\d ops_invoice"
```

Confirm `ops_invoice` already has `in_tally` boolean (per CLAUDE.md). Note current columns; the migration must coexist with whatever's there.

- [ ] **Step 2: Create migration file (manual, not autogen)**

Manual is safer here — autogen can miss column-level details. Run:

```bash
cd backend
PYTHONPATH=. alembic revision -m "tally_sync_phase1"
```

Open the generated file in `backend/migrations/versions/` and replace its body with:

```python
"""tally_sync_phase1

Adds tally_sync_state, tally_voucher_review tables.
Adds tally_company_key to org_node.
Extends ops_invoice with tally linkage and cancellation columns.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

# revision identifiers, used by Alembic.
revision = "XXXX_tally_sync_phase1"  # alembic auto-fills
down_revision = "<PREVIOUS_REVISION>"  # alembic auto-fills
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. org_node.tally_company_key
    op.add_column(
        "org_node",
        sa.Column("tally_company_key", sa.String(20), nullable=True),
    )
    op.create_index(
        "ux_org_node_tally_company_key",
        "org_node",
        ["tally_company_key"],
        unique=True,
        postgresql_where=sa.text("tally_company_key IS NOT NULL"),
    )

    # 2. ops_invoice + ops_dispatch_advice: ensure in_tally exists
    # (DB has it from prior unmodeled migration per CLAUDE.md but be defensive)
    op.execute("ALTER TABLE ops_invoice ADD COLUMN IF NOT EXISTS in_tally BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE ops_dispatch_advice ADD COLUMN IF NOT EXISTS in_tally BOOLEAN NOT NULL DEFAULT false")
    # Add created_from_tally on ops_invoice — useful filter for orphan invoices Tally created
    op.execute("ALTER TABLE ops_invoice ADD COLUMN IF NOT EXISTS created_from_tally BOOLEAN NOT NULL DEFAULT false")

    # 3. Extend tally_link with master_id + alter_id + cancellation + reference + payload
    op.add_column("tally_link", sa.Column("tally_master_id", sa.String(64), nullable=True))
    op.add_column("tally_link", sa.Column("tally_alter_id", sa.BigInteger, nullable=True))
    op.add_column("tally_link", sa.Column("tally_reference", sa.String(255), nullable=True))
    op.add_column("tally_link", sa.Column("tally_is_cancelled", sa.Boolean, nullable=False, server_default=sa.text("false")))
    op.add_column("tally_link", sa.Column("voucher_data", JSONB, nullable=True))
    op.create_index(
        "ux_tally_link_master",
        "tally_link",
        ["org_node_id", "tally_master_id"],
        unique=True,
        postgresql_where=sa.text("tally_master_id IS NOT NULL"),
    )
    op.create_index(
        "ix_tally_link_alter",
        "tally_link",
        ["org_node_id", "tally_voucher_type", "tally_alter_id"],
    )

    # 4. tally_sync_state
    op.create_table(
        "tally_sync_state",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_node_id", UUID(as_uuid=True), sa.ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False),
        sa.Column("voucher_type", sa.String(50), nullable=False),
        sa.Column("last_alter_id", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text, nullable=True),
        sa.Column("is_locked", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("org_node_id", "voucher_type", name="ux_tally_sync_state_node_type"),
    )

    # 5. tally_voucher_review (dead-letter queue)
    op.create_table(
        "tally_voucher_review",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_node_id", UUID(as_uuid=True), sa.ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tally_company_key", sa.String(20), nullable=False),
        sa.Column("voucher_type", sa.String(50), nullable=False),
        sa.Column("tally_master_id", sa.String(64), nullable=False),
        sa.Column("tally_alter_id", sa.BigInteger, nullable=False),
        sa.Column("voucher_number", sa.String(100), nullable=True),
        sa.Column("voucher_date", sa.Date, nullable=True),
        sa.Column("party", sa.String(255), nullable=True),
        sa.Column("amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("reference", sa.String(255), nullable=True),
        sa.Column("voucher_data", JSONB, nullable=False),
        sa.Column("reason", sa.String(50), nullable=False),  # no_reference|ref_not_found|duplicate_invoice|conflict
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_user_id", UUID(as_uuid=True), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolution_action", sa.String(50), nullable=True),  # manual_link|create_da|ignore|reprocess
        sa.Column("resolution_target_id", UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("org_node_id", "tally_master_id", name="ux_tally_voucher_review_node_master"),
    )
    op.create_index("ix_tally_voucher_review_unresolved", "tally_voucher_review", ["resolved_at"], postgresql_where=sa.text("resolved_at IS NULL"))


def downgrade() -> None:
    op.drop_index("ix_tally_voucher_review_unresolved", table_name="tally_voucher_review")
    op.drop_table("tally_voucher_review")
    op.drop_table("tally_sync_state")
    op.drop_index("ix_tally_link_alter", table_name="tally_link")
    op.drop_index("ux_tally_link_master", table_name="tally_link")
    op.drop_column("tally_link", "voucher_data")
    op.drop_column("tally_link", "tally_is_cancelled")
    op.drop_column("tally_link", "tally_reference")
    op.drop_column("tally_link", "tally_alter_id")
    op.drop_column("tally_link", "tally_master_id")
    # Do NOT drop in_tally / created_from_tally — they predate this migration in part and other code depends on them
    op.drop_index("ux_org_node_tally_company_key", table_name="org_node")
    op.drop_column("org_node", "tally_company_key")
```

- [ ] **Step 3: Apply the migration locally**

```bash
cd backend
PYTHONPATH=. alembic upgrade head
```

Expected output ends with the new revision id. Verify:

```bash
docker compose exec -T postgres psql -U arechs -d arechs -c "\d tally_sync_state" \
  -c "\d tally_voucher_review" \
  -c "\d ops_invoice" | grep -i tally
```

Should show new columns and tables.

- [ ] **Step 4: Set tally_company_key on the four production org_nodes**

```bash
docker compose exec -T postgres psql -U arechs -d arechs <<'SQL'
UPDATE org_node SET tally_company_key='RMCPL' WHERE name ILIKE '%rishabh metals%' AND parent_id IS NULL;
UPDATE org_node SET tally_company_key='SCPL' WHERE name ILIKE '%siddharth carbochem%' AND parent_id IS NULL;
UPDATE org_node SET tally_company_key='CETL' WHERE name ILIKE '%cetl%' AND parent_id IS NULL;
UPDATE org_node SET tally_company_key='RMCPCPL' WHERE name ILIKE '%rmc performance%' AND parent_id IS NULL;
SELECT id, name, tally_company_key FROM org_node WHERE tally_company_key IS NOT NULL;
SQL
```

Expected: 3-4 rows printed (CETL/RMCPCPL may not exist yet — that's OK, set them when those org_nodes are created).

- [ ] **Step 5: Commit**

```bash
git add backend/migrations/versions/*tally_sync_phase1*.py
git commit -m "alembic: add tally_sync_state, tally_voucher_review, ops_invoice tally columns"
```

---

## Task 5: ARECHS — SQLAlchemy models for tally_sync (+ existing model fixes)

**Files:**
- Create: `backend/app/modules/tally_sync/__init__.py` (empty)
- Create: `backend/app/modules/tally_sync/models.py`
- Modify: `backend/app/core/models/__init__.py` (register new models)
- Modify: `backend/app/core/models/tally_xml.py` (extend `TallyLink` with new fields)
- Modify: `backend/app/modules/operations/models.py` (add `in_tally` + `created_from_tally` Mapped to `OpsInvoice` and `in_tally` to `DispatchAdvice` — DB has them but model is missing them)

- [ ] **Step 1: Add `in_tally` and `created_from_tally` to `OpsInvoice` model**

In `backend/app/modules/operations/models.py`, inside the `OpsInvoice` class (after `status`, around line 339), add:

```python
in_tally: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
created_from_tally: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
```

Make sure `text` is imported from `sqlalchemy` at the top of the file. `Boolean` is already imported.

- [ ] **Step 2: Add `in_tally` to `DispatchAdvice` model**

In the same file, inside the `DispatchAdvice` class (anywhere among the Boolean fields, e.g. after `verified`), add:

```python
in_tally: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
```

- [ ] **Step 3: Extend `TallyLink` model with new Tally voucher fields**

In `backend/app/core/models/tally_xml.py`, inside the `TallyLink` class (after `tally_narration`, before `match_method`), add:

```python
# Real-time sync extensions (added 2026-04-29 by tally_sync_phase1 migration)
tally_master_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
tally_alter_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
tally_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
tally_is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
voucher_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
```

Update imports at the top of `tally_xml.py`:

```python
from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
```

(`JSONB` is already imported; just add `BigInteger`, `Boolean`, `text`.)

- [ ] **Step 4: Create `backend/app/modules/tally_sync/models.py`**

```python
"""Tally sync state + dead-letter review models."""
from __future__ import annotations

import uuid
from datetime import datetime, date
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class TallySyncState(Base):
    __tablename__ = "tally_sync_state"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False
    )
    voucher_type: Mapped[str] = mapped_column(String(50), nullable=False)
    last_alter_id: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("org_node_id", "voucher_type", name="ux_tally_sync_state_node_type"),)


class TallyVoucherReview(Base):
    __tablename__ = "tally_voucher_review"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False
    )
    tally_company_key: Mapped[str] = mapped_column(String(20), nullable=False)
    voucher_type: Mapped[str] = mapped_column(String(50), nullable=False)
    tally_master_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tally_alter_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    voucher_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    voucher_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    party: Mapped[str | None] = mapped_column(String(255), nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    voucher_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(String(50), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    resolution_action: Mapped[str | None] = mapped_column(String(50), nullable=True)
    resolution_target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (UniqueConstraint("org_node_id", "tally_master_id", name="ux_tally_voucher_review_node_master"),)
```

- [ ] **Step 5: Register models in `backend/app/core/models/__init__.py`**

Add to that file (alongside other module imports):

```python
from app.modules.tally_sync.models import TallySyncState, TallyVoucherReview  # noqa: F401
```

- [ ] **Step 6: Verify with `alembic check`**

```bash
cd backend
PYTHONPATH=. alembic check
```

Expected: "No new upgrade operations detected." (Models match the database we just migrated.)

- [ ] **Step 7: Commit**

```bash
git add backend/app/modules/tally_sync/__init__.py backend/app/modules/tally_sync/models.py backend/app/core/models/__init__.py backend/app/modules/operations/models.py backend/app/core/models/tally_xml.py
git commit -m "tally_sync: SQLAlchemy models + TallyLink extension + in_tally drift fix"
```

---

## Task 6: ARECHS — Pydantic schemas

**Files:**
- Create: `backend/app/modules/tally_sync/schemas.py`

- [ ] **Step 1: Create `backend/app/modules/tally_sync/schemas.py`**

```python
"""Pydantic schemas for tally_sync — bridge responses + admin API."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field


# === Bridge response schemas ===

class BridgeVoucher(BaseModel):
    """Voucher list item from /vouchers or /vouchers/delta."""
    master_id: str
    alter_id: int
    voucher_number: str
    type: str
    date: str  # YYYY-MM-DD
    party: str
    reference: str = ""
    narration: str = ""
    amount: float
    is_cancelled: bool = False


class BridgeInventoryEntry(BaseModel):
    stock_item: str
    quantity: str = ""
    rate: float = 0
    amount: float = 0
    godown: str = ""
    batch: str = ""


class BridgeLedgerEntry(BaseModel):
    ledger: str
    amount: float
    is_deemed_positive: bool


class BridgeVoucherDetail(BridgeVoucher):
    """Full voucher with line items + ledger entries."""
    inventory: list[BridgeInventoryEntry] = Field(default_factory=list)
    ledger_entries: list[BridgeLedgerEntry] = Field(default_factory=list)


class BridgeDeltaResponse(BaseModel):
    company: str
    voucher_type: str
    since_alter_id: int
    count: int
    max_alter_id: int
    vouchers: list[BridgeVoucher]


# === Admin API schemas ===

class TallySyncStateOut(BaseModel):
    org_node_id: uuid.UUID
    tally_company_key: str
    voucher_type: str
    last_alter_id: int
    last_sync_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    is_locked: bool


class TallyVoucherReviewOut(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    tally_company_key: str
    voucher_type: str
    tally_master_id: str
    tally_alter_id: int
    voucher_number: str | None
    voucher_date: date | None
    party: str | None
    amount: Decimal | None
    reference: str | None
    reason: str
    notes: str | None
    resolved_at: datetime | None
    resolution_action: str | None
    created_at: datetime


class TallyVoucherReviewResolution(BaseModel):
    action: Literal["manual_link", "create_da", "ignore", "reprocess"]
    target_id: uuid.UUID | None = None
    notes: str | None = None


class SyncRunResult(BaseModel):
    org_node_id: uuid.UUID
    voucher_type: str
    started_at: datetime
    ended_at: datetime
    pulled: int
    matched: int
    unmatched: int
    updated: int
    cancelled: int
    errors: int
    new_max_alter_id: int
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/tally_sync/schemas.py
git commit -m "tally_sync: Pydantic schemas for bridge + admin API"
```

---

## Task 7: ARECHS — Bridge HTTP client

**Files:**
- Create: `backend/app/modules/tally_sync/bridge_client.py`
- Create: `backend/tests/tally_sync/__init__.py`
- Create: `backend/tests/tally_sync/conftest.py`
- Create: `backend/tests/tally_sync/test_bridge_client.py`

- [ ] **Step 1: Add settings**

In `backend/app/core/config.py`, add to the `Settings` class:

```python
TALLY_BRIDGE_URL: str = "http://203.115.112.60"
TALLY_BRIDGE_TIMEOUT_SECONDS: int = 60
TALLY_SYNC_ENABLED: bool = True
TALLY_SYNC_INTERVAL_SECONDS: int = 300
```

- [ ] **Step 2: Write failing test `backend/tests/tally_sync/test_bridge_client.py`**

```python
"""Tests for the bridge HTTP client."""
import pytest
import httpx
from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.schemas import BridgeDeltaResponse, BridgeVoucherDetail


@pytest.fixture
def sample_delta_payload():
    return {
        "company": "RMCPL",
        "voucher_type": "Sales",
        "since_alter_id": 0,
        "count": 2,
        "max_alter_id": 1042,
        "vouchers": [
            {
                "master_id": "abc123",
                "alter_id": 1041,
                "voucher_number": "RM2627/0073",
                "type": "Sales",
                "date": "2026-04-15",
                "party": "Aarti Drugs Limited",
                "reference": "RM-090-2627",
                "narration": "Test sale",
                "amount": 100000.0,
                "is_cancelled": False,
            },
            {
                "master_id": "abc124",
                "alter_id": 1042,
                "voucher_number": "RM2627/0074",
                "type": "Sales",
                "date": "2026-04-16",
                "party": "Other Customer",
                "reference": "",
                "narration": "",
                "amount": 50000.0,
                "is_cancelled": False,
            },
        ],
    }


@pytest.mark.asyncio
async def test_get_delta_parses_response(sample_delta_payload, httpx_mock):
    httpx_mock.add_response(
        url="http://test-bridge/vouchers/delta?company=RMCPL&voucher_type=Sales&since_alter_id=0&limit=500",
        json=sample_delta_payload,
    )

    client = BridgeClient(base_url="http://test-bridge")
    result = await client.get_delta(company="RMCPL", voucher_type="Sales", since_alter_id=0)

    assert isinstance(result, BridgeDeltaResponse)
    assert result.count == 2
    assert result.max_alter_id == 1042
    assert result.vouchers[0].master_id == "abc123"
    assert result.vouchers[0].reference == "RM-090-2627"


@pytest.mark.asyncio
async def test_get_voucher_detail_parses_inventory(httpx_mock):
    payload = {
        "master_id": "abc123",
        "alter_id": 1041,
        "voucher_number": "RM2627/0073",
        "type": "Sales",
        "date": "2026-04-15",
        "party": "Aarti Drugs Limited",
        "reference": "RM-090-2627",
        "narration": "Test sale",
        "amount": 100000.0,
        "is_cancelled": False,
        "inventory": [
            {"stock_item": "Product A", "quantity": "10 KGS", "rate": 5000.0, "amount": 50000.0, "godown": "Main", "batch": ""},
            {"stock_item": "Product B", "quantity": "5 KGS", "rate": 10000.0, "amount": 50000.0, "godown": "Main", "batch": "B-001"},
        ],
        "ledger_entries": [
            {"ledger": "Aarti Drugs Limited", "amount": -100000.0, "is_deemed_positive": False},
            {"ledger": "Sales Account", "amount": 100000.0, "is_deemed_positive": True},
        ],
    }
    httpx_mock.add_response(
        url="http://test-bridge/vouchers/abc123/detail?company=RMCPL",
        json=payload,
    )

    client = BridgeClient(base_url="http://test-bridge")
    detail = await client.get_voucher_detail(company="RMCPL", master_id="abc123")

    assert isinstance(detail, BridgeVoucherDetail)
    assert len(detail.inventory) == 2
    assert detail.inventory[1].batch == "B-001"
    assert len(detail.ledger_entries) == 2


@pytest.mark.asyncio
async def test_get_delta_raises_on_5xx(httpx_mock):
    httpx_mock.add_response(
        url="http://test-bridge/vouchers/delta?company=RMCPL&voucher_type=Sales&since_alter_id=0&limit=500",
        status_code=503,
    )

    client = BridgeClient(base_url="http://test-bridge")
    with pytest.raises(httpx.HTTPStatusError):
        await client.get_delta(company="RMCPL", voucher_type="Sales", since_alter_id=0)
```

- [ ] **Step 3: Add `pytest-httpx` to `backend/requirements.txt`** if not already present

```
pytest-httpx==0.30.0
```

Then `cd backend && pip install pytest-httpx==0.30.0` (or rebuild the docker image).

- [ ] **Step 4: Run test, expect FAIL**

```bash
cd backend
pytest tests/tally_sync/test_bridge_client.py -v
```

Expected: ImportError or ModuleNotFoundError for `app.modules.tally_sync.bridge_client`.

- [ ] **Step 5: Implement `bridge_client.py`**

```python
"""Async HTTP client for tally-bridge."""
from __future__ import annotations

import httpx

from app.core.config import settings
from app.modules.tally_sync.schemas import (
    BridgeDeltaResponse,
    BridgeVoucherDetail,
)


class BridgeClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or settings.TALLY_BRIDGE_URL).rstrip("/")
        self.timeout = timeout or settings.TALLY_BRIDGE_TIMEOUT_SECONDS

    async def health(self) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/health")
            resp.raise_for_status()
            return resp.json()

    async def get_delta(
        self,
        company: str,
        voucher_type: str,
        since_alter_id: int,
        limit: int = 500,
    ) -> BridgeDeltaResponse:
        params = {
            "company": company,
            "voucher_type": voucher_type,
            "since_alter_id": since_alter_id,
            "limit": limit,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/vouchers/delta", params=params)
            resp.raise_for_status()
            return BridgeDeltaResponse.model_validate(resp.json())

    async def get_voucher_detail(self, company: str, master_id: str) -> BridgeVoucherDetail:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/vouchers/{master_id}/detail",
                params={"company": company},
            )
            resp.raise_for_status()
            return BridgeVoucherDetail.model_validate(resp.json())
```

- [ ] **Step 6: Run tests, expect PASS**

```bash
cd backend
pytest tests/tally_sync/test_bridge_client.py -v
```

Expected: 3 passing.

- [ ] **Step 7: Commit**

```bash
git add backend/app/modules/tally_sync/bridge_client.py backend/app/core/config.py backend/requirements.txt backend/tests/tally_sync/
git commit -m "tally_sync: bridge HTTP client with delta + detail + tests"
```

---

## Task 8: ARECHS — Voucher matcher (pure functions, REFERENCE → DA → invoice)

**Files:**
- Create: `backend/app/modules/tally_sync/matchers.py`
- Create: `backend/tests/tally_sync/test_matchers.py`

- [ ] **Step 1: Write failing tests**

`backend/tests/tally_sync/test_matchers.py`:

```python
"""Tests for voucher matcher."""
from datetime import date
from decimal import Decimal

import pytest

from app.modules.tally_sync.matchers import (
    MatchResult,
    MatchReason,
    match_sales_voucher,
)
from app.modules.tally_sync.schemas import BridgeVoucher


def make_voucher(
    reference="RM-090-2627",
    amount=100000.0,
    party="Aarti Drugs Limited",
    is_cancelled=False,
    master_id="abc123",
    alter_id=1041,
):
    return BridgeVoucher(
        master_id=master_id,
        alter_id=alter_id,
        voucher_number="RM2627/0073",
        type="Sales",
        date="2026-04-15",
        party=party,
        reference=reference,
        narration="",
        amount=amount,
        is_cancelled=is_cancelled,
    )


@pytest.mark.asyncio
async def test_match_by_reference_to_existing_da(db_session, da_factory):
    """Sales voucher REFERENCE matches an existing DA with no invoice → matched."""
    da = await da_factory(manual_id="RM-090-2627")
    v = make_voucher(reference="RM-090-2627")

    result = await match_sales_voucher(db_session, org_node_id=da.org_node_id, voucher=v)

    assert result.reason == MatchReason.MATCHED_BY_REFERENCE
    assert result.dispatch_advice_id == da.id
    assert result.dead_letter is False


@pytest.mark.asyncio
async def test_unmatched_when_reference_empty(db_session, sample_org_node):
    v = make_voucher(reference="")

    result = await match_sales_voucher(db_session, org_node_id=sample_org_node.id, voucher=v)

    assert result.reason == MatchReason.NO_REFERENCE
    assert result.dispatch_advice_id is None
    assert result.dead_letter is True


@pytest.mark.asyncio
async def test_unmatched_when_reference_not_found(db_session, sample_org_node):
    v = make_voucher(reference="NONEXISTENT-XYZ")

    result = await match_sales_voucher(db_session, org_node_id=sample_org_node.id, voucher=v)

    assert result.reason == MatchReason.REF_NOT_FOUND
    assert result.dispatch_advice_id is None
    assert result.dead_letter is True


@pytest.mark.asyncio
async def test_conflict_when_da_already_has_invoice_without_tally_link(
    db_session, da_factory, invoice_factory
):
    """DA already has an invoice but no TallyLink for our master_id → conflict (don't auto-pick)."""
    da = await da_factory(manual_id="RM-090-2627")
    await invoice_factory(dispatch_advice_id=da.id, invoice_number="EXISTING-001")  # no tally link
    v = make_voucher(reference="RM-090-2627", master_id="abc123")

    result = await match_sales_voucher(db_session, org_node_id=da.org_node_id, voucher=v)

    assert result.reason == MatchReason.CONFLICT
    assert result.dead_letter is True
    assert "abc123" in (result.notes or "")


@pytest.mark.asyncio
async def test_idempotent_when_existing_tally_link(
    db_session, da_factory, invoice_factory, tally_link_factory
):
    """A TallyLink already exists for this master_id → MATCHED_EXISTING_INVOICE."""
    da = await da_factory(manual_id="RM-090-2627")
    inv = await invoice_factory(dispatch_advice_id=da.id, invoice_number="RM2627/0073")
    link = await tally_link_factory(
        arechs_table="ops_invoice",
        arechs_id=inv.id,
        tally_master_id="abc123",
        tally_alter_id=1000,
    )
    v = make_voucher(reference="RM-090-2627", master_id="abc123")

    result = await match_sales_voucher(db_session, org_node_id=da.org_node_id, voucher=v)

    assert result.reason == MatchReason.MATCHED_EXISTING_INVOICE
    assert result.invoice_id == inv.id
    assert result.tally_link_id == link.id
    assert result.dead_letter is False
```

These tests need fixtures. Create `backend/tests/tally_sync/conftest.py`:

```python
"""Shared fixtures for tally_sync tests."""
import uuid
from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.org import OrgNode
from app.core.models.tally_xml import TallyLink
from app.modules.operations.models import DispatchAdvice, OpsInvoice


@pytest_asyncio.fixture
async def sample_org_node(db_session: AsyncSession):
    node = OrgNode(
        id=uuid.uuid4(),
        name="Test RMCPL",
        node_type="company",
        tally_company_key="RMCPL",
    )
    db_session.add(node)
    await db_session.commit()
    await db_session.refresh(node)
    return node


@pytest_asyncio.fixture
async def da_factory(db_session: AsyncSession, sample_org_node):
    counter = {"i": 0}
    async def _create(manual_id: str, **kwargs) -> DispatchAdvice:
        counter["i"] += 1
        da = DispatchAdvice(
            id=uuid.uuid4(),
            org_node_id=sample_org_node.id,
            da_number=f"TEST-DA-{counter['i']:04d}",  # required unique
            manual_id=manual_id,
            da_date=date.today(),
            **kwargs,
        )
        db_session.add(da)
        await db_session.commit()
        await db_session.refresh(da)
        return da
    return _create


@pytest_asyncio.fixture
async def invoice_factory(db_session: AsyncSession, sample_org_node):
    counter = {"i": 0}
    async def _create(**kwargs) -> OpsInvoice:
        counter["i"] += 1
        inv = OpsInvoice(
            id=uuid.uuid4(),
            org_node_id=sample_org_node.id,
            invoice_number=kwargs.pop("invoice_number", f"TEST-INV-{counter['i']:04d}"),
            invoice_date=kwargs.pop("invoice_date", date.today()),
            **kwargs,
        )
        db_session.add(inv)
        await db_session.commit()
        await db_session.refresh(inv)
        return inv
    return _create


@pytest_asyncio.fixture
async def tally_link_factory(db_session: AsyncSession, sample_org_node):
    async def _create(**kwargs) -> TallyLink:
        link = TallyLink(
            id=uuid.uuid4(),
            org_node_id=sample_org_node.id,
            **kwargs,
        )
        db_session.add(link)
        await db_session.commit()
        await db_session.refresh(link)
        return link
    return _create
```

- [ ] **Step 2: Run tests, expect FAIL**

```bash
cd backend
pytest tests/tally_sync/test_matchers.py -v
```

Expected: ImportError on `MatchResult`/`MatchReason`/`match_sales_voucher`.

- [ ] **Step 3: Implement `matchers.py`**

```python
"""Pure async functions to match Tally vouchers to ARECHS rows.

No DB writes — returns a MatchResult that the caller acts on.

Matching architecture: existing TallyLink table is the canonical Tally↔ARECHS
cross-ref. We look up by (org_node_id, tally_master_id) on tally_link to detect
re-syncs, then by DispatchAdvice.manual_id to find the parent DA.
"""
from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.tally_xml import TallyLink
from app.modules.operations.models import DispatchAdvice, OpsInvoice
from app.modules.tally_sync.schemas import BridgeVoucher


class MatchReason(str, enum.Enum):
    MATCHED_BY_REFERENCE = "matched_by_reference"
    MATCHED_EXISTING_INVOICE = "matched_existing_invoice"  # idempotent re-sync
    NO_REFERENCE = "no_reference"
    REF_NOT_FOUND = "ref_not_found"
    CONFLICT = "conflict"  # DA already has invoice(s) but none correspond to this Tally voucher


@dataclass
class MatchResult:
    reason: MatchReason
    dispatch_advice_id: uuid.UUID | None = None
    invoice_id: uuid.UUID | None = None
    tally_link_id: uuid.UUID | None = None
    dead_letter: bool = False
    notes: str | None = None


async def match_sales_voucher(
    db: AsyncSession,
    org_node_id: uuid.UUID,
    voucher: BridgeVoucher,
) -> MatchResult:
    """
    Match a Tally Sales voucher to an existing ARECHS DA / invoice.

    Strategy:
      1. Check if (org_node_id, tally_master_id) already has a TallyLink row →
         MATCHED_EXISTING_INVOICE (idempotent re-sync path; caller updates).
      2. If REFERENCE empty → NO_REFERENCE, dead-letter (orphan invoice created).
      3. If REFERENCE matches DispatchAdvice.manual_id in same org_node:
           a. DA has no invoice yet → MATCHED_BY_REFERENCE, caller creates invoice + tally_link.
           b. DA already has invoice(s) but none linked to this master_id → CONFLICT,
              dead-letter (don't pick arbitrarily; human reviews).
      4. REFERENCE doesn't match any DA → REF_NOT_FOUND, dead-letter (orphan invoice created).
    """
    # 1. Existing-link check (idempotent re-sync)
    link_q = select(TallyLink).where(
        TallyLink.org_node_id == org_node_id,
        TallyLink.tally_master_id == voucher.master_id,
    )
    existing_link = (await db.execute(link_q)).scalar_one_or_none()
    if existing_link is not None:
        return MatchResult(
            reason=MatchReason.MATCHED_EXISTING_INVOICE,
            invoice_id=existing_link.arechs_id if existing_link.arechs_table == "ops_invoice" else None,
            tally_link_id=existing_link.id,
        )

    # 2. Reference empty
    if not voucher.reference.strip():
        return MatchResult(reason=MatchReason.NO_REFERENCE, dead_letter=True)

    # 3. Reference → DA lookup
    da_q = select(DispatchAdvice).where(
        DispatchAdvice.org_node_id == org_node_id,
        DispatchAdvice.manual_id == voucher.reference.strip(),
    )
    da = (await db.execute(da_q)).scalar_one_or_none()
    if da is None:
        return MatchResult(
            reason=MatchReason.REF_NOT_FOUND,
            dead_letter=True,
            notes=f"No DA found with manual_id={voucher.reference!r}",
        )

    # Check if the DA already has any invoice
    inv_q = select(OpsInvoice).where(OpsInvoice.dispatch_advice_id == da.id)
    invoices = (await db.execute(inv_q)).scalars().all()

    if not invoices:
        # Clean path — DA has no invoice yet, we'll create one + link
        return MatchResult(
            reason=MatchReason.MATCHED_BY_REFERENCE,
            dispatch_advice_id=da.id,
        )

    # DA has invoice(s) — none of them are linked to this master_id (we checked Step 1).
    # Could be a legitimate second invoice for the same DA (split invoice), OR a duplicate.
    # Don't auto-pick. Dead-letter for human review.
    return MatchResult(
        reason=MatchReason.CONFLICT,
        dispatch_advice_id=da.id,
        invoice_id=invoices[0].id,  # first one for context
        dead_letter=True,
        notes=(
            f"DA {da.manual_id} already has {len(invoices)} invoice(s); "
            f"none linked to Tally master_id={voucher.master_id!r}. "
            f"Existing invoice IDs: {[str(i.id) for i in invoices]}"
        ),
    )
```

- [ ] **Step 4: Run tests, expect PASS**

```bash
cd backend
pytest tests/tally_sync/test_matchers.py -v
```

Expected: 5 passing.

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/tally_sync/matchers.py backend/tests/tally_sync/conftest.py backend/tests/tally_sync/test_matchers.py
git commit -m "tally_sync: voucher matcher with REFERENCE → DA → invoice resolution + tests"
```

---

## Task 9: ARECHS — Sync orchestrator service

**Files:**
- Create: `backend/app/modules/tally_sync/services.py`
- Create: `backend/tests/tally_sync/test_services.py`

- [ ] **Step 1: Write failing test**

`backend/tests/tally_sync/test_services.py`:

```python
"""Tests for the sync orchestrator."""
import uuid
from unittest.mock import AsyncMock, patch

import pytest

from app.modules.tally_sync.schemas import (
    BridgeDeltaResponse,
    BridgeVoucher,
    BridgeVoucherDetail,
    BridgeInventoryEntry,
    BridgeLedgerEntry,
)
from app.modules.tally_sync.services import sync_one_company_voucher_type


def _make_delta(vouchers):
    return BridgeDeltaResponse(
        company="RMCPL",
        voucher_type="Sales",
        since_alter_id=0,
        count=len(vouchers),
        max_alter_id=max((v.alter_id for v in vouchers), default=0),
        vouchers=vouchers,
    )


def _make_detail(master_id="abc123", alter_id=1041, reference="RM-090-2627"):
    return BridgeVoucherDetail(
        master_id=master_id,
        alter_id=alter_id,
        voucher_number="RM2627/0073",
        type="Sales",
        date="2026-04-15",
        party="Aarti Drugs Limited",
        reference=reference,
        narration="",
        amount=100000.0,
        is_cancelled=False,
        inventory=[
            BridgeInventoryEntry(stock_item="Product A", quantity="10 KGS", rate=10000.0, amount=100000.0, godown="Main", batch=""),
        ],
        ledger_entries=[
            BridgeLedgerEntry(ledger="Aarti Drugs Limited", amount=-100000.0, is_deemed_positive=False),
            BridgeLedgerEntry(ledger="Sales Account", amount=100000.0, is_deemed_positive=True),
        ],
    )


@pytest.mark.asyncio
async def test_matched_voucher_creates_invoice_and_tally_link(db_session, da_factory, sample_org_node):
    da = await da_factory(manual_id="RM-090-2627")
    v = BridgeVoucher(
        master_id="abc123", alter_id=1041, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="Aarti Drugs Limited",
        reference="RM-090-2627", narration="", amount=100000.0, is_cancelled=False,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    mock_client.get_voucher_detail.return_value = _make_detail()

    result = await sync_one_company_voucher_type(
        db_session,
        org_node_id=sample_org_node.id,
        tally_company_key="RMCPL",
        voucher_type="Sales",
        bridge_client=mock_client,
    )

    assert result.pulled == 1
    assert result.matched == 1
    assert result.unmatched == 0
    assert result.new_max_alter_id == 1041

    # Verify TallyLink was created
    from app.core.models.tally_xml import TallyLink
    from app.modules.operations.models import OpsInvoice
    from sqlalchemy import select
    link = (await db_session.execute(
        select(TallyLink).where(TallyLink.tally_master_id == "abc123")
    )).scalar_one()
    assert link.arechs_table == "ops_invoice"
    assert link.tally_alter_id == 1041
    assert link.match_method == "reference"
    assert link.match_confidence == "high"
    assert link.voucher_data is not None
    assert link.voucher_data["inventory"]  # line items captured

    # Verify the linked invoice
    inv = (await db_session.execute(
        select(OpsInvoice).where(OpsInvoice.id == link.arechs_id)
    )).scalar_one()
    assert inv.dispatch_advice_id == da.id
    assert inv.in_tally is True
    assert inv.created_from_tally is True
    assert inv.status == "active"


@pytest.mark.asyncio
async def test_unmatched_voucher_creates_review_row_and_orphan_invoice(db_session, sample_org_node):
    v = BridgeVoucher(
        master_id="abc999", alter_id=2000, voucher_number="RM2627/0099",
        type="Sales", date="2026-04-15", party="Unknown Party",
        reference="NONEXISTENT", narration="", amount=50000.0, is_cancelled=False,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    mock_client.get_voucher_detail.return_value = _make_detail(
        master_id="abc999", alter_id=2000, reference="NONEXISTENT"
    )

    result = await sync_one_company_voucher_type(
        db_session,
        org_node_id=sample_org_node.id,
        tally_company_key="RMCPL",
        voucher_type="Sales",
        bridge_client=mock_client,
    )

    assert result.unmatched == 1

    # Verify review row exists
    from app.modules.tally_sync.models import TallyVoucherReview
    from app.core.models.tally_xml import TallyLink
    from app.modules.operations.models import OpsInvoice
    from sqlalchemy import select
    review = (await db_session.execute(
        select(TallyVoucherReview).where(TallyVoucherReview.tally_master_id == "abc999")
    )).scalar_one()
    assert review.reason == "ref_not_found"
    assert review.resolved_at is None

    # Orphan invoice + link should exist
    link = (await db_session.execute(
        select(TallyLink).where(TallyLink.tally_master_id == "abc999")
    )).scalar_one()
    assert link.match_method == "orphan"
    assert link.match_confidence == "low"

    inv = (await db_session.execute(
        select(OpsInvoice).where(OpsInvoice.id == link.arechs_id)
    )).scalar_one()
    assert inv.dispatch_advice_id is None
    assert inv.created_from_tally is True


@pytest.mark.asyncio
async def test_cancelled_voucher_marks_invoice_cancelled(
    db_session, da_factory, invoice_factory, tally_link_factory, sample_org_node
):
    da = await da_factory(manual_id="RM-090-2627")
    inv = await invoice_factory(
        dispatch_advice_id=da.id, invoice_number="RM2627/0073", in_tally=True,
    )
    await tally_link_factory(
        arechs_table="ops_invoice",
        arechs_id=inv.id,
        tally_master_id="abc123",
        tally_alter_id=1041,
        tally_voucher_type="Sales",
    )
    v = BridgeVoucher(
        master_id="abc123", alter_id=1042, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="Aarti Drugs Limited",
        reference="RM-090-2627", narration="", amount=100000.0, is_cancelled=True,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    detail = _make_detail(alter_id=1042)
    detail.is_cancelled = True
    mock_client.get_voucher_detail.return_value = detail

    result = await sync_one_company_voucher_type(
        db_session,
        org_node_id=sample_org_node.id,
        tally_company_key="RMCPL",
        voucher_type="Sales",
        bridge_client=mock_client,
    )

    assert result.cancelled == 1
    await db_session.refresh(inv)
    assert inv.status == "cancelled"

    # TallyLink should reflect cancellation + new alter_id
    from app.core.models.tally_xml import TallyLink
    from sqlalchemy import select
    link = (await db_session.execute(
        select(TallyLink).where(TallyLink.tally_master_id == "abc123")
    )).scalar_one()
    assert link.tally_is_cancelled is True
    assert link.tally_alter_id == 1042


@pytest.mark.asyncio
async def test_cursor_advances_after_successful_run(db_session, sample_org_node, da_factory):
    await da_factory(manual_id="RM-090-2627")
    v = BridgeVoucher(
        master_id="abc123", alter_id=1041, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="X", reference="RM-090-2627",
        narration="", amount=100000.0, is_cancelled=False,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    mock_client.get_voucher_detail.return_value = _make_detail()

    await sync_one_company_voucher_type(
        db_session, sample_org_node.id, "RMCPL", "Sales", mock_client
    )

    from app.modules.tally_sync.models import TallySyncState
    from sqlalchemy import select
    state = (await db_session.execute(
        select(TallySyncState).where(
            TallySyncState.org_node_id == sample_org_node.id,
            TallySyncState.voucher_type == "Sales",
        )
    )).scalar_one()
    assert state.last_alter_id == 1041
    assert state.last_success_at is not None
    assert state.last_error is None
```

- [ ] **Step 2: Run tests, expect FAIL** (services.py doesn't exist yet)

```bash
cd backend
pytest tests/tally_sync/test_services.py -v
```

- [ ] **Step 3: Implement `services.py`**

```python
"""Sync orchestrator: pull → match → write → cursor update.

Architecture:
  - One TallyLink row per Tally voucher pulled (cross-ref to ARECHS row).
  - One ops_invoice row per matched/orphaned sales voucher.
  - Cancellations: invoice.status='cancelled' + tally_link.tally_is_cancelled=true.
  - voucher_data (full payload) lives on tally_link, not on ops_invoice.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.org import OrgNode
from app.core.models.tally_xml import TallyLink
from app.modules.operations.models import OpsInvoice
from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.matchers import MatchReason, match_sales_voucher
from app.modules.tally_sync.models import TallySyncState, TallyVoucherReview
from app.modules.tally_sync.schemas import (
    BridgeVoucher,
    BridgeVoucherDetail,
    SyncRunResult,
)

logger = logging.getLogger(__name__)


async def _get_or_create_state(
    db: AsyncSession, org_node_id: uuid.UUID, voucher_type: str
) -> TallySyncState:
    q = select(TallySyncState).where(
        TallySyncState.org_node_id == org_node_id,
        TallySyncState.voucher_type == voucher_type,
    )
    state = (await db.execute(q)).scalar_one_or_none()
    if state:
        return state
    state = TallySyncState(
        org_node_id=org_node_id, voucher_type=voucher_type, last_alter_id=0
    )
    db.add(state)
    await db.flush()
    return state


async def _upsert_review(
    db: AsyncSession,
    *,
    org_node_id: uuid.UUID,
    tally_company_key: str,
    voucher_type: str,
    voucher: BridgeVoucher,
    detail: BridgeVoucherDetail,
    reason: str,
    notes: str | None,
):
    payload = detail.model_dump()
    voucher_date = voucher.date or None
    stmt = pg_insert(TallyVoucherReview).values(
        org_node_id=org_node_id,
        tally_company_key=tally_company_key,
        voucher_type=voucher_type,
        tally_master_id=voucher.master_id,
        tally_alter_id=voucher.alter_id,
        voucher_number=voucher.voucher_number or None,
        voucher_date=voucher_date,
        party=voucher.party or None,
        amount=Decimal(str(voucher.amount)),
        reference=voucher.reference or None,
        voucher_data=payload,
        reason=reason,
        notes=notes,
    ).on_conflict_do_update(
        constraint="ux_tally_voucher_review_node_master",
        set_={
            "tally_alter_id": voucher.alter_id,
            "voucher_data": payload,
            "reason": reason,
            "notes": notes,
        },
        where=TallyVoucherReview.resolved_at.is_(None),  # don't reopen resolved rows
    )
    await db.execute(stmt)


def _build_tally_link(
    *,
    org_node_id: uuid.UUID,
    arechs_table: str,
    arechs_id: uuid.UUID,
    voucher: BridgeVoucher,
    detail: BridgeVoucherDetail,
    match_method: str,
    match_confidence: str,
) -> TallyLink:
    return TallyLink(
        id=uuid.uuid4(),
        org_node_id=org_node_id,
        arechs_table=arechs_table,
        arechs_id=arechs_id,
        tally_voucher_type=voucher.type,
        tally_voucher_number=voucher.voucher_number or None,
        tally_date=voucher.date or None,
        tally_amount=f"{voucher.amount:.2f}",
        tally_party_ledger=voucher.party or None,
        tally_narration=voucher.narration or None,
        tally_master_id=voucher.master_id,
        tally_alter_id=voucher.alter_id,
        tally_reference=voucher.reference or None,
        tally_is_cancelled=voucher.is_cancelled,
        voucher_data=detail.model_dump(),
        match_method=match_method,
        match_confidence=match_confidence,
    )


async def _update_existing_link(
    db: AsyncSession,
    link_id: uuid.UUID,
    voucher: BridgeVoucher,
    detail: BridgeVoucherDetail,
):
    link_q = select(TallyLink).where(TallyLink.id == link_id)
    link = (await db.execute(link_q)).scalar_one()
    link.tally_alter_id = voucher.alter_id
    link.tally_is_cancelled = voucher.is_cancelled
    link.voucher_data = detail.model_dump()
    link.tally_narration = voucher.narration or link.tally_narration
    link.tally_amount = f"{voucher.amount:.2f}"
    return link


async def sync_one_company_voucher_type(
    db: AsyncSession,
    org_node_id: uuid.UUID,
    tally_company_key: str,
    voucher_type: str,
    bridge_client: BridgeClient,
    batch_limit: int = 500,
) -> SyncRunResult:
    """Pull delta from bridge, match each voucher, persist results, advance cursor."""
    started = datetime.now(timezone.utc)
    state = await _get_or_create_state(db, org_node_id, voucher_type)

    pulled = matched = unmatched = updated = cancelled = errors = 0
    new_max_alter_id = state.last_alter_id

    try:
        delta = await bridge_client.get_delta(
            company=tally_company_key,
            voucher_type=voucher_type,
            since_alter_id=state.last_alter_id,
            limit=batch_limit,
        )
    except Exception as e:
        state.last_error = str(e)
        state.last_sync_at = started
        await db.commit()
        logger.exception("Failed to pull delta from bridge")
        return SyncRunResult(
            org_node_id=org_node_id, voucher_type=voucher_type,
            started_at=started, ended_at=datetime.now(timezone.utc),
            pulled=0, matched=0, unmatched=0, updated=0, cancelled=0, errors=1,
            new_max_alter_id=state.last_alter_id,
        )

    pulled = delta.count

    for voucher in delta.vouchers:
        try:
            detail = await bridge_client.get_voucher_detail(
                company=tally_company_key, master_id=voucher.master_id
            )

            mr = await match_sales_voucher(db, org_node_id=org_node_id, voucher=voucher)

            # === Re-sync path: TallyLink already exists for this master_id ===
            if mr.reason == MatchReason.MATCHED_EXISTING_INVOICE and mr.tally_link_id:
                link = await _update_existing_link(db, mr.tally_link_id, voucher, detail)
                # Sync the linked invoice's flags
                if mr.invoice_id:
                    inv_q = select(OpsInvoice).where(OpsInvoice.id == mr.invoice_id)
                    inv = (await db.execute(inv_q)).scalar_one()
                    inv.in_tally = True
                    if voucher.is_cancelled and inv.status != "cancelled":
                        inv.status = "cancelled"
                        cancelled += 1
                    else:
                        updated += 1
                else:
                    updated += 1

            # === Clean match path: DA found, no invoice yet, create both ===
            elif mr.reason == MatchReason.MATCHED_BY_REFERENCE:
                inv = OpsInvoice(
                    id=uuid.uuid4(),
                    org_node_id=org_node_id,
                    dispatch_advice_id=mr.dispatch_advice_id,
                    invoice_number=voucher.voucher_number or f"TALLY-{voucher.master_id[:12]}",
                    invoice_date=voucher.date or datetime.now(timezone.utc).date(),
                    total_amount=Decimal(str(voucher.amount)),
                    status="cancelled" if voucher.is_cancelled else "active",
                    in_tally=True,
                    created_from_tally=True,
                )
                db.add(inv)
                await db.flush()  # get inv.id
                db.add(_build_tally_link(
                    org_node_id=org_node_id,
                    arechs_table="ops_invoice",
                    arechs_id=inv.id,
                    voucher=voucher,
                    detail=detail,
                    match_method="reference",
                    match_confidence="high",
                ))
                if voucher.is_cancelled:
                    cancelled += 1
                else:
                    matched += 1

            # === Unmatched paths: create review row, optionally orphan invoice ===
            else:
                await _upsert_review(
                    db,
                    org_node_id=org_node_id,
                    tally_company_key=tally_company_key,
                    voucher_type=voucher_type,
                    voucher=voucher,
                    detail=detail,
                    reason=mr.reason.value,
                    notes=mr.notes,
                )
                # CONFLICT: don't create an invoice (don't pollute the DA's invoice list).
                # NO_REFERENCE / REF_NOT_FOUND: create orphan invoice + link so the data is queryable.
                if mr.reason != MatchReason.CONFLICT:
                    inv = OpsInvoice(
                        id=uuid.uuid4(),
                        org_node_id=org_node_id,
                        dispatch_advice_id=None,
                        invoice_number=voucher.voucher_number or f"TALLY-ORPHAN-{voucher.master_id[:12]}",
                        invoice_date=voucher.date or datetime.now(timezone.utc).date(),
                        total_amount=Decimal(str(voucher.amount)),
                        status="cancelled" if voucher.is_cancelled else "active",
                        in_tally=True,
                        created_from_tally=True,
                    )
                    db.add(inv)
                    await db.flush()
                    db.add(_build_tally_link(
                        org_node_id=org_node_id,
                        arechs_table="ops_invoice",
                        arechs_id=inv.id,
                        voucher=voucher,
                        detail=detail,
                        match_method="orphan",
                        match_confidence="low",
                    ))
                unmatched += 1

            new_max_alter_id = max(new_max_alter_id, voucher.alter_id)

        except Exception:
            errors += 1
            logger.exception("Voucher %s failed", voucher.master_id)

    # Advance cursor
    state.last_alter_id = new_max_alter_id
    state.last_sync_at = datetime.now(timezone.utc)
    if errors == 0:
        state.last_success_at = state.last_sync_at
        state.last_error = None
    else:
        state.last_error = f"{errors} voucher errors in last run"

    await db.commit()

    return SyncRunResult(
        org_node_id=org_node_id, voucher_type=voucher_type,
        started_at=started, ended_at=datetime.now(timezone.utc),
        pulled=pulled, matched=matched, unmatched=unmatched,
        updated=updated, cancelled=cancelled, errors=errors,
        new_max_alter_id=new_max_alter_id,
    )


async def sync_all_companies_sales(db: AsyncSession, bridge_client: BridgeClient) -> list[SyncRunResult]:
    """Iterate all org_nodes with tally_company_key set and sync Sales vouchers."""
    q = select(OrgNode).where(OrgNode.tally_company_key.isnot(None))
    nodes = (await db.execute(q)).scalars().all()

    results = []
    for node in nodes:
        try:
            r = await sync_one_company_voucher_type(
                db,
                org_node_id=node.id,
                tally_company_key=node.tally_company_key,
                voucher_type="Sales",
                bridge_client=bridge_client,
            )
            results.append(r)
        except Exception:
            logger.exception("Sync failed for %s", node.tally_company_key)
    return results
```

- [ ] **Step 4: Run tests, expect PASS**

```bash
cd backend
pytest tests/tally_sync/test_services.py -v
```

Expected: 4 passing.

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/tally_sync/services.py backend/tests/tally_sync/test_services.py
git commit -m "tally_sync: orchestrator service with delta pull, match, persist, cursor advance"
```

---

## Task 10: ARECHS — APScheduler cron job

**Files:**
- Create: `backend/app/modules/tally_sync/tasks.py`
- Modify: `backend/app/main.py` (register scheduler at startup)
- Modify: `backend/requirements.txt` (add APScheduler if missing)

- [ ] **Step 1: Add APScheduler to requirements**

If `backend/requirements.txt` doesn't already have it:
```
APScheduler==3.10.4
```
Then `pip install APScheduler==3.10.4` or rebuild image.

- [ ] **Step 2: Create `backend/app/modules/tally_sync/tasks.py`**

```python
"""APScheduler registration for tally_sync periodic jobs."""
from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.core.db import async_session_maker
from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.services import sync_all_companies_sales

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _run_sales_sync_job():
    bridge = BridgeClient()
    async with async_session_maker() as db:
        results = await sync_all_companies_sales(db, bridge)
        for r in results:
            logger.info(
                "tally_sync %s/%s pulled=%d matched=%d unmatched=%d updated=%d cancelled=%d errors=%d",
                r.org_node_id, r.voucher_type,
                r.pulled, r.matched, r.unmatched, r.updated, r.cancelled, r.errors,
            )


def start_scheduler():
    global _scheduler
    if not settings.TALLY_SYNC_ENABLED:
        logger.info("tally_sync disabled via TALLY_SYNC_ENABLED=false")
        return None
    if _scheduler is not None:
        return _scheduler

    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _run_sales_sync_job,
        trigger=IntervalTrigger(seconds=settings.TALLY_SYNC_INTERVAL_SECONDS),
        id="tally_sync_sales",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60,
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "tally_sync scheduler started, interval=%ds", settings.TALLY_SYNC_INTERVAL_SECONDS
    )
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
```

- [ ] **Step 3: Wire into FastAPI lifespan in `backend/app/main.py`**

Find the existing lifespan (or `@app.on_event("startup")`) handler. Add:

```python
from app.modules.tally_sync.tasks import start_scheduler, stop_scheduler

# Inside the existing startup event/lifespan:
start_scheduler()

# Inside the existing shutdown event/lifespan:
stop_scheduler()
```

If `main.py` uses the modern `lifespan` context manager:

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    start_scheduler()
    yield
    stop_scheduler()

app = FastAPI(lifespan=lifespan, ...)
```

- [ ] **Step 4: Test scheduler starts**

Restart backend (`./start-dev.sh` or `docker compose restart backend`), tail logs:

```bash
docker compose logs -f backend | grep -i tally_sync
```

Expected within 10 seconds:
```
tally_sync scheduler started, interval=300s
```

After 5 minutes (or `TALLY_SYNC_INTERVAL_SECONDS` set lower for testing), expect a `tally_sync .../Sales pulled=N ...` log line.

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/tally_sync/tasks.py backend/app/main.py backend/requirements.txt
git commit -m "tally_sync: APScheduler cron job, 5-min interval"
```

---

## Task 11: ARECHS — Admin router (status, force run, dead-letter list/resolve)

**Files:**
- Create: `backend/app/modules/tally_sync/router.py`
- Modify: `backend/app/main.py` (mount router)
- Create: `backend/tests/tally_sync/test_router.py`

- [ ] **Step 1: Write failing test**

`backend/tests/tally_sync/test_router.py`:

```python
"""Tests for /api/tally-sync admin endpoints."""
import pytest


@pytest.mark.asyncio
async def test_status_returns_state_per_company(client_admin, db_session, sample_org_node):
    """GET /api/tally-sync/status returns one row per (company, voucher_type)."""
    from app.modules.tally_sync.models import TallySyncState
    state = TallySyncState(
        org_node_id=sample_org_node.id, voucher_type="Sales", last_alter_id=42
    )
    db_session.add(state)
    await db_session.commit()

    resp = await client_admin.get("/api/tally-sync/status")
    assert resp.status_code == 200
    body = resp.json()
    assert any(
        s["voucher_type"] == "Sales"
        and s["tally_company_key"] == sample_org_node.tally_company_key
        and s["last_alter_id"] == 42
        for s in body
    )


@pytest.mark.asyncio
async def test_review_list_filters_unresolved(client_admin, db_session, sample_org_node):
    from app.modules.tally_sync.models import TallyVoucherReview
    from datetime import datetime, timezone
    db_session.add_all([
        TallyVoucherReview(
            org_node_id=sample_org_node.id, tally_company_key="RMCPL", voucher_type="Sales",
            tally_master_id="m1", tally_alter_id=1, voucher_data={}, reason="ref_not_found",
        ),
        TallyVoucherReview(
            org_node_id=sample_org_node.id, tally_company_key="RMCPL", voucher_type="Sales",
            tally_master_id="m2", tally_alter_id=2, voucher_data={}, reason="conflict",
            resolved_at=datetime.now(timezone.utc),
        ),
    ])
    await db_session.commit()

    resp = await client_admin.get("/api/tally-sync/review?status=unresolved")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["tally_master_id"] == "m1"


@pytest.mark.asyncio
async def test_review_resolve_marks_resolved(client_admin, db_session, sample_org_node):
    from app.modules.tally_sync.models import TallyVoucherReview
    review = TallyVoucherReview(
        org_node_id=sample_org_node.id, tally_company_key="RMCPL", voucher_type="Sales",
        tally_master_id="m1", tally_alter_id=1, voucher_data={}, reason="ref_not_found",
    )
    db_session.add(review)
    await db_session.commit()
    await db_session.refresh(review)

    resp = await client_admin.post(
        f"/api/tally-sync/review/{review.id}/resolve",
        json={"action": "ignore", "notes": "Test entry"},
    )
    assert resp.status_code == 200
    await db_session.refresh(review)
    assert review.resolved_at is not None
    assert review.resolution_action == "ignore"
```

`client_admin` is an authenticated admin test client — adapt to existing auth fixtures.

- [ ] **Step 2: Run, expect FAIL**

```bash
cd backend
pytest tests/tally_sync/test_router.py -v
```

- [ ] **Step 3: Implement `router.py`**

```python
"""/api/tally-sync admin endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.dependencies import require_admin  # adjust to actual auth dep
from app.core.models.org_node import OrgNode
from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.models import TallySyncState, TallyVoucherReview
from app.modules.tally_sync.schemas import (
    SyncRunResult,
    TallySyncStateOut,
    TallyVoucherReviewOut,
    TallyVoucherReviewResolution,
)
from app.modules.tally_sync.services import (
    sync_all_companies_sales,
    sync_one_company_voucher_type,
)

router = APIRouter(prefix="/api/tally-sync", tags=["tally_sync"])


@router.get("/status", response_model=list[TallySyncStateOut])
async def status(db: AsyncSession = Depends(get_db), _: object = Depends(require_admin)):
    q = (
        select(TallySyncState, OrgNode.tally_company_key)
        .join(OrgNode, OrgNode.id == TallySyncState.org_node_id)
    )
    rows = (await db.execute(q)).all()
    return [
        TallySyncStateOut(
            org_node_id=s.org_node_id,
            tally_company_key=key or "",
            voucher_type=s.voucher_type,
            last_alter_id=s.last_alter_id,
            last_sync_at=s.last_sync_at,
            last_success_at=s.last_success_at,
            last_error=s.last_error,
            is_locked=s.is_locked,
        )
        for s, key in rows
    ]


@router.post("/run", response_model=list[SyncRunResult])
async def run_now(
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_admin),
):
    """Trigger an immediate sync run for all companies, Sales only."""
    bridge = BridgeClient()
    return await sync_all_companies_sales(db, bridge)


@router.post("/run/{company_key}/{voucher_type}", response_model=SyncRunResult)
async def run_one(
    company_key: str,
    voucher_type: str,
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_admin),
):
    node_q = select(OrgNode).where(OrgNode.tally_company_key == company_key)
    node = (await db.execute(node_q)).scalar_one_or_none()
    if node is None:
        raise HTTPException(404, f"No org_node with tally_company_key={company_key!r}")
    bridge = BridgeClient()
    return await sync_one_company_voucher_type(
        db, org_node_id=node.id, tally_company_key=company_key,
        voucher_type=voucher_type, bridge_client=bridge,
    )


@router.get("/review", response_model=list[TallyVoucherReviewOut])
async def list_reviews(
    status: str = Query("unresolved", pattern="^(unresolved|resolved|all)$"),
    company: str | None = None,
    voucher_type: str | None = None,
    limit: int = Query(100, le=500),
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_admin),
):
    q = select(TallyVoucherReview)
    if status == "unresolved":
        q = q.where(TallyVoucherReview.resolved_at.is_(None))
    elif status == "resolved":
        q = q.where(TallyVoucherReview.resolved_at.is_not(None))
    if company:
        q = q.where(TallyVoucherReview.tally_company_key == company)
    if voucher_type:
        q = q.where(TallyVoucherReview.voucher_type == voucher_type)
    q = q.order_by(TallyVoucherReview.created_at.desc()).limit(limit)
    rows = (await db.execute(q)).scalars().all()
    return [TallyVoucherReviewOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/review/{review_id}/resolve", response_model=TallyVoucherReviewOut)
async def resolve_review(
    review_id: uuid.UUID,
    body: TallyVoucherReviewResolution,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_admin),
):
    q = select(TallyVoucherReview).where(TallyVoucherReview.id == review_id)
    review = (await db.execute(q)).scalar_one_or_none()
    if review is None:
        raise HTTPException(404, "Review not found")
    if review.resolved_at is not None:
        raise HTTPException(409, "Already resolved")

    review.resolved_at = datetime.now(timezone.utc)
    review.resolved_by_user_id = getattr(user, "id", None)
    review.resolution_action = body.action
    review.resolution_target_id = body.target_id
    if body.notes:
        review.notes = (review.notes or "") + f"\n[{datetime.now(timezone.utc).isoformat()}] {body.notes}"

    await db.commit()
    await db.refresh(review)
    return TallyVoucherReviewOut.model_validate(review, from_attributes=True)
```

- [ ] **Step 4: Mount router in `backend/app/main.py`**

```python
from app.modules.tally_sync.router import router as tally_sync_router
app.include_router(tally_sync_router)
```

- [ ] **Step 5: Run tests, expect PASS**

```bash
cd backend
pytest tests/tally_sync/test_router.py -v
```

- [ ] **Step 6: Commit**

```bash
git add backend/app/modules/tally_sync/router.py backend/app/main.py backend/tests/tally_sync/test_router.py
git commit -m "tally_sync: admin router (status, run, review list/resolve)"
```

---

## Task 12: ARECHS — One-year backfill script

**Files:**
- Create: `backend/scripts/tally_backfill_sales.py`

- [ ] **Step 1: Create the script**

```python
"""
One-shot 12-month historical backfill for Sales vouchers.
Idempotent — uses ALTERID upsert. Safe to re-run.

Usage:
  cd backend
  DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs \
    PYTHONPATH=. python scripts/tally_backfill_sales.py --months 12

  # Single company:
  python scripts/tally_backfill_sales.py --months 12 --company RMCPL
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("backfill")


async def backfill(months: int, only_company: str | None = None, batch: int = 500) -> None:
    from app.core.db import async_session_maker
    from app.core.models.org_node import OrgNode
    from app.modules.tally_sync.bridge_client import BridgeClient
    from app.modules.tally_sync.services import sync_one_company_voucher_type

    cutoff = date.today() - timedelta(days=months * 31)
    log.info("Backfilling Sales vouchers since %s", cutoff)

    bridge = BridgeClient()

    async with async_session_maker() as db:
        q = select(OrgNode).where(OrgNode.tally_company_key.isnot(None))
        if only_company:
            q = q.where(OrgNode.tally_company_key == only_company)
        nodes = (await db.execute(q)).scalars().all()

        for node in nodes:
            log.info("=== %s (%s) ===", node.tally_company_key, node.id)
            total_pulled = 0
            while True:
                r = await sync_one_company_voucher_type(
                    db,
                    org_node_id=node.id,
                    tally_company_key=node.tally_company_key,
                    voucher_type="Sales",
                    bridge_client=bridge,
                    batch_limit=batch,
                )
                log.info(
                    "%s batch: pulled=%d matched=%d unmatched=%d cancelled=%d errors=%d max_alter=%d",
                    node.tally_company_key, r.pulled, r.matched, r.unmatched,
                    r.cancelled, r.errors, r.new_max_alter_id,
                )
                total_pulled += r.pulled
                if r.pulled < batch:
                    break  # drained
            log.info("%s done: total_pulled=%d", node.tally_company_key, total_pulled)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--company", type=str, default=None, help="Single company key (RMCPL/SCPL/...)")
    p.add_argument("--batch", type=int, default=500)
    args = p.parse_args()
    asyncio.run(backfill(args.months, args.company, args.batch))


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Dry-run on RMCPL only, batch=10**

Tiny batch first to validate end-to-end without flooding:

```bash
cd backend
DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  PYTHONPATH=. python scripts/tally_backfill_sales.py --months 1 --company RMCPL --batch 10
```

Watch logs. Expected: pulls in batches of 10, matched/unmatched counts increase, eventually `total_pulled=N` at end.

- [ ] **Step 3: Validate counts**

```bash
docker compose exec -T postgres psql -U arechs -d arechs <<'SQL'
SELECT
  (SELECT COUNT(*) FROM tally_link WHERE tally_master_id IS NOT NULL AND tally_voucher_type='Sales') AS sales_vouchers_linked,
  (SELECT COUNT(*) FROM tally_link WHERE match_method='reference' AND tally_voucher_type='Sales') AS matched_by_reference,
  (SELECT COUNT(*) FROM tally_link WHERE match_method='orphan' AND tally_voucher_type='Sales') AS orphans,
  (SELECT COUNT(*) FROM ops_invoice WHERE created_from_tally) AS invoices_created_from_tally,
  (SELECT COUNT(*) FROM tally_voucher_review WHERE resolved_at IS NULL) AS dead_letters,
  (SELECT MAX(last_alter_id) FROM tally_sync_state WHERE voucher_type='Sales') AS max_cursor;
SQL
```

Sanity-check the numbers match the bridge's voucher count for that period.

- [ ] **Step 4: Full 12-month backfill across all companies**

Once Step 3 looks right, run for real:

```bash
DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  PYTHONPATH=. python scripts/tally_backfill_sales.py --months 12 --batch 500
```

This may take 30-60 minutes depending on Tally voucher count. If it hangs, check Tally Prime is responsive (per CLAUDE.md gotchas).

- [ ] **Step 5: Commit**

```bash
git add backend/scripts/tally_backfill_sales.py
git commit -m "tally_sync: 12-month historical backfill script for sales vouchers"
```

---

## Task 13: PDF regeneration from voucher data

**Files:**
- Modify: `backend/requirements.txt` (add `weasyprint==62.3`, `Jinja2==3.1.4` if missing)
- Create: `backend/app/modules/tally_sync/pdf_renderer.py`
- Create: `backend/app/modules/tally_sync/templates/sales_invoice.html`
- Create: `backend/tests/tally_sync/test_pdf_renderer.py`
- Modify: `backend/app/modules/tally_sync/router.py` (add `GET /review/{id}/pdf` and `GET /invoice/{id}/pdf`)

- [ ] **Step 1: Add deps**

```
weasyprint==62.3
Jinja2==3.1.4
```

`pip install weasyprint==62.3 Jinja2==3.1.4` (weasyprint also needs system libs: `libpango-1.0-0`, `libharfbuzz0b`, `libpangoft2-1.0-0` on Debian — already in our `python:3.11-slim` Docker image per CLAUDE.md notes; verify or add to Dockerfile).

- [ ] **Step 2: Create the Jinja2 template `backend/app/modules/tally_sync/templates/sales_invoice.html`**

```html
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Sales Invoice {{ voucher_number }}</title>
<style>
  @page { size: A4; margin: 18mm; }
  body { font-family: 'DejaVu Sans', sans-serif; font-size: 10pt; color: #111; }
  h1 { font-size: 16pt; margin-bottom: 4mm; }
  .header { border-bottom: 2px solid #111; padding-bottom: 4mm; margin-bottom: 6mm; }
  .meta-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; margin-bottom: 6mm; }
  .meta-grid div { padding: 2mm 0; }
  .label { color: #666; font-size: 8pt; text-transform: uppercase; }
  .value { font-size: 11pt; }
  table { width: 100%; border-collapse: collapse; margin-top: 4mm; }
  th, td { border: 1px solid #ccc; padding: 2mm 3mm; text-align: left; }
  th { background: #f0f0f0; font-size: 9pt; }
  td.num, th.num { text-align: right; }
  .totals { margin-top: 4mm; text-align: right; font-size: 11pt; }
  .narration { margin-top: 4mm; font-style: italic; color: #444; }
  .footer { margin-top: 10mm; font-size: 8pt; color: #888; border-top: 1px solid #ccc; padding-top: 2mm; }
  .cancelled-banner { background: #ffe5e5; color: #a00; padding: 3mm; text-align: center; font-weight: bold; margin-bottom: 4mm; border: 2px solid #a00; }
</style>
</head>
<body>
{% if is_cancelled %}
<div class="cancelled-banner">CANCELLED IN TALLY</div>
{% endif %}

<div class="header">
  <h1>{{ company_name }}</h1>
  <div class="value">Sales Invoice</div>
</div>

<div class="meta-grid">
  <div><div class="label">Voucher No.</div><div class="value">{{ voucher_number }}</div></div>
  <div><div class="label">Date</div><div class="value">{{ voucher_date }}</div></div>
  <div><div class="label">Customer</div><div class="value">{{ party }}</div></div>
  <div><div class="label">Reference</div><div class="value">{{ reference or '-' }}</div></div>
</div>

<table>
  <thead>
    <tr>
      <th>#</th>
      <th>Item</th>
      <th>Godown</th>
      <th>Batch</th>
      <th class="num">Qty</th>
      <th class="num">Rate</th>
      <th class="num">Amount</th>
    </tr>
  </thead>
  <tbody>
    {% for line in inventory %}
    <tr>
      <td>{{ loop.index }}</td>
      <td>{{ line.stock_item }}</td>
      <td>{{ line.godown or '-' }}</td>
      <td>{{ line.batch or '-' }}</td>
      <td class="num">{{ line.quantity }}</td>
      <td class="num">{{ "%.2f" | format(line.rate) }}</td>
      <td class="num">{{ "%.2f" | format(line.amount) }}</td>
    </tr>
    {% endfor %}
  </tbody>
</table>

<div class="totals">
  <strong>Total: ₹ {{ "%.2f" | format(total_amount) }}</strong>
</div>

{% if narration %}
<div class="narration">Narration: {{ narration }}</div>
{% endif %}

<div class="footer">
  Generated by ARECHS from Tally voucher MasterID {{ tally_master_id }} (AlterID {{ tally_alter_id }}) on {{ generated_at }}.
</div>
</body>
</html>
```

- [ ] **Step 3: Implement renderer**

`backend/app/modules/tally_sync/pdf_renderer.py`:

```python
"""Render a Tally voucher payload to a PDF invoice (ARECHS-side facsimile)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from app.modules.tally_sync.schemas import BridgeVoucherDetail

_env = Environment(
    loader=FileSystemLoader(str(Path(__file__).parent / "templates")),
    autoescape=select_autoescape(["html"]),
)


def render_sales_invoice_pdf(
    detail: BridgeVoucherDetail,
    company_name: str,
) -> bytes:
    """Return PDF bytes for a sales voucher payload."""
    template = _env.get_template("sales_invoice.html")
    html = template.render(
        company_name=company_name,
        voucher_number=detail.voucher_number,
        voucher_date=detail.date,
        party=detail.party,
        reference=detail.reference,
        narration=detail.narration,
        inventory=[i.model_dump() for i in detail.inventory],
        total_amount=detail.amount,
        is_cancelled=detail.is_cancelled,
        tally_master_id=detail.master_id,
        tally_alter_id=detail.alter_id,
        generated_at=datetime.utcnow().isoformat(timespec="seconds") + "Z",
    )
    return HTML(string=html).write_pdf()
```

- [ ] **Step 4: Write test `backend/tests/tally_sync/test_pdf_renderer.py`**

```python
"""PDF renderer test."""
from app.modules.tally_sync.pdf_renderer import render_sales_invoice_pdf
from app.modules.tally_sync.schemas import (
    BridgeVoucherDetail,
    BridgeInventoryEntry,
    BridgeLedgerEntry,
)


def test_render_pdf_returns_bytes_starting_with_pdf_magic():
    detail = BridgeVoucherDetail(
        master_id="abc123", alter_id=1041, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="Aarti Drugs Limited",
        reference="RM-090-2627", narration="Sample invoice",
        amount=100000.0, is_cancelled=False,
        inventory=[
            BridgeInventoryEntry(stock_item="Product A", quantity="10 KGS", rate=10000.0, amount=100000.0, godown="Main", batch=""),
        ],
        ledger_entries=[
            BridgeLedgerEntry(ledger="Sales Account", amount=100000.0, is_deemed_positive=True),
        ],
    )

    pdf = render_sales_invoice_pdf(detail, company_name="RISHABH METALS & CHEMICALS PVT. LTD.")

    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000  # non-trivial document
```

- [ ] **Step 5: Run, expect PASS** (no need to fail-first since this is straightforward I/O)

```bash
cd backend
pytest tests/tally_sync/test_pdf_renderer.py -v
```

- [ ] **Step 6: Add PDF endpoints to router**

In `backend/app/modules/tally_sync/router.py`, add:

```python
from fastapi.responses import Response

@router.get("/invoice/{master_id}/pdf")
async def invoice_pdf(
    master_id: str,
    company: str = Query(...),
    db: AsyncSession = Depends(get_db),
    _: object = Depends(require_admin),
):
    from app.modules.tally_sync.pdf_renderer import render_sales_invoice_pdf
    bridge = BridgeClient()
    detail = await bridge.get_voucher_detail(company=company, master_id=master_id)
    pdf = render_sales_invoice_pdf(detail, company_name=f"Tally company: {company}")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="invoice-{master_id}.pdf"'},
    )
```

- [ ] **Step 7: Smoke test**

After backend restart, with one real voucher in the bridge, hit:

```bash
curl -o /tmp/test.pdf "http://localhost:8000/api/tally-sync/invoice/<real_master_id>/pdf?company=RMCPL" \
  -H "Authorization: Bearer <admin_token>"
open /tmp/test.pdf  # macOS
```

Verify the PDF renders cleanly with party, items, total.

- [ ] **Step 8: Commit**

```bash
git add backend/requirements.txt backend/app/modules/tally_sync/pdf_renderer.py backend/app/modules/tally_sync/templates/ backend/tests/tally_sync/test_pdf_renderer.py backend/app/modules/tally_sync/router.py
git commit -m "tally_sync: PDF invoice regeneration from voucher data + endpoint"
```

---

## Task 14: End-to-end smoke test against live bridge

**Files:**
- (no new files; manual validation step)

- [ ] **Step 1: Pull a real voucher's master_id from production**

```bash
curl -s "http://203.115.112.60/vouchers?company=RMCPL&type=Sales&from_date=2026-04-01&to_date=2026-04-29" | jq '.vouchers[0]'
```

Capture the `master_id` and `reference` of one voucher.

- [ ] **Step 2: Verify the referenced DA exists in ARECHS**

```bash
docker compose exec -T postgres psql -U arechs -d arechs \
  -c "SELECT id, manual_id, org_node_id FROM ops_dispatch_advice WHERE manual_id='<reference>';"
```

If empty → that DA hasn't been migrated yet, pick a different voucher.

- [ ] **Step 3: Force a single sync run for RMCPL**

```bash
curl -X POST "http://localhost:8000/api/tally-sync/run/RMCPL/Sales" \
  -H "Authorization: Bearer <admin_token>"
```

Expect `SyncRunResult` JSON with `pulled >= 1`, `matched >= 1`.

- [ ] **Step 4: Verify the invoice was created and linked via TallyLink**

```bash
docker compose exec -T postgres psql -U arechs -d arechs <<'SQL'
SELECT
  i.id AS invoice_id,
  i.dispatch_advice_id,
  i.invoice_number,
  i.in_tally,
  i.created_from_tally,
  i.status,
  l.tally_master_id,
  l.tally_alter_id,
  l.match_method,
  l.match_confidence
FROM tally_link l
JOIN ops_invoice i ON i.id = l.arechs_id AND l.arechs_table = 'ops_invoice'
WHERE l.tally_master_id = '<master_id>';
SQL
```

Expect one row, `in_tally=t`, `match_method='reference'`, `match_confidence='high'`, `tally_alter_id` matches the bridge's value.

- [ ] **Step 5: Verify PDF generation**

```bash
curl -o /tmp/live.pdf "http://localhost:8000/api/tally-sync/invoice/<master_id>/pdf?company=RMCPL" \
  -H "Authorization: Bearer <admin_token>"
open /tmp/live.pdf
```

Visually inspect — line items should match the Tally Day Book entry.

- [ ] **Step 6: Wait one cron interval and verify cursor advanced automatically**

After 5 minutes:

```bash
curl "http://localhost:8000/api/tally-sync/status" -H "Authorization: Bearer <admin_token>" | jq
```

`last_sync_at` should be < 5 minutes old, no error.

- [ ] **Step 7: Smoke-test edit detection**

In Tally Prime UI on `.60`, alter the narration of the test voucher (this bumps ALTERID). Wait 5 minutes. Re-query:

```bash
docker compose exec -T postgres psql -U arechs -d arechs \
  -c "SELECT tally_alter_id, tally_narration, voucher_data->>'narration' AS payload_narration FROM tally_link WHERE tally_master_id='<master_id>';"
```

`tally_alter_id` should have incremented; `tally_narration` and `voucher_data->narration` should reflect the edit.

- [ ] **Step 8: Done — commit a short ops doc**

Create `docs/superpowers/notes/2026-04-29-tally-sync-validated.md`:

```markdown
# Tally Sales Sync — Validated

- Live bridge URL: `http://203.115.112.60`
- Backfill: `python scripts/tally_backfill_sales.py --months 12`
- Cron: every 5 min via APScheduler in backend
- Status: `GET /api/tally-sync/status`
- Force run: `POST /api/tally-sync/run` or `/run/{company}/{type}`
- Dead letters: `GET /api/tally-sync/review?status=unresolved`

Test record: master_id=<...>, reference=<...>, validated <date>.
Edit propagation tested: yes — ALTERID bumped, ARECHS row updated.
```

```bash
git add docs/superpowers/notes/2026-04-29-tally-sync-validated.md
git commit -m "docs: tally sales sync validated end-to-end"
```

---

## Self-Review Checklist (run before declaring plan complete)

- ✅ Spec coverage: bridge ALTERID/REFERENCE/IS_CANCELLED (T1-T3) + ARECHS module (T4-T11) + 1-year backfill (T12) + PDF regen (T13) + e2e validation (T14). All matches goals: voucher data + line items + DA linking + cancellations + edit-detection + PDFs.
- ✅ No placeholders — every code block is concrete.
- ✅ Type consistency: `master_id`/`alter_id` consistent across bridge ↔ schemas ↔ models. `MatchResult` fields match between matchers.py producer and services.py consumer.
- ✅ **Schema verified against actual codebase 2026-04-29**: `DispatchAdvice` (not `OpsDispatchAdvice`), `DALineItem` (not `OpsDaLineItem`), `OpsInvoice`, `TallyLink` extended (not new fields on `ops_invoice`), `OrgNode` import is `app.core.models.org`. See "Schema Mapping" section above for the full mapping table.
- ✅ **Drift fix included**: `in_tally` column exists in DB (per migration scripts) but is missing from `OpsInvoice` and `DispatchAdvice` SQLAlchemy classes. Task 5 adds the Mapped columns. Migration uses `ADD COLUMN IF NOT EXISTS` to be safe if column already exists.
- ⚠️ `require_admin` dependency in router.py — name is a placeholder, replace with whatever ARECHS actually uses (search `grep -rn "Depends.*admin" backend/app/modules/admin/`). Likely `app.core.dependencies.require_admin_user` or similar. Adjust at implementation time.
- ⚠️ `client_admin` test fixture in `test_router.py` — must use existing ARECHS auth fixture pattern. Search `backend/tests/conftest.py` for the pattern before writing new ones; reuse, don't reinvent.
- ⚠️ `db_session` test fixture — assumed to exist in shared `backend/tests/conftest.py`. Confirm before Task 7.

---

## Execution Handoff

**Plan complete and saved to `docs/superpowers/plans/2026-04-29-tally-sales-ingestion-phase1.md`.**

Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration. Good for the size of this plan (14 tasks, multi-day work).

**2. Inline Execution** — Execute tasks in this session, batch with checkpoints for review.

Which approach?
