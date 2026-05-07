# Market Map Scripts

All market data operations are unified under `market_pipeline.py`.

## Quick Start

```bash
cd backend
export PYTHONPATH=.
export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs

# Check current state
python3 scripts/market_pipeline.py status

# Export structured data for Apify
python3 scripts/market_pipeline.py export --format csv --out ./export/apify_input
```

## Pipeline Workflow

```
Step 1: Discover companies from regulatory databases
  market_pipeline.py adapt [--all | adapter_name]

Step 2: Backfill company website domains
  market_pipeline.py domains --source both          # Apollo + Serper
  market_pipeline.py domains --source apollo        # Apollo only (free, 600/hr)
  market_pipeline.py domains --source serper        # Serper only (free, 2500/key)

Step 3: Cluster US facilities into geographic regions
  market_pipeline.py cluster

Step 4: Import MPS distributors (pharma/HPC/F&F)
  market_pipeline.py distributors

Step 5: Apollo people search for sales/procurement contacts
  market_pipeline.py reps

Step 6: Export for Apify enrichment
  market_pipeline.py export --format csv --out ./export/apify_input
```

## Export Files

| File | Description | Rows |
|---|---|---|
| `companies.csv` | US prospect companies with domains, verticals, tier | ~1,800 |
| `facilities.csv` | Geocoded facilities with company domain, lat/lng | ~4,500 |
| `titles.json` | Role title keywords per vertical (pharma/HPC/F&F) | 32 keywords |
| `domains.txt` | Unique domains, one per line (direct Apify input) | ~1,600 |

## Environment Variables

| Variable | Required For | Source |
|---|---|---|
| `DATABASE_URL` | All commands | Postgres connection string |
| `APOLLO_ORG_SEARCH_KEY` | `domains --source apollo` | Free Apollo API key |
| `APOLLO_PEOPLE_SEARCH_KEY` | `reps` | Free Apollo API key |
| `SERPER_API_KEY` | `domains --source serper` | Free Serper key (2500 queries) |

## Underlying Scripts

The pipeline delegates to these individual scripts (can also be run standalone):

| Script | Purpose |
|---|---|
| `market_run_adapter.py` | Run 15 source adapters (OpenFDA, EMA, DailyMed, etc.) |
| `market_apollo_domains.py` | Apollo org search domain backfill |
| `market_serper_domains.py` | Serper Google search domain backfill |
| `market_serper_sites.py` | Site location enrichment (Serper + Gemini) |
| `market_us_reps.py` | US rep finder (cluster, import, Apollo people search) |
| `import_us_distributors.py` | Import 9 distributor research lists |
| `market_validate.py` | Validation and MPS cross-reference |

## Data Sources

**Regulatory adapters (15):** OpenFDA, EMA Art.57, DailyMed SPL, Pharmexcil, PharmaCompass, EMA SPOR, IFRA, FEMA GRAS, India HPC, Japan, UK, China, Korea, ANVISA, FDA DECRS

**Domain enrichment:** Apollo org search (free, name-to-domain matching) + Serper Google search (free, catches acquired/subsidiary companies via parent domain)

**People discovery:** Apollo people search (free, returns names + titles, no contact details)

**Contact enrichment (paid, not yet run):** Apify `code_crafter~leads-finder` ($1.5/1K leads)
