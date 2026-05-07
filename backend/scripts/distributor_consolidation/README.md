# Distributor Consolidation

Consolidate all distributor data from multiple sources into a single registry in ARECHS.

## Data Sources

| Source | Table | Records | Has Contacts |
|---|---|---|---|
| MPS Commercial | `sales_distributor` (source_system='mps_catalyst') | ~200 | Yes (via sales_contact) |
| Market Map Research | `market_company` (company_type='distributor') | ~260 | No |
| Apify Enrichment | `market_rep_candidate` (company_domain IS NOT NULL) | ~6,743 | Yes (email/LinkedIn/phone) |
| Apollo Search | `market_rep_candidate` (company_domain IS NULL) | ~2,113 | No (names+titles only) |

## Goal

- Every distributor has exactly ONE canonical row in `sales_distributor`
- `market_company.sales_distributor_id` links market research to the canonical row
- Apify contacts become `sales_contact` rows with `distributor_id` set
- Each distributor classified by segment: pharma, HPC, F&F in `business_units` JSONB

## Schema References

- `sales_distributor`: `backend/app/modules/sales/models.py` — canonical distributor table
- `market_company`: `backend/app/modules/market/models.py` — market research companies
- `market_rep_candidate`: same file — enriched contacts from Apify/Apollo
- MPS migration: `backend/migrations/data/full_population/011_contacts.py`
- Distributor import: `backend/scripts/import_us_distributors.py`

## Scripts (to be created)

```
01_match_and_link.py   — Deduplicate market_company distributors against sales_distributor
02_import_contacts.py  — Convert market_rep_candidate leads to sales_contact
03_validate.py         — Validation queries with pass/fail
```
