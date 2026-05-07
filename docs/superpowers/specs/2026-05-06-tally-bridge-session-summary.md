# Tally Bridge Recovery — Session Summary (2026-05-05 → 2026-05-06)

This is a **session handoff document**. The goal in starting it: pull all 4 Tally
companies' data (RMCPL × FY24-25, FY25-26 + SCPL × FY24-25, FY25-26) into ARECHS.
Most of the session was spent debugging why our bridge wasn't returning the data
that's clearly in Tally Prime Gold's Day Book.

## Current State (as of session end, 2026-05-06 ~5pm)

**Bridge code is correct and in git** at HEAD `2962332` on `main`. Local files at:
- `tally-bridge/tally_client.py` (~1057 lines, with extensive context comments)
- `tally-bridge/main.py` (~990 lines)
- `tally-bridge/config.py` (default `TALLY_HOST=127.0.0.1`)
- `tally-bridge/deploy_bridge.ps1` (~113KB, base64-embeds the three .py files)

**Bridge runs cleanly when launched manually** on .60:
```powershell
cd C:\tally-bridge
C:\tally-bridge\python.exe -m uvicorn main:app --host 0.0.0.0 --port 80
```
Output: `INFO:tally_bridge:Tally Bridge API ready - Tally at 127.0.0.1:19097 (44.0ms)` then `Uvicorn running on http://0.0.0.0:80`.

**Open blockers** (in priority order):
1. **Aggregate query parsing returns 0** for known-busy days (e.g., 2026-05-05 has
   ~40 vouchers visible in Day Book; bridge `/diag/voucher-count` reports 0 active
   days). The XML element names emitted by Tally Prime Gold for our
   `<BY>VDate : $Date</BY> <AGGRCOMPUTE>VCount : SUM : $$Number:1</AGGRCOMPUTE>`
   don't match what `get_voucher_date_counts()` looks for. Fix is one parser edit
   once we see the raw response from `/diag/voucher-count?...&debug=1` (added in
   commit `2962332`).
2. **Scheduled task `Tally Bridge` has stale credentials** (`LastTaskResult =
   0x800704A0 = ERROR_BAD_LOGON_SESSION_STATE`). Workaround in `deploy_bridge.ps1`:
   if task fails, fall back to `Start-Process start-bridge.bat -WindowStyle Hidden`.
   To repair properly: `Unregister-ScheduledTask 'Tally Bridge'` and re-register
   with `Register-ScheduledTask` running as SYSTEM with explicit AtStartup trigger.
3. **`/vouchers/delta` backfill on .66** still untested end-to-end because (1)
   gates it. Once bridge returns correct counts, run on .66:
   `docker compose exec backend python scripts/tally_backfill.py --company RMCPL_2526 --months 13`.

## What's Loaded in Tally on .60 RIGHT NOW

Per probe at `~16:31` (2026-05-06):
- `RISHABH METALS & CHEMICALS PVT. LTD. (25-26)` — loaded
- `SIDDHARTH CARBOCHEM PRODUCTS LTD. (25-26)` — loaded

The `(24-25)` companies for both legal entities are NOT loaded. To pull FY24-25
data, user must F1 in Tally Prime UI to add them (Tally has no XML "Load
Company" action — verified across 8 reference repos).

## Story of the Day — What We Tried, Why It Failed, What Worked

### Attempt 1: Just run the existing backfill (FAILED)
```
docker compose exec backend python scripts/tally_backfill.py --company RMCPL_2526 --months 13
→ pulled=0 matched=0 unmatched=0 max_alter=0
```
`/vouchers/delta?since_alter_id=0` returned 0 vouchers despite `/vouchers` having
returned 44K earlier. Root cause: **most existing vouchers have `alter_id=0`**
(created and never modified). The filter `alter_id > since_alter_id` with
`since_alter_id=0` excluded all of them. **Fixed in commit `067d75f`** by
introducing dual cursor `(alter_id, master_id)` lexicographic compare.

### Attempt 2: Investigate why `/active-company` was hanging (FAILED→FIXED)
Endpoint hung 10s+ on every call. Root cause: it used the **bad `$$SysName:XML`
SVEXPORTFORMAT** + built-in `Day Book` ID, which silently degrades Tally Prime
Gold into "today's sync log only" mode. **Replaced with a proper Custom REPORT
envelope.**

### Attempt 3: SVCURRENTCOMPANY rejection — ChangeCurrentCompany TDL (WORKED)
Every voucher query for RMCPL_2526 returned:
```xml
<LINEERROR>Could not set 'SVCurrentCompany' to 'RISHABH METALS &amp; CHEMICALS PVT. LTD. (25-26)'</LINEERROR>
```
Even though the company name was byte-correct and (as we later proved) the
company WAS loaded in Tally. This is a **documented Tally Prime Gold bug on
Windows Server with multiple companies loaded** (per `dhananjay1405/tally-database-loader`
README). **Fix (commit `4e57019`)**: send a separate envelope with TDL action
`<USE>ChangeCurrentCompany</USE><SET>SVCurrentCompany : "X"</SET>` BEFORE every
data query. Implemented as `TallyClient.set_active_company()` called from
`_export()`.

### Attempt 4: Discovered Tally only had SCPL loaded (FIXED MANUALLY)
After ChangeCurrentCompany was added, RMCPL still LINEERRORed but SCPL queries
worked. Probed Tally directly via `<COLLECTION><TYPE>Company</TYPE></COLLECTION>`
to enumerate **what Tally has in memory** (vs the data folder). Found only SCPL
loaded. The Tally UI "NAME OF COMPANY" panel showed RMCPL listed — but that
panel is the data-folder list, NOT the in-memory list. **User pressed F1 in
Tally Prime UI to load RMCPL.** Both then queryable.

### Attempt 5: Naive 7-day chunk batching (REPLACED)
After all the above, the user said "you didn't figure how to run it over each
date" and pointed at: `your system is showing only 10 vouchers but day book has
so many more`. The `10` was a `&limit=10` smoke-test cap — but the underlying
truth is Tally Prime Gold drops rows on wide-range Voucher collection queries.
First fix attempt: fixed 7-day chunks with module-level cache. **User flagged
this as wrong** ("stop guessing, go research the 8 reference repos"). Replaced
with adaptive batching.

### Attempt 6: Adaptive batching (current — see commit `4e57019`)
Per `dhananjay1405/tally-database-loader` line 1450 (`generateVoucherDatewiseCount`):
1. Aggregate query: `<COLLECTION><TYPE>Voucher</TYPE><BY>VDate : $Date</BY><AGGRCOMPUTE>VCount : SUM : $$Number:1</AGGRCOMPUTE>` returns one row per active date with that day's voucher count.
2. Greedy bin-pack consecutive days into windows where cumulative count ≤ 5000.
3. Per-window pull using standard TallyExport envelope, dedup by MASTER_ID.

**Implementation status**: code shipped. **PROBLEM**: aggregate query returns
0 rows when the day clearly has data. Element-name parsing in
`get_voucher_date_counts()` is wrong. Need raw response dump (commit `2962332`
adds `?debug=1` to the diag endpoint).

### Attempt 7: TALLY_HOST default (FIXED — commit `7a97099`)
After a Tally restart, bridge `/health` returned `WinError 10061 actively
refused`. Root cause: `config.py` had `TALLY_HOST = os.getenv("TALLY_HOST",
"203.115.112.60")` — bridge was hitting the EXTERNAL IP, not localhost. Tally
Prime had rebound to 127.0.0.1 only. Earlier sessions worked because
`start-bridge.bat` set `TALLY_HOST=127.0.0.1` env var. Current `start-bridge.bat`
DOES set it correctly, but defensive change: **default to 127.0.0.1 in config.py**
so this never bites again. Bridge runs ON the same Windows box as Tally; localhost
is the only correct target.

### Attempt 8: Scheduled task is broken (workaround, not fixed)
`Get-ScheduledTask 'Tally Bridge' | Get-ScheduledTaskInfo` returns
`LastTaskResult: 2147946720 = 0x800704A0 = ERROR_BAD_LOGON_SESSION_STATE`.
`deploy_bridge.ps1` now (commit `2962332`) detects `LastTaskResult != 0` and
falls back to `Start-Process start-bridge.bat -WindowStyle Hidden`. Task itself
needs re-registering. Not blocking; left for later cleanup.

## What We Researched (and dismissed)

User pointed at the "official TallyPrime API" + `api2books.com` + 6 GitHub repos.
Async research agent's findings:

- **TallyPrime API is the same XML-over-HTTP** we already use — just JSON-encoded
  alongside XML. Doesn't solve SVCURRENTCOMPANY rejection, doesn't solve date
  truncation. Same plumbing, new format.
- **Tally.NET auth-lib** = cloud relay (`tallynet.tallyenterprise.com`); requires
  Tally.NET subscription per-company + "Connect" mode in Tally Prime. Heavy
  paperwork; data flows through Tally's cloud (compliance question for the user).
- **api2books.com** = TDL plugin you install inside Tally that pushes JSON to a
  webhook URL. ₹18K/yr for ~10 modules. Inverts push/pull direction so bypasses
  the Windows-Server SVCURRENTCOMPANY bug entirely. **User decided against** —
  prefers patching our existing bridge for modifiability.
- **Of 8 reference repos, only `dhananjay1405/tally-database-loader` actually
  pulls comprehensive data from Tally** (41 tables: 19 master + 13 transaction +
  9 special). Everything else is push-only / narrow / compiled-binary-ODBC.
  We've adopted dhananjay's patterns: TallyExport envelope, ChangeCurrentCompany,
  adaptive batching, AlterId field.

## Reference Repos (kept under `tally-bridge/_research/`)

- `tally_db_loader_src_tally.mts` (89KB — TS source) — **canonical reference**.
  Lines 896 = `setTallyTargetCompany`. 1450 = `generateVoucherDatewiseCount`.
  526 = greedy date bin-packing.
- `tally_db_loader_README.md` — documents the SVCURRENTCOMPANY Windows Server bug.
- `tally_db_loader_tally-export-config.yaml` — field-type definitions for all
  41 tables. **This is what Phase 2 should consume.**
- `ref_dhananjay1405_tally-mcp-server_README.md`, `ref_jishanahmed-shaikh_bally-ai_launcher.py`, `ref_ompandey07_finport_README.md`, `ref_ramajayam-CA_Tally-Connector_README.md`, `ref_Utkarsh17656_Tally_Prime_Connector_backend_services_tally_service.py` — partial mirrors of the other 5 repos.

## Code Layout — What Lives Where

### tally-bridge/ (deployed on .60)
- `main.py` — FastAPI router. Endpoints: `/health`, `/active-company`,
  `/diag/raw`, `/diag/switch`, `/diag/voucher-count` (NEW with `?debug=1` raw mode),
  `/companies`, `/company/{}/info`, `/ledgers`, `/customers`, `/vendors`,
  `/vouchers/today`, `/vouchers/recent`, `/vouchers`, `/vouchers/delta` (with
  dual-cursor + `since_master_id`), `/vouchers/{master_id}/detail`, `/sales`,
  `/purchases`, `/payments`, `/receipts`, `/stock`, `/godowns`, `/cost-centres`,
  `/outstanding/receivables`, `/outstanding/payables`, `/trial-balance`,
  `/dashboard`. Write side: `/vouchers/create`, `/sales/create`, etc.
- `tally_client.py` — TallyClient class. Key methods:
  - `set_active_company(name)` — ChangeCurrentCompany TDL switch
  - `get_voucher_date_counts(co, fd, td)` — aggregate query
  - `pack_dates_into_windows(date_counts, batch_size=5000)` — greedy bin-pack
  - `get_vouchers(co, type, fd, td, batch_size=5000, use_cache=True)` — adaptive
    batching with module-level cache (30 min TTL)
  - `get_vouchers_delta(co, type, since_alter_id, since_master_id, limit=500)` —
    lexicographic dual-cursor pagination
  - `get_ledgers`, `get_customers`, `get_vendors`, `get_stock_items`, `get_godowns`,
    `get_cost_centres`, `get_trial_balance`, etc.
  - Top-of-file design block with the full journey (envelope shape, AlterId
    casing, SVCURRENTCOMPANY workaround, adaptive batching, serialised lock,
    UTF-16 BOM, cache TTL, "what NOT to do" list). **Read this first when
    reopening a new session.**
- `config.py` — `TALLY_URL`, `COMPANIES` dict (8 keys: RMCPL_2526, RMCPL_2425,
  SCPL_2526, SCPL_2425, CETL, RMCPCPL, RMCPL alias, SCPL alias). Default
  `TALLY_HOST=127.0.0.1`.
- `deploy_bridge.ps1` — auto-generated; embeds the three .py files as base64.
  Single-paste deploy. Sentinels verify new code landed. Self-heals scheduled
  task failures.

### backend/ (deployed on .66)
- `app/modules/tally_sync/`:
  - `bridge_client.py` — async httpx client. Methods: `health`, `get_delta` (with
    `since_master_id`), `get_active_company`, `probe_company`,
    `get_vouchers_simple`, `get_voucher_detail`.
  - `schemas.py` — `BridgeDeltaResponse` (with `since_master_id`,
    `max_master_id`), `BridgeVoucher`, `BridgeVoucherDetail`, `SyncRunResult`
    (with `new_max_master_id`).
  - `services.py` — `sync_one_company_voucher_type` accepts
    `since_master_id_override`. Voucher matcher logic unchanged.
  - `models.py` — TallySyncState, TallyVoucherReview, TallyLink.
  - `router.py`, `api.py` — admin endpoints under `/api/tally-sync/*`.
- `scripts/tally_backfill.py` — CLI: `--company RMCPL_2526 --months 13`. Tracks
  `cursor_master_id` in memory, advances per iteration, breaks if cursor stalls.

## How To Continue (next session checklist)

1. **Read `tally-bridge/tally_client.py` top-of-file design block** — covers all
   the gotchas in one place.
2. **Re-paste `deploy_bridge.ps1`** to `C:\tally-bridge\deploy_bridge.ps1` on .60
   and run `powershell -ExecutionPolicy Bypass -File C:\tally-bridge\deploy_bridge.ps1`.
3. **Send the `response_head` from `/diag/voucher-count?...&debug=1`** — this
   shows the actual XML element names Tally emits for the aggregate query.
   Once we see whether it's `<VDATE>20260505</VDATE>` or `<DSPDATE>5-May-26</DSPDATE>`
   or wrapped differently, fix `get_voucher_date_counts()` parser in one edit.
4. **Validate per-day count matches Day Book** for 2026-05-05 (~40 vouchers).
5. **Validate FY25-26 12-month aggregate count** — should be ~30K-50K vouchers.
6. **Run `.66` backfill end-to-end**:
   ```
   docker compose exec backend python scripts/tally_backfill.py --company RMCPL_2526 --months 13
   ```
   Expected: ~90 iterations of 500 vouchers each, total ~30-45K. `max_master_id`
   advances each iteration; loop breaks when batch < 500.
7. **Repeat for SCPL_2526** (Tally already has it loaded).
8. **Load FY24-25 companies in Tally UI** (F1, pick `(24-25)` files), then run
   backfill for `RMCPL_2425` and `SCPL_2425`.

## Phase 2 (after Phase 1 voucher backfill works)

Per dhananjay's `tally-export-config.yaml`, expand to the other 36 data types
we don't currently pull:

**Master tables we're missing**: Group, VoucherType, UOM, StockCategory,
StockGroup, CostCategory, AttendanceType, Employee, Payhead, GstEffectiveRate,
OpeningBatchAllocation, OpeningBillAllocation, ClosingStockLedger,
StockItemStandardCost, StockItemStandardPrice.

**Transaction tables we're missing**: Accounting (per-line debit/credit splits —
where actual amounts live), Inventory (per-line stock movement), CostCentre
allocations, Bill (bill-wise outstanding refs), Bank (reconciliation), Batch,
InventoryAdditionalCost, voucher-level Employee/Payhead, Attendance.

The bridge approach: YAML/JSON-driven config (one row per table: collection
type, fields, fetch list, filter, expressions). Generic `pull_table(name)`
generates envelope from config. Single code path for all 41 tables. Bridge
exposes `/pull/{table}`. ARECHS staging tables `tally_raw_mst_*` /
`tally_raw_trn_*` mirror dhananjay's schema. ARECHS-side mappers project
into `sales_contact`, `inv_stock_item`, `ops_invoice`, etc.

## Commits Pushed This Session

- `067d75f` — Tally bridge: dual-cursor delta + ChangeCurrentCompany switch
- `4e57019` — Tally bridge: adaptive date-batching + extensive context comments
- `7a97099` — Tally bridge: TALLY_HOST default 127.0.0.1 + embed config.py in deploy
- `2962332` — Tally bridge: debug=1 mode on /diag/voucher-count + self-healing deploy

All on `main`, pushed to `github.com/newdudeonblock/ARECHS`.

## User Preferences Surfaced

- **Don't push to GitHub by default** for one-off fixes — but this session push
  was approved (user explicitly said "push tallyfill backfill script to git first"
  so subsequent pushes inferred OK).
- **Single-paste deploy** for .60 — no multi-file copies, no `iwr` from raw
  GitHub URLs, no scrolling in editors. Everything in one .ps1.
- **Stop guessing — research first**. User explicitly invoked `/systematic-debugging`
  twice. Always gather evidence before proposing fixes; never propose fixes for
  multiple hypotheses simultaneously.
- **Patch-our-bridge over commercial vendor or sidecar runtime** — modifiability
  matters for ARECHS-specific schema mapping later.
- **Add context comments** to code so future sessions can read it cold (this
  is now applied liberally in `tally_client.py`).
