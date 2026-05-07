# Market Map Source Adapters

## Quick Start

```bash
# From project root
cd backend
source venv/bin/activate
export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
export PYTHONPATH=.

# Run a single adapter
python3 scripts/market_run_adapter.py openfda

# Run all adapters (safe — skips already-completed recent runs)
python3 scripts/market_run_adapter.py --all

# Run specific adapters
python3 scripts/market_run_adapter.py openfda ema_article57 pharmexcil

# Validate data after running
python3 scripts/market_validate.py

# Check status of all runs
python3 scripts/market_run_adapter.py --status
```

## Adapters (15 total)

### Regulatory (API-based, real data)

| Adapter | Source | Coverage | Data | Run time |
|---|---|---|---|---|
| `openfda` | OpenFDA NDC + DrugsFDA + Labels | US | Companies + chemistry edges (confirmed) | ~6 min |
| `ema_article57` | EMA Article 57 XLSX (7.4MB) | EU/EEA | Companies + chemistry edges + licenses | ~1 min |
| `dailymed_spl` | DailyMed SPL XMLs | US + global | Establishments with DUNS/FEI + chemistry | ~30 min |
| `ema_spor` | EMA SPOR/OMS (auth fails, uses curated fallback) | EU | 74 manufacturing sites with addresses | ~1 min |
| `pharmexcil` | Pharmexcil member directory (scrape A-Z) | India | 4,000+ pharma exporters (tagged competitor) | ~1 min |
| `pharmacompass` | PharmaCompass manufacturer pages (scrape) | Global | DMF/CEP holders + addresses (partial) | ~6 min |
| `anvisa` | Brazil ANVISA CKAN API (with fallback) | Brazil | Pharma companies | ~1s |
| `fda_decrs` | FDA DECRS bulk download | US | BROKEN (FDA changed URL, returns PDF) | - |

### Curated Lists (hardcoded, need periodic manual update)

| Adapter | Coverage | Companies | Notes |
|---|---|---|---|
| `ifra` | Global F&F | 25 | IFRA regular + supporting members + major non-IFRA |
| `fema_gras` | US/Global F&F | 14 | Major flavor companies |
| `india_hpc` | India HPC | 32 | FMCG/personal care brands (prospects) |
| `japan_companies` | Japan | 25 | Pharma + HPC companies |
| `uk_companies` | UK | 32 | Pharma + HPC + F&F |
| `china_companies` | China | 29 | Pharma + HPC + F&F |
| `korea_companies` | Korea | 28 | K-beauty + pharma |

### Adapter Priority Order (recommended)

1. `openfda` — largest US data source, run first
2. `ema_article57` — largest EU data source
3. `dailymed_spl` — enriches US companies with establishment data (long-running)
4. `pharmexcil` — India pharma directory (mostly competitors)
5. `pharmacompass` — global address enrichment
6. `ema_spor` — EU site-level data
7. Curated lists (ifra, fema_gras, india_hpc, japan, uk, china, korea) — quick, run anytime
8. `anvisa` — Brazil data

## Data Quality

### Relationship Types
- `prospect` — companies that BUY our molecules (real customers)
- `competitor` — companies that MAKE similar products (Pharmexcil exporters, PharmaCompass API manufacturers)
- `distributor` — companies that resell

### BU Tags
- `pharma` — pharmaceutical companies using our APIs
- `hpc` — home & personal care using UV filters, preservatives, anti-dandruff
- `ff` — flavor & fragrance using salicylates, aroma chemicals

### Chemistry Edge Confidence
- `confirmed` — from regulatory filings (FDA/EMA product registrations)
- `probable` — from curated lists or trade directories
- `possible` — vertical match only (no specific evidence)

## Environment Variables

```bash
DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
PYTHONPATH=.
# Optional — for Apollo enrichment (not used by adapters)
APOLLO_PEOPLE_SEARCH_KEY=SluvpeWgNfjxuj3Iy1HvAw
APOLLO_ORG_SEARCH_KEY=uhMdp82IrmJWyFdE7LEx4g
```

## Troubleshooting

### StringDataRightTruncationError
A company name or address exceeds column varchar limit. Fix: add `[:250]` truncation in the adapter's resolve method.

### PendingRollbackError
Previous row in a batch failed, poisoning the transaction. Fix: add `async with db.begin_nested():` savepoint per row.

### 429 Rate Limited
Source API is throttling. Fix: increase delay between requests in the adapter.

### Empty results from a regulatory source
URL may have changed. Check with `curl -sI <url>` and web search for the current URL.
