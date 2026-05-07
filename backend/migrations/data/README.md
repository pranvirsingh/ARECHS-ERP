# Data Migration Scripts

## Directory Structure

```
migrations/data/
  _resolver.py              # Legacy ID -> UUID resolver helper
  data_source_resolution.json  # Master mapping of all legacy sources
  README.md                 # This file

  ## Phase scripts (original, ran once during initial setup)
  migrate_masters.py        # Phase 0: org_node seed, initial masters
  migrate_legacy.py         # Phase 0: DAs, invoices, batches, daily activity from rmcpl + ERP
  migrate_cetl.py           # CETL company data (DO NOT rerun without checking "Chemical Export" filter)
  migrate_phase1_operations.py
  migrate_phase1_procurement.py
  migrate_phase1_production.py
  migrate_phase2_inventory.py
  migrate_phase2_quality.py
  migrate_phase2_trade.py
  migrate_phase3_sales.py
  migrate_phase4_finance.py
  migrate_phase4_hr.py
  migrate_tally_xml.py      # Import Tally XML exports

  ## Numbered scripts (ran after phase scripts, more targeted)
  010_sales_contacts_migration.py    # Multi-source dedup: Old ERP + New ERP + MPS + ContactSwift
  011_sales_distributors_migration.py
  012_sales_leads_enquiries_migration.py
  013_outreach_campaigns_migration.py  # Email campaigns from MPS
  014_trade_imports.py
  015_quality_specifications.py
  016_quality_batch_tests.py
  017_quality_complaints.py
  018_inventory_tally_sync.py        # Tally bridge API sync (stock items, godowns)
  020_hr_employees.py
  021_hr_attendance.py
  022_hr_salary_heads.py
  023_hr_leave_types.py
  024_fin_expense_heads.py
  025_fin_budgets.py
  027_adm_masters_regions.py
  028_adm_masters_dealers.py
  029_adm_masters_agents.py

  ## Post-migration utilities
  backfill_vendors.py         # Fill vendor_id FKs by name matching
  link_tally_to_records.py    # Cross-link ARECHS records to Tally vouchers
  cross_validate_databases.py # QA: compare row counts across systems
  restore_new_bak_files.sh    # Restore .bak files into mssql-test container

  ## Full population scripts (idempotent, can be re-run safely)
  full_population/
    _common.py                # Shared helpers: MSSQL connection, PG engine, coerce functions
    01_masters.py             # Geo, regions, designations, divisions, industries, areas
    02_customers_vendors.py   # sales_contact, proc_vendor with legacy codes
    03_invoices_da_link.py    # ops_invoice with DA linkage + Tally reconciliation
    04_production_linkage.py  # Recipe items, batch RM linkage
    05_hr.py                  # Employees, salary heads from SmartOfficedb
    06_finance.py             # Expenses, vouchers
    07_quality.py             # QC parameters, specs
    08_inventory.py           # Stock items, inward
    09_trade.py               # Trade imports
    10_scpl.py                # SCPL-specific data
    11_samples_sales_deeper.py
    12_tally_reconcile.py     # Tally voucher matching
    13_reattribute_orgs.py    # Fix org_node assignments using DispatchForm prefix
    14_employees_from_new2.py # Import from New ERP (ERP_new2, rmcpl_new2)
    15_tally_parties.py       # Tally party ledger matching
    16_tally_masters_ingest.py
    30_tier2_masters.py       # Admin masters gap fill (designations, grades, FP codes, etc.)
```

## How to Run

All scripts use the same pattern:
```bash
cd backend/migrations/data/full_population
../../venv/bin/python3 <script_name>.py
```

## Prerequisites

1. Docker running with `arechs-postgres-1` and `mssql-test` containers
2. ARECHS seed data loaded (`python seed.py`)
3. Alembic migrations applied (`alembic upgrade head`)

## Idempotency

All `full_population/` scripts check row counts before inserting.
If a table already has data, the script SKIPs that section.
Safe to re-run at any time.

## Legacy Database Sources

| Container | Host | Port | User | Password | Databases |
|-----------|------|------|------|----------|-----------|
| mssql-test | localhost | 1433 | sa | Rmcpl@2020 | rmcpl, ERP, SmartOfficedb, RMCPLNew, RmcplN, ProcurementFMS |
| arechs-postgres-1 | localhost | 5432 | arechs | arechs_dev_2026 | arechs |

## Key Rules

1. **Use `rmcpl` (not RMCPLNew or RmcplN)** as canonical Old ERP source (most recent data)
2. **Use `ERP` (not ERP_new2)** for Alpha ERP data unless specifically pulling from New ERP server
3. **SmartOfficedb** is biometric only. NEVER use `Employees` table for headcount (includes ex-employees)
4. **CETL filter**: Use `DispatchForm ILIKE '%CETL%'` only. Never `LIKE '%chemical export%'` (over-matches)
5. **DispatchForm prefix** determines company: `RM-` = RMCPL, `SJ-` = SCPL Jalgaon, `SS-` = SCPL Silvassa
6. **Savepoint every row** in batch loops: `async with pg.begin_nested():`
7. **asyncpg JSONB**: `json.dumps()` before binding Python list/dict to JSONB columns
8. **asyncpg text**: `str(int_value)` for text columns, no auto-cast
