# ARECHS - Unified ERP

## Quick Start
```bash
cp .env.example .env  # edit with real values
docker compose up -d
docker compose exec backend alembic upgrade head
docker compose exec backend python seed.py
```

## Stack
- Backend: FastAPI + SQLAlchemy 2.0 (async) + Alembic
- Frontend: Next.js 14 (App Router) + TypeScript + TailwindCSS + shadcn/ui
- Database: PostgreSQL 16
- Tally: Two Bridge API instances (chemicals + RREPL), read-only Phase 1

## Module Structure
Each module in `backend/app/modules/<name>/` has:
- `api.py` - public interface for other modules (import this)
- `router.py` - HTTP endpoints mounted at `/api/<name>/`
- `models.py` - SQLAlchemy models (table prefix: `<name>_`)
- `schemas.py` - Pydantic request/response schemas
- `services.py` - business logic

NEVER import another module's models directly. Use its `api.py`.

## Multi-Company
Every module table has `org_node_id` for company/BU isolation.
All queries filter by the user's accessible org nodes.

## Error Logging
Unhandled exceptions are caught by middleware, stored in `error_log` table,
and emailed to ERROR_ALERT_RECIPIENTS. View errors at /admin/errors.

## Tests
```bash
docker compose exec backend pytest -v
```

## Deploy
```bash
./deploy.sh
```

## Architecture Docs
- Design spec: `docs/superpowers/specs/2026-04-08-arechs-unified-erp-design.md`
- Phase 0 plan: `docs/superpowers/plans/2026-04-08-phase0-foundation.md`
- Phase 1-4 plans: `docs/superpowers/plans/`

## Data Sources (external)
- **Old ERP & Alpha ERP**: `203.115.112.59`, SQL Server Express `ERP\SQLEXPRESS`, sa/Rmcpl@2020
  - `ERP` db (procurement, production, QC, inventory, recipes, R&D)
  - `rmcpl` db (sales, dispatch, invoicing, CRM, tour plans, expenses)
  - Also: AlphaERPApiDB, FMS, ProcurementFMS, RMCPLNew, RmcplN, SmartOfficedb
- **New ERP**: `27.107.115.66`, SQL Server 2019 full edition (supports BACKUP WITH COMPRESSION)
  - Databases: ERP, ERPNew, rmcpl, RMCPLNew, scpl, ScplProject
- **Tally Prime Gold**: port `19097` on the Tally host, XML over HTTP (not default 9000)
- **Data Weaver**: Flask + MongoDB at `https://27.107.115.66:4443/login.html`

## TandemX cloud data sources
- **MPS Commercial (Cloud SQL)**: instance `tandemx-480119:us-central1:tandemx-db`, db `mps_db` (NOT `mps_commercial`), user `app_user`. Pull with `scripts/pull-cloud-data.sh` → local `mps_shadow` DB.
- **ContactSwift prod DB is Supabase** (`db.bhdvvivpoutihbfioqxj.supabase.co`), not Neon or Cloud SQL `contactswift_db` (empty/abandoned). Direct connection is IPv6-only; Docker-on-Mac can't route. Use pooler `aws-0-{region}.pooler.supabase.com:6543` with `postgres.{project_ref}` user if needed.
- **Cloud SQL DB list (verified)**: `mps_db`, `contactswift_db` (empty), `dialer_db`, `factory_db`, `subscriptions_db`, `tandemx_demo`, `tandemx_enrichment`. Always `psql -l` before assuming a name.
- **Cloud Run env truth**: `gcloud run services describe <svc> --region us-central1 --format=json` — more authoritative than READMES.
- **cloud-sql-proxy** at `~/bin/cloud-sql-proxy` (direct binary download, not brew). Start: `~/bin/cloud-sql-proxy tandemx-480119:us-central1:tandemx-db --address 127.0.0.1 --port 5433 &`
- Pull reusable: `./scripts/pull-cloud-data.sh` — idempotent, restores 17MB dump of mps_db → mps_shadow in ~30s.

## Tally integration gotchas
- Tally XML exports contain illegal control chars (`&#4;`, raw `\x05`) in `CSTFORMISSUETYPE`/`CSTFORMRECVTYPE`. Strip before parsing — see `scripts/tally_sample/clean_and_inspect.py`.
- `Day Book` is the source of truth for all vouchers. `Sales Register`/`Purchase Register` return monthly summaries without date filtering — derive registers from Day Book by `VCHTYPE`.
- `SVCURRENTCOMPANY` only switches between already-loaded companies, doesn't load from disk. Load target company in Tally UI first.
- Company names containing `&` must be XML-escaped as `&amp;`. The `(25-26)` suffix in the Select Company list is **part of the actual internal company name** (per probe 2026-05-06: bare name returns 260B "actively refused", suffixed name returns 10MB). Tally's UI "NAME OF COMPANY" panel shows the full string including the suffix — use it verbatim. Earlier note that suffix was display-only was wrong.
- Use `TYPE=Data` with built-in report names. `TYPE=Collection` with `List of X` IDs requires custom TDL.
- ALTERID is the incremental sync cursor — monotonic per company, bumps on create AND edit. Tally field is `AlterId` (lowercase 'd'), NOT `AlterID` — sending wrong case returns all 0s silently. Most existing vouchers have `alter_id=0` (created and never modified) — naive `> 0` filter excludes them. Use lexicographic `(alter_id, master_id)` cursor for paginated deltas (see `tally_client.get_vouchers_delta`).
- **Tally Prime Gold XML server can freeze.** Long `Invoke-WebRequest -TimeoutSec 600` requests that time out leave Tally's HTTP worker in a stuck state; subsequent requests all block. Recovery: full `Ctrl+Q` quit in Tally Prime, End Task any `tally.exe` in Task Manager, relaunch, select company, stay on "Gateway of Tally" screen (no modal dialogs).
- **Always test Tally XML with `-TimeoutSec 10` or `30` first**, not 300+. A short timeout exposes Tally-stuck state in seconds and avoids leaving more dead connections in the queue.
- **Diagnostic ping** for Tally XML server (zero data, should return in < 1s): `(Invoke-WebRequest -Uri "http://localhost:19097" -Method POST -Body "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>List of Companies</ID></HEADER></ENVELOPE>" -ContentType "text/xml" -UseBasicParsing -TimeoutSec 10).Content`
- **Custom TDL in the request envelope** is the proven way to extract Ledger/Group/Stock Item masters from Prime Gold. Plain `TYPE=Collection ID="Ledger"` without an inline `<TDL><TDLMESSAGE><REPORT>...<COLLECTION>` block hangs the server.
- **`SVEXPORTFORMAT` MUST be the literal string `XML (Data Interchange)`**, NOT `$$SysName:XML`. The latter silently degrades Tally Prime Gold into "today's sync log only" mode (returns 16 entries always, ignoring date filter). Verified against `dhananjay1405/tally-database-loader` line 981.
- **Built-in `Day Book` report ID returns sync log, not real vouchers**, on Prime Gold. Use a custom REPORT with ID="TallyExport" wrapping `<COLLECTION><TYPE>Voucher</TYPE>`. See `tally_client.build_export_envelope`.
- **Empty-date sentinel from `$$StrByCharCode:241`** comes back as `'ñ'` (Latin-1) or `'�'` (UTF-8 mojibake) or `chr(0xF1)`. Strip in `parse_export_rows`.
- **List loaded companies with raw probe** — Tally's COLLECTION TYPE=Company iteration returns one row per *currently-loaded* company (NOT what's in the data folder). One-line PowerShell that returns ground-truth loaded names: `$x='<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>TallyExport</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>XML (Data Interchange)</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><REPORT NAME="TallyExport"><FORMS>F</FORMS></REPORT><FORM NAME="F"><PARTS>P</PARTS></FORM><PART NAME="P"><LINES>L</LINES><REPEAT>L : C</REPEAT><SCROLLED>Vertical</SCROLLED></PART><LINE NAME="L"><FIELDS>FldN</FIELDS><XMLTAG>ROW</XMLTAG></LINE><FIELD NAME="FldN"><SET>$Name</SET><XMLTAG>NAME</XMLTAG></FIELD><COLLECTION NAME="C"><TYPE>Company</TYPE></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'; (iwr -Uri 'http://localhost:19097' -Method POST -Body $x -ContentType 'text/xml' -UseBasicParsing -TimeoutSec 15).Content`. The Tally UI "NAME OF COMPANY" panel shows companies in the data folder (available to load), NOT the in-memory loaded list — those can differ.
- **SVCURRENTCOMPANY in-envelope rejection on Windows Server.** When multiple companies are loaded simultaneously, `<SVCURRENTCOMPANY>X</SVCURRENTCOMPANY>` inside a data envelope can fail with `<LINEERROR>Could not set 'SVCurrentCompany' to 'X'</LINEERROR>` — silent fail returning empty/error envelope. Documented by `dhananjay1405/tally-database-loader` README. **Workaround**: send a `<USE>ChangeCurrentCompany</USE><SET>SVCurrentCompany : "X"</SET>` TDL action FIRST as a separate envelope to actually flip the gateway-active company; then the data query inherits the switch. Implemented as `TallyClient.set_active_company()` in tally-bridge — called automatically before every `_export()`.
- **Adaptive date-batching for voucher pulls.** Tally Prime Gold drops rows or whole types on wide-range Voucher collection queries under load. Fixed-size chunks (e.g., 7 days) waste roundtrips on quiet weeks AND still truncate on busy days. Pattern (dhananjay1405:1450): (1) aggregate query returns `[(date, count)]` per active day; (2) greedy bin-pack consecutive days into windows where cumulative count ≤ 5000; (3) per-window pull, dedup by MASTER_ID. Implemented as `TallyClient.get_voucher_date_counts` + `pack_dates_into_windows` + `get_vouchers`.
- **Aggregate envelope MUST be the two-COLLECTION SOURCECOLLECTION pattern** (dhananjay tally.mts:1082-1116). Single-COLLECTION with `TYPE+FILTER+BY+AGGRCOMPUTE` together returns empty/error on Tally Prime Gold — that was the 2026-05-06 regression. Correct shape: inner `<COLLECTION NAME="X_Ex"><TYPE>Voucher</TYPE><FILTER>...</FILTER></COLLECTION>` + outer `<COLLECTION NAME="X"><SOURCECOLLECTION>X_Ex</SOURCECOLLECTION><BY>Date : $Date</BY><AGGRCOMPUTE>Count : SUM : $$Number:1</AGGRCOMPUTE></COLLECTION>`. Use built-in TDL filter `IsNonOptionalCancelledVchs` (no `<SYSTEM TYPE="Formulae">` definition needed). Labels are `Date`/`Count` (NOT `VDate`/`VCount`). Tally returns `<OBJECT>` rows with `<DATE>` (`d-MMM-yy` format) + `<COUNT>` children. Permissive parser walks OBJECT rows first, falls back to any element with DATE+COUNT children. See `_build_aggregate_envelope` + `_parse_date_count_rows`.
- **Don't include `<SVCURRENTCOMPANY>` in the data envelope when ChangeCurrentCompany has already run** — on Windows Server multi-company load it can fail with `LINEERROR: Could not set 'SVCurrentCompany' to 'X'` (gotcha #83 below). dhananjay's envelope omits it entirely; we follow.
- **Wire-format follows dhananjay 1:1, schema is ours.** Every TDL envelope (aggregate, voucher pull, master pull, future tables) uses his exact patterns: two-collection `TallyDatabaseLoaderColl[Ex]` for aggregations, `TallyDatabaseLoaderReport` REPORT/FORM/PART/LINE/FIELD for table pulls, his built-in filter names, his `Date`/`Count`/etc. labels, his `<OBJECT>`-row response parsing. We add fields to his envelope shapes — never invent new envelope shapes. Reference: `tally-bridge/_research/tally_db_loader_src_tally.mts` + `tally_db_loader_tally-export-config.yaml`.
- **Regenerate deploy_bridge.ps1 via `python3 tally-bridge/build_deploy.py`** after editing any of `main.py` / `tally_client.py` / `config.py`. The generator base64-encodes them, splits into 3KB PS-line-safe chunks, and emits the same template (sentinel checks + scheduled-task fallback + smoke tests at TimeoutSec 10/30). Never hand-edit the base64.

## Tally voucher-pull validation gate
- **Compare bridge per-day count to Tally's own Day Book footer count** before running any backfill — call `/diag/voucher-count?company=X&from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`. Numbers MUST match. Use `?debug=1` to dump the raw Tally aggregate response when parsing returns 0 (element-name mismatch debugging).
- **Sentinels in `deploy_bridge.ps1`** that prove the new code landed (not stale pre-edit version): `_build_aggregate_envelope`, `IsNonOptionalCancelledVchs`, `pack_dates_into_windows`, `set_active_company`, `XML (Data Interchange)`, `build_export_envelope_yaml`, `pull_table` (in tally_client.py); `/diag/voucher-count`, `get_voucher_date_counts_debug`, `/pull/{table_name}`, `/diag/pull/{table_name}` (in main.py); `TALLY_HOST = os.getenv("TALLY_HOST", "127.0.0.1")` (in config.py); `trn_accounting`, `trn_inventory`, `Voucher.AllLedgerEntries`, `mst_vouchertype` (in tally_export_config.json). Maintained in `tally-bridge/build_deploy.py:SENTINELS`.
- **YAML-driven generic puller (Phase 2)**: `tally_export_config.yaml` is the source of truth, ported from `dhananjay1405/tally-database-loader`. Lists 19 master + 13 transaction tables. Includes line-level data: `trn_accounting` (Voucher.AllLedgerEntries — debit/credit per line), `trn_inventory` (Voucher.AllInventoryEntries — item/qty/rate per line), `trn_bill` (bill-wise outstanding), `trn_batch` (batch allocations). Mac-side `build_export_config_json.py` converts YAML → JSON (embedded Python on .60 has no PyYAML, JSON is stdlib). Bridge endpoints: `/pull` lists tables, `/pull/{table_name}` returns rows, `/diag/pull/{table_name}` exposes raw envelope+response. Envelope generator handles `Primary` (single collection) AND `Derived` (dot-notation walk like `Voucher.AllLedgerEntries`) via multi-PART/EXPLODE pattern from dhananjay tally.mts:980-1080. Field XML tags are NUMBERED (F00, F01, ...) to avoid TDL field-name collisions; parser maps back via field index.

## Tally bridge deploy on .60 (NO GIT)
- **`.60` has NO git, NO docker, NO compose.** It's a bare Windows box with embedded Python (`C:\tally-bridge\python.exe`, Python 3.8 zipped runtime) + scheduled task. Never tell the user to `git pull`, `docker compose`, `alembic` etc on .60.
- **Bridge Python source** lives in `C:\tally-bridge\` (`main.py`, `tally_client.py`, `config.py`, plus the embedded Python distribution: `python.exe`, `python38.dll`, `python38.zip`, `Lib\`, `Scripts\`).
- **`start-bridge.bat`** lives in `C:\tally-bridge-app\` and is the entry point for the scheduled task. Current correct version:
  ```bat
  @echo off
  set "TALLY_HOST=127.0.0.1"
  set "TALLY_PORT=19097"
  cd /d C:\tally-bridge
  c:\tally-bridge\python.exe -m uvicorn main:app --host 0.0.0.0 --port 80
  ```
  CWD is `C:\tally-bridge`, so uvicorn loads `main.py` from there. Files written to **both** `C:\tally-bridge\` and `C:\tally-bridge-app\` defensively in case the .bat ever cds elsewhere.
- **`config.py` default `TALLY_HOST = "127.0.0.1"`** (was `203.115.112.60` historically — caused WinError 10061 "actively refused" on 2026-05-06 after Tally rebound to localhost-only). Bridge runs on the SAME box as Tally; localhost is correct.
- **`deploy_bridge.ps1`** is the **single-file paste-safe deploy package**. Base64-embeds `main.py` + `tally_client.py` + `config.py` so RDP paste of one ~110KB .ps1 is the entire deploy. Auto-regenerated by Mac-side build step, never hand-edit base64. After paste-save to `C:\tally-bridge\deploy_bridge.ps1`: `powershell -ExecutionPolicy Bypass -File C:\tally-bridge\deploy_bridge.ps1`.
- **Self-healing scheduled task fallback**: if `Get-ScheduledTask 'Tally Bridge' | Get-ScheduledTaskInfo` shows `LastTaskResult ≠ 0` (we hit `0x800704A0 = ERROR_BAD_LOGON_SESSION_STATE` on 2026-05-06 — task creds went stale), `deploy_bridge.ps1` falls back to `Start-Process start-bridge.bat -WindowStyle Hidden`. Bridge comes up regardless. Repair the scheduled task definition separately when convenient.
- **DO NOT copy `main.py` / `tally_client.py` / `config.py` separately to .60.** Those are embedded in `deploy_bridge.ps1`. Copying them separately risks the deploy writing the new version then a manual paste overwriting with stale.
- **Manual bridge launch (no scheduled task)** for debugging:
  ```powershell
  cd C:\tally-bridge
  C:\tally-bridge\python.exe -m uvicorn main:app --host 0.0.0.0 --port 80
  ```
  Outputs `Uvicorn running on http://0.0.0.0:80` on success. Any Python import error / traceback prints in red. Ctrl+C to stop.
- **Notepad shows .py / .ps1 files as one giant line** because we write LF newlines, Notepad pre-Win10-1809 expects CRLF. Files are NOT corrupted — Python imports them fine. Use Notepad++ or VS Code on .60 if you need to read them. Or `Get-Content C:\tally-bridge\main.py | Select-String '<pattern>'` from PowerShell.
- **The ARECHS repo + `docker compose` lives on .66** (production), NOT .60. The .66 box can `git pull`. The .60 box cannot.

## PowerShell + RDC paste gotchas
- **Never use here-strings (`@'...'@` or `@"..."@`) in scripts that will be pasted via RDC.** The closing `'@` MUST be at column 1 with zero leading whitespace — RDC paste into Notepad regularly inserts spaces and breaks this with `WhitespaceBeforeHereStringFooter` parser errors. Use **one-line single-quoted strings** instead for XML/TDL payloads.
- **`[char]36` for `$`** in string-concatenated PowerShell envelopes is safer than backtick `` `$ ``; the backtick form works but has subtle scope/escaping bugs when wrapped inside a `function`.
- **Don't wrap Tally request logic in a PowerShell `function`** in older PowerShell (pre v5). Observed silent script termination with no error printed — inline `foreach` over a `$reports` array is the proven pattern from `scripts/tally_sample/Fetch-TallySample.ps1`.

## Local test data pool
- `_data/DataDump/` — 8 Old ERP `.bak` files restored into local Docker MSSQL container `mssql-test` (sa/Rmcpl@2020, port 1433)
- `_data/Tally DataDump/<company>/` — raw Tally XML per company (cetl, rmcpl, scpl)
- `_data/Tally DataDump/<company>/_clean/` — illegal-char-stripped versions, parseable
- `scripts/tally_sample/` — Tally fetch + clean scripts (PowerShell for server-side, Python for Mac-side)

## Local dev commands
- Query ARECHS Postgres: `docker compose exec -T postgres psql -U arechs -d arechs -c "..."`
- Query legacy SQL Server: `docker exec mssql-test /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P 'Rmcpl@2020' -C -Q "USE <db>; ..."`
- Query Cloud SQL (via proxy on :5433): `docker run --rm -e PGPASSWORD=... postgres:16 psql -h host.docker.internal -p 5433 -U app_user -d mps_db -c "..."`
- **`pg_dump`/`psql` without local install**: `docker run --rm -e PGPASSWORD=... postgres:16 pg_dump ...` — no brew needed.
- **zsh `for` loops strip PATH** for tools invoked inside. Prepend `export PATH="/usr/bin:/bin:/opt/homebrew/bin:$PATH"` at the top of any Bash tool invocation that loops over endpoints or uses `curl`/`python3` inline.
- **Docker-on-Mac networking**: inside a container, use `host.docker.internal` to reach host-bound ports (not `127.0.0.1` or `localhost`).
- Backend launched manually (not via docker compose) needs `DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs` and `JWT_SECRET` env vars
- Login for testing: `admin@rmc.in` / `admin123`
- **Scripts run from host shell need explicit env vars.** `cd backend && PYTHONPATH=. python3 scripts/X.py` fails with `InvalidPasswordError: password authentication failed for user "arechs"` because the .env loader only fires when launched via `docker compose exec`. Prefix with `DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"` explicitly.
- **Subagent Bash tool blocks `git add`/`git commit`/`git push`** — controller (parent agent) has to run those after a subagent reports DONE.

## Legacy DB inventory (local mssql-test)
- **RMCPL side**: rmcpl, RMCPLNew, RmcplN, ERP, ProcurementFMS, FMS, AlphaERPApiDB
- **HR/Payroll**: `SmartOfficedb` (Matrix Cosec biometric DB, ~2837 employees, 915k attendance logs) — historical, NOT current headcount
- **SCPL side**: scpl_new2, ScplProject_new2 — no master Employees table, derive from `Tbl_Attendance.EmployeeId` distincts
- **_new2 suffix** = restored from `_data/DataDump_NewERP_Server/` later; older DBs are from the first `DataDump/` restore
- **Tally coverage is thin** — only ~96 day_book vouchers currently loaded across 3 companies
- **Real current employee masters** (not historical): `rmcpl_new2.RMCPL_EMP_MASTER` (157 active, filter `RMCPL_ACTIVE='Y'`) for RMCPL; `ERP_new2.Mst_Employees` (146 active, filter `EMP_ACTIVE IN ('Y','y','True')`) for SCPL (ERP_new2 IS the SCPL ERP — `t_VendorMst.CompanyName='SCPL'` for all rows confirms). **Do NOT use `SmartOfficedb.Employees` for headcount** — it's biometric history including ex-employees.
- **DA/invoice seller attribution**: `Rmcpl_Dispatch_Advice.DispatchForm` is the authoritative seller name. Prefixes: `RM-` → RMCPL (42k rows), `SJ-` → SCPL Jalgaon (24k), `SS-` → SCPL Silvassa (525), `RP-` → RMC Performance Chemicals (separate entity), `OG-` → OGL. Invoice number prefixes: `RMM`/`RME`/`REF` → RMCPL, `SJM`/`SJE`/`SJX` → SCPL. **There are NO CETL DAs or invoices in the rmcpl legacy DB** — CETL data must come from Tally exports.
- **"Chemical Export" is NOT CETL.** `migrate_cetl.py`'s `LIKE '%chemical export%'` filter over-matches `ABC Chemical Exports Pvt.Ltd` which is an unrelated RMCPL customer. Use `DispatchForm ILIKE '%CETL%'` only, and verify against the Tally CETL company ledger.

## Legacy→ARECHS join keys
- `ops_dispatch_advice.legacy_dispatch_id` ↔ `Rmcpl_Dispatch_Advice.DispatchId` (int) and `rmcpl.INVOICE.DaNo`
- `sales_contact.legacy_customer_code` ↔ `RMCPL_CUSTOMER_MASTER.RMCPL_CUST_CD`; `ops_dispatch_advice.dispatch_to_customer_code` uses the same codes
- `proc_vendor.legacy_vendor_id` ↔ `ERP.t_VendorMst.VendorID` — but `CompanyName='SCPL'` for all rows; use `VendorName` as the supplier name
- `hr_employee.legacy_employee_id` ↔ `SmartOfficedb.Employees.EmployeeId`

## Schema gotchas (verified 2026-04-10)
- `proc_vendor` uses `gstin` (not gst_no), `contact_name` (not contact_person)
- `hr_leave_type` is GLOBAL — no `org_node_id` column
- `hr_attendance` uses `punch_in`/`punch_out` timestamps (combine date+time), not `check_in_time`
- `sales_lead` uses `contact_name`/`company_name`, not `full_name`/`company`
- `trade_forex_rate` uses `currency_from`/`currency_to` + `buying_rate`/`selling_rate`
- `sample_requisition` requires `requisition_number` (not `sample_code`)
- `sales_tour_plan` uses `tour_date` (not `plan_date`)
- `inv_asset` is an ASSIGNMENT table (equipment→employee), not an asset master — use `inv_equipment` instead
- `proc_quality_inspection` handles incoming material QC; `qc_batch_test` is for production batches and requires `batch_id`
- `fin_voucher`, `ops_invoice`, `ops_dispatch_advice`, `proc_bill_approval` have `in_tally` boolean flag (added 2026-04-10)
- `sales_contact.legacy_customer_code` column exists for joining to legacy DA/daily activity
- `sales_contact.legacy_distributor_id` (TEXT) holds the original MPS `distributors.id` int (as string). Populated by 010 contacts migration, consumed by 011's `link_contacts_to_distributors` via JOIN to `sales_distributor.source_id`. Don't drop.
- `sales_distributor` has partial unique index `ux_sales_distributor_source (source_system, source_id) WHERE source_system IS NOT NULL` — used for idempotent re-imports from MPS.
- `hr_travel_request` uses `travel_purpose`/`destination_city` (not `purpose`/`destination`), requires `is_advance_required` boolean
- `hr_evaluation` has no `evaluator_id`/`overall_rating` — uses `strengths`/`kra`/`kpi`/`training_details`
- `hr_hiring_request` has no `position`/`vacancies`/`requested_by` — uses `department_name`/`requirement_priority`/`is_within_budget`/`job_description`
- `inv_stock_alert` uses `stock_item_id` FK (not item_name), `current_level`/`threshold_level` (not current_qty/threshold_qty)
- `trade_export_shipment` uses `export_number`/`export_date`/`buyer_name` (not shipment_number/destination_country)
- `adm_notice` requires `is_pinned` (bool) + `publish_date` (date, NOT NULL)
- `proc_indent_item` uses `item_name`/`required_qty` (not item_description/quantity)
- `proc_po_item` has minimal columns: `purchase_order_id`, `quantity`, `is_received` — no description/unit/price
- `approval_chain_config` uses `company_id` (not org_node_id), no `created_by` column
- `approval_step` uses `chain_id`/`approver_id`/`can_skip` (not chain_config_id/approver_user_id/label)
- `role` table requires `company_id` (NOT NULL FK to org_node)
- `market_rep_candidate.vertical_fit` (JSONB) can be **a scalar, not an array** in legacy rows (~1,259 rows). `jsonb_array_elements_text(vertical_fit)` errors with "cannot extract elements from a scalar". Guard with `WHERE jsonb_typeof(vertical_fit) = 'array'` before using.
- `market_company.company_type` canonical values: `brand_owner` (H&PC parents), `manufacturer`, `distributor`, `cmo`, `trader`. The H&PC loader sets `brand_owner` for new rows but does NOT update existing rows' `company_type` on conflict.
- `market_chemistry_edge.business_unit_id` (added 2026-04-28) — nullable FK to `market_business_unit`, used for brand-attributable chemistry edges. Site-level edges leave it NULL; brand-level edges (from `market_cosmetic_product` INCI) set it.

## Tally reconciliation rule
- **Tally is source of truth.** Every Tally voucher MUST have a matching ARECHS row. Reverse (ARECHS row with no Tally link) is allowed but flagged via `in_tally=false`.
- Tally `REFERENCE` field holds the DA manual_id (e.g. `RM-090-2627`), NOT the invoice number. Use indirection: ref → `ops_dispatch_advice.manual_id` → `ops_invoice.dispatch_advice_id`.
- Tally sales voucher numbers look like `RM2627/0073` — different format from ARECHS invoice numbers.
- Tally voucher types observed: `Sales Mfg.`, `Purchase`, `Journal`, `Payment`, `Bank Payment- HO`
- **Long-PO model gap (verified 2026-05-06):** for multi-shipment contracts, ERP creates ONE DA (with full PO value) and ONE invoice (first shipment). Tally posts a Sales Mfg. voucher per shipment. Result: ERP under-counts billing for multi-shipment customers. Worst observed: 1 ref / 13 Tally vouchers / 1 ERP invoice. Fix needs a "delivery release" entity below DA.
- **Reconciliation outputs** land at `~/Desktop/tally-erp-reconciliation/<date>/` (gitignored). Full session writeup at `docs/llm-platform/sessions/2026-05-06-mcp-rig-and-tally-recon.md`.
- **openpyxl** for formatted XLSX from python on Mac: `python3 -m pip install --user openpyxl` (one-time).

## Backend route naming (easy to get wrong)
- Finance expense requests: `/api/finance/expenses` (NOT `/expense-requests`)
- Finance budgets: `/api/finance/budgets`
- Finance vouchers: `/api/finance/vouchers`
- Trade imports: `/api/trade/imports` (NOT `/import-shipments`)
- Trade exports: `/api/trade/exports`
- Trade forex: `/api/trade/forex`
- Procurement vendors return bare list (not paginated); `/api/procurement/vendors`
- HR employees return bare list with default page size 50: `/api/hr/employees`

## Migration script conventions
- Scripts live in `backend/migrations/data/full_population/`; shared helpers in `_common.py`
- All scripts idempotent via early `SELECT COUNT(*)` check
- Per-row error handling: `async with pg.begin_nested(): try/except`
- **asyncpg quirks**: requires `str(int_value)` for text columns (no auto-cast); `:param::text` syntax breaks — use `cast(:param as text)` or pre-convert in Python
- **asyncpg JSONB**: Python `list`/`dict` must be `json.dumps()`ed before binding to JSONB, else `'list' object has no attribute 'encode'`. Use a `_jsonify()` helper that also unwraps double-encoded source strings (common in MPS `distributors.business_units` text→jsonb).
- **Savepoint EVERY row in batch loops**: `async with target_db.begin_nested():` — one bad row without this poisons the whole transaction with `InFailedSQLTransactionError` and every subsequent row fails with cascade aborts (happened in 013 send_logs).
- **Schema introspection before SELECT**: legacy/cloud source columns drift. Query `information_schema.columns WHERE table_name=...` and build the SELECT list dynamically so the script tolerates renamed/missing columns.
- **pg enum case-sensitivity**: e.g. `out_reply.direction` is `messagedirection` enum with `'SENT'`/`'RECEIVED'` UPPERCASE. Always check via `SELECT enumlabel FROM pg_enum WHERE enumtypid='<type>'::regtype`.
- **Varchar truncation at source**: cloud data often has values longer than target `varchar(N)` limits. Use a `_trunc(value, maxlen)` helper on every bounded text column, or inserts fail with `StringDataRightTruncationError`.
- **Junk email filter**: Apollo returns `email_not_unlocked@domain.com` placeholders; filter these before dedup or thousands of rows collapse into one bogus bucket.
- **pymssql**: always `cursor(as_dict=True)` + `row.get("COL")` — index access `row[0]` breaks with dict cursor
- Target modest batch sizes (2000-5000 rows) per source table; legacy tables can have hundreds of thousands of rows
- **Alembic env.py with asyncpg**: alembic needs sync URL. In `env.py`: `sync_url = settings.DATABASE_URL.replace("+asyncpg", "")` then `config.set_main_option("sqlalchemy.url", sync_url)`. Also import all models via `app.core.models` so autogenerate discovers them.
- **Always sample legacy tables first**: `SELECT TOP 1 * FROM table` + `print(sorted(row.keys()))` before writing migration SQL. Legacy MSSQL column names are wildly inconsistent (`DepartmentID` vs `DEPARTMENT_ID`, `RemarkAccount` vs `RemarkAccounts`, `DAPreparedByCD` vs `PreparedBy`, `DID` vs `RMCPL_DA_CD`).
- **Always check target columns too**: `SELECT column_name FROM information_schema.columns WHERE table_name='...'` — ARECHS model files drift from actual DB schema (e.g. `prod_fp_code` has `fp_code` not `code`; `inv_indent_type` has no `code` column).
- **asyncpg integer columns**: pass Python `int` not `str` — `legacy_dispatch_id` is integer in Postgres; passing `str(id)` causes `DataError: 'str' object cannot be interpreted as an integer`.
- **Idempotency blocks delta loads**: the `COUNT(*) > 0` skip pattern prevents loading remaining rows when a prior partial migration loaded TOP N. For delta, use explicit set comparison: `WHERE legacy_id NOT IN existing_ids`.
- **Numbered migration scripts (30+)**: 30=tier2 masters, 31=DA delta, 32=tour plans, 33=invoices delta, 34=batches delta, 35=daily activity delta, 36=DA batch details, 37=expenses, 38=inward.
- **`*.sql` is gitignored** (`.gitignore:23`). For one-off SQL fixes, write a Python script under `backend/scripts/` that runs the SQL via SQLAlchemy `text()` — don't drop bare `.sql` files in the repo.
- **Always truncate user/agent strings to column varchar limits** before insert. `market_facility.city` and `state_province` are varchar(100); 110-char descriptive text from LLM agents (e.g. "Provence region (specific commune not publicly disclosed)") will throw `StringDataRightTruncationError` and poison the transaction. Apply `(value or "")[:100]` defensively in any loader sourced from agent JSON.

## Migration data status (as of 2026-04-16)
- **100% migrated**: ops_dispatch_advice (69K), sales_daily_activity (142K), sales_tour_plan (83K), ops_invoice (47K), prod_batch (32K), sales_contact (11K), proc_vendor (4K), all admin masters, prod_fp_code (791), transporter (357), qc_parameter (362)
- **Partial (prior loads, need delta)**: ops_da_line_item (5K of 85K), fin_expense_request (5K of 16K), inv_inward (16 of 50K)
- **Not started**: hr_attendance (915K from SmartOfficedb.DeviceLogs_*), QC batch results (182K from Mst_RawMaterialBatchSpec)
- **Full schema map**: `docs/COMPLETE_DATABASE_SCHEMA.md` (cross-system table inventory)
- **Migration README**: `backend/migrations/data/README.md`

## Market Map module
- **GANS scope is strictly pharma + H&PC + F&F.** Not paper/pulp, environment/process, textile, or instrumentation — those use other go-to-market. The `market_company.verticals` JSONB tags are exactly `pharma`, `hpc`, `ff`; `market_rep_candidate.functional_level` is `sales | operations | procurement` (procurement is a distinct RA archetype with its own COI rules — finder fee only on referrals, no commission on sales to own employer).
- **Master pipeline script**: `backend/scripts/market_pipeline.py` — unified entry point (status, domains, adapt, cluster, distributors, reps, export). README at `backend/scripts/README_market.md`.
- **Export for Apify**: `market_pipeline.py export --out ./export/apify_input` produces companies.csv, facilities.csv, domains.txt, titles.json
- **Apollo org search key** (`uhMdp82IrmJWyFdE7LEx4g`): free, 600 calls/hr. Use `X-Api-Key` header (NOT in JSON body). Endpoint: `/mixed_companies/search` with `q_organization_name`.
- **Apollo people search key** (`SluvpeWgNfjxuj3Iy1HvAw`): free, returns names+titles only (NO email/phone/LinkedIn). Endpoint: `/mixed_people/search`. Pagination: `total_entries` returns 0 — check `len(people) < per_page` to detect last page.
- **Serper API**: free Google search (2500 queries/key). Key `245b40c96153618ecf5fc807848719b93a41ab66`. Must maintain SKIP_DOMAINS list in `market_serper_domains.py` or results include aggregator sites (pharmacompass.com, ulprospector.com, indiamart.com) instead of company homepages.
- **Domain matching gotcha**: generic words (pharma, health, lab, chemical) cause false containment matches. Use distinctive-token matching only. Acquired companies resolve to parent/acquirer domain (acceptable for Apify input).
- **Reps (market_rep_candidate)**: NOT used for outreach. Only title distribution data matters — feed title keywords into Apify actor. Keep running counters on title types, don't treat reps as leads.
- **Apify actor**: `code_crafter~leads-finder` ($1.5/1K leads). Input = company domains + title keywords. NOT yet run — waiting for user budget approval.
- **.env for Apollo/Serper keys**: root `.env` isn't loaded by backend scripts (CWD is `backend/`). Pass keys via env vars: `APOLLO_ORG_SEARCH_KEY=... python3 scripts/market_pipeline.py domains`
- **market_company.verticals is JSONB**: use `jsonb_array_elements_text(verticals)` not `unnest(verticals)` in raw SQL.
- **Data state (as of 2026-04-20)**: 1,930 US prospects (1,829 with domains = 95%), 6,917 facilities (4,545 geocoded), 33,789 chemistry edges, 260 US distributors, 2,113 Apollo people results (title data only).
- **H&PC pipeline (loaded 2026-04-28, synced to prod 2026-04-29)**: 398 parents, 1,952 brands, 5,081 facilities (~51% with lat/lng), 15,980 chemistry edges (2,091 brand-tagged via `business_unit_id`), 13 chemistry families, 92 molecules. Loader: `backend/scripts/load_hpc_consolidated.py` (idempotent — re-runs produce 0 inserts). Reads `backend/export/site_verification/CONSOLIDATED.json` + `brand_parent_all.csv`.
- **Nominatim country handling**: `NormalizeService.country_to_iso3(name_or_code)` is the public method (handles "France"/"FRA"/"FR"/aliases). The `_resolve_country_iso3` name does NOT exist. Pass full country name to `geocode()` directly — it converts internally via `_ISO3_TO_NAME` / `_ISO3_TO_ISO2`.
- **Routes added 2026-04-28/29**: `/api/market/ras/stats` (RA dashboard counts), `/api/market/chemistry/autocomplete?q=` (family + molecule fuzzy match), `/api/market/chemistry/{family|molecule}/{id}/usage` (facilities + nearby reps via haversine, max 500km/5 reps).
- **Pages added**: `/market/map` (standalone full-viewport map — moved out of `/market/companies` to fix double-scroll), `/market/ras` (RA stats dashboard). `/market/companies` Map tab removed; only Targets / RAs / Chemistry tabs remain.
- **Type filter is multi-select**: backend `/api/market/companies` and `/api/market/facilities/map` accept `types=cmo,brand_owner,distributor` (comma-separated). Filter is `(relationship_type IN types OR company_type IN types)`. Frontend renders as a checkbox dropdown.

## Codebase scale (accurate, do not inflate)
- Backend app code: ~34K lines (`backend/app/`), migrations: ~14K, tally-bridge: ~1.5K
- Frontend: ~42K lines (222 .tsx/.ts files)
- Total project code: ~92K lines. **Never count `venv/`, `.next/`, or `node_modules/`** — they inflate counts 18x (falsely reported 1.67M).
- 213 Postgres tables across 14 modules + core (admin, sales, procurement, production, operations, finance, hr, inventory, quality, trade, samples, reporting, outreach, docstore)

## Background process gotchas
- **`run_in_background=true` buffers stdout**: output files stay empty until process exits. Check progress via direct DB queries (`SELECT COUNT(*)`), not output files.
- **Piping to `head -N` kills background processes**: `cmd 2>&1 | head -20` terminates the script after N lines. Never pipe background migration commands.
- Kill stuck migration: `pkill -f "<script_name>"`

## Company switcher / multi-company filtering
- JWT `company_id` → `user.current_company_id` → `get_accessible_org_nodes()` narrows to that company's subtree
- Superadmin with NO `company_id` sees all; with `company_id` set, only that subtree (via `get_org_subtree_ids`)
- Frontend `CompanySwitcher` component hits `/api/auth/switch-company` which returns a fresh access+refresh token pair
- Company logos: `frontend/public/logos/{rmcpl,scpl,cetl}.png` — render in a white padded chip (`background: #fff; padding: 2px; box-shadow: 0 0 0 1px rgba(255,255,255,0.12)`) for dark-theme compatibility

## Multi-company attribution rules
- **RMCPL + SCPL share masters, CETL is isolated.** `sales_contact`, `proc_vendor`, `qc_parameter` endpoints use `get_shared_master_org_nodes` (returns RMCPL+SCPL subtrees when user is on either; CETL-only when on CETL). Same real-world customer/vendor can buy from/sell to both companies — one canonical row displayed under both.
- **Transactional tables stay strictly per-company**: DAs, invoices, POs, bills, batches, attendance, expenses, vouchers → `get_accessible_org_nodes` (narrows by switcher).
- **Tally ledger attribution stays per-company** even for shared masters: `tally_xml_export.org_node_id` and `tally_link.org_node_id` are already per-company. Same customer has a separate Tally ledger entry in each company's books — never merge them.
- **Every Tally voucher MUST have a matching ARECHS row** (flag `in_tally=true` when linked). The reverse (ARECHS row with no Tally link) is allowed but flagged `in_tally=false`. If a Tally voucher has no ARECHS match, the reconciler creates the missing row (`created_from_tally` match method).

## Testing methodology
- **Never validate only as superadmin.** Superadmin bypasses permissions, sees all scopes, and hides 90% of bugs. Always create test users with realistic roles (staff/executive/manager) and test as each.
- **Test hierarchy:** seed script at `backend/seed_test_hierarchy.py` creates 7 users (amit/raj/neha/varun/priya/deepak/sunita @rmc.in, password=same as admin) with roles (staff/executive/manager), reporting chain, linked hr_employee records, and 5 approval chains.
- **Test records:** `backend/seed_test_records.py` + `seed_test_records_v2.py` populate dummy data across all modules as specific users.
- **CRUD test pattern:** for every module, verify Create (POST) -> Read detail (GET /{id}) -> List (GET) -> Update (PUT/PATCH) -> scope filtering -> permission denial for unauthorized roles.

## Async SQLAlchemy gotchas
- **MissingGreenlet crash:** Any `relationship()` accessed during Pydantic `model_validate()` without `selectinload()` crashes with `MissingGreenlet: greenlet_spawn has not been called`. Fix: add `.options(selectinload(Model.items))` to the query, or re-fetch after `flush()` with selectinload before returning from create methods.
- **After `flush()` in create methods:** the returned object has lazy relationships. Either `await db.refresh(obj, ["items"])` or re-query with `select(Model).where(Model.id == obj.id).options(selectinload(Model.items))`.

## Team scope filtering (reporting chain)
- **`resolve_team_ids(user, db, scope)`** in `app/core/dependencies.py` — plain async helper (not a FastAPI dependency) that returns visible user UUIDs based on recursive `hr_employee.reporting_manager_id` chain. Returns `None` for superadmin+all (no filter).
- **Scope query parameter:** every scoped list endpoint accepts `?scope=mine|team|all`. Default is `"team"`. Applied to: indents, POs, DAs, batches, complaints, samples, enquiries, quotations, tour plans, daily activities, leave requests, expenses, employees.
- **Service layer pattern:** add `created_by_in: list[uuid.UUID] | None = None` parameter to service list methods, then `if created_by_in is not None: query = query.where(Model.created_by.in_(created_by_in))`.
- **Frontend pattern:** `ScopeToggle` component at `components/ui/scope-toggle.tsx` + `const [scope, setScope] = useState("team")` + append `&scope=${scope}` to API URL + add `scope` to useEffect/useCallback dependency arrays.

## Approval flow pattern
- **Approve/reject/send-back** endpoints follow: `POST /<entity>/{id}/approve`, `POST /<entity>/{id}/reject`, `POST /<entity>/{id}/send-back`
- **Send-back** returns status to "draft" or "returned" so the creator can modify and resubmit
- **Notifications on approval actions:** inline `from app.core.models.notification import Notification`, then `db.add(Notification(user_id=target_user_id, title="...", body="...", module="...", entity_type="...", entity_id=str(entity.id)))` — commit after add
- **Notification API:** `GET /api/admin/notifications` returns `{ unread_count, notifications: [...] }` — NOT a flat list. Excluded from admin permission check (user-facing).

## Dev gotchas
- Start everything: `./start-dev.sh` (Postgres Docker + backend uvicorn + frontend next dev)
- Alembic requires `PYTHONPATH=.` and swaps `+asyncpg` → sync URL internally. Run: `PYTHONPATH=. alembic revision --autogenerate -m "..."`
- `docker-compose.yml` has obsolete `version:` attribute (warning, not error — ignore)
- Seed script is idempotent: skips if org_node table is non-empty
- Kill leftover dev servers: `pkill -f "uvicorn.*8000"; pkill -f "next dev"`

## Git safety
- ARECHS is now its own git repo (`github.com/newdudeonblock/ARECHS`, private). Previous parent-repo-at-Desktop setup was removed.
- Always stage explicit paths: `git add backend/app/... frontend/app/...`
- Paths with parentheses need quoting: `git add "frontend/app/(app)/admin/..."`
- NEVER add `Co-Authored-By:` trailers to commits (user preference)
- Large initial pushes fail with HTTP 400 — run `git config http.postBuffer 524288000` once.
- `gh repo delete` needs `delete_repo` scope — not default. Force-push is the practical workaround.

## Directory organization
- `_data/` = database dumps (4.2GB: DataDump, DataDump_NewERP_Server, Tally DataDump). Gitignored.
- `_legacy/` = old ERPs + reference docs (Alpha ERP, Old Erp, New Erp, READMES). Gitignored.
- `_other_projects/` = sibling projects ported into ARECHS modules (ContactSwift, MPS Commercial, Unified, tandemx-dialer, TandemX Store). Gitignored.
- Underscore prefix sorts them to top and signals "don't touch". Only `backend/`, `frontend/`, `tally-bridge/`, `scripts/`, `docs/`, `bugathon/` are live ARECHS.
- `bugathon/` has its own repo at `github.com/newdudeonblock/BUGATHON` — gitignored from main ARECHS repo.
- References in comments/docstrings to "MPS Commercial", "ContactSwift", "TandemX Store" are historical attribution ("ported from X") — safe to keep.

## Generating report PDFs
- Chrome headless is reliable, no brew install needed: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --disable-gpu --print-to-pdf=out.pdf --print-to-pdf-no-header "file://$(pwd)/input.html"`
- Use `@page { size: A3 landscape; margin: 14mm; }` for horizontal flowcharts; `A4` for reports with text tables.
- Need `-webkit-print-color-adjust: exact; print-color-adjust: exact;` on `body` to preserve background colors in print.
- BPA reports live in `docs/business-process-automation/` with source HTMLs in `HTMLS/` subfolder.

## Generating report DOCX (for stakeholder presentations)
- Markdown → DOCX with TOC: `pandoc in.md -o out.docx --from=markdown --to=docx --toc --toc-depth=2 -V papersize=A4`
- Read text from existing .docx (Read tool can't parse): `unzip -p file.docx word/document.xml | sed 's|<[^>]*>| |g' | tr -s ' '` — or `pandoc file.docx -o file.md` to convert to markdown
- pandoc at `/opt/homebrew/bin/pandoc` (3.7+); no Python libs needed

## Document conventions
- `docs/strategy/` — group-level strategy / roadmap docs for stakeholders
- `docs/superpowers/specs/` — technical implementation designs (from superpowers brainstorming flow)
- `docs/superpowers/plans/` — implementation plans for engineers
- `docs/gans/` — GANS network strategy + sourcing playbook
- `docs/business-process-automation/` — BPA strategy + Bala's plans + gap analysis
- Stakeholder-presentable DOCX renders to repo root (e.g., `ARECHS-Master-Roadmap.docx`, `GANS-Phase1-US-Decision-Memo.docx`)

## Docker production deployment gotchas
- `apt-key` is removed in Debian Bookworm (python:3.11-slim). Use `gpg --dearmor` + `signed-by` for apt repos.
- `passlib[bcrypt]==1.7.4` requires `bcrypt==4.0.1` pin — bcrypt 4.1+ breaks password hashing with `ValueError: password cannot be longer than 72 bytes`.
- `pyodbc` is NOT imported at runtime (only in migration scripts). Safe to exclude from Docker image; no ODBC headers needed.
- DB passwords with `@` break `DATABASE_URL` string interpolation. Config.py constructs URL from parts using `urllib.parse.quote_plus()`.
- Alembic `config.set_main_option()` uses configparser which treats `%` as interpolation. Escape with `.replace("%", "%%")` before passing URL-encoded strings.
- `PYTHONPATH=/app` must be set in backend Dockerfile for alembic/seed.py to find the `app` module.
- Next.js `output: "standalone"` requires `node .next/standalone/server.js` (NOT `npm start`), plus explicit COPY of `public/` and `.next/static/` in multi-stage Dockerfile.
- `NEXT_PUBLIC_*` env vars are baked at build time, NOT runtime. Never set Docker-internal URLs (like `http://backend:8000`) as NEXT_PUBLIC — browser can't resolve them. Use empty string default for relative URLs + nginx routing.
- Windows Server HTTP.sys (PID 4) reserves port 80. Use alternative port (9000) for nginx.
- Windows Server firewall blocks all ports by default: `netsh advfirewall firewall add rule name="ARECHS" dir=in action=allow protocol=tcp localport=9000,8000,3000,5432`

## Production server (27.107.115.66)
- Windows Server 2019 running Docker Desktop + WSL2
- App accessed at `http://27.107.115.66:9000` (nginx on port 9000)
- `deploy.bat` = one-click deploy (pull, build, start, migrate, seed)
- `auto-deploy.bat` = polls GitHub every 2 min, auto-deploys on new commits
- `sync-db-to-server.sh` = pushes local Mac Postgres to production (run from Mac)
- DB password: `Arechs@2026` (contains @, handled by quote_plus in config.py)
- Git clone at `C:\Users\Administrator\Desktop\ARECHS`
- Port 5432 open for remote DB restore
- **Port allocation on .66:** `9000` nginx, `8000` arechs-backend, `3000` arechs-frontend, `5432` postgres, `9090` tally-bridge-chemicals, `9091` tally-bridge-rrepl, `8001` arechs-mcp-test. Pick higher numbers for new services to avoid clashes.

## MCP test rig (.66)
- **Location:** `C:\arechs-mcp-test\` on .66 (separate from main ARECHS Docker stack and `C:\tally-bridge\`). Local stage on Mac: `~/arechs-mcp-test/`.
- **Purpose:** throwaway validator for Claude.ai Custom Connector + OAuth before building production MCP at `backend/app/modules/llm_gateway/`.
- **Spec:** `docs/superpowers/specs/2026-05-05-arechs-claude-enterprise-mcp-design.md` (production design — this rig is throwaway).
- **Tally XML for the rig:** `C:\Users\Administrator\Desktop\ARECHS\backend\export\` (daybook XMLs are 800 MB–1 GB; **stream with `lxml.iterparse(recover=True, huge_tree=True)`**, never `ET.fromstring`). The older D:\ folder has stale test exports.
- **Tunnel:** Cloudflare Quick Tunnel — URL rotates per restart; `ISSUER_URL` in `.env` AND the connector URL in claude.ai must both be re-pasted each restart.
- **OAuth:** auto-approves all authorize() calls (single-tenant test); production must add real consent UI + persistent token store.

## FastMCP integration gotchas
- **Mount at root, not at `/mcp`.** `streamable_http_app()` exposes its handler at `/mcp` internally; `app.mount("/mcp", ...)` makes the public URL `/mcp/mcp`. Use `app.mount("/", mcp.streamable_http_app())`.
- **Lifespan must run `session_manager.run()`** or first request 500s with `RuntimeError: Task group is not initialized`:
  ```python
  @asynccontextmanager
  async def lifespan(app):
      async with mcp.session_manager.run():
          yield
  app = FastAPI(lifespan=lifespan)
  ```
- **DNS rebinding rejects non-localhost Host headers (HTTP 421).** Behind a tunnel/proxy: `FastMCP(..., transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))` for testing, or pin `allowed_hosts=[...]` for prod.
- **OAuth via SDK:** pass `auth_server_provider=Impl()` + `AuthSettings(issuer_url=..., resource_server_url=..., client_registration_options=..., revocation_options=...)`. SDK auto-mounts `/.well-known/oauth-{authorization-server,protected-resource}`, `/register`, `/authorize`, `/token`, `/revoke`.
- **Claude.ai Custom Connector UI only supports OAuth** (with optional OAuth Client ID/Secret) — no bearer-token field. MCP servers exposed there must implement OAuth 2.1 + DCR (RFC 7591) + PKCE + RFC 9728 RS metadata.

## Anthropic plan minimums (verified 2026-05, claude.com/pricing)
- **Pro:** $20/mo individual.
- **Max 5x:** $100/mo. **Max 20x:** $200/mo.
- **Team Standard:** $20/seat/mo annual ($25 monthly), **5-seat min** (150 max), USAGE INCLUDED, SSO + Custom Connectors.
- **Team Premium:** $100/seat/mo for 5x usage; mix-and-match with Standard.
- **Enterprise:** $20/seat fee + **usage billed at API rates** on top, **20-seat min self-serve / 50-seat min sales-assisted**, 500K context (chat) / 1M (Code), SCIM, audit logs, IP allowlisting.
- Custom Connectors (remote MCP) work on Pro/Max/Team/Enterprise. UI exposes OAuth only — no bearer-token field.

## Frontend API call rules
- NEVER use `fetch()` with `process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"` directly. Use the `api` helper from `@/lib/api` which defaults to relative URLs.
- If `fetch()` must be used directly (e.g. file uploads), fallback to `""` not `"http://localhost:8000"`: `process.env.NEXT_PUBLIC_API_URL || ""`
- Search for `localhost:8000` in frontend before any deployment push: `grep -r "localhost:8000" frontend/app/ frontend/components/ frontend/lib/`

## Frontend patterns
- Paginated list endpoints return `{items, total, page, page_size}` — use `unwrapList<T>(await resp.json())` from `@/lib/api`
- Only apply `unwrapList` to ARRAY state setters — skip `setData`/`setStats`/`setBoard`/`setConfig`/`setForm` (single-object responses)
- For popups/dialogs, hardcode hex colors (`#ffffff`, `#111827`, `#6b7280`) — CSS vars like `var(--text-muted)` render too muted and hurt contrast
- Error logging: `ErrorBoundary` + `GlobalErrorHandler` + `reportClientError()` all POST to `/api/errors/client` → `error_log` table → viewable at `/admin/errors`
- PDF export uses `html2canvas` + `jspdf` via dynamic import (keeps bundle small)
- **Leaflet map panes go up to z-index ~1000** — any custom dropdown/popover that overlaps the map (filter dropdowns, autocomplete results, tooltips on `/market/companies` or `/market/map`) needs `z-index: 9999` minimum or it renders behind the map tiles.
- `useSearchParams()` from `next/navigation` reads URL query params on App Router pages — used in `/market/companies` to auto-open a company detail panel via `?company=<uuid>` (set by `/market/map` marker clicks).

## Module wiring reminders
- New backend router: mount in `backend/app/main.py` (import at top, `app.include_router()` at bottom)
- New frontend page: add to `components/layout/Sidebar.tsx` NAV_GROUPS or it will be orphaned
- New model: register in `backend/app/core/models/__init__.py` for Alembic autogenerate
- Two separate trees, two separate pages:
  - `org_node` = structural tree (companies/BUs/departments) → `/admin/companies`
  - `user.reports_to` = people hierarchy → `/admin/org-tree` (Company Hierarchy)
