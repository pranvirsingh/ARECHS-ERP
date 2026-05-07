# ARECHS Unified ERP - System Design Specification

**Date:** 2026-04-08
**Status:** Draft - Pending Review
**Scope:** Consolidation of 9 existing systems into one unified ERP

---

## 1. Overview

ARECHS is a unified ERP system that consolidates all existing business systems for SCPL, RMCPL, RREPL, and CETL into a single application. It replaces the Old ERP (Classic ASP), Alpha ERP (ASP.NET VB.NET), New ERP (ASP.NET C#), and all TandemX cloud products (Catalyst/MPS, ContactSwift, Dialer, Store) with one modular monolith deployed on the local server.

**What ARECHS replaces:**

| System | Current Stack | Current Server | What It Handles |
|---|---|---|---|
| Old ERP | Classic ASP / VBScript | 203.115.112.61 | Masters, bulk uploads, invoices, DA, budgets |
| Alpha ERP | ASP.NET Web Forms (VB.NET) | 203.115.112.59/.61 | Production, QC, QA, R&D, DA, polymer, MS plant |
| New ERP | ASP.NET Web Forms (C#) | 27.107.115.66 | HR, payroll, attendance, CRM, finance (185+ pages) |
| TandemX Catalyst (MPS) | FastAPI + Next.js | GCP Cloud Run | Distributor discovery, email campaigns |
| TandemX ContactSwift | Express + React | GCP Cloud Run | Field CRM, mobile, WhatsApp, OCR |
| TandemX Dialer | FastAPI + Next.js | AWS EC2 | Power dialer with FreeSWITCH |
| TandemX Store | FastAPI | GCP Cloud Run | Document repository |
| Data Weaver | Flask + MongoDB | Local server | Maps, CRM (being killed - overlaps Catalyst) |
| FMS | Google Sheets (50) | Google | Being deprecated as modules go live |

**What stays as-is:**
- TallyPrime Gold 6.2 remains the accounting source of truth
- ARECHS connects to Tally via the Bridge API (read-only in Phase 1)

**What gets dropped:**
- Lead Pipeline (not needed)
- Data Weaver (duplicate of Catalyst)
- FMS Google Sheets (replaced module by module)

---

## 2. Architecture

**Pattern:** Modular monolith with strict module boundaries. Tally Bridge as the only separate service.

**Why modular monolith over microservices:**
- Single server deployment (27.107.115.66) - no scaling benefit from microservices
- Single development team - monolith is faster to build and debug
- Cross-module queries are trivial (SQL joins vs HTTP call chains)
- Module boundaries are enforced in code, so extraction to microservices is possible later if needed
- Phase 2 AI automation layer benefits from direct module imports

---

## 3. Technology Stack

| Layer | Choice | Rationale |
|---|---|---|
| Frontend | Next.js 14 (App Router) + TypeScript + TailwindCSS + shadcn/ui | Proven in TandemX code, responsive, single application |
| Backend | FastAPI + Python 3.11+ | Already used in tally-bridge, MPS, Store, Dialer |
| ORM | SQLAlchemy 2.0 (async) + Alembic | Async performance, battle-tested migrations |
| Database | PostgreSQL 16 (single instance) | All TandemX products use it, strong JSON support |
| Legacy DB Access | pyodbc (SQL Server, read-only) | Migration + reference during transition |
| Accounting | Tally Bridge API (separate FastAPI service) | Already built and tested (32 read + 8 write endpoints) |
| Auth | JWT (access + refresh tokens) + bcrypt + RBAC in PostgreSQL | No external dependency, fully automatable |
| File Storage | Local filesystem on server | No cloud dependency |
| Deployment | Docker Compose on 27.107.115.66 | Containerized, reproducible, version-controlled |
| DevOps | Git + deploy.sh | Zero version control currently - this fixes it |

---

## 4. Project Structure

```
arechs/
├── backend/
│   ├── app/
│   │   ├── core/                        # Shared foundation
│   │   │   ├── config.py               # Environment, settings
│   │   │   ├── database.py             # PostgreSQL (async) + SQL Server (pyodbc) connections
│   │   │   ├── security.py             # JWT, password hashing, RBAC enforcement
│   │   │   ├── dependencies.py         # FastAPI dependency injection
│   │   │   ├── models/                 # Shared models: User, OrgNode, Role, Permission, AuditLog
│   │   │   ├── tally_client.py         # HTTP client for Tally Bridge
│   │   │   ├── email.py               # Transactional email sending
│   │   │   ├── file_storage.py        # Local filesystem save/retrieve
│   │   │   ├── bulk_upload.py         # CSV parsing, validation, preview, commit
│   │   │   ├── approval_engine.py     # Generic approval workflow engine
│   │   │   └── export.py             # PDF/Excel generation
│   │   │
│   │   ├── modules/
│   │   │   ├── operations/             # Module 1: Operations & Dispatch
│   │   │   │   ├── __init__.py
│   │   │   │   ├── api.py             # Public interface for other modules
│   │   │   │   ├── router.py          # HTTP endpoints (/api/operations/...)
│   │   │   │   ├── models.py          # SQLAlchemy models (ops_ prefixed tables)
│   │   │   │   ├── schemas.py         # Pydantic request/response schemas
│   │   │   │   └── services.py        # Business logic
│   │   │   ├── production/             # Module 2: Production & Manufacturing
│   │   │   ├── procurement/            # Module 3: Procurement & Supply Chain
│   │   │   ├── trade/                  # Module 4: Trade (Import/Export)
│   │   │   ├── quality/                # Module 5: Quality (QA/QC/R&D)
│   │   │   ├── inventory/              # Module 6: Inventory & Warehouse
│   │   │   ├── sales/                  # Module 7: Sales & CRM
│   │   │   ├── outreach/              # Module 8: Outreach & Campaigns
│   │   │   ├── hr/                     # Module 9: HR & Payroll
│   │   │   ├── finance/               # Module 10: Finance & Budgets
│   │   │   ├── reporting/             # Module 11: Reporting & BI
│   │   │   ├── admin/                 # Module 12: Admin & Platform
│   │   │   └── docstore/             # Module 13: Document Store
│   │   │   # DEFERRED: dialer/ (backburner - FreeSWITCH needs dedicated Linux host)
│   │   │
│   │   └── main.py                     # FastAPI app, mounts all module routers
│   │
│   ├── alembic/                        # Database migrations
│   ├── migrations/data/                # Data migration scripts (old SQL Server -> PostgreSQL)
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
│
├── tally-bridge/                       # Separate service (already built)
│   ├── main.py
│   ├── tally_client.py
│   ├── config.py
│   └── Dockerfile
│
├── frontend/
│   ├── app/
│   │   ├── (auth)/                     # Login, forgot password
│   │   ├── (app)/                      # Protected routes
│   │   │   ├── layout.tsx              # Shell: sidebar, header, company switcher
│   │   │   ├── dashboard/
│   │   │   ├── operations/
│   │   │   ├── production/
│   │   │   ├── procurement/
│   │   │   ├── trade/
│   │   │   ├── quality/
│   │   │   ├── inventory/
│   │   │   ├── sales/
│   │   │   ├── outreach/
│   │   │   ├── hr/
│   │   │   ├── finance/
│   │   │   ├── reporting/
│   │   │   ├── admin/
│   │   │   └── documents/
│   │   │   # dialer/ deferred
│   │   └── layout.tsx
│   ├── components/
│   │   ├── ui/                         # shadcn/ui base components
│   │   ├── shared/                     # DataTable, EntityForm, ApprovalTimeline
│   │   └── modules/                    # Module-specific components
│   ├── lib/
│   │   ├── api.ts                      # Typed API client (auto-generated from OpenAPI)
│   │   ├── auth.ts                     # JWT handling, refresh, company switching
│   │   └── utils.ts
│   ├── Dockerfile
│   └── package.json
│
├── docker-compose.yml                  # PostgreSQL + Backend + Frontend + Tally Bridge
├── deploy.sh                           # Git pull + docker compose build + migrate
├── backup.sh                           # Nightly PostgreSQL dump
├── .env.example
└── CLAUDE.md
```

---

## 5. Module Boundary Rules

Each module follows strict encapsulation:

1. **Table ownership:** Each module owns its tables with a prefix (`ops_`, `prod_`, `proc_`, `trade_`, `qc_`, `inv_`, `sales_`, `out_`, `hr_`, `fin_`, `rpt_`, `adm_`, `dial_`, `doc_`)
2. **Public API:** Each module exposes an `api.py` with functions other modules can call
3. **No cross-imports:** Modules never import another module's models or services directly
4. **Shared entities:** User, OrgNode, Role, Permission, AuditLog live in `core/models/`
5. **Router mounting:** Every module's router mounts under `/api/{module_name}/`

```python
# ALLOWED
from app.modules.quality.api import get_batch_status

# FORBIDDEN
from app.modules.quality.models import QcBatchTest
```

---

## 6. Module Table Ownership

| Module | Prefix | Key Entities |
|---|---|---|
| Operations | `ops_` | dispatch_advice, dispatch_schedule, invoice, transport_log, gate_pass, lorry_receipt |
| Production | `prod_` | batch, reactor, sop, sop_raw_material, production_history, timecycle |
| Procurement | `proc_` | indent, purchase_order, po_item, cost_sheet, grn, vendor_rating |
| Trade | `trade_` | import_shipment, export_shipment, lc, hts_classification, customs_doc, forex_rate |
| Quality | `qc_` | batch_test, specification, parameter, coa, non_conformance, capa, pds_msds |
| Inventory | `inv_` | stock_item, godown, stock_transfer, stock_alert, equipment, asset |
| Sales & CRM | `sales_` | contact, distributor, lead, enquiry, follow_up, pipeline_stage, coverage_map |
| Outreach | `out_` | campaign, template, sequence, email_account, send_log, reply, enrichment_log |
| HR | `hr_` | employee, attendance, leave_request, salary, salary_head, loan, recruitment |
| Finance | `fin_` | budget, budget_line, expense_request, voucher, revenue |
| Reporting | `rpt_` | saved_report, scheduled_report, dashboard_config |
| Admin | `adm_` | org_node, bulk_upload_log, notice, holiday, task |
| Doc Store | `doc_` | file, tag, file_tag |

Deferred modules (backburner): Dialer (`dial_`), Enrichment Gateway (absorbed into Outreach with dummy API keys for now)

Core tables (no prefix): `user`, `user_org_access`, `role`, `permission`, `role_permission`, `user_role`, `audit_log`, `notification`, `approval_chain_config`, `approval_step`, `approval_instance`, `tally_company_map`, `country`, `state`, `district`, `city`

---

## 7. Organization Model

**Dynamic org tree (no hardcoded levels):**

```sql
org_node
  id              UUID PRIMARY KEY
  parent_id       UUID REFERENCES org_node(id) -- nullable for root nodes
  node_type       VARCHAR -- company / business_unit / division / department / team / custom
  name            VARCHAR
  code            VARCHAR -- short code (RMCPL, SCPL, etc.)
  is_active       BOOLEAN
  sort_order      INTEGER
  created_at      TIMESTAMP
```

`node_type` is a label, not a constraint. Depth is unlimited.

**Current org structure:**

```
RMCPL (company)
├── Paper & Pulp (business_unit)
├── Environment & Process Industry Chemicals (business_unit)
├── Textiles (business_unit)
└── Instrumentation (business_unit)

SCPL (company)
├── Pharma (business_unit)
├── F&F (business_unit)
└── H&PC (business_unit)

RREPL (company)
└── (add BUs as needed)

CETL (company)
└── (add BUs as needed)
```

New companies, BUs, or sub-levels can be added from the admin panel at any time.

---

## 8. Authentication & Authorization

**Auth flow:**

```
POST /api/auth/login (email + password)
  → Verify bcrypt hash
  → Load user's companies (user_org_access)
  → Return JWT scoped to default company
    Payload: { user_id, company_id, exp, iat }

POST /api/auth/switch-company (target_company_id)
  → Verify user has access to target company
  → Return new JWT scoped to target company
  → No re-login required

POST /api/auth/refresh (refresh_token)
  → Return new access token
```

**People hierarchy (visibility tree):**

```sql
user
  id              UUID PRIMARY KEY
  email           VARCHAR UNIQUE
  password_hash   VARCHAR
  full_name       VARCHAR
  org_node_id     UUID REFERENCES org_node(id)  -- where they sit in the org
  reports_to      UUID REFERENCES user(id)       -- who they report to (nullable for top)
  is_active       BOOLEAN
  is_superadmin   BOOLEAN
  last_login      TIMESTAMP
  created_at      TIMESTAMP
```

**Visibility rule:** A user sees their own data + data from everyone in their subtree (recursive). Implemented as a PostgreSQL recursive CTE:

```sql
WITH RECURSIVE subtree AS (
  SELECT id FROM "user" WHERE id = :current_user_id
  UNION ALL
  SELECT u.id FROM "user" u JOIN subtree s ON u.reports_to = s.id
)
SELECT * FROM ops_dispatch_advice WHERE created_by IN (SELECT id FROM subtree)
```

**Cross-org access:** A user can be granted explicit access to org nodes outside their reporting line via `user_org_access`. Visibility = subtree + explicitly granted org nodes.

**RBAC:**

```sql
role
  id, name, description, company_id  -- roles are per-company

permission
  id, module, action  -- e.g. ("operations", "create"), ("hr", "approve")

role_permission
  role_id, permission_id

user_role
  user_id, role_id
```

Permissions checked via FastAPI dependency: `has_permission("operations", "create")`. Sidebar only shows modules the user has at least `view` permission for.

**User lifecycle (fully manageable from admin panel):**
- Create/delete/deactivate users
- Assign to org nodes, change reporting lines
- Assign/revoke roles
- Grant/revoke cross-company access
- All changes logged in audit_log

---

## 9. Tally Integration

**Phase 1: Read-only.** Users continue entering financial transactions directly in Tally. ARECHS reads from Tally for display, dashboards, and reports.

**Phase 2 (future): Write operations.** Once the system is proven, ARECHS can push invoices, payments, journals to Tally via the Bridge API's write endpoints.

**Tally Bridge:** Separate FastAPI service (already built and tested April 2026). Translates JSON to/from Tally's XML API. 32 read endpoints + 8 write endpoints. In-memory cache with 60s TTL.

**Companies in Tally:** RMCPL, SCPL, RMCPCPL + 9 historical entities.

**Data synced from Tally (read direction):**
- Ledgers (customers, vendors, banks, expense heads) - 2,018 ledgers
- Stock items and godowns - 1,156 items, 1,125 godowns
- Vouchers (sales, purchase, receipt, payment, journal)
- Outstanding receivables and payables
- Trial balance and P&L
- Cost centres - 1,394

**Tally Bridge runs as its own Docker container** because:
- Talks to a different server (203.115.112.60) over XML
- Benefits from its own process and cache
- Can be restarted independently without affecting the main app

**Tally-to-Company Mapping (admin-configurable):**

Not every ARECHS company has a 1:1 Tally account. The admin can map any ARECHS company to any Tally company:

```sql
tally_company_map
  id                  UUID PRIMARY KEY
  org_node_id         UUID REFERENCES org_node(id)  -- ARECHS company
  tally_company_name  VARCHAR                        -- exact name in Tally
  is_active           BOOLEAN
  mapped_by           UUID REFERENCES user(id)
  mapped_at           TIMESTAMP
```

All Tally companies appear in the Tally module. Admin force-maps each ARECHS company to a Tally account. If RREPL doesn't have its own Tally company, admin can map it to an existing one. RMCPCPL in Tally gets mapped to its corresponding ARECHS org node.

---

## 9b. Multi-Company Data Isolation

**Critical design note:** Alpha ERP does NOT track which BU a batch/product belongs to. Division exists only at the employee level. ARECHS adds `org_node_id` to every transactional table as a new field that doesn't exist in any current system.

**Every module table includes:**

```sql
org_node_id     UUID REFERENCES org_node(id) NOT NULL  -- which company/BU this record belongs to
created_by      UUID REFERENCES user(id)
created_at      TIMESTAMP DEFAULT now()
updated_by      UUID REFERENCES user(id)
updated_at      TIMESTAMP
```

**Query isolation:** Every query in every module automatically filters by the user's current company context (from JWT) + any accessible child org nodes:

```sql
-- User is in RMCPL > Paper & Pulp
-- They see records for Paper & Pulp and any nodes below it
WHERE org_node_id IN (
  WITH RECURSIVE subtree AS (
    SELECT id FROM org_node WHERE id = :user_org_node_id
    UNION ALL
    SELECT o.id FROM org_node o JOIN subtree s ON o.parent_id = s.id
  )
  SELECT id FROM subtree
)
```

**During migration:** Since old systems don't have BU on records, migration scripts must infer the BU from context (which product type maps to which BU, which user created the record, etc.) or default to the company level. Admin can reassign records after migration.

---

## 9c. Approval Engine

**Tables:**

```sql
approval_chain_config
  id              UUID PRIMARY KEY
  company_id      UUID REFERENCES org_node(id)
  entity_type     VARCHAR  -- 'dispatch_advice', 'leave_request', 'indent', 'expense', 'purchase_order', 'budget'
  name            VARCHAR  -- "DA Approval Chain", "Leave Approval"
  is_active       BOOLEAN

approval_step
  id              UUID PRIMARY KEY
  chain_id        UUID REFERENCES approval_chain_config(id)
  step_order      INTEGER  -- 1, 2, 3...
  approver_type   VARCHAR  -- 'specific_user', 'reports_to', 'role', 'org_node_head'
  approver_id     UUID     -- user_id if specific_user, role_id if role, org_node_id if org_node_head
  can_skip        BOOLEAN  -- auto-skip if same as previous approver
  timeout_hours   INTEGER  -- optional: auto-escalate after N hours

approval_instance
  id              UUID PRIMARY KEY
  chain_id        UUID REFERENCES approval_chain_config(id)
  entity_type     VARCHAR
  entity_id       UUID     -- the record being approved (DA id, leave request id, etc.)
  current_step    INTEGER
  status          VARCHAR  -- 'pending', 'approved', 'rejected', 'escalated'
  submitted_by    UUID REFERENCES user(id)
  submitted_at    TIMESTAMP

approval_action
  id              UUID PRIMARY KEY
  instance_id     UUID REFERENCES approval_instance(id)
  step_order      INTEGER
  action          VARCHAR  -- 'approved', 'rejected', 'escalated', 'skipped'
  acted_by        UUID REFERENCES user(id)
  remarks         TEXT
  acted_at        TIMESTAMP
```

**How it works:** Admin configures chains per entity type per company. When a user submits a DA, the approval engine creates an instance, identifies step 1 approver (could be "reports_to" which walks the people tree, or a specific role like "Factory Head"), and sends a notification. Each approval advances to the next step. Rejection stops the chain.

**The key flexibility:** `approver_type = 'reports_to'` means the engine walks the people hierarchy dynamically. No hardcoded names. If someone's manager changes, approvals automatically route to the new manager.

---

## 9d. Notification System

```sql
notification
  id              UUID PRIMARY KEY
  user_id         UUID REFERENCES user(id)  -- recipient
  title           VARCHAR
  body            TEXT
  module          VARCHAR                    -- 'operations', 'hr', etc.
  entity_type     VARCHAR                    -- 'dispatch_advice', 'leave_request', etc.
  entity_id       UUID                       -- link to the record
  is_read         BOOLEAN DEFAULT false
  channel         VARCHAR                    -- 'in_app', 'email', 'both'
  email_sent      BOOLEAN DEFAULT false
  created_at      TIMESTAMP
```

**Delivery:**
- **In-app:** Bell icon in header with unread count. Clicking opens notification panel. Clicking a notification navigates to the relevant record.
- **Email:** Transactional email via SMTP (same as Old ERP's existing SMTP setup). Sent async (background task).
- **Both:** Default for approval notifications. Admin-configurable per notification type.

**Triggers:** Approval engine fires notifications automatically. Modules can also fire custom notifications (e.g., "stock below reorder point" from Inventory).

---

## 9e. Integration Status Indicator

Not all modules will be fully connected on day one. Data sources may still be pending (biometric, specific FMS sheets, etc.).

**UI pattern:** A persistent header banner with a red exclamation mark appears for any module that has incomplete integrations:

```
[!] Operations: Tally write sync pending | Transport GPS not connected
```

**Implementation:** A `module_integration_status` table tracks what's connected and what's pending per module. Admin updates status as integrations complete. The banner disappears when all integrations for the current module are marked complete.

```sql
module_integration_status
  id              UUID PRIMARY KEY
  module          VARCHAR
  integration     VARCHAR  -- 'tally_write', 'biometric', 'gps_tracking', etc.
  status          VARCHAR  -- 'connected', 'pending', 'not_applicable'
  notes           TEXT
  updated_by      UUID REFERENCES user(id)
  updated_at      TIMESTAMP
```

---

## 9f. Global Search

The search bar in the header searches **modules and submodules**, not data records.

**Behavior:** Type "dispatch" > shows "Operations > Dispatch Advice", "Operations > Dispatch Schedule". Type "leave" > shows "HR > Leave Management". Type "batch" > shows "Production > Batches", "Quality > Batch Testing".

**Implementation:** Static index of all module routes with searchable labels. No database query. Fast, instant filtering as user types. Keyboard shortcut (Ctrl+K) to focus.

Record-level search (find a specific DA or customer) happens within each module's DataTable using its own filters.

---

## 10. Data Migration Strategy

**Approach:** Module-by-module, gradual, parallel run with old systems.

**Old servers are NOT a runtime dependency.** They are migration data sources accessed read-only via pyodbc over the LAN.

**Network topology:**

```
27.107.115.66 (ARECHS Docker containers)
  ├── Backend container → PostgreSQL container (internal Docker network)
  ├── Backend container → 203.115.112.61:1433 (Old/Alpha ERP SQL Server, LAN)
  ├── Backend container → 27.107.115.66:1433 (New ERP SQL Server, same machine)
  ├── Tally Bridge container → 203.115.112.60:19097 (Tally, LAN)
  │
  Old systems continue running untouched on their servers.
```

**Migration order:**

1. **Master data first (Phase 0):** Customers, vendors, agents, dealers from Old ERP. Products from Alpha ERP. Employees from New ERP. Ledgers/stock from Tally.
2. **Per-module migration (Phase 1+):** Each module gets a migration script that reads from the relevant old SQL Server tables and writes to PostgreSQL.
3. **Deduplication:** Same customer may exist in Old ERP, New ERP, Alpha ERP, and Tally. Migration scripts deduplicate and map to a single record with `tally_ledger_name`.
4. **Validation:** Compare record counts, spot-check key records, run parallel for 1-2 weeks per module.
5. **Decommission:** Turn off the old system's corresponding pages only after the module is validated in production.

**Migration scripts live in the repo:**

```
backend/migrations/data/
  001_master_customers.py
  002_master_products.py
  003_master_employees.py
  004_sync_tally_ledgers.py
  005_ops_dispatch.py
  ...
```

**Old SQL Server connections stay available indefinitely** as read-only references.

**Prerequisite:** Verify SQL Server on .61 accepts direct database connections from .66 (port 1433). The network path exists (New ERP already reads from Alpha ERP via API), but direct SQL access may need firewall rule.

---

## 11. Shared Frontend Components

Three reusable components handle the majority of UI across all modules:

**1. DataTable** - Every list page
- Server-side pagination, sorting, filtering
- Column configuration per entity
- Bulk actions (select, delete, export)
- Inline editing for quick fields
- CSV/Excel/PDF export
- Saved filter presets
- Filters persist in URL (shareable links)

**2. EntityForm** - Every create/edit page
- Schema-driven from backend Pydantic models
- Field types: text, number, date, select, multi-select, file, textarea, rich text
- Dependent dropdowns (Company > BU filtering)
- Inline validation
- Bulk upload mode (CSV import with validation preview)
- Audit trail display

**3. ApprovalTimeline** - Every approval workflow
- Configurable approval chain (who approves what, in what order)
- Status tracking with timeline view
- Comments/remarks at each stage
- Email notification on state change
- Works for any entity type: DA, leave, expense, indent, PO, budget

---

## 12. Frontend Shell

```
+-----------------------------------------------------+
|  [Company: RMCPL v]          [Search]    [User Menu] |
+----------+------------------------------------------+
|          |                                          |
| Sidebar  |  Main Content Area                       |
|          |                                          |
| Dashboard|  (module pages render here)              |
| -------- |                                          |
| Operations|                                         |
| Production|                                         |
| Procurement|                                        |
| Trade    |                                          |
| Quality  |                                          |
| Inventory|                                          |
| -------- |                                          |
| Sales/CRM|                                          |
| Outreach |                                          |
| -------- |                                          |
| HR       |                                          |
| Finance  |                                          |
| -------- |                                          |
| Reports  |                                          |
| Admin    |                                          |
| Dialer   |                                          |
| Documents|                                          |
+----------+------------------------------------------+
```

- Sidebar is permission-aware (users only see modules their role grants)
- Company switcher in header (switches JWT context, no re-login)
- API client auto-generated from FastAPI's OpenAPI spec (typed TypeScript)

---

## 13. Modules (12 Active + 2 Deferred)

### Module 1: Operations & Dispatch
**Priority:** CRITICAL
**Consolidates from:** Alpha ERP (DA module) + Old ERP (DA/Invoice bulk uploads)

- DA creation, approval, tracking, printing
- Dispatch scheduling, truck allocation, gate pass
- Invoice generation with PDF export
- LR (Lorry Receipt) details management
- Transport management (inward/outward logging, vehicle tracking from FMS)
- Bulk upload support for DA, Invoice, Payment (from Old ERP)
- Real-time status dashboard
- Tally read: display voucher data for cross-reference

### Module 2: Production & Manufacturing
**Priority:** CRITICAL
**Consolidates from:** Alpha ERP (Production, Polymer, MS Plant, Raw Materials) + FMS sheets

- Batch creation and lifecycle management
- Polymer reactor management and SOP tracking
- MS Plant: reactor, SOP, batch time/details, timecycle, reports
- Raw material management: add/view, pricing, specifications, batches, sample requisitions
- Recipe management: add/view/edit recipes, cost calculations
- Production output recording and yield analysis
- FMS production tracking sheet workflows absorbed

### Module 3: Procurement & Supply Chain
**Priority:** CRITICAL
**Consolidates from:** Alpha ERP (Products/Cost Sheets) + Old ERP (Budget Master) + FMS

- Cost calculations, cost sheets, cost sheet by product type
- Product types, classifications, add/view products
- Purchase requisitions with approval workflow
- Indent management with indent-to-PO conversion
- Vendor management (synced with Tally Sundry Creditors via read)
- Budget master management (from Old ERP)
- GRN (Goods Receipt Note) and 3-way matching
- Tally read: vendor outstanding for reference

### Module 4: Trade (Import/Export)
**Priority:** HIGH
**Consolidates from:** Alpha ERP (import/export logic) + FMS export sheet + HTS Classification

- Import shipment tracking with LC management
- Export documentation and compliance
- HTS/HSN tariff classification (AI-powered, from existing TandemX codebase)
- Customs documentation generation
- Landed cost calculation
- Forex rate management

### Module 5: Quality (QA/QC/R&D)
**Priority:** HIGH
**Consolidates from:** Alpha ERP (QC + QA + R&D modules)

- Quality Control: batch approval/rejection, batch history tracking
- Quality Assurance: batch approval, customer complaint management, PDS & MSDS documents, ADS
- Research: project details, R&D, batch management
- Certificate of Analysis (COA) generation per batch
- Non-conformance and CAPA tracking
- Vendor quality ratings

### Module 6: Inventory & Warehouse
**Priority:** HIGH
**Consolidates from:** New ERP (stock tracking) + Tally (1,150 items, 1,121 godowns)

- Stock item management (synced with Tally via read)
- Godown/warehouse management (synced with Tally's 1,121 godowns)
- Stock transfers between locations
- Min/max stock alerts and reorder points
- Equipment and IT asset tracking (from New ERP)

### Module 7: Sales & CRM
**Priority:** MEDIUM
**Consolidates from:** New ERP CRM (35 pages) + Catalyst pipeline + ContactSwift contacts

- Unified contact database (customers + distributors + leads)
- Distributor discovery with matching engine (from Catalyst/MPS)
- Coverage maps and visualization
- Business card OCR (from ContactSwift)
- Deal pipeline / Kanban board
- Activity logging, channel partner management
- Tally read: customer ledger outstanding for sales team

### Module 8: Outreach & Campaigns
**Priority:** MEDIUM
**Consolidates from:** Catalyst campaigns + Lead Pipeline sequences + ContactSwift campaigns

- Email campaigns with templates and A/B testing
- Multi-step email sequences with trigger routing
- Gmail/Outlook OAuth (single implementation)
- Reply detection, threading, unified inbox
- WhatsApp messaging (from ContactSwift)
- Conference lead sourcing
- Contact enrichment via Apollo (dummy API keys initially, full enrichment deferred)
- Campaign analytics: opens, clicks, replies, conversions

### Module 9: HR & Payroll
**Priority:** MEDIUM
**Consolidates from:** New ERP (HR 30p + Attendance 15p + Payroll 10p)

- Employee database (personal, job, statutory info)
- Attendance management with biometric device integration (existing biometric machines across locations; New ERP has a `SyncToday` endpoint for biometric sync - study that protocol during implementation)
- Leave and holiday management with approval workflows
- Payroll: monthly salary + daily wages + TDS/PF/ESI
- Pay slip generation, loan management
- Recruitment pipeline, performance appraisals

### Module 10: Finance & Budgets
**Priority:** LOW (Tally is primary for accounting)
**Consolidates from:** New ERP Finance (25 pages) + Old ERP (Budget Master) + Tally Bridge

- Budget creation, tracking, variance analysis
- Expense request and approval workflows (from New ERP)
- Cost centre analysis (reading Tally's 1,394 cost centres)
- Real-time P&L and Balance Sheet (via Tally Bridge read)
- Outstanding receivables and payables dashboard
- Tally remains source of truth for all accounting

### Module 11: Reporting & BI
**Priority:** LOW (builds on all other modules)
**Consolidates from:** New ERP reports + Old ERP logs + FMS

- Unified dashboard combining ERP data + accounting data
- AI-powered Text-to-SQL (ask questions in English, get data)
- Sales, production, procurement, HR reports
- Custom report builder
- Scheduled PDF report generation and email delivery

### Module 12: Admin & Platform
**Priority:** LOW (but Phase 0 builds core admin)
**Consolidates from:** Old ERP (all masters + bulk uploads) + New ERP (Master Data + Tasks)

- Org tree management (visual editor, add/remove/move nodes)
- User management with full lifecycle automation
- Role and permission management
- Approval chain configuration (per entity type, per company)
- Tally company mapping (admin maps ARECHS companies to Tally accounts)
- All master data: customer, agent, dealer, region, territory, area, product, division, industry, designation
- Bulk upload support for all masters (from Old ERP). Old ERP supports 13+ entity bulk uploads (Employee, Customer, Agent, Dealer, Region/Territory/Area, Designation, Product, Division/Industry, Tally Inputs, DA, Invoice, Payment, Bulletin). Each entity type needs: CSV template download, upload with validation preview showing errors per row, confirm/reject, and commit. Study Old ERP's bulk upload validation rules during implementation and replicate them.
- Task management with checklists (from New ERP)
- Document management, notice board, holiday management
- Bulletin board (from Old ERP)
- Module integration status management (mark integrations as connected/pending)
- Audit logs for all system actions

### Module 13: Document Store
**Priority:** LOW
**Consolidates from:** TandemX Store

- File management (upload, download, view, soft delete)
- Tagging system with multi-tag support
- File type classification (NDA, contract, invoice, proposal, report, etc.)
- Audit logging of all file operations
- Local filesystem storage (no Google Drive dependency)
- Pagination and search

### DEFERRED: Dialer Module
**Status:** Backburner. FreeSWITCH requires a dedicated Linux host with real-time audio capabilities. Running SIP/RTP through Docker on Windows Server via Hyper-V adds latency that may break real-time calling. Will be addressed separately, likely on a dedicated Linux VM or the existing AWS EC2 instance.

### DEFERRED: Enrichment Gateway
**Status:** Backburner. Apollo API integration in the Outreach module uses dummy API keys for now. When ready, the 3-tier dedup logic (apollo_id, email, SHA256 dedupe_key) and credit audit trail from the existing Enrichment Gateway codebase will be ported into the Outreach module's services.

---

## 14. Deployment

**Target:** 27.107.115.66 (Windows Server 2022, Intel Xeon, 64GB RAM)

**Docker Compose services:**

| Service | Port | Purpose |
|---|---|---|
| postgres | 5432 | PostgreSQL 16 database |
| backend | 8000 | FastAPI application |
| frontend | 3000 | Next.js application |
| tally-bridge | 9090 | Tally XML API proxy |

**Deploy process:**

```bash
# deploy.sh
cd /opt/arechs
git pull origin main
docker compose build
docker compose up -d --remove-orphans
docker compose exec backend alembic upgrade head
```

**Backup (database + files):**

```bash
# backup.sh (nightly cron)
TIMESTAMP=$(date +%Y%m%d_%H%M)
# Database
docker compose exec postgres pg_dump -U arechs arechs > /backups/db/arechs_${TIMESTAMP}.sql
find /backups/db -name "arechs_*.sql" -mtime +30 -delete
# Uploaded files (Doc Store, attachments, etc.)
tar -czf /backups/files/uploads_${TIMESTAMP}.tar.gz /opt/arechs/uploads/
find /backups/files -name "uploads_*.tar.gz" -mtime +30 -delete
```

**Docker prerequisites (must be done before Phase 0):**
- Install Docker Engine on Windows Server 2022 (supports Linux containers via Hyper-V isolation)
- Enable Hyper-V and Containers Windows features
- Verify `docker compose version` works
- Verify Linux containers can reach LAN IPs (test: `docker run --rm alpine ping 203.115.112.60`)
- Ensure ports 3000, 5432, 8000, 9090 are not blocked by Windows Firewall
- Verify SQL Server on .61 accepts connections from .66 on port 1433

**Git workflow:**

```
main     ← production, always deployable
  └── dev     ← integration branch
       ├── feat/operations-dispatch
       ├── feat/production-batches
       └── fix/da-approval-bug
```

**Environment:**

```
.env.example    ← committed to git, no secrets
.env            ← actual secrets, gitignored
```

---

## 15. Phase 0: Foundation (3 Days)

Everything modules depend on, built before any business logic.

**Pre-Day 1: Docker Prerequisites (on-server setup)**
- Install Docker Engine on Windows Server 2022
- Enable Hyper-V and Containers features
- Verify Linux containers work and can reach LAN (203.115.112.60, .61)
- Verify SQL Server on .61 accepts connections from .66 on port 1433
- Open firewall ports: 3000, 5432, 8000, 9090

**Day 1: Backend scaffold + Database + Auth**
- FastAPI app with modular router mounting
- PostgreSQL connection (async SQLAlchemy) + SQL Server connection (pyodbc read-only)
- Alembic first migration with core tables: org_node, user, user_org_access, role, permission, role_permission, user_role, audit_log, notification, approval_chain_config, approval_step, approval_instance, approval_action, tally_company_map, module_integration_status, country, state, district, city
- Auth endpoints: login, refresh, switch-company, me
- RBAC middleware: has_permission() dependency
- Hierarchy visibility: get_visible_users() recursive CTE
- Multi-company data isolation: get_accessible_org_nodes() recursive CTE
- Audit logging middleware
- Notification service (in-app + email via SMTP)
- Approval engine (generic, configurable per entity type)

**Day 2: Frontend shell + Admin basics**
- Next.js 14 app with TailwindCSS + shadcn/ui
- Auth flow: login page, JWT storage, refresh logic, protected routes
- Shell layout: sidebar (permission-aware), header (company switcher, user menu, notification bell, global module search with Ctrl+K)
- Integration status banner (red exclamation for modules with pending integrations)
- Shared components v1: DataTable, EntityForm, ApprovalTimeline
- Admin pages: org tree editor, user management, role management, approval chain configuration, Tally company mapping, module integration status, audit log viewer

**Day 3: Tally Bridge deploy + Master data seed + Docker**
- Docker Compose with all 4 services
- Tally Bridge connected to 203.115.112.60
- deploy.sh and backup.sh (database + file uploads) scripts
- Git repo initialized
- Seed: 4 companies (RMCPL, SCPL, RREPL, CETL), BUs under RMCPL and SCPL, reference data (countries, states, cities from Old ERP)
- Tally company mapping: admin maps RMCPL/SCPL/RMCPCPL to their Tally accounts
- Sync from Tally: customers, vendors, stock items, godowns
- Create initial admin users and roles
- Set all module integration statuses to "pending"
- Validation: login, switch company, see Tally data, notifications work, RBAC enforced

**Phase 0 exit criteria:**
- Admin can log in, create users, assign roles, configure approval chains
- Company switcher works across RMCPL/SCPL/RREPL/CETL
- Org tree shows correct hierarchy with BUs
- Tally company mapping configured and Tally Bridge returns live data
- Notification bell shows test notification (in-app + email)
- Global search (Ctrl+K) finds modules/submodules
- Integration status banner shows red indicators for all modules (expected at this stage)
- Restricted user cannot see admin pages
- All actions logged in audit_log
- File upload backup included in backup.sh

---

## 16. Build Phases (After Phase 0)

| Phase | Duration | Modules | Source Systems |
|---|---|---|---|
| Phase 1: Core Ops | 2 weeks | 1. Operations & Dispatch, 2. Production & Mfg, 3. Procurement | Alpha ERP + Old ERP + FMS |
| Phase 2: Quality & Trade | 1.5 weeks | 4. Trade, 5. Quality, 6. Inventory | Alpha ERP + Tally sync + FMS |
| Phase 3: Sales & CRM | 1.5 weeks | 7. Sales & CRM, 8. Outreach | Catalyst + ContactSwift + New ERP CRM |
| Phase 4: Internal Ops | 1.5 weeks | 9. HR & Payroll, 10. Finance, 11. Reporting, 12. Admin, 13. Doc Store | New ERP (185 pages) + Old ERP masters |

**Total Phase 1 estimate:** ~7-8 weeks (consolidation of existing proven logic, not ground-up build)

**Approach per module:**
1. Study the source code of the system being consolidated
2. Identify all data inputs, outputs, and cross-module flows
3. Identify double-entries that can be eliminated by interlinking
4. Build backend (models, routes, services)
5. Migrate data from old SQL Server tables
6. Build frontend pages
7. Validate against old system
8. Run parallel, then decommission old

---

## 17. Phase 2: AI Automation Layer (Future)

Prerequisite: Phase 1 complete. All data in one database, all workflows standardized.

| Automation Area | What It Does |
|---|---|
| Document OCR & Extraction | Auto-read invoices, POs, shipping docs, COAs into ERP fields |
| Auto-Classification & Routing | Incoming emails, complaints, leads auto-classified and routed |
| Smart Approval Workflows | Auto-approve routine items within policy, flag exceptions |
| Predictive Analytics | Demand forecasting, inventory reorder, cash flow predictions |
| Text-to-SQL Reporting | Ask questions in English, get data from any module |
| Automated Reconciliation | Match ERP transactions with Tally entries, flag discrepancies |
| Intelligent Email/WhatsApp | Auto-draft responses to routine enquiries |
| Quality Prediction | Predict batch outcomes based on raw material specs and process parameters |

Phase 2 scope will be determined after Phase 1 review.
