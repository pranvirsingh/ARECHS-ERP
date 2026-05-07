# Distributor Consolidation Task

Read `README.md` first for data sources and schema.

## Matching Strategy

1. **Domain match** (high confidence): normalize both `sales_distributor.website` and `market_company.website`, match on root domain
2. **Name fuzzy match**: use `NormalizeService.normalize_company_name()` from `app.modules.market.services.normalize`, threshold >= 90%
3. **Manual review**: anything below threshold goes to CSV

## Steps

### Step 1: Count both sides before touching anything
```sql
SELECT COUNT(*) FROM sales_distributor WHERE source_system = 'mps_catalyst';
SELECT COUNT(*) FROM market_company WHERE company_type = 'distributor';
SELECT COUNT(*) FROM market_company WHERE company_type = 'distributor' AND sales_distributor_id IS NOT NULL;
```

### Step 2: Dedup market_company against sales_distributor
- Match by domain, then by name
- Set `market_company.sales_distributor_id` for matches
- Create new `sales_distributor` rows for unmatched (source_system='market_map')

### Step 3: Import Apify contacts to sales_contact
- For each `market_rep_candidate` with email at a distributor company
- Create `sales_contact` row, set `distributor_id`
- Set `market_rep_candidate.converted_contact_id`
- Skip Apollo-only reps (no email/phone) — leave as status='new'

### Step 4: Validate
- All distributor market_company rows have sales_distributor_id
- All sales_distributor rows have business_units JSONB
- Contact linkage rate for Apify leads

## Conventions
- `sales_distributor` uses `company_name` (not `name`)
- Segment codes: `"pharma"`, `"hpc"`, `"ff"` — keep consistent
- asyncpg JSONB: `json.dumps()` before binding
- `_trunc(value, maxlen)` on all varchar columns
- `async with db.begin_nested()` per row — one bad row must not abort batch
- Scripts must be idempotent and safe to re-run
