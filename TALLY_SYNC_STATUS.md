# Tally Sync — Live Status & Decision Log

**Last updated:** 2026-04-30 (evening — root cause found)

## 🔥 Root cause discovered

The bridge source files on `C:\tally-bridge\` on .60 were **corrupted**:
- `main.py` had setuptools `_warnings.py` content (NOT our FastAPI bridge)
- `tally_client.py` was empty (0 bytes)
- `config.py` had a PowerShell diag script

The running bridge worked only because Python was loading `__pycache__/main.cpython-38.pyc` from an old correct deploy. Every code change I "deployed" by asking the user to copy `main.py` was overwritten with wrong content, so nothing we pushed in the second half of the day actually took effect.

**Lesson for future deploys:** never trust a manual copy to .60. Always pull from GitHub raw via `iwr`, then `Remove-Item __pycache__ -Recurse -Force`, then restart. Verify with `Select-String -Path C:\tally-bridge\main.py -Pattern "FastAPI"` — if no match, the file was corrupted by the copy process.



This file tracks the Tally backfill effort across 4 company files (RMCPL × FY24-25 + FY25-26, SCPL × FY24-25 + FY25-26). Update at the end of every working session so context isn't lost between conversations.

---

## What works today

- **Bridge HTTP service** on `.60` (Windows, port 80, scheduled task "Tally Bridge"). Code at `C:\tally-bridge\` (NOT `C:\tally-bridge-app\` — that's where `start-bridge.bat` lives, but `cd` was previously pointing there incorrectly; fixed 2026-04-30 to `cd /d C:\tally-bridge`).
- **Bridge endpoints proven live:** `/health`, `/companies`, `/vouchers`, `/vouchers/delta`, `/diag/raw`, `/active-company` (the latter two added 2026-04-30 for diagnostics).
- **Day Book XML envelope** — minimal form (`SVCURRENTCOMPANY + SVFROMDATE + SVTODATE`) returns full Day Book responses (~2.5 MB / 50+ vouchers) when target company is active. Adding `SVCURRENTPERIODFROM/TO` or `SVCURRENTDATE` breaks the response (returns 0 vouchers). Adding `SVEXPORTFORMAT` truncates response to today-only (40 rows).
- **Backfill script** `backend/scripts/tally_dump.py` — explicit dates per (company, FY), no cursor magic, idempotent via `tally_link.tally_master_id` dedup.
- **Master bat** `scripts/tally_dump_all.bat` — runs cleanup + 4 (company, FY) dumps with prompts for active-company switching between each.

## Backfill counts so far

| Company | Tally Active when run | Vouchers ingested | Notes |
|---|---|---|---|
| RMCPL_2526 | RMCPL (25-26) | **78** | Correct — probe OK |
| RMCPL_2425 | RMCPL (25-26) was still active | 0 | Probe correctly aborted before mistagging |
| SCPL_2526 | SCPL (25-26) | **117** | Correct — probe OK |
| SCPL_2425 | SCPL (25-26) was still active | 0 | Probe correctly aborted |

Cleanly tagged so far: **195 FY25-26 vouchers**. FY24-25 data still pending — see "current blocker".

## The current blocker — FY24-25 companies

When we send the XML envelope with `SVCURRENTCOMPANY = "SIDDHARTH CARBOCHEM PRODUCTS LTD. (24-25)"`, Tally responds:

```xml
<LINEERROR>Could not set 'SVCurrentCompany' to 'SIDDHARTH CARBOCHEM PRODUCTS LTD. (24-25)'</LINEERROR>
```

Even when **all 4 companies are loaded** in Tally Prime Gold (verified by user screenshot — gateway lists all 4 entries).

### Working hypothesis

The `(24-25)` / `(25-26)` suffix in the company list is a **display label** that Tally adds when two loaded companies share the same internal name. The actual internal `$$CmpName` is identical for both FY files of the same company. Tally only resolves SVCURRENTCOMPANY for the **active** company when the names collide; for the non-active siblings it returns the LINEERROR above.

This explains why:
- RMCPL_2526 worked when RMCPL (25-26) was active.
- SCPL_2526 worked when SCPL (25-26) was active.
- RMCPL_2425 / SCPL_2425 fail because their FY26 sibling is active and "wins" the name lookup.

### Open question

Does Tally accept any other identifier in SVCURRENTCOMPANY (path, GUID, REMOTEID)? Untested. If yes, we can switch programmatically. If no, we need a fallback.

### Operational steps confirmed working (2026-04-30 evening)

When user pressed F3 → Select Company → clicked target FY25-26 file, gateway-top updated to that company AND the SVCURRENTCOMPANY probe passed. So switching DOES work for FY25-26.

When user did the same flow targeting a FY24-25 file, the gateway-top did NOT update (probe failed). Hypothesis: Tally Prime Gold won't promote a duplicate-named loaded company by Select Company alone — need to Shut Company the current FY25-26 first, OR Tally has a UI quirk where Select Company on a same-display-name sibling silently fails.

Untested next step: F3 → Shut Company (current FY25-26) → F3 → Select Company (target FY24-25). If this lets the probe pass, we have a complete operational flow. If not, we go to Option A (manual UI export).

## Decision pending

**Option A — Fallback to manual UI export for FY24-25 files (one-time):**
- User opens Tally → switches to RMCPL (24-25) → File > Export > Day Book > XML → save file.
- Same for SCPL (24-25).
- We write a small ingest script that parses the saved XML files (we already parse this format from `_data/Tally DataDump/`).
- Pros: works today, sidesteps the naming issue.
- Cons: not automatic; needs a re-export when historical data changes (rare for FY24-25).

**Option B — Investigate alternate SVCURRENTCOMPANY identifiers:**
- Try `<SVCURRENTCOMPANY>` with path, MD5 of name, GUID from REMOTEID, etc.
- Custom TDL probing for `$$CmpName` of all loaded companies to discover the real internal names.
- Pros: keeps everything automatic.
- Cons: speculative, may dead-end.

**Option C — Rename Tally companies on disk** so each FY has a globally unique name (e.g. "RMCPL FY24-25" on disk).
- Pros: solves it at root.
- Cons: requires owner sign-off; may break other Tally integrations and reports.

## Files & key code locations

- `tally-bridge/main.py` — HTTP service. `/diag/raw` and `/active-company` are diagnostic-only.
- `tally-bridge/tally_client.py` — `get_vouchers()` is the proven Day Book pull (line ~222).
- `tally-bridge/config.py` — `COMPANIES` dict mapping keys (RMCPL_2526 etc.) → full Tally names.
- `backend/scripts/tally_dump.py` — current simple backfill script.
- `scripts/tally_dump_all.bat` — master orchestrator (.66 box).
- `backend/app/modules/tally_sync/` — orchestrator, matchers, schemas, models for cron-driven incremental sync.
- `backend/alembic/versions/d4e5f6a7b8c9_*.py` — schema migration for `tally_company_keys` JSONB on `org_node` + 3-col unique on `tally_sync_state`.

## Server topology reminder

- **.60** — Tally box. NO git, NO docker. Files at `C:\tally-bridge\` (Python source) and `C:\tally-bridge-app\` (start-bridge.bat). Deploy code by manually copying files. Bridge runs as scheduled task on port 80 (provider firewall only opens 80/443/3389; IIS disabled to free 80).
- **.66** — Production. ARECHS repo at `C:\Users\Administrator\Desktop\ARECHS`. Has docker compose. Backend image is **baked, not bind-mounted** — must `docker compose build backend && docker compose up -d backend` after backend code changes.
- **.59** — Legacy Old/Alpha ERP (SQL Server). Unrelated to this effort.

## Update protocol for this file

- After every working session, update the "Backfill counts so far" table.
- When we resolve the blocker, move it from "current blocker" → "what works today" and date the change.
- Don't delete history — strike through obsolete sections so future-us knows what was already tried.
