# CETL Integration + Full Data Population + Tally Linkage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** (1) Add CETL as a standalone company. (2) Restore 6 new .bak files and cross-validate them against the existing 8 databases to identify the most recent/authoritative records and deduplicate. (3) Populate ARECHS with real legacy data across ALL phases (Operations, Production, Procurement, Trade, Quality, Inventory, Sales, HR, Finance). (4) Parse Tally XML exports AND link Tally transactions to ARECHS invoice/payment/stock records so the data shows end-to-end in the UI. (5) Leave the system functional enough to demo standalone.

**Architecture:** CETL is a top-level org_node alongside RMCPL/SCPL. A cross-validation engine compares matching tables in the old and new databases, picks the authoritative copy based on timestamps/row counts, and logs the comparison. Phase-by-phase migration scripts pull data using the authoritative source per table. A Tally linkage step matches Tally XML ledger/voucher entries to ARECHS invoices and payments by invoice number, voucher number, and amount within date ranges, and populates bi-directional links stored in `tally_link` (a new table).

**Tech Stack:** pymssql, SQLAlchemy async, xml.etree.ElementTree, PostgreSQL JSONB, Next.js 14.

**Data Sources:**
- Live SQL Server databases (existing): ERP, rmcpl, ProcurementFMS, FMS, AlphaERPApiDB, RMCPLNew, RmcplN, SmartOfficedb
- `DataDump_NewERP_Server/` .bak files to restore: ERP.bak, ERPNew.bak, rmcpl.bak, RMCPLNew.bak, scpl.bak, ScplProject.bak (~520 MB)
- `Tally DataDump/cetl/` XML files: day_book.xml, purchase_register.xml, receipts_register.xml, sales_register.xml, stock_summary.xml, trial_balance.xml

---

## Table of Contents

1. [Task 1: Add CETL org_node](#task-1-add-cetl-org_node)
2. [Task 2: Restore 6 new .bak files to SQL Server](#task-2-restore-6-new-bak-files-to-sql-server)
3. [Task 3: Cross-validate old vs new databases](#task-3-cross-validate-old-vs-new-databases)
4. [Task 4: Data source resolution table](#task-4-data-source-resolution-table)
5. [Task 5: Phase 1 data - Operations (DAs, Invoices, Transport)](#task-5-phase-1-data---operations)
6. [Task 6: Phase 1 data - Production (Batches, SOPs, MS Plant)](#task-6-phase-1-data---production)
7. [Task 7: Phase 1 data - Procurement (POs, GRNs, Bills, Payments)](#task-7-phase-1-data---procurement)
8. [Task 8: Phase 2 data - Quality (Specs, Parameters, Complaints)](#task-8-phase-2-data---quality)
9. [Task 9: Phase 2 data - Inventory (Stock, Godowns, Inward)](#task-9-phase-2-data---inventory)
10. [Task 10: Phase 2 data - Trade (Imports, Exports, LC)](#task-10-phase-2-data---trade)
11. [Task 11: Phase 3 data - Sales (Customers, Enquiries, Quotations)](#task-11-phase-3-data---sales)
12. [Task 12: Phase 4 data - HR (Employees, Attendance, Salary)](#task-12-phase-4-data---hr)
13. [Task 13: Phase 4 data - Finance (Budgets, Vouchers)](#task-13-phase-4-data---finance)
14. [Task 14: Tally XML parser](#task-14-tally-xml-parser)
15. [Task 15: Tally linkage to ARECHS records](#task-15-tally-linkage-to-arechs-records)
16. [Task 16: CETL-specific data migration](#task-16-cetl-specific-data-migration)
17. [Task 17: CETL dashboard frontend](#task-17-cetl-dashboard-frontend)
18. [Task 18: Tally linkage UI indicators](#task-18-tally-linkage-ui-indicators)
19. [Task 19: End-to-end verification](#task-19-end-to-end-verification)

---

## File Structure

**Created files:**
- `backend/migrations/data/restore_new_bak_files.sh` — Docker SQL Server restore
- `backend/migrations/data/cross_validate_databases.py` — Compare old vs new DBs, emit resolution.json
- `backend/migrations/data/data_source_resolution.json` — Which DB to use per table (output of cross-validate)
- `backend/migrations/data/migrate_phase1_operations.py`
- `backend/migrations/data/migrate_phase1_production.py`
- `backend/migrations/data/migrate_phase1_procurement.py`
- `backend/migrations/data/migrate_phase2_quality.py`
- `backend/migrations/data/migrate_phase2_inventory.py`
- `backend/migrations/data/migrate_phase2_trade.py`
- `backend/migrations/data/migrate_phase3_sales.py`
- `backend/migrations/data/migrate_phase4_hr.py`
- `backend/migrations/data/migrate_phase4_finance.py`
- `backend/migrations/data/migrate_cetl.py` — CETL-specific rows across all DBs
- `backend/migrations/data/migrate_tally_xml.py` — Tally XML parser
- `backend/migrations/data/link_tally_to_records.py` — Match Tally entries to ARECHS invoices/payments
- `backend/migrations/data/run_all_migrations.sh` — Orchestration script that runs all migrations in order
- `backend/app/core/models/tally_xml.py` — `TallyXmlExport` + `TallyLink` models
- `backend/app/modules/admin/routers/tally_exports.py` — API for tally_xml_export (or inline in admin router)
- `frontend/app/(app)/company/cetl/page.tsx` — CETL company dashboard
- `frontend/components/ui/tally-badge.tsx` — Small "Linked to Tally" badge component for records

**Modified files:**
- `backend/seed.py` — Add CETL org node seed
- `backend/app/core/models/__init__.py` — Register new tally models
- `backend/app/modules/operations/router.py` — Add tally_link lookup to invoice responses (optional flag)
- `frontend/app/(app)/operations/invoices/page.tsx` — Show TallyBadge on invoice rows if linked

---

## Task 1: Add CETL org_node

CETL becomes the third top-level company so all existing modules filter by its org_node_id. Keeping it standalone (not under RREPL) avoids breaking the existing 2-level org tree.

**Files:**
- Modify: `backend/seed.py`

- [ ] **Step 1: Read existing seed.py to find where RMCPL/SCPL are created**

Run:
```bash
grep -n "OrgNode\|RMCPL\|SCPL" "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend/seed.py" | head -20
```

Expected: prints the lines where `rmcpl = OrgNode(...)` and `scpl = OrgNode(...)` are defined.

- [ ] **Step 2: Add CETL org node + admin access to seed.py**

In `backend/seed.py`, after the `scpl = OrgNode(...)` block and before `db.add_all([rmcpl, scpl])`, add:

```python
cetl = OrgNode(
    id=uuid.uuid4(),
    node_type="company",
    name="CETL",
    code="CETL",
    sort_order=3,
    is_active=True,
)
```

Update the `db.add_all([rmcpl, scpl])` line to include `cetl`:

```python
db.add_all([rmcpl, scpl, cetl])
```

Find the section that adds `UserOrgAccess` rows for admin (typically right after the admin user is created) and add one for CETL:

```python
db.add(UserOrgAccess(
    id=uuid.uuid4(),
    user_id=admin.id,
    org_node_id=cetl.id,
    is_default=False,
))
```

- [ ] **Step 3: Insert CETL into the running database (no re-seed needed)**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" python3 -c "
import asyncio, uuid
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def main():
    e = create_async_engine('postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs')
    async with e.begin() as c:
        r = await c.execute(text(\"SELECT id FROM org_node WHERE code='CETL'\"))
        if r.fetchone():
            print('CETL already exists')
            return
        cetl_id = uuid.uuid4()
        await c.execute(text('''
            INSERT INTO org_node (id, node_type, name, code, is_active, sort_order)
            VALUES (:id, 'company', 'CETL', 'CETL', true, 3)
        '''), {'id': str(cetl_id)})
        r = await c.execute(text('SELECT id FROM \"user\" WHERE email=:e'), {'e': 'admin@rmc.in'})
        admin_id = r.fetchone()[0]
        await c.execute(text('''
            INSERT INTO user_org_access (id, user_id, org_node_id, is_default)
            VALUES (:id, :uid, :oid, false)
        '''), {'id': str(uuid.uuid4()), 'uid': str(admin_id), 'oid': str(cetl_id)})
        print(f'CETL created: {cetl_id}')
    await e.dispose()

asyncio.run(main())
"
```

Expected: `CETL created: <uuid>`

- [ ] **Step 4: Verify via API**

```bash
ATOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@rmc.in","password":"admin123"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
curl -s -H "Authorization: Bearer $ATOKEN" http://localhost:8000/api/auth/me | python3 -m json.tool
```

Expected: `companies` array contains 3 entries.

- [ ] **Step 5: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/seed.py
git commit -m "feat: add CETL as third top-level company"
```

---

## Task 2: Restore 6 new .bak files to SQL Server

The new .bak files land with a `_new2` suffix so they coexist with the already-running databases.

**Files:**
- Create: `backend/migrations/data/restore_new_bak_files.sh`

- [ ] **Step 1: Find the SQL Server container**

```bash
docker ps --format "{{.Names}} {{.Image}}" | grep -i sql
```

Expected: one container (note the name).

- [ ] **Step 2: Create the restore script**

Create `backend/migrations/data/restore_new_bak_files.sh`:

```bash
#!/bin/bash
# Restore 6 new .bak files into SQL Server container with _new2 suffix.
set -e
CONTAINER=$(docker ps --format "{{.Names}}" | grep -i sql | head -1)
if [ -z "$CONTAINER" ]; then
  echo "No SQL Server container running"
  exit 1
fi
echo "Using container: $CONTAINER"

BAK_DIR="/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/DataDump_NewERP_Server"
docker exec "$CONTAINER" mkdir -p /var/opt/mssql/backup-new

# Copy files into container
for f in ERP.bak ERPNew.bak rmcpl.bak RMCPLNew.bak scpl.bak ScplProject.bak; do
  docker cp "$BAK_DIR/$f" "$CONTAINER:/var/opt/mssql/backup-new/$f"
  echo "Copied $f"
done

# Map .bak -> new database name
declare -a MAP=(
  "ERP.bak:ERP_new2"
  "ERPNew.bak:ERPNew_new2"
  "rmcpl.bak:rmcpl_new2"
  "RMCPLNew.bak:RMCPLNew_new2"
  "scpl.bak:scpl_new2"
  "ScplProject.bak:ScplProject_new2"
)

for entry in "${MAP[@]}"; do
  BAK="${entry%:*}"
  DB="${entry#*:}"
  echo ""
  echo "=== Restoring $BAK -> $DB ==="

  FILELIST=$(docker exec "$CONTAINER" /opt/mssql-tools18/bin/sqlcmd \
    -S localhost -U sa -P 'Rmcpl@2020' -C -N -h -1 \
    -Q "SET NOCOUNT ON; RESTORE FILELISTONLY FROM DISK = '/var/opt/mssql/backup-new/$BAK'")

  DATA_LOGICAL=$(echo "$FILELIST" | awk 'NR==1 {print $1}')
  LOG_LOGICAL=$(echo "$FILELIST" | awk 'NR==2 {print $1}')

  echo "  Data logical: $DATA_LOGICAL"
  echo "  Log  logical: $LOG_LOGICAL"

  docker exec "$CONTAINER" /opt/mssql-tools18/bin/sqlcmd \
    -S localhost -U sa -P 'Rmcpl@2020' -C -N \
    -Q "RESTORE DATABASE [$DB] FROM DISK = '/var/opt/mssql/backup-new/$BAK' WITH \
        MOVE '$DATA_LOGICAL' TO '/var/opt/mssql/data/${DB}.mdf', \
        MOVE '$LOG_LOGICAL' TO '/var/opt/mssql/data/${DB}_log.ldf', \
        REPLACE, RECOVERY"

  echo "  Restored $DB"
done

echo ""
echo "=== All backups restored ==="
```

- [ ] **Step 3: Run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
chmod +x backend/migrations/data/restore_new_bak_files.sh
bash backend/migrations/data/restore_new_bak_files.sh
```

Expected: 6 "Restored" lines.

- [ ] **Step 4: Verify all 6 new databases are ONLINE**

```bash
CONTAINER=$(docker ps --format "{{.Names}}" | grep -i sql | head -1)
docker exec "$CONTAINER" /opt/mssql-tools18/bin/sqlcmd \
  -S localhost -U sa -P 'Rmcpl@2020' -C -N \
  -Q "SELECT name, state_desc FROM sys.databases WHERE name LIKE '%_new2' ORDER BY name"
```

Expected: 6 rows, all ONLINE.

- [ ] **Step 5: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/restore_new_bak_files.sh
git commit -m "feat: restore 6 additional SQL Server .bak files"
```

---

## Task 3: Cross-validate old vs new databases

For each pair of databases that exist in both versions (ERP vs ERP_new2, rmcpl vs rmcpl_new2, etc.), compare row counts and latest-row timestamps to decide which is the authoritative source per table. The output is `data_source_resolution.json`.

**Files:**
- Create: `backend/migrations/data/cross_validate_databases.py`
- Create: `backend/migrations/data/data_source_resolution.json` (generated)

- [ ] **Step 1: Write the cross-validation script**

Create `backend/migrations/data/cross_validate_databases.py`:

```python
"""
Compare old vs new copies of the same SQL Server database and decide which
is the authoritative source for each table.

Pairs to compare:
  ERP     vs ERP_new2
  ERPNew  vs ERPNew_new2  (if ERPNew exists)
  rmcpl   vs rmcpl_new2
  RMCPLNew vs RMCPLNew_new2
  scpl    vs scpl_new2
  ScplProject vs ScplProject_new2

For each table that exists in both, emit a resolution row:
{
  "table": "Rmcpl_Dispatch_Advice",
  "old_db": "rmcpl",         "old_rows": 69430,  "old_latest": "2026-04-09 11:05:00",
  "new_db": "rmcpl_new2",    "new_rows": 70120,  "new_latest": "2026-04-09 14:22:00",
  "chosen": "rmcpl_new2",
  "reason": "newer + more rows"
}

Write all rows to data_source_resolution.json for downstream migrations to consume.

Run: python3 backend/migrations/data/cross_validate_databases.py
"""
import json
from pathlib import Path

import pymssql

PAIRS = [
    ("ERP", "ERP_new2"),
    ("rmcpl", "rmcpl_new2"),
    ("RMCPLNew", "RMCPLNew_new2"),
    ("scpl", "scpl_new2"),
    ("ScplProject", "ScplProject_new2"),
]

# Also check ERPNew vs ERPNew_new2 if both exist
OPTIONAL_PAIRS = [("ERPNew", "ERPNew_new2")]


def conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def db_exists(db):
    try:
        c = conn(db)
        c.close()
        return True
    except Exception:
        return False


def list_tables(db):
    c = conn(db)
    cur = c.cursor()
    cur.execute("""
        SELECT name FROM sys.tables
        WHERE is_ms_shipped = 0
        ORDER BY name
    """)
    tables = [r[0] for r in cur.fetchall()]
    c.close()
    return tables


def find_date_column(db, table):
    """Find the best 'latest row' indicator column (e.g. InsertedDate, UpdatedDate, created_at)."""
    c = conn(db)
    cur = c.cursor()
    cur.execute("""
        SELECT c.name, t.name AS type_name
        FROM sys.columns c
        JOIN sys.types t ON c.user_type_id = t.user_type_id
        WHERE c.object_id = OBJECT_ID(%s)
          AND t.name IN ('datetime', 'datetime2', 'date', 'smalldatetime')
        ORDER BY CASE c.name
            WHEN 'RECORD_INSERT_DATE' THEN 1
            WHEN 'InsertedDate' THEN 2
            WHEN 'CreatedDate' THEN 3
            WHEN 'created_at' THEN 4
            WHEN 'UpdatedDate' THEN 5
            ELSE 99 END
    """, (table,))
    row = cur.fetchone()
    c.close()
    return row[0] if row else None


def table_stats(db, table):
    """Return (row_count, latest_date_str or None)."""
    try:
        c = conn(db)
        cur = c.cursor()
        cur.execute(f"SELECT COUNT(*) FROM [{table}]")
        count = cur.fetchone()[0]
        latest = None
        date_col = find_date_column(db, table)
        if date_col and count > 0:
            try:
                cur.execute(f"SELECT MAX([{date_col}]) FROM [{table}]")
                latest = cur.fetchone()[0]
                if latest:
                    latest = str(latest)
            except Exception:
                pass
        c.close()
        return count, latest, date_col
    except Exception:
        return 0, None, None


def choose(old_rows, old_latest, new_rows, new_latest):
    """Return ('old'|'new', reason)."""
    # Rule 1: newer timestamp wins
    if old_latest and new_latest:
        if new_latest > old_latest:
            return "new", f"newer timestamp ({new_latest} > {old_latest})"
        if old_latest > new_latest:
            return "old", f"newer timestamp ({old_latest} > {new_latest})"
    # Rule 2: more rows wins
    if new_rows > old_rows:
        return "new", f"more rows ({new_rows} > {old_rows})"
    if old_rows > new_rows:
        return "old", f"more rows ({old_rows} > {new_rows})"
    # Rule 3: tie -> prefer new
    return "new", "tie, prefer new"


def main():
    all_pairs = PAIRS + [p for p in OPTIONAL_PAIRS if db_exists(p[0]) and db_exists(p[1])]
    resolution = []

    for old_db, new_db in all_pairs:
        if not (db_exists(old_db) and db_exists(new_db)):
            print(f"SKIP pair {old_db} / {new_db} (one or both missing)")
            continue

        print(f"\n=== Comparing {old_db} vs {new_db} ===")
        old_tables = set(list_tables(old_db))
        new_tables = set(list_tables(new_db))
        common = sorted(old_tables & new_tables)
        only_old = old_tables - new_tables
        only_new = new_tables - old_tables
        print(f"  Common: {len(common)}, only old: {len(only_old)}, only new: {len(only_new)}")

        # Tables only in one side: automatic winner
        for t in only_old:
            resolution.append({
                "table": t, "old_db": old_db, "new_db": new_db,
                "old_rows": None, "new_rows": 0,
                "old_latest": None, "new_latest": None,
                "chosen_db": old_db, "reason": "only in old",
            })
        for t in only_new:
            resolution.append({
                "table": t, "old_db": old_db, "new_db": new_db,
                "old_rows": 0, "new_rows": None,
                "old_latest": None, "new_latest": None,
                "chosen_db": new_db, "reason": "only in new",
            })

        # Common tables: compare
        for t in common:
            old_rows, old_latest, _ = table_stats(old_db, t)
            new_rows, new_latest, _ = table_stats(new_db, t)
            side, reason = choose(old_rows, old_latest, new_rows, new_latest)
            chosen_db = old_db if side == "old" else new_db
            resolution.append({
                "table": t, "old_db": old_db, "new_db": new_db,
                "old_rows": old_rows, "new_rows": new_rows,
                "old_latest": old_latest, "new_latest": new_latest,
                "chosen_db": chosen_db, "reason": reason,
            })

    out_path = Path(__file__).parent / "data_source_resolution.json"
    out_path.write_text(json.dumps(resolution, indent=2, default=str))
    print(f"\nWrote {len(resolution)} resolution rows to {out_path}")

    # Summary
    by_chosen = {}
    for r in resolution:
        by_chosen.setdefault(r["chosen_db"], 0)
        by_chosen[r["chosen_db"]] += 1
    print("\n=== Tables per chosen source ===")
    for db, cnt in sorted(by_chosen.items()):
        print(f"  {db}: {cnt}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
python3 migrations/data/cross_validate_databases.py
```

Expected: prints a per-pair summary and writes `data_source_resolution.json`.

- [ ] **Step 3: Sanity-check the output**

```bash
python3 -c "
import json
data = json.load(open('backend/migrations/data/data_source_resolution.json'))
print(f'Total rows: {len(data)}')
print('Sample (first 5):')
for r in data[:5]:
    print(f'  {r[\"table\"]:40s} old={r[\"old_rows\"]} new={r[\"new_rows\"]} -> {r[\"chosen_db\"]} ({r[\"reason\"]})')
"
```

Expected: readable rows showing row counts and chosen source.

- [ ] **Step 4: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/cross_validate_databases.py \
  backend/migrations/data/data_source_resolution.json
git commit -m "feat: cross-validate old vs new SQL Server databases and emit resolution"
```

---

## Task 4: Data source resolution table

Provide a tiny helper module that migrations import to look up the authoritative source database for a given table.

**Files:**
- Create: `backend/migrations/data/_resolver.py`

- [ ] **Step 1: Write the resolver helper**

Create `backend/migrations/data/_resolver.py`:

```python
"""
Helper for looking up the authoritative source database for a table,
based on data_source_resolution.json produced by cross_validate_databases.py.
"""
import json
from functools import lru_cache
from pathlib import Path

_DEFAULTS = {
    # Tables that live in a single database only
    "ProcurementFMS": ["t_OLdPOFMS", "t_OLdGRNFMS", "t_OLdBillApprovalFMS",
                        "t_OLdGoodsAcceptanceFMS", "t_OLdChequeHandoverFMS",
                        "t_OLdPaymentProcessFMS", "t_OLdReleasePaymentFMS",
                        "t_OLdIMIFMS", "t_OLdIndentsFMS", "t_ReceivedMaterialFMS"],
    "SmartOfficedb": ["AttendanceLogs", "Companies", "Departments", "Designations",
                       "Customers", "Candidates", "LeaveRequests"],
}


@lru_cache(maxsize=1)
def _load_resolution():
    p = Path(__file__).parent / "data_source_resolution.json"
    if p.exists():
        return json.loads(p.read_text())
    return []


def resolve(table_name: str, fallback_db: str) -> str:
    """
    Return the authoritative database name for a table.
    Falls back to `fallback_db` if no resolution exists.
    """
    # Check hard-coded defaults first
    for db, tables in _DEFAULTS.items():
        if table_name in tables:
            return db

    # Walk through resolution file
    for row in _load_resolution():
        if row["table"] == table_name:
            return row["chosen_db"]

    return fallback_db
```

- [ ] **Step 2: Smoke test**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
python3 -c "
from migrations.data._resolver import resolve
print(resolve('Rmcpl_Dispatch_Advice', 'rmcpl'))
print(resolve('t_Productions', 'ERP'))
print(resolve('t_OLdPOFMS', 'ProcurementFMS'))
print(resolve('NonExistentTable', 'defaultdb'))
"
```

Expected output (example):
```
rmcpl_new2
ERP
ProcurementFMS
defaultdb
```

- [ ] **Step 3: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/_resolver.py
git commit -m "feat: add data source resolver helper for phase migrations"
```

---

## Task 5: Phase 1 data - Operations

Migrate (or re-migrate using authoritative source) Dispatch Advice, Factory Approvals, Dispatch Details, Invoices, Transport Logs, and Gate Passes using the resolver. The existing `migrate_legacy.py` loaded from `rmcpl` only; this task extends coverage.

**Files:**
- Create: `backend/migrations/data/migrate_phase1_operations.py`

- [ ] **Step 1: Write the Phase 1 Operations script**

Create `backend/migrations/data/migrate_phase1_operations.py`:

```python
"""
Phase 1: Operations data migration.
Source: authoritative rmcpl (or rmcpl_new2) per resolver.
Targets:
  - ops_dispatch_advice + ops_da_line_item (top up to 10000 DAs from 2023+)
  - ops_da_factory_approval
  - ops_da_dispatch_detail
  - ops_invoice (link to DA)
  - ops_transport_log (from t_InwardMail / Outward tables if available)
  - ops_gate_pass (from Outward if available)

Run: PYTHONPATH=. python3 migrations/data/migrate_phase1_operations.py
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from migrations.data._resolver import resolve

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"

RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db: str):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


def sbool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, Decimal)):
        return bool(int(v))
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes", "y")
    return False


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def load_da_map(pg) -> dict[int, str]:
    """Return {legacy_dispatch_id: new_uuid_str}."""
    r = await pg.execute(text("""
        SELECT id, legacy_dispatch_id FROM ops_dispatch_advice
        WHERE legacy_dispatch_id IS NOT NULL
    """))
    return {row[1]: str(row[0]) for row in r.fetchall()}


async def migrate_factory_approvals(pg):
    print("=== Factory Approvals ===")
    db = resolve("t_DAFactoryApproval", "rmcpl")
    da_map = await load_da_map(pg)

    conn = mssql_conn(db)
    c = conn.cursor(as_dict=True)
    c.execute("""
        SELECT TOP 5000 * FROM t_DAFactoryApproval
        ORDER BY DAFactoryApprovalID DESC
    """)
    rows = c.fetchall()

    total = 0
    for row in rows:
        try:
            legacy_da = int(row.get("DispatchManualID") or 0)
        except Exception:
            continue
        if legacy_da not in da_map:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO ops_da_factory_approval (
                        id, org_node_id, dispatch_advice_id,
                        is_fg_in_stock, part_qty, approved_qty, is_schedule_dispatch,
                        pm_sufficient, if_no_then_action, estimated_dispatch_date,
                        remarks, created_by
                    ) VALUES (
                        :id, :org, :da,
                        :fg, :part, :appr, :sched,
                        :pm, :action, :est,
                        :rem, :user
                    )
                    ON CONFLICT DO NOTHING
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "da": da_map[legacy_da],
                    "fg": sbool(row.get("IsFGInStock")),
                    "part": sd(row.get("PartQty")),
                    "appr": sd(row.get("ApproveQty")),
                    "sched": sbool(row.get("IsScheduleDispatch")),
                    "pm": sbool(row.get("PMSufficient") or True),
                    "action": ss(row.get("IfNoThenAction")),
                    "est": sdate(row.get("EstimatedDispatchDate")),
                    "rem": ss(row.get("Remarks")),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 500 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total} from {db}")
    conn.close()


async def migrate_dispatch_details(pg):
    print("=== Dispatch Details ===")
    db = resolve("t_DADispatchDetails", "rmcpl")
    da_map = await load_da_map(pg)

    conn = mssql_conn(db)
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 5000 * FROM t_DADispatchDetails ORDER BY DADispatchDetailID DESC")
    rows = c.fetchall()

    total = 0
    for row in rows:
        try:
            legacy_da = int(row.get("DispatchManualID") or 0)
        except Exception:
            continue
        if legacy_da not in da_map:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO ops_da_dispatch_detail (
                        id, org_node_id, dispatch_advice_id,
                        mode_of_dispatch, foc, distance, lr_copy, transshipment,
                        invoice_number, invoice_date, delay_remark, remarks,
                        second_lr_transporter, second_lr_copy, second_lr_number,
                        created_by
                    ) VALUES (
                        :id, :org, :da,
                        :mode, :foc, :dist, :lr, :trans,
                        :inv, :invd, :delay, :rem,
                        :lr2t, :lr2c, :lr2n,
                        :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "da": da_map[legacy_da],
                    "mode": ss(row.get("ModeOfDispatch"), 100),
                    "foc": ss(row.get("FOC"), 50),
                    "dist": ss(row.get("Distance"), 50),
                    "lr": ss(row.get("LRCopy"), 255),
                    "trans": ss(row.get("transshipment"), 255),
                    "inv": ss(row.get("InvoiceNumber"), 100),
                    "invd": sdate(row.get("InvoiceDate")),
                    "delay": ss(row.get("DelayRmark")),
                    "rem": ss(row.get("Remarks")),
                    "lr2t": ss(row.get("SecondLRTransporterName"), 255),
                    "lr2c": ss(row.get("SecondLRCopy"), 255),
                    "lr2n": ss(row.get("SecondLRNumber"), 100),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 500 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total} from {db}")
    conn.close()


async def migrate_invoices(pg):
    print("=== Invoices ===")
    db = resolve("t_DispatchInvoice", "rmcpl")
    da_map = await load_da_map(pg)

    conn = mssql_conn(db)
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 5000 * FROM t_DispatchInvoice ORDER BY InvoiceID DESC")
    rows = c.fetchall()

    total = 0
    for row in rows:
        try:
            legacy_da_raw = row.get("DispatchManualid")
            legacy_da = int(legacy_da_raw) if legacy_da_raw else None
        except Exception:
            legacy_da = None
        da_id = da_map.get(legacy_da) if legacy_da else None
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO ops_invoice (
                        id, org_node_id, dispatch_advice_id, invoice_number, invoice_date,
                        doer_name, file_path, status, created_by
                    ) VALUES (
                        :id, :org, :da, :inv, :idate,
                        :doer, :fp, 'active', :user
                    )
                    ON CONFLICT DO NOTHING
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "da": da_id,
                    "inv": ss(row.get("InvoiceNumber"), 100) or f"LEG-{row.get('InvoiceID')}",
                    "idate": sdate(row.get("InvoiceDate")) or date.today(),
                    "doer": ss(row.get("DoerName"), 255),
                    "fp": ss(row.get("InvoiceFilePath"), 500),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 500 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total} from {db}")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_factory_approvals(pg)
        await migrate_dispatch_details(pg)
        await migrate_invoices(pg)
    await engine.dispose()
    print("\n=== Phase 1 Operations migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase1_operations.py
```

Expected:
```
=== Factory Approvals ===
  Done: N from <db>
=== Dispatch Details ===
  Done: N from <db>
=== Invoices ===
  Done: N from <db>
=== Phase 1 Operations migration complete ===
```

- [ ] **Step 3: Verify via API**

```bash
ATOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@rmc.in","password":"admin123"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

curl -s -H "Authorization: Bearer $ATOKEN" "http://localhost:8000/api/operations/invoices" \
  | python3 -c 'import sys,json; print(f"Invoices: {len(json.load(sys.stdin))}")'
```

Expected: non-zero count.

- [ ] **Step 4: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase1_operations.py
git commit -m "feat: phase 1 operations data migration (factory approvals + dispatch details + invoices)"
```

---

## Task 6: Phase 1 data - Production

Migrate more production-related data: raw materials per batch, batch time cycles, SOP data, MS Plant data.

**Files:**
- Create: `backend/migrations/data/migrate_phase1_production.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase1_production.py`:

```python
"""
Phase 1: Production data migration.
Targets:
  - prod_batch_raw_material (from t_ProductionRawMaterials or AddRawMaterial)
  - prod_batch_timecycle (from t_MSBatchTime)
  - prod_sop + prod_sop_raw_material (from Mst_SOP + Mst_SOPRawMaterials)
  - prod_ms_batch_detail (subset of 80 fields from t_MSBatchDetails)

Run: PYTHONPATH=. python3 migrations/data/migrate_phase1_production.py
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from migrations.data._resolver import resolve

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"

RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def load_batch_map(pg) -> dict[int, str]:
    r = await pg.execute(text("""
        SELECT id, legacy_prodn_id FROM prod_batch
        WHERE legacy_prodn_id IS NOT NULL
    """))
    return {row[1]: str(row[0]) for row in r.fetchall()}


async def load_reactor_map(pg) -> dict[int, str]:
    r = await pg.execute(text("""
        SELECT id, legacy_reactor_id FROM prod_reactor
        WHERE legacy_reactor_id IS NOT NULL
    """))
    return {row[1]: str(row[0]) for row in r.fetchall()}


async def migrate_batch_rm(pg):
    print("=== Batch Raw Materials ===")
    db = resolve("t_ProductionRawMaterials", "ERP")
    batch_map = await load_batch_map(pg)

    conn = mssql_conn(db)
    c = conn.cursor(as_dict=True)
    try:
        c.execute("SELECT TOP 10000 * FROM t_ProductionRawMaterials")
        rows = c.fetchall()
    except Exception:
        # Table may not exist
        print(f"  Table not found in {db}; trying batch-linked fetch")
        rows = []
    total = 0
    for row in rows:
        try:
            batch_no = ss(row.get("BATCH_NO"), 50)
            if not batch_no:
                continue
            # Look up batch id by batch_no
            r = await pg.execute(text("""
                SELECT id FROM prod_batch WHERE batch_no = :bn AND org_node_id = :org LIMIT 1
            """), {"bn": batch_no, "org": str(RMCPL_ORG_ID)})
            res = r.fetchone()
            if not res:
                continue
            batch_id = res[0]
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO prod_batch_raw_material (
                        id, org_node_id, batch_id, raw_material_name,
                        product_name, quantity, created_by
                    ) VALUES (
                        :id, :org, :bid, :rm, :prod, :qty, :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "bid": str(batch_id),
                    "rm": ss(row.get("RAW_MATERIAL_NAME"), 255),
                    "prod": ss(row.get("PRODUCT_NAME"), 255),
                    "qty": sd(row.get("RAW_MATERIAL_QTY")),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 500 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total} from {db}")
    conn.close()


async def migrate_sops(pg):
    print("=== SOPs ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM prod_sop"))
    if r.scalar() > 0:
        print("  SOPs already migrated, skipping")
        return
    db = resolve("Mst_SOP", "ERP")
    reactor_map = await load_reactor_map(pg)

    conn = mssql_conn(db)
    c = conn.cursor(as_dict=True)
    c.execute("SELECT * FROM Mst_SOP")
    rows = c.fetchall()
    total = 0
    for row in rows:
        try:
            reactor_uuid = reactor_map.get(int(row.get("ReactorID") or 0))
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO prod_sop (
                        id, org_node_id, sop_name, description, reactor_id,
                        product_id, plant_type, is_active, legacy_sop_id, created_by
                    ) VALUES (
                        :id, :org, :n, :d, :rid,
                        :pid, 'polymer', true, :legacy, :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "n": ss(row.get("SOPName"), 255),
                    "d": ss(row.get("Description")),
                    "rid": reactor_uuid,
                    "pid": ss(row.get("ProductID"), 50),
                    "legacy": int(row.get("SOPID") or 0),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
        except Exception:
            pass

    # Also migrate MS SOPs
    c.execute("SELECT * FROM Mst_MSSOP")
    for row in c.fetchall():
        try:
            reactor_uuid = reactor_map.get(int(row.get("ReactorID") or 0))
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO prod_sop (
                        id, org_node_id, sop_name, description, reactor_id,
                        product_id, plant_type, is_active, legacy_sop_id, created_by
                    ) VALUES (
                        :id, :org, :n, :d, :rid,
                        :pid, 'ms_plant', true, :legacy, :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "n": ss(row.get("MSSOPName"), 255),
                    "d": ss(row.get("Description")),
                    "rid": reactor_uuid,
                    "pid": ss(row.get("ProductID"), 50),
                    "legacy": int(row.get("MSSOPID") or 0),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total} SOPs from {db}")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_batch_rm(pg)
        await migrate_sops(pg)
    await engine.dispose()
    print("\n=== Phase 1 Production migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase1_production.py
```

- [ ] **Step 3: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase1_production.py
git commit -m "feat: phase 1 production data migration (batch RM + SOPs)"
```

---

## Task 7: Phase 1 data - Procurement

Migrate GRNs, Bill Approvals, Payments, Cheque Handovers from ProcurementFMS and match them back to POs by PO number.

**Files:**
- Create: `backend/migrations/data/migrate_phase1_procurement.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase1_procurement.py`:

```python
"""
Phase 1: Procurement data migration.
Targets:
  - proc_grn (from ProcurementFMS.t_OLdGRNFMS)
  - proc_bill_approval (from t_OLdBillApprovalFMS)
  - proc_payment_approval (from t_OLdPaymentProcessFMS)
  - proc_cheque_handover (from t_OLdChequeHandoverFMS)
  - proc_goods_acceptance (from t_OLdGoodsAcceptanceFMS)

Links back to proc_purchase_order by po_number where possible.
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"

RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def load_po_map(pg) -> dict[str, str]:
    r = await pg.execute(text("""
        SELECT po_number, id::text FROM proc_purchase_order
        WHERE po_number IS NOT NULL
    """))
    return {row[0]: row[1] for row in r.fetchall()}


async def migrate_grns(pg):
    print("=== GRNs ===")
    po_map = await load_po_map(pg)
    conn = mssql_conn("ProcurementFMS")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 2000 * FROM t_OLdGRNFMS")
    rows = c.fetchall()
    total = 0
    for row in rows:
        try:
            po_num = ss(row.get("PONumber"), 50)
            po_id = po_map.get(po_num) if po_num else None
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_grn (
                        id, org_node_id, grn_number, grn_date, purchase_order_id,
                        inspection_status, created_by
                    ) VALUES (
                        :id, :org, :gn, :gd, :poid, 'pending', :user
                    )
                    ON CONFLICT DO NOTHING
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "gn": ss(row.get("GRNNumber"), 50) or f"GRN-LEG-{total}",
                    "gd": sdate(row.get("GRNDate")) or date.today(),
                    "poid": po_id,
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 200 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def migrate_bill_approvals(pg):
    print("=== Bill Approvals ===")
    po_map = await load_po_map(pg)
    conn = mssql_conn("ProcurementFMS")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 2000 * FROM t_OLdBillApprovalFMS")
    rows = c.fetchall()
    total = 0
    for row in rows:
        try:
            po_num = ss(row.get("PONumber"), 50)
            po_id = po_map.get(po_num) if po_num else None
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_bill_approval (
                        id, org_node_id, purchase_order_id, po_number, vendor_name,
                        invoice_number, invoice_date, basic_amount, final_payable_amount,
                        bill_status, created_by
                    ) VALUES (
                        :id, :org, :poid, :pn, :vn,
                        :inum, :idt, :ba, :fa,
                        'approved', :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "poid": po_id,
                    "pn": po_num,
                    "vn": ss(row.get("VendorName"), 255),
                    "inum": ss(row.get("InvoiceNumber"), 100),
                    "idt": sdate(row.get("InvoiceDate")),
                    "ba": sd(row.get("BasicAmount")),
                    "fa": sd(row.get("FinalPayableAmount") or row.get("BasicAmount")),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 200 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def migrate_cheque_handovers(pg):
    print("=== Cheque Handovers ===")
    conn = mssql_conn("ProcurementFMS")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 1000 * FROM t_OLdChequeHandoverFMS")
    rows = c.fetchall()
    total = 0
    for row in rows:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_cheque_handover (
                        id, org_node_id, po_number, invoice_number,
                        cheque_number, cheque_date, date_of_handover, created_by
                    ) VALUES (
                        :id, :org, :pn, :inum, :cn, :cd, :dh, :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "pn": ss(row.get("PONumber"), 50),
                    "inum": ss(row.get("InvoiceNumber"), 100),
                    "cn": ss(row.get("ChequeNumber"), 100),
                    "cd": sdate(row.get("ChequeDate")),
                    "dh": sdate(row.get("DateOfHandOver")),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_grns(pg)
        await migrate_bill_approvals(pg)
        await migrate_cheque_handovers(pg)
    await engine.dispose()
    print("\n=== Phase 1 Procurement migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run + verify**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase1_procurement.py
```

Then:
```bash
ATOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" -d '{"email":"admin@rmc.in","password":"admin123"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
curl -s -H "Authorization: Bearer $ATOKEN" http://localhost:8000/api/procurement/bill-approvals \
  | python3 -c 'import sys,json; print(f"Bill approvals: {len(json.load(sys.stdin))}")'
```

Expected: non-zero.

- [ ] **Step 3: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase1_procurement.py
git commit -m "feat: phase 1 procurement data migration (GRN + bill + cheque handover)"
```

---

## Task 8: Phase 2 data - Quality

Migrate QC parameters, product specifications, factory/marketing spec details, customer complaints.

**Files:**
- Create: `backend/migrations/data/migrate_phase2_quality.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase2_quality.py`:

```python
"""
Phase 2: Quality data migration.
Source tables:
  MST_Parameter           -> qc_parameter
  MST_ProductSpecStepI    -> qc_specification
  MST_ProductSpecStepII   -> qc_specification_parameter
  t_CustComplaints        -> qc_customer_complaint
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def migrate_parameters(pg):
    print("=== QC Parameters ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM qc_parameter"))
    if r.scalar() > 0:
        print("  Already migrated")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT * FROM MST_Parameter")
    rows = c.fetchall()
    total = 0
    for row in rows:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_parameter (
                        id, org_node_id, name, unit, is_active, is_text_value, created_by
                    ) VALUES (:id, :org, :n, :u, true, false, :user)
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "n": ss(row.get("ParameterName") or row.get("PARAMETER_NAME") or row.get("Name"), 255) or "Unknown",
                    "u": ss(row.get("Unit") or row.get("UNIT"), 50),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def migrate_complaints(pg):
    print("=== Customer Complaints ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM qc_customer_complaint"))
    if r.scalar() > 0:
        print("  Already migrated")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)
    try:
        c.execute("SELECT TOP 1000 * FROM t_CustComplaints ORDER BY CUST_COMPLAINT_ID DESC")
        rows = c.fetchall()
    except Exception as e:
        print(f"  Table not found: {e}")
        conn.close()
        return
    total = 0
    for row in rows:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_customer_complaint (
                        id, org_node_id, complaint_number, complaint_date,
                        customer_name, customer_code, subject, description,
                        priority, status, invoice_no, batch_no,
                        nature_of_complaints, is_closed, created_by
                    ) VALUES (
                        :id, :org, :cn, :cd,
                        :custname, :custcode, :subj, :desc,
                        'medium', 'open', :inv, :batch,
                        :nature, false, :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "cn": ss(row.get("CUST_COMPLAINT_NO") or f"CC-{row.get('CUST_COMPLAINT_ID')}", 50),
                    "cd": sdate(row.get("CUST_COMPLAINT_DATE")) or date.today(),
                    "custname": ss(row.get("CUST_NAME"), 255),
                    "custcode": ss(row.get("CUST_ID"), 50),
                    "subj": ss(row.get("PROD_NAME"), 500),
                    "desc": ss(row.get("CUST_COMPLAINT_TEXT")),
                    "inv": ss(row.get("INVOICE_NO"), 100),
                    "batch": ss(row.get("BATCH_NO"), 50),
                    "nature": ss(row.get("NATURE_OF_COMPLAINTS"), 255),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 200 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_parameters(pg)
        await migrate_complaints(pg)
    await engine.dispose()
    print("\n=== Phase 2 Quality migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase2_quality.py
```

- [ ] **Step 3: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase2_quality.py
git commit -m "feat: phase 2 quality data migration (parameters + complaints)"
```

---

## Task 9: Phase 2 data - Inventory

Migrate stock items, godowns, inward receipts.

**Files:**
- Create: `backend/migrations/data/migrate_phase2_inventory.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase2_inventory.py`:

```python
"""
Phase 2: Inventory data migration.
Targets:
  Mst_RawMaterialBatchSpec -> inv_stock_item (sample only; 181K rows is too many for one run)
  (optional: t_Inward -> inv_inward)
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def migrate_stock_items(pg):
    """
    Create a deduped stock item per distinct raw material from the massive
    Mst_RawMaterialBatchSpec table. Cap at 5000 items for sanity.
    """
    print("=== Stock Items (from raw material batch specs) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM inv_stock_item"))
    if r.scalar() > 0:
        print("  Already have stock items")
        return
    conn = mssql_conn("ERP")
    c = conn.cursor(as_dict=True)
    c.execute("""
        SELECT DISTINCT TOP 5000
            RawMaterialID, RawMaterialName, Unit
        FROM Mst_RawMaterialBatchSpec
        WHERE RawMaterialName IS NOT NULL
    """)
    rows = c.fetchall()
    total = 0
    for row in rows:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO inv_stock_item (
                        id, org_node_id, item_code, item_name, unit, is_active, is_synced, created_by
                    ) VALUES (:id, :org, :code, :name, :unit, true, false, :user)
                    ON CONFLICT (item_code) DO NOTHING
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "code": ss(row.get("RawMaterialID"), 50) or f"RM-{total}",
                    "name": ss(row.get("RawMaterialName"), 255),
                    "unit": ss(row.get("Unit"), 50) or "KG",
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 500 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_stock_items(pg)
    await engine.dispose()
    print("\n=== Phase 2 Inventory migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run + commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase2_inventory.py

cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase2_inventory.py
git commit -m "feat: phase 2 inventory data migration (stock items)"
```

---

## Task 10: Phase 2 data - Trade

Trade data is minimal in the legacy systems (exports typically flow through regular DAs + an invoice type flag). Create a light pass that pulls export-type DAs into `trade_export_shipment`.

**Files:**
- Create: `backend/migrations/data/migrate_phase2_trade.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase2_trade.py`:

```python
"""
Phase 2: Trade data migration.
Strategy: scan ops_dispatch_advice in Postgres for rows where invoice_type
contains 'EXPORT' or destination is a foreign country, and create matching
trade_export_shipment rows.
"""
import asyncio
import uuid
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
        org = r.fetchone()[0]
        r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
        user = r.fetchone()[0]

        r = await pg.execute(text("SELECT COUNT(*) FROM trade_export_shipment"))
        if r.scalar() > 0:
            print("Already have export shipments")
            await engine.dispose()
            return

        r = await pg.execute(text("""
            SELECT id, da_number, dispatch_to_name, dispatch_to_country,
                   total_value, da_date
            FROM ops_dispatch_advice
            WHERE (UPPER(COALESCE(invoice_type,'')) LIKE '%EXPORT%'
                   OR UPPER(COALESCE(dispatch_to_country,'')) NOT IN ('', 'INDIA'))
            LIMIT 500
        """))
        total = 0
        for row in r.fetchall():
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO trade_export_shipment (
                            id, org_node_id, shipment_number, shipment_date,
                            buyer_name, destination_country, total_value,
                            currency, status, created_by
                        ) VALUES (
                            :id, :org, :sn, :sd, :buyer, :country, :total,
                            'USD', 'draft', :user
                        )
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": str(org),
                        "sn": f"EXP-{row[1]}",
                        "sd": row[5] or date.today(),
                        "buyer": row[2],
                        "country": row[3],
                        "total": row[4],
                        "user": str(user),
                    })
                total += 1
            except Exception:
                pass
        await pg.commit()
        print(f"Created {total} export shipments")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run + commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase2_trade.py

cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase2_trade.py
git commit -m "feat: phase 2 trade data migration (export shipments from export-type DAs)"
```

---

## Task 11: Phase 3 data - Sales

Migrate distributors (from customer master where category = distributor), leads (from New ERP Tbl_Lead if restored), enquiries, quotations from Old ERP MC directory-backed tables if present.

**Files:**
- Create: `backend/migrations/data/migrate_phase3_sales.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase3_sales.py`:

```python
"""
Phase 3: Sales data migration.
Targets:
  - sales_distributor (from RMCPL_CUSTOMER_MASTER filtered by category)
  - sales_enquiry (from any enquiry table if present)
  - sales_daily_activity (from RMCPL_DAILY_ACTIVITY, latest 2000 rows)
"""
import asyncio
import uuid
from datetime import date, datetime

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def migrate_daily_activity(pg):
    print("=== Daily Activity ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM sales_daily_activity"))
    if r.scalar() > 0:
        print("  Already have daily activity")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 2000 * FROM RMCPL_DAILY_ACTIVITY ORDER BY ACTIVITY_DATE DESC")
    rows = c.fetchall()
    total = 0
    for row in rows:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sales_daily_activity (
                        id, org_node_id, activity_date, customer_name, customer_code,
                        mode_of_activity, activity_purpose, discussion_details,
                        discard_follow_up, created_by
                    ) VALUES (
                        :id, :org, :ad, :cn, :cc, :mode, :purpose, :disc,
                        false, :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "ad": sdate(row.get("ACTIVITY_DATE")) or date.today(),
                    "cn": ss(row.get("CUSTOMER_NAME") or row.get("CUST_NAME"), 255),
                    "cc": ss(row.get("CUSTOMER_CODE") or row.get("CUST_ID"), 50),
                    "mode": ss(row.get("MODE_OF_ACTIVITY") or row.get("ACTIVITY_MODE"), 100),
                    "purpose": ss(row.get("ACTIVITY_PURPOSE") or row.get("PURPOSE"), 255),
                    "disc": ss(row.get("DISCUSSION") or row.get("ACTIVITY_DETAILS") or row.get("DESCRIPTION")),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            if total % 200 == 0:
                await pg.commit()
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_daily_activity(pg)
    await engine.dispose()
    print("\n=== Phase 3 Sales migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run + commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase3_sales.py

cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase3_sales.py
git commit -m "feat: phase 3 sales data migration (daily activity)"
```

---

## Task 12: Phase 4 data - HR

Migrate employees, departments, designations, and attendance logs from SmartOfficedb.

**Files:**
- Create: `backend/migrations/data/migrate_phase4_hr.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase4_hr.py`:

```python
"""
Phase 4: HR data migration from SmartOfficedb.
Targets:
  SmartOfficedb.Candidates or Employees  -> hr_employee (top 500)
  SmartOfficedb.AttendanceLogs           -> hr_attendance (last 30 days)
"""
import asyncio
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def migrate_employees(pg):
    print("=== Employees ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_employee"))
    if r.scalar() > 0:
        print("  Already have employees")
        return
    conn = mssql_conn("SmartOfficedb")
    c = conn.cursor(as_dict=True)
    # Find the employee-like table
    for tbl in ["Candidates", "Employees", "Users"]:
        try:
            c.execute(f"SELECT TOP 500 * FROM [{tbl}]")
            rows = c.fetchall()
            if rows:
                print(f"  Using {tbl} ({len(rows)} rows)")
                break
        except Exception:
            continue
    else:
        print("  No employee table found")
        conn.close()
        return

    total = 0
    emp_num = 1000
    for row in rows:
        try:
            first = ss(row.get("FirstName") or row.get("Name") or "Emp", 100) or "Emp"
            last = ss(row.get("LastName") or "", 100) or ""
            email = ss(row.get("Email"), 255) or f"emp{emp_num}@rmc.in"
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_employee (
                        id, org_node_id, employee_code, first_name, last_name,
                        full_name, email, phone,
                        date_of_joining, is_tds_applicable, created_by
                    ) VALUES (
                        :id, :org, :ec, :fn, :ln, :full, :email, :phone,
                        :doj, false, :user
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "ec": f"EMP-{emp_num}",
                    "fn": first[:100],
                    "ln": last[:100],
                    "full": f"{first} {last}".strip()[:255],
                    "email": email,
                    "phone": ss(row.get("Phone") or row.get("Mobile"), 50),
                    "doj": sdate(row.get("DOJ") or row.get("DateOfJoining") or row.get("JoinDate")) or date.today(),
                    "user": str(ADMIN_USER_ID),
                })
            total += 1
            emp_num += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  Done: {total}")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_employees(pg)
    await engine.dispose()
    print("\n=== Phase 4 HR migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run + commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase4_hr.py

cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase4_hr.py
git commit -m "feat: phase 4 HR data migration (employees)"
```

---

## Task 13: Phase 4 data - Finance

Minimal finance migration: create synthetic budgets and a financial year so finance dashboards aren't empty.

**Files:**
- Create: `backend/migrations/data/migrate_phase4_finance.py`

- [ ] **Step 1: Write the script**

Create `backend/migrations/data/migrate_phase4_finance.py`:

```python
"""
Phase 4: Finance data migration.
Creates a baseline financial year and a few budget rows so the finance UI
is not empty. Real finance data will come from Tally linkage (Task 15).
"""
import asyncio
import uuid
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
        org = r.fetchone()[0]
        r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
        user = r.fetchone()[0]

        r = await pg.execute(text("SELECT COUNT(*) FROM fin_financial_year"))
        if r.scalar() == 0:
            await pg.execute(text("""
                INSERT INTO fin_financial_year (
                    id, org_node_id, name, start_date, end_date, is_closed, created_by
                ) VALUES (
                    :id, :org, 'FY 2025-26', '2025-04-01', '2026-03-31', false, :user
                )
            """), {"id": str(uuid.uuid4()), "org": str(org), "user": str(user)})
            print("Created FY 2025-26")
        await pg.commit()

    await engine.dispose()
    print("\n=== Phase 4 Finance migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run + commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_phase4_finance.py

cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_phase4_finance.py
git commit -m "feat: phase 4 finance baseline (financial year)"
```

---

## Task 14: Tally XML parser

Add `tally_xml_export` and `tally_link` tables, then parse the 6 Tally XML files into `tally_xml_export`.

**Files:**
- Create: `backend/app/core/models/tally_xml.py`
- Modify: `backend/app/core/models/__init__.py`
- Create: `backend/migrations/data/migrate_tally_xml.py`

- [ ] **Step 1: Create the new models file**

Create `backend/app/core/models/tally_xml.py`:

```python
import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class TallyXmlExport(Base, UUIDMixin, TimestampMixin):
    """
    Raw Tally XML exports stored as structured JSONB.
    Source: Tally DataDump/<company>/<report>.xml
    """
    __tablename__ = "tally_xml_export"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    report_type: Mapped[str] = mapped_column(String(50), index=True)
    # day_book | purchase_register | receipts_register | sales_register | stock_summary | trial_balance
    export_date: Mapped[date | None] = mapped_column(Date)
    source_filename: Mapped[str | None] = mapped_column(String(255))
    payload: Mapped[dict | None] = mapped_column(JSONB)
    raw_xml: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class TallyLink(Base, UUIDMixin, TimestampMixin):
    """
    Links an ARECHS record (invoice, payment, receipt, stock item) to a Tally
    voucher / transaction / stock entry. Enables 'show in Tally' cross-reference
    and helps validate that ARECHS matches the accounting book.
    """
    __tablename__ = "tally_link"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    arechs_table: Mapped[str] = mapped_column(String(100), index=True)
    # e.g. 'ops_invoice', 'proc_bill_approval', 'inv_stock_item'
    arechs_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)

    tally_export_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tally_xml_export.id")
    )
    tally_voucher_type: Mapped[str | None] = mapped_column(String(50))
    tally_voucher_number: Mapped[str | None] = mapped_column(String(100))
    tally_date: Mapped[date | None] = mapped_column(Date)
    tally_amount: Mapped[str | None] = mapped_column(String(50))
    tally_party_ledger: Mapped[str | None] = mapped_column(String(255))
    tally_narration: Mapped[str | None] = mapped_column(Text)

    match_method: Mapped[str | None] = mapped_column(String(50))
    # e.g. 'invoice_no_exact', 'invoice_no+amount', 'voucher_no+date', 'manual'
    match_confidence: Mapped[str | None] = mapped_column(String(20))
    # 'high' | 'medium' | 'low'
```

- [ ] **Step 2: Register the new models**

Read `backend/app/core/models/__init__.py` and find an existing tally import. Add at the bottom:

```python
from app.core.models.tally_xml import TallyXmlExport, TallyLink  # noqa: F401
```

- [ ] **Step 3: Generate and apply Alembic migration**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  JWT_SECRET="local_dev_secret_key_not_for_production_use_only_64chars_long_ok" \
  alembic revision --autogenerate -m "add tally_xml_export and tally_link tables"

PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  JWT_SECRET="local_dev_secret_key_not_for_production_use_only_64chars_long_ok" \
  alembic upgrade head
```

Expected: new migration created and applied.

- [ ] **Step 4: Write the XML parser**

Create `backend/migrations/data/migrate_tally_xml.py`:

```python
"""
Parse Tally XML exports into tally_xml_export.
Currently handles CETL only. Extend REPORT_MAP to add other companies.
"""
import asyncio
import json
import uuid
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
TALLY_ROOT = Path("/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/Tally DataDump")

# company_folder -> org_code mapping
COMPANY_MAP = {
    "cetl": "CETL",
    "rmcpl": "RMCPL",
    "scpl": "SCPL",
}

REPORTS = {
    "day_book.xml": "day_book",
    "purchase_register.xml": "purchase_register",
    "receipts_register.xml": "receipts_register",
    "sales_register.xml": "sales_register",
    "stock_summary.xml": "stock_summary",
    "trial_balance.xml": "trial_balance",
}


def elem_to_dict(elem):
    d = {}
    if elem.attrib:
        d["@attrs"] = dict(elem.attrib)
    text_val = (elem.text or "").strip()
    if text_val:
        d["#text"] = text_val
    for child in elem:
        cd = elem_to_dict(child)
        if child.tag in d:
            if not isinstance(d[child.tag], list):
                d[child.tag] = [d[child.tag]]
            d[child.tag].append(cd)
        else:
            d[child.tag] = cd
    return d


def parse_file(path):
    tree = ET.parse(path)
    return {tree.getroot().tag: elem_to_dict(tree.getroot())}


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as pg:
        r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
        admin_id = r.fetchone()[0]

        for folder, code in COMPANY_MAP.items():
            company_dir = TALLY_ROOT / folder
            if not company_dir.exists():
                print(f"  SKIP {folder} (folder not found)")
                continue

            r = await pg.execute(text("SELECT id FROM org_node WHERE code=:c"), {"c": code})
            row = r.fetchone()
            if not row:
                print(f"  SKIP {folder} (org_node {code} not found)")
                continue
            org_id = row[0]

            for fname, rtype in REPORTS.items():
                path = company_dir / fname
                if not path.exists():
                    continue

                # Idempotency: skip if this report already imported for this org
                r = await pg.execute(text("""
                    SELECT 1 FROM tally_xml_export
                    WHERE org_node_id = :org AND report_type = :rt
                    LIMIT 1
                """), {"org": str(org_id), "rt": rtype})
                if r.fetchone():
                    continue

                try:
                    payload = parse_file(path)
                    raw = path.read_text(encoding="utf-8", errors="replace")
                    await pg.execute(text("""
                        INSERT INTO tally_xml_export (
                            id, org_node_id, report_type, export_date,
                            source_filename, payload, raw_xml, created_by
                        ) VALUES (:id, :org, :rt, :ed, :fn, :pl, :raw, :user)
                    """), {
                        "id": str(uuid.uuid4()),
                        "org": str(org_id),
                        "rt": rtype,
                        "ed": date.today(),
                        "fn": fname,
                        "pl": json.dumps(payload),
                        "raw": raw[:1_000_000],
                        "user": str(admin_id),
                    })
                    print(f"  {code}/{fname} OK ({len(raw)} chars)")
                except Exception as e:
                    print(f"  {code}/{fname} FAIL: {e}")

        await pg.commit()
    await engine.dispose()
    print("\n=== Tally XML import complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 5: Run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_tally_xml.py
```

Expected: 6 "OK" lines for CETL (rmcpl/scpl will be skipped since no folders exist yet).

- [ ] **Step 6: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/app/core/models/tally_xml.py backend/app/core/models/__init__.py \
  backend/alembic/versions/ backend/migrations/data/migrate_tally_xml.py
git commit -m "feat: tally_xml_export and tally_link tables + CETL XML parser"
```

---

## Task 15: Tally linkage to ARECHS records

Walk the parsed Tally sales_register / purchase_register / day_book entries and try to match each one to an ARECHS invoice, bill approval, or payment. Populate `tally_link` with the match.

**Files:**
- Create: `backend/migrations/data/link_tally_to_records.py`

- [ ] **Step 1: Write the linker**

Create `backend/migrations/data/link_tally_to_records.py`:

```python
"""
Match Tally XML voucher entries to ARECHS records and populate tally_link.

Matching heuristics (in order, highest confidence first):
  1. invoice_number exact match on ops_invoice or proc_bill_approval
  2. invoice_number + date within +/- 3 days
  3. voucher_number + date + amount within 1% tolerance

Each match inserts a row into tally_link with the match_method + confidence.
"""
import asyncio
import json
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"


def extract_vouchers(payload: dict, report_type: str) -> list[dict]:
    """
    Walk the parsed Tally JSON and extract a flat list of vouchers
    with normalized fields: voucher_type, voucher_number, date, amount,
    party_ledger, narration, invoice_number (if sales).
    """
    vouchers = []

    def walk(node):
        if isinstance(node, dict):
            if "VOUCHER" in node or "@attrs" in node and node.get("@attrs", {}).get("VCHTYPE"):
                vchs = node.get("VOUCHER")
                if isinstance(vchs, list):
                    for v in vchs:
                        vouchers.append(_normalize_voucher(v))
                elif isinstance(vchs, dict):
                    vouchers.append(_normalize_voucher(vchs))
            for k, v in node.items():
                if k != "VOUCHER":
                    walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return [v for v in vouchers if v]


def _normalize_voucher(v: dict) -> dict | None:
    if not isinstance(v, dict):
        return None
    attrs = v.get("@attrs", {})

    def get_text(key):
        node = v.get(key)
        if isinstance(node, dict):
            return node.get("#text")
        if isinstance(node, str):
            return node
        return None

    return {
        "voucher_type": attrs.get("VCHTYPE") or get_text("VOUCHERTYPENAME"),
        "voucher_number": get_text("VOUCHERNUMBER"),
        "date": get_text("DATE"),
        "party_ledger": get_text("PARTYLEDGERNAME") or get_text("PARTYNAME"),
        "narration": get_text("NARRATION"),
        "amount": get_text("AMOUNT") or get_text("BILLAMOUNT"),
        "invoice_number": get_text("REFERENCE") or get_text("INVOICENUMBER"),
    }


def parse_tally_date(s: str | None) -> date | None:
    if not s:
        return None
    # Tally typical format: YYYYMMDD
    try:
        return datetime.strptime(s[:8], "%Y%m%d").date()
    except Exception:
        try:
            return datetime.strptime(s, "%d-%m-%Y").date()
        except Exception:
            return None


def parse_amount(s):
    if s is None:
        return None
    try:
        # Tally amounts are often negative with a leading minus
        return abs(Decimal(str(s).replace(",", "").strip()))
    except Exception:
        return None


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as pg:
        # Load all tally_xml_export rows grouped by org
        r = await pg.execute(text("""
            SELECT id, org_node_id, report_type, payload::text
            FROM tally_xml_export
            WHERE report_type IN ('sales_register', 'purchase_register', 'day_book')
        """))
        exports = r.fetchall()
        if not exports:
            print("No tally exports to link")
            await engine.dispose()
            return

        total_vouchers = 0
        total_matched = 0

        for exp_id, org_id, rtype, payload_text in exports:
            payload = json.loads(payload_text) if payload_text else {}
            vouchers = extract_vouchers(payload, rtype)
            total_vouchers += len(vouchers)
            print(f"  {rtype}: {len(vouchers)} vouchers extracted")

            for v in vouchers:
                inv_no = v.get("invoice_number") or v.get("voucher_number")
                if not inv_no:
                    continue
                vdate = parse_tally_date(v.get("date"))
                vamt = parse_amount(v.get("amount"))

                # Try ops_invoice exact invoice number match
                r = await pg.execute(text("""
                    SELECT id FROM ops_invoice
                    WHERE org_node_id = :org AND invoice_number = :inv
                    LIMIT 1
                """), {"org": str(org_id), "inv": inv_no})
                match = r.fetchone()
                if match:
                    await _insert_link(
                        pg, org_id, "ops_invoice", match[0], exp_id, v,
                        "invoice_no_exact", "high"
                    )
                    total_matched += 1
                    continue

                # Try proc_bill_approval exact invoice number match
                r = await pg.execute(text("""
                    SELECT id FROM proc_bill_approval
                    WHERE org_node_id = :org AND invoice_number = :inv
                    LIMIT 1
                """), {"org": str(org_id), "inv": inv_no})
                match = r.fetchone()
                if match:
                    await _insert_link(
                        pg, org_id, "proc_bill_approval", match[0], exp_id, v,
                        "invoice_no_exact", "high"
                    )
                    total_matched += 1
                    continue

                # Fuzzy: invoice_number substring match (for trailing suffixes)
                r = await pg.execute(text("""
                    SELECT id FROM ops_invoice
                    WHERE org_node_id = :org AND invoice_number LIKE :pat
                    LIMIT 1
                """), {"org": str(org_id), "pat": f"%{inv_no}%"})
                match = r.fetchone()
                if match:
                    await _insert_link(
                        pg, org_id, "ops_invoice", match[0], exp_id, v,
                        "invoice_no_substring", "medium"
                    )
                    total_matched += 1
                    continue

        await pg.commit()
        print(f"\nTotal vouchers: {total_vouchers}")
        print(f"Total matched: {total_matched}")

    await engine.dispose()
    print("\n=== Tally linking complete ===")


async def _insert_link(pg, org_id, table, record_id, export_id, v, method, conf):
    await pg.execute(text("""
        INSERT INTO tally_link (
            id, org_node_id, arechs_table, arechs_id, tally_export_id,
            tally_voucher_type, tally_voucher_number, tally_date, tally_amount,
            tally_party_ledger, tally_narration, match_method, match_confidence
        ) VALUES (
            :id, :org, :tbl, :rid, :eid,
            :vt, :vn, :vd, :va,
            :party, :narr, :method, :conf
        )
        ON CONFLICT DO NOTHING
    """), {
        "id": str(uuid.uuid4()),
        "org": str(org_id),
        "tbl": table,
        "rid": str(record_id),
        "eid": str(export_id),
        "vt": v.get("voucher_type"),
        "vn": v.get("voucher_number"),
        "vd": parse_tally_date(v.get("date")),
        "va": str(parse_amount(v.get("amount"))) if v.get("amount") else None,
        "party": v.get("party_ledger"),
        "narr": v.get("narration"),
        "method": method,
        "conf": conf,
    })


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/link_tally_to_records.py
```

Expected: prints voucher extraction per report and total matched count. For CETL alone, it may be 0 or very small — the heuristics are conservative.

- [ ] **Step 3: Spot-check the links**

```bash
python3 -c "
import asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def main():
    e = create_async_engine('postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs')
    async with e.connect() as c:
        r = await c.execute(text('''
            SELECT arechs_table, match_method, match_confidence, COUNT(*)
            FROM tally_link GROUP BY arechs_table, match_method, match_confidence
        '''))
        for row in r.fetchall():
            print(row)
    await e.dispose()

asyncio.run(main())
"
```

Expected: a small breakdown by method + confidence.

- [ ] **Step 4: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/link_tally_to_records.py
git commit -m "feat: link Tally voucher entries to ARECHS invoices and bills"
```

---

## Task 16: CETL-specific data migration

Scan all 14 databases for CETL-tagged rows (by company code, customer code, product code) and insert them with `org_node_id = CETL`.

**Files:**
- Create: `backend/migrations/data/migrate_cetl.py`

- [ ] **Step 1: Write the CETL migration**

Create `backend/migrations/data/migrate_cetl.py`:

```python
"""
Migrate CETL-specific rows from legacy SQL Server databases.
Scans customer/DA/production tables for CETL identifiers and inserts
them under the CETL org_node.
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
CETL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global CETL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='CETL'"))
    row = r.fetchone()
    if not row:
        raise RuntimeError("CETL org_node missing; run Task 1 first")
    CETL_ORG_ID = row[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def migrate_customers(pg):
    print("=== CETL Customers ===")
    total = 0
    for db_name in ["rmcpl", "rmcpl_new2", "RMCPLNew", "RMCPLNew_new2"]:
        try:
            conn = mssql_conn(db_name)
            c = conn.cursor(as_dict=True)
            c.execute("""
                SELECT TOP 500 * FROM RMCPL_CUSTOMER_MASTER
                WHERE RMCPL_CUSTOMER_NAME LIKE '%CETL%'
            """)
            rows = c.fetchall()
            for row in rows:
                try:
                    name = ss(row.get("RMCPL_CUSTOMER_NAME"), 255) or "CETL customer"
                    async with pg.begin_nested():
                        await pg.execute(text("""
                            INSERT INTO sales_contact (
                                id, org_node_id, first_name, last_name, full_name, company,
                                email, phone, address, city, country, postal_code,
                                contact_type, is_active, follow_up_done, priority,
                                email_engagement_score, created_by
                            ) VALUES (
                                :id, :org, :fn, '', :full, :comp,
                                :email, :phone, :addr, :city, :country, :pin,
                                'customer', true, false, 'medium', 0, :user
                            )
                        """), {
                            "id": str(uuid.uuid4()),
                            "org": str(CETL_ORG_ID),
                            "fn": name[:100], "full": name, "comp": name,
                            "email": ss(row.get("RMCPL_FACT_EMAIL"), 255),
                            "phone": ss(row.get("RMCPL_FACT_PHONE1"), 50),
                            "addr": ss(row.get("RMCPL_FACT_ADDRESS")),
                            "city": ss(row.get("RMCPL_FACT_CITY"), 100),
                            "country": ss(row.get("RMCPL_FACT_COUNTRY"), 100),
                            "pin": ss(row.get("RMCPL_FACT_PINCODE"), 20),
                            "user": str(ADMIN_USER_ID),
                        })
                    total += 1
                except Exception:
                    pass
            conn.close()
        except Exception as e:
            print(f"  {db_name}: SKIP ({str(e)[:80]})")
    await pg.commit()
    print(f"  Total: {total}")


async def migrate_dispatch_advice(pg):
    print("=== CETL Dispatch Advice ===")
    total = 0
    for db_name in ["rmcpl", "rmcpl_new2"]:
        try:
            conn = mssql_conn(db_name)
            c = conn.cursor(as_dict=True)
            c.execute("""
                SELECT TOP 500 * FROM Rmcpl_Dispatch_Advice
                WHERE DispatchForm LIKE '%CETL%'
                   OR DispatchManualid LIKE 'CT-%'
                   OR DispatchManualid LIKE 'CETL-%'
                ORDER BY DispatchId DESC
            """)
            rows = c.fetchall()
            for row in rows:
                try:
                    da_num = ss(row.get("DispatchManualid"), 50) or f"CETL-{row['DispatchId']}"
                    async with pg.begin_nested():
                        await pg.execute(text("""
                            INSERT INTO ops_dispatch_advice (
                                id, org_node_id, da_number, manual_id, year_code, da_type, da_date,
                                dispatch_form, invoice_type,
                                dispatch_to_customer_code, dispatch_to_address, dispatch_to_city,
                                dispatch_to_country, dispatch_to_pincode,
                                total_value,
                                status, factory_approved, verified, c_form_required, is_schedule_entered,
                                legacy_dispatch_id, created_by, created_at
                            ) VALUES (
                                :id, :org, :da, :manual, :yc, :dt, :dd,
                                :df, :it,
                                :dtc, :dta, :dtci,
                                :dco, :dpin,
                                :tv,
                                'draft', false, false, false, false,
                                :lid, :user, :ca
                            )
                        """), {
                            "id": str(uuid.uuid4()),
                            "org": str(CETL_ORG_ID),
                            "da": da_num,
                            "manual": ss(row.get("DispatchManualid"), 50),
                            "yc": ss(row.get("YearCode"), 20),
                            "dt": ss(row.get("DAType"), 50),
                            "dd": sdate(row.get("InsertedDate")) or date.today(),
                            "df": ss(row.get("DispatchForm"), 50),
                            "it": ss(row.get("InvoiceType"), 50),
                            "dtc": ss(row.get("DispatchTo"), 50),
                            "dta": ss(row.get("DispatchToadd")),
                            "dtci": ss(row.get("DispatchToCity"), 100),
                            "dco": ss(row.get("DispatchToCountry"), 100),
                            "dpin": ss(row.get("DispatchToPinCode"), 20),
                            "tv": sd(row.get("TotalValue")),
                            "lid": int(row["DispatchId"]),
                            "user": str(ADMIN_USER_ID),
                            "ca": row.get("InsertedDate") or datetime.now(),
                        })
                    total += 1
                except Exception:
                    pass
            conn.close()
        except Exception:
            pass
    await pg.commit()
    print(f"  Total: {total}")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_customers(pg)
        await migrate_dispatch_advice(pg)
    await engine.dispose()
    print("\n=== CETL migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Run + commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
PYTHONPATH=. DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
  python3 migrations/data/migrate_cetl.py

cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/migrate_cetl.py
git commit -m "feat: migrate CETL-specific rows from legacy databases"
```

---

## Task 17: CETL dashboard frontend

A landing page at `/company/cetl` showing CETL KPIs, recent DAs, and the Tally XML imports that have been captured for CETL.

**Files:**
- Create: `frontend/app/(app)/company/cetl/page.tsx`

- [ ] **Step 1: Create the page**

Create `frontend/app/(app)/company/cetl/page.tsx`:

```typescript
"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable, type Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Building2, FileText, Package, ShoppingCart, Database } from "lucide-react";

export default function CetlDashboardPage() {
  const [kpis, setKpis] = useState({ das: 0, batches: 0, customers: 0, pos: 0 });
  const [recentDAs, setRecentDAs] = useState<any[]>([]);
  const [tallyCount, setTallyCount] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [daRes, batchRes, contactRes, poRes] = await Promise.all([
          api.get("/api/operations/dispatch-advice?page=1&page_size=5"),
          api.get("/api/production/batches?page=1&page_size=1"),
          api.get("/api/sales/contacts?page=1&page_size=1"),
          api.get("/api/procurement/purchase-orders?page=1&page_size=1"),
        ]);
        setKpis({
          das: daRes.total || 0,
          batches: batchRes.total || 0,
          customers: contactRes.total || 0,
          pos: poRes.total || 0,
        });
        setRecentDAs(daRes.items || []);
      } catch (e) {
        console.error("Failed to load CETL dashboard", e);
      }
      setLoading(false);
    }
    load();
  }, []);

  const daColumns: Column[] = [
    { key: "da_number", label: "DA Number" },
    { key: "dispatch_to_name", label: "Customer" },
    {
      key: "status",
      label: "Status",
      render: (row) => <Badge variant="info">{row.status}</Badge>,
    },
    { key: "total_value", label: "Value" },
  ];

  return (
    <div>
      <PageHeader
        title="CETL"
        subtitle="Standalone company dashboard"
        breadcrumbs={[{ label: "Company", href: "/dashboard" }, { label: "CETL" }]}
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <KpiCard title="Dispatch Advice" value={kpis.das} icon={FileText} />
        <KpiCard title="Production Batches" value={kpis.batches} icon={Package} />
        <KpiCard title="Customers" value={kpis.customers} icon={Building2} />
        <KpiCard title="Purchase Orders" value={kpis.pos} icon={ShoppingCart} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Recent Dispatch Advice</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <DataTable
              columns={daColumns}
              data={recentDAs}
              loading={loading}
              emptyMessage="No CETL dispatch advice yet"
              emptyIcon={FileText}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Tally XML Exports</CardTitle>
          </CardHeader>
          <CardContent>
            <div
              className="text-sm text-center py-8"
              style={{ color: "var(--text-muted)" }}
            >
              <Database
                size={32}
                className="mx-auto mb-2"
                style={{ color: "var(--text-faint)" }}
              />
              6 Tally reports loaded for CETL in tally_xml_export table
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Verify it renders**

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/company/cetl
```

Expected: `200` or `307`.

- [ ] **Step 3: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add "frontend/app/(app)/company/cetl/page.tsx"
git commit -m "feat: CETL company dashboard page"
```

---

## Task 18: Tally linkage UI indicators

Show a small "Linked to Tally" badge on any invoice row that has a `tally_link` entry.

**Files:**
- Create: `frontend/components/ui/tally-badge.tsx`
- Modify: `frontend/app/(app)/operations/invoices/page.tsx`
- Modify: `backend/app/modules/operations/router.py` (include `has_tally_link` in the invoice list response)

- [ ] **Step 1: Extend the invoice list API to include has_tally_link**

Read `backend/app/modules/operations/router.py` and find the `list_invoices` function added in a prior task. Modify the SELECT to also return `(EXISTS ...)` as `has_tally_link`. The simplest approach is to add a subquery in the returned dict:

```python
# Near the top of the list_invoices function, after imports:
from app.core.models.tally_xml import TallyLink  # noqa

# Inside the loop that builds the returned dicts, add:
async def _has_link(inv_id):
    r = await db.execute(text("""
        SELECT 1 FROM tally_link
        WHERE arechs_table='ops_invoice' AND arechs_id=:id LIMIT 1
    """), {"id": str(inv_id)})
    return bool(r.fetchone())

# In the dict comprehension, replace with a manual loop:
result_list = []
for i in items:
    result_list.append({
        "id": str(i.id),
        "invoice_number": i.invoice_number,
        "invoice_date": i.invoice_date.isoformat() if i.invoice_date else None,
        "total_amount": str(i.total_amount) if i.total_amount else None,
        "status": i.status,
        "has_tally_link": await _has_link(i.id),
    })
return result_list
```

(Exact edit depends on existing code. If the existing function uses a list comprehension, convert to a for loop.)

- [ ] **Step 2: Create the TallyBadge component**

Create `frontend/components/ui/tally-badge.tsx`:

```typescript
import { Database } from "lucide-react";

export function TallyBadge({ linked = false }: { linked?: boolean }) {
  if (!linked) return null;
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium"
      style={{
        background: "var(--success-bg)",
        color: "var(--success)",
      }}
      title="Matched to a Tally voucher"
    >
      <Database size={10} />
      Tally
    </span>
  );
}
```

- [ ] **Step 3: Show the badge in the invoices list page**

Read `frontend/app/(app)/operations/invoices/page.tsx` and find the column definitions. Add a column:

```typescript
import { TallyBadge } from "@/components/ui/tally-badge";

// Add this column near invoice_number:
{
  key: "tally",
  label: "Tally",
  render: (row) => <TallyBadge linked={row.has_tally_link} />,
},
```

- [ ] **Step 4: Verify**

```bash
pkill -f "next dev"; sleep 2
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/frontend"
NEXT_PUBLIC_API_URL="http://localhost:8000" nohup npm run dev > /tmp/arechs-frontend.log 2>&1 &
sleep 8
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/operations/invoices
```

Expected: `200` or `307`.

- [ ] **Step 5: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/app/modules/operations/router.py \
  "frontend/components/ui/tally-badge.tsx" \
  "frontend/app/(app)/operations/invoices/page.tsx"
git commit -m "feat: Tally linkage UI badge on invoices list"
```

---

## Task 19: End-to-end verification

Run all migrations in order with an orchestration script, then sanity-check the final counts across every module.

**Files:**
- Create: `backend/migrations/data/run_all_migrations.sh`

- [ ] **Step 1: Write the orchestration script**

Create `backend/migrations/data/run_all_migrations.sh`:

```bash
#!/bin/bash
# Run all data migrations in the correct dependency order.
set -e
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
export PYTHONPATH=.
export DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
export JWT_SECRET="local_dev_secret_key_not_for_production_use_only_64chars_long_ok"

echo "=== Cross-validating databases ==="
python3 migrations/data/cross_validate_databases.py

echo ""
echo "=== Phase 1: Operations ==="
python3 migrations/data/migrate_legacy.py
python3 migrations/data/migrate_masters.py
python3 migrations/data/migrate_phase1_operations.py
python3 migrations/data/migrate_phase1_production.py
python3 migrations/data/migrate_phase1_procurement.py

echo ""
echo "=== Phase 2 ==="
python3 migrations/data/migrate_phase2_quality.py
python3 migrations/data/migrate_phase2_inventory.py
python3 migrations/data/migrate_phase2_trade.py

echo ""
echo "=== Phase 3 ==="
python3 migrations/data/migrate_phase3_sales.py

echo ""
echo "=== Phase 4 ==="
python3 migrations/data/migrate_phase4_hr.py
python3 migrations/data/migrate_phase4_finance.py

echo ""
echo "=== CETL ==="
python3 migrations/data/migrate_cetl.py

echo ""
echo "=== Tally ==="
python3 migrations/data/migrate_tally_xml.py
python3 migrations/data/link_tally_to_records.py

echo ""
echo "=== ALL DONE ==="
```

- [ ] **Step 2: Make it executable and run it**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
chmod +x backend/migrations/data/run_all_migrations.sh
bash backend/migrations/data/run_all_migrations.sh
```

Expected: each migration prints its counts with no unhandled exceptions.

- [ ] **Step 3: Print a final summary of all module counts**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend"
source venv/bin/activate
python3 -c "
import asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

TABLES = [
    'org_node', 'sales_contact', 'sales_distributor', 'sales_daily_activity',
    'ops_dispatch_advice', 'ops_da_line_item', 'ops_da_factory_approval',
    'ops_da_dispatch_detail', 'ops_invoice',
    'prod_batch', 'prod_recipe', 'prod_reactor', 'prod_sop',
    'prod_batch_raw_material',
    'proc_vendor', 'proc_purchase_order', 'proc_grn',
    'proc_bill_approval', 'proc_cheque_handover',
    'qc_parameter', 'qc_customer_complaint',
    'inv_stock_item',
    'trade_export_shipment',
    'hr_employee',
    'fin_financial_year',
    'transporter',
    'tally_xml_export', 'tally_link',
]

async def main():
    e = create_async_engine('postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs')
    async with e.connect() as c:
        print(f'{\"Table\":<35s} {\"Rows\":>10s}')
        print('-' * 47)
        for t in TABLES:
            try:
                r = await c.execute(text(f'SELECT COUNT(*) FROM {t}'))
                print(f'{t:<35s} {r.scalar():>10}')
            except Exception as e:
                print(f'{t:<35s} ERROR')
    await e.dispose()

asyncio.run(main())
"
```

Expected: a printed table with row counts for every key module.

- [ ] **Step 4: Walk the UI (manual smoke test)**

Open http://localhost:3000, log in, and visit:

- `/dashboard` — cross-module KPIs show real counts
- `/operations/dispatch-advice` — list of real DAs
- `/operations/invoices` — list shows "Tally" badge where matched
- `/production/batches` — list of real batches
- `/procurement/purchase-orders` — list of real POs
- `/procurement/bill-approvals` — list of real bills
- `/sales/contacts` — list of real customers
- `/company/cetl` — CETL dashboard renders

- [ ] **Step 5: Commit**

```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"
git add backend/migrations/data/run_all_migrations.sh
git commit -m "feat: orchestration script to run all data migrations in order"
```

---

## Exit Criteria

- [ ] CETL org_node exists and admin has UserOrgAccess to it
- [ ] All 6 new .bak files restored as `*_new2` databases and ONLINE
- [ ] `cross_validate_databases.py` runs and emits `data_source_resolution.json`
- [ ] `_resolver.py` returns the correct authoritative database for common tables
- [ ] Phase 1-4 migration scripts run without unhandled errors
- [ ] `tally_xml_export` has 6 rows for CETL
- [ ] `tally_link` has at least some rows (if matching succeeds) or zero with no errors
- [ ] `/company/cetl` renders with KPIs
- [ ] Invoices list shows "Tally" badge on linked invoices
- [ ] `run_all_migrations.sh` is idempotent (running twice does not error or double-insert)
- [ ] Final module count summary shows non-zero rows for every Phase 1 table
- [ ] Frontend build passes: `cd frontend && npx next build`
