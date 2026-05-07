# ARECHS Deployment Guide

## Architecture

```
                    Office Network (203.115.112.x)
                    ┌─────────────────────────────┐
                    │  Tally Prime Gold            │
                    │  203.115.112.60:19097        │
                    │  (XML over HTTP, read-only)  │
                    └──────────┬──────────────────┘
                               │ HTTP POST (XML)
                               │ every 5 min (polling)
┌──────────────────────────────┼──────────────────────────────┐
│  ARECHS Server (27.107.115.66)                              │
│                              │                              │
│  ┌───────────────┐    ┌──────▼──────────┐                   │
│  │  PostgreSQL    │    │ Tally Bridge    │                   │
│  │  :5432         │    │ :9090           │                   │
│  └───────┬───────┘    │ (3 companies)   │                   │
│          │            └──────┬──────────┘                   │
│  ┌───────▼───────┐          │ JSON                          │
│  │  Backend       ◄─────────┘                               │
│  │  :8000         │                                         │
│  └───────┬───────┘                                          │
│          │                                                  │
│  ┌───────▼───────┐                                          │
│  │  Frontend      │ ◄──── Users browse http://server:3000   │
│  │  :3000         │                                         │
│  └───────────────┘                                          │
└─────────────────────────────────────────────────────────────┘
```

## Prerequisites

- Docker + Docker Compose on the server
- Network access from server to Tally host (203.115.112.60:19097)
- Tally Prime Gold running with companies loaded (RMCPL, SCPL, CETL)

## Step 1: Copy files to server

From your Mac:
```bash
cd "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS"

# Create deployment archive (excludes dev files)
tar czf /tmp/arechs-deploy.tar.gz \
  --exclude='node_modules' --exclude='venv' --exclude='__pycache__' \
  --exclude='.next' --exclude='DataDump' --exclude='DataDump_NewERP_Server' \
  --exclude='Tally DataDump' --exclude='*.bak' --exclude='.git' \
  backend frontend tally-bridge docker-compose.yml \
  .env.production deploy-production.sh DEPLOY.md

# Copy to server
scp /tmp/arechs-deploy.tar.gz user@27.107.115.66:/opt/
```

On the server:
```bash
mkdir -p /opt/arechs
cd /opt/arechs
tar xzf /opt/arechs-deploy.tar.gz
```

## Step 2: Configure environment

```bash
cd /opt/arechs
cp .env.production .env
nano .env
```

Change these values:
```env
DB_PASSWORD=<strong-random-password>
JWT_SECRET=<64-char-random-string>

# Verify Tally host is reachable from this server
TALLY_CHEMICALS_HOST=203.115.112.60
TALLY_CHEMICALS_PORT=19097
```

Generate a random JWT secret:
```bash
openssl rand -hex 32
```

## Step 3: First-time deploy

```bash
chmod +x deploy-production.sh
./deploy-production.sh setup
```

This will:
1. Build all Docker images (~5 min first time)
2. Start PostgreSQL, Backend, Frontend, Tally Bridge
3. Run database migrations (Alembic)
4. Run seed script (creates admin user, org nodes)

## Step 4: Verify

```bash
# All services running?
docker compose ps

# Backend healthy?
curl http://localhost:8000/health

# Frontend serving?
curl -I http://localhost:3000

# Tally bridge connected?
curl http://localhost:9090/health
curl http://localhost:9090/companies
```

Access from your browser: `http://27.107.115.66:3000`

Login: `admin@rmc.in` / (password set during seed)

## Step 5: Load initial data

After first deploy, run the data population scripts:
```bash
# Enter the backend container
docker compose exec backend bash

# Inside the container:
cd /app
python seed_test_hierarchy.py    # Creates test users + roles + approval chains
python seed_test_records.py      # Creates sample records across all modules
```

---

## Tally Bridge: Live Data Flow

### How it works

The Tally Bridge is a FastAPI service that polls Tally Prime's XML server and serves the data as JSON REST endpoints. It runs inside Docker on the ARECHS server.

**Polling approach (recommended):**
- The bridge sends HTTP POST requests to Tally's XML server (port 19097)
- Each request contains an XML envelope asking for specific data
- Tally responds with XML, the bridge parses it to JSON
- Polling interval: configurable, default 5 minutes for background sync
- On-demand: any API call to the bridge triggers a fresh Tally fetch

**Why polling over events:**
- Tally Prime Gold has NO event/webhook system
- Tally's XML API is request-response only
- Polling is reliable and works with network interruptions (just retries)
- 30-second polling would be excessive; 5-minute is sufficient for ERP data
- Critical data (like today's vouchers) is fetched on-demand, not polled

### Companies configured

The bridge serves ALL 3 companies from a single Tally instance:

| Company | Tally Name | API Parameter |
|---------|-----------|---------------|
| RMCPL | RISHABH METALS & CHEMICALS PVT. LTD. (25-26) | `?company=RMCPL` |
| SCPL | SIDDHARTH CARBOCHEM PRODUCTS LTD. (25-26) | `?company=SCPL` |
| CETL | CETL (25-26) | `?company=CETL` |

### Available endpoints

Base URL: `http://localhost:9090` (or `http://27.107.115.66:9090`)

**Master Data (cached, refreshed every 5 min):**
```
GET /customers?company=RMCPL          # Sundry Debtors (customer list)
GET /vendors?company=RMCPL            # Sundry Creditors (vendor list)
GET /ledgers?company=RMCPL            # All ledgers (customers + vendors + GL)
GET /stock?company=RMCPL              # Stock summary (inventory)
GET /godowns?company=RMCPL            # Godown/warehouse list
GET /cost-centres?company=RMCPL       # Cost centres
```

**Live Transaction Data (fetched fresh each call):**
```
GET /vouchers/today?company=RMCPL     # Today's vouchers (all types)
GET /vouchers/recent?company=RMCPL    # Last 7 days
GET /vouchers?company=RMCPL&from=20260401&to=20260413  # Date range

GET /sales?company=RMCPL&from=20260401&to=20260413     # Sales vouchers only
GET /purchases?company=RMCPL&from=20260401&to=20260413 # Purchase vouchers
GET /payments?company=RMCPL                             # Payment vouchers
GET /receipts?company=RMCPL                             # Receipt vouchers
```

**Financial Reports:**
```
GET /trial-balance?company=RMCPL      # Trial balance snapshot
GET /outstanding/receivables?company=RMCPL   # Receivables aging
GET /outstanding/payables?company=RMCPL      # Payables aging
```

**Company Info:**
```
GET /companies                        # List loaded companies
GET /company/RMCPL/info               # Company details
GET /health                           # Bridge health + Tally connectivity
```

### How ARECHS uses the bridge

The ARECHS backend calls the bridge for:

1. **Finance module** — Tally P&L (`/api/finance/tally/pl`) and Outstanding (`/api/finance/tally/outstanding`) pages fetch data from the bridge's `/trial-balance` and `/outstanding/*` endpoints.

2. **Inventory module** — Tally stock sync (`/api/inventory/tally-sync`) polls `/stock` endpoint every 5 minutes and updates `inv_stock_item` + `inv_godown_stock` tables.

3. **Dashboard** — KPI cards can show live Tally data (receivables total, payables total).

4. **Reconciliation** — The `tally_link` table maps ARECHS records (invoices, bills) to Tally vouchers by matching reference numbers.

### Tally server requirements

On the Windows machine running Tally Prime Gold (203.115.112.60):

1. **Tally must be running** with all 3 companies loaded
2. **Port 19097** must be open in Windows Firewall
3. **No password prompts** — either disable company security or auto-login

To verify Tally is responding from the ARECHS server:
```bash
# From the ARECHS server
curl -X POST http://203.115.112.60:19097 \
  -H "Content-Type: text/xml" \
  -d '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Data</TYPE><ID>List of Companies</ID></HEADER></ENVELOPE>'
```

If this returns XML with company names, the connection works.

### Troubleshooting

**Bridge can't connect to Tally:**
```bash
# Check bridge logs
docker compose logs tally-bridge-chemicals

# Test connectivity from bridge container
docker compose exec tally-bridge-chemicals curl http://203.115.112.60:19097
```

**Tally not responding (frozen):**
- Close all PowerShell/terminal windows that may have hung connections
- Quit Tally completely (Ctrl+Q)
- Kill any remaining tally.exe in Task Manager
- Restart Tally, load companies
- Test with the diagnostic ping above

**Data stale / not updating:**
- Check bridge health: `curl http://localhost:9090/health`
- Force refresh: `curl http://localhost:9090/vouchers/today?company=RMCPL`
- Check inventory sync logs: `docker compose logs backend | grep tally_sync`

---

## Updating

After code changes:
```bash
cd /opt/arechs
./deploy-production.sh
```

This pulls latest code, rebuilds containers, runs migrations.

## Backup

```bash
# Database backup
docker compose exec -T postgres pg_dump -U arechs arechs > backup_$(date +%Y%m%d).sql

# Restore
docker compose exec -T postgres psql -U arechs arechs < backup_20260413.sql
```

## Ports

| Service | Port | Access |
|---------|------|--------|
| Frontend | 3000 | Users (browser) |
| Backend API | 8000 | Internal + API consumers |
| Tally Bridge | 9090 | Internal only |
| PostgreSQL | 5432 | Internal only |
