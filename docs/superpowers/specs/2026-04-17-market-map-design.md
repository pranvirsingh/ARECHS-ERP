# Market Map + ChemRep Finder -- Design Spec

**Date:** 2026-04-17
**Module:** `backend/app/modules/market/`
**Frontend:** `/market/*` routes (8 screens)

## Problem

Lead generation is only effective when you know the full universe of potential buyers. Today, ARECHS has partial data in `sales_distributor` (subset of known companies) and chemrep-finder scripts running offline. Without a complete market map, the matching engine scores against survivorship-biased data. The sales team wastes time on cold outreach to companies that may not even use our chemistries, and has no systematic way to find and recruit representative agents in target regions.

## Solution

A new `market/` module that:

1. **Maps 100% of the addressable market** across 3 verticals (Pharma, HPC, F&F) and 3 geographic tiers using free public regulator data + brand-led seeding
2. **Extracts chemistry-usage evidence** from regulatory labels, patents, and trade press to identify which companies consume our specific chemistries
3. **Finds potential representative agents (RAs) and distributors** near target companies using Apollo free search + Apify leads-finder for contact details
4. **Links reps to companies** in a many-to-many graph (200-mile radius, scored)
5. **Promotes qualified companies** into `sales_distributor` for outreach via the existing pipeline
6. **Recruits reps** via email sequences and LinkedIn connect

## Scope

### Verticals (3 only)

| BU | Products |
|---|---|
| **Pharma** | Salicylates, APIs, Aspirin, Intermediates, Lidocaine, Guaifenisin, Benzyl Alcohol |
| **HPC** | UV Filters (HMS, OS, OMC, OCR, BP3, BP4), Benzyl Salicylate, ZPTO, Piroctone Olamine, Polyquaternium |
| **F&F** | Methyl Salicylate, Benzyl Salicylate, Hexyl Salicylate, Nirolin, Rose Crystals |

### Geographic tiers

| Tier | Countries | Coverage target |
|---|---|---|
| **Tier 1** | India, US, Germany, France, UK, Italy, China | Fully mapped (regulator + brand-led + chemistry extraction) |
| **Tier 2** | Japan, Korea, Brazil, MENA, Canada, Australia, Spain, Netherlands | Enrichment-only (regulator skeleton + Apollo firmographics) |
| **Tier 3** | Rest of world | Known-only (appears in any source, no proactive search) |

### Unit of record: Hierarchical

```
market_company (legal entity)
  -> market_facility (manufacturing site / plant)
       -> market_license (regulatory registration)
       -> market_chemistry_edge (chemistry usage evidence)
            -> market_evidence (provenance trail)
  -> market_business_unit (inferred division)
```

### Coverage definition: A + C

- **A (Regulator-anchored):** Every legally registered company per vertical per region from public regulator databases
- **C (Brand-led):** Top 300-500 global brands mapped with subsidiaries, facilities, CMOs
- **CMOs included:** Licensed contract manufacturers are discoverable via the same regulator databases. CMO-to-brand linkage from DMF references, DailyMed "manufactured by" fields, trade press

### Chemistry-usage signals: A + B + C + D (no LLM inference)

| Signal | Source type | Confidence band |
|---|---|---|
| **A. Regulatory labels** | DailyMed SPL, EMA Art.57 compositions, FEMA GRAS, INCI disclosure | CONFIRMED |
| **B. Patents** | USPTO, EPO, IPO -- assignee + chemistry claims | CONFIRMED (additive only, absence is NOT negative) |
| **C. Job postings** | Apollo people search title/keyword analysis | PROBABLE |
| **D. Trade press** | News articles, LLM as parser (not oracle) | PROBABLE |

Patents are additive signal only. Absence of patent evidence has zero effect on confidence. Most companies buy and use chemicals without ever filing a patent.

LLM usage: extraction/parsing of human-authored documents only. Never LLM inference from company descriptions.

### Chemistry taxonomy: Family -> Molecule (CAS)

```
market_chemistry_family (seed, ~20 rows)
  -> market_chemistry_molecule (~150-300 rows, CAS-indexed)
```

Evidence edges attach at molecule level (CAS) when source is precise, family level when source is coarse. prod_fp_code links to molecule for commercial "can we supply this" queries.

## Data sources (free/public only + existing search keys)

### Regulator adapters (all free, no auth required)

**Pharma:**
- FDA DECRS (US drug establishments) -- chemrep-finder: PRODUCTION-READY
- OpenFDA NDC + Drugs@FDA + Labels -- chemrep-finder: PRODUCTION-READY
- DailyMed SPL (US drug labels, ingredients) -- TO BUILD
- FDA DMF (Type II API supplier filings) -- chemrep-finder: PARTIAL
- EMA Article 57 + SPOR/OMS (EU medicines + mfg orgs) -- chemrep-finder: PARTIAL
- EDQM CEP + PharmaCompass (EU API supplier certificates) -- chemrep-finder: PARTIAL
- France ANSM BDPM (CKAN API) -- chemrep-finder: PARTIAL
- UK MHRA Products API + data.gov.uk -- chemrep-finder: PARTIAL
- Brazil ANVISA (CKAN) -- chemrep-finder: PARTIAL
- Mexico COFEPRIS -- chemrep-finder: STUB
- Colombia INVIMA -- chemrep-finder: STUB
- Argentina ANMAT -- chemrep-finder: STUB
- India CDSCO -- TO BUILD
- India Pharmexcil member directory -- TO BUILD
- China NMPA -- TO BUILD
- Japan PMDA -- TO BUILD

**HPC:**
- FDA VCRP (US cosmetics, voluntary/partial) -- TO BUILD
- India FSSAI (food/oral-care licenses) -- TO BUILD
- India BIS (cosmetics/toiletries cert) -- TO BUILD
- Brand website INCI scrape (product ingredient lists) -- TO BUILD
- EU CPNP (not public, but Responsible Person disclosable on-pack)

**F&F:**
- IFRA member directory -- TO BUILD (web scrape, free)
- FEMA GRAS list (public PDF) -- TO BUILD

**Patents:**
- USPTO bulk data -- TO BUILD (free)
- EPO OPS (free tier) -- TO BUILD
- Indian Patent Office IPAIRS -- TO BUILD (web scrape)

**News / trade press:**
- In-PharmaTechnologist RSS -- TO BUILD
- Cosmetics Design RSS -- TO BUILD
- Perfumer & Flavorist RSS -- TO BUILD
- Chemical Weekly RSS -- TO BUILD

**Geocoding:**
- Nominatim / OSM (free, 1 req/sec) -- TO BUILD

### Apollo (free search-only keys, no credits consumed)

| Key | Endpoint | Returns | Does NOT return |
|---|---|---|---|
| `SluvpeWgNfjxuj3Iy1HvAw` | `POST /mixed_people/api_search` | Names, titles, company name/website/industry/employee_count/revenue | Email, phone, LinkedIn URL |
| `uhMdp82IrmJWyFdE7LEx4g` | Org research search | Company firmographics | Contact details |
| Third key (C***aBQ) | Org/companies search | Company firmographics with description, tags, logo | Contact details |

Rate limit: 600 calls/hr per key. Display cap: 50,000 records per query (100/page, 500 pages).

Apollo's role: FREE discovery of who exists (companies + people by title). No contact details.

### Apify (paid, for contact enrichment)

**Actor: `code_crafter~leads-finder`** (Apify ID: `IoSHqwTR9YGhzccez`)
- Cost: ~$1.5 per 1,000 leads
- Input: company_domain[], contact_job_title[], seniority_level[], contact_location[], email_status[]
- Output: verified email, personal_email, linkedin URL, mobile_number (paying plans), company_phone, full company fields
- This is the ONLY source of actual contact details (email, LinkedIn URL, phone)
- Dedup: email (primary) -> linkedin (secondary) -> (full_name, company_domain) fallback

**Actor: `harvestapi/linkedin-profile-scraper`**
- Cost: $0.004 per profile
- Input: LinkedIn profile URLs (from leads-finder output)
- Output: graduation_year, education history
- Used for: retirement tier scoring (age 60+ = Tier 1, 55-59 = Tier 2, 50-54 = Tier 3)

### Enrichment flow

```
Apollo free search (discovery: who exists, what titles, which companies)
  |
  v
Apify leads-finder ($1.5/1K, contact details: email, LinkedIn, phone)
  |
  v
Apify LinkedIn scraper ($0.004/profile, graduation year -> retirement tier)
```

Apollo feeds company domains + title context into Apify. Apify returns the actionable contact details. LinkedIn scraper adds age for retirement scoring.

## Schema

### Chemistry taxonomy tables

**`market_chemistry_family`** (seed data, ~20 rows)
- `id` UUID PK
- `name` varchar(100) -- e.g. "Salicylates", "UV Filters", "Vitamin E Esters"
- `description` text
- `hs_codes` JSONB -- array of HS tariff codes (for future trade-data hookup)

**`market_chemistry_molecule`** (~150-300 rows)
- `id` UUID PK
- `family_id` FK -> market_chemistry_family
- `cas_number` varchar(20) UNIQUE -- e.g. "119-36-8"
- `iupac_name` text
- `common_names` JSONB -- e.g. ["methyl salicylate", "oil of wintergreen"]
- `molecular_formula` varchar(50)

### Core hierarchy tables

**`market_company`** (legal entities, ~5,000-30,000 at scale)
- `id` UUID PK
- `name` varchar(255) -- canonical name after dedup
- `name_aliases` JSONB -- all names seen across sources
- `country` varchar(3) -- ISO 3166-1 alpha-3
- `website` varchar(500)
- `verticals` JSONB -- ["pharma", "hpc", "ff"]
- `company_type` enum: manufacturer, distributor, cmo, brand_owner, trader
- `tier` enum: tier_1, tier_2, tier_3
- `employee_count_range` varchar(20)
- `revenue_range` varchar(30)
- `linkedin_url` varchar(500)
- `apollo_org_id` varchar(50) -- for dedup against Apollo
- `description` text -- from Apollo org search
- `tags` JSONB -- from Apollo org search
- `logo_url` varchar(500)
- `is_existing_customer` bool -- matched against sales_contact
- `promoted_to_sales_at` timestamptz NULL
- `sales_distributor_id` FK -> sales_distributor NULL -- back-link after promotion
- `created_at` timestamptz
- `updated_at` timestamptz

**`market_facility`** (sites/plants, ~15,000-80,000)
- `id` UUID PK
- `company_id` FK -> market_company
- `name` varchar(255)
- `address` text
- `city` varchar(100)
- `state_province` varchar(100)
- `country` varchar(3) -- ISO alpha-3
- `latitude` numeric(10,7)
- `longitude` numeric(10,7)
- `facility_type` enum: manufacturing, r_and_d, warehouse, office, cmo_site
- `gmp_status` varchar(50) -- "WHO-GMP", "EU-GMP", "FDA-inspected", NULL

**`market_business_unit`** (inferred, ~10,000-50,000)
- `id` UUID PK
- `company_id` FK -> market_company
- `name` varchar(255)
- `vertical` enum: pharma, hpc, ff
- `inferred_from` varchar(50) -- "apollo", "linkedin_job", "news", "manual"

**`market_license`** (regulatory registrations, ~50,000-200,000)
- `id` UUID PK
- `facility_id` FK -> market_facility
- `license_type` enum: fda_decrs, fda_dmf, ema_article57, edqm_cep, cdsco, who_gmp, ansm_bdpm, anvisa, mhra, nmpa, pmda, fssai, bis, cofepris, anmat, invima, fda_vcrp
- `license_number` varchar(100)
- `regulator_url` text -- deep link to source record
- `issued_date` date
- `expiry_date` date NULL
- `status` varchar(30) -- "active", "expired", "suspended"
- `raw_payload` JSONB -- original regulator record verbatim

**`market_chemistry_edge`** (who uses what, ~50,000-500,000)
- `id` UUID PK
- `facility_id` FK -> market_facility
- `molecule_id` FK -> market_chemistry_molecule NULL -- CAS-level if precise
- `family_id` FK -> market_chemistry_family -- always populated
- `confidence` enum: confirmed, probable, possible
- `usage_context` varchar(100) -- "active_ingredient", "excipient", "flavoring_agent", "fragrance", "uv_filter"
- `estimated_volume_kg` numeric NULL
- `first_seen_at` timestamptz
- `last_confirmed_at` timestamptz

**`market_evidence`** (provenance trail, ~200,000-1,000,000)
- `id` UUID PK
- `chemistry_edge_id` FK -> market_chemistry_edge
- `source_type` enum: regulator_label, patent, job_posting, news_article, dmf_filing, cep_certificate, inci_disclosure
- `source_id` varchar(255) -- DailyMed SPL ID, patent number, job URL
- `source_url` text -- deep link
- `excerpt` text -- relevant snippet proving chemistry usage
- `extracted_at` timestamptz
- `extractor_version` varchar(20)

### Rep finder tables

**`market_rep_candidate`** (potential RAs/distributors)
- `id` UUID PK
- `apollo_person_id` varchar(50) -- from Apollo free search
- `apify_lead_id` varchar(50) -- from leads-finder
- `full_name` varchar(255)
- `first_name` varchar(100)
- `last_name` varchar(100)
- `job_title` varchar(255)
- `headline` varchar(500)
- `company_name` varchar(255) -- the distributor/agency they work at
- `company_domain` varchar(255)
- `company_website` varchar(500)
- `seniority_level` varchar(30) -- director, vp, manager, owner, c_suite
- `functional_level` varchar(30) -- sales, operations, procurement
- `email` varchar(255) -- from Apify leads-finder
- `personal_email` varchar(255) -- from Apify leads-finder
- `linkedin_url` varchar(500) -- from Apify leads-finder
- `mobile_number` varchar(50) -- from Apify leads-finder (paying plans)
- `city` varchar(100)
- `state_province` varchar(100)
- `country` varchar(3)
- `latitude` numeric(10,7)
- `longitude` numeric(10,7)
- `vertical_fit` JSONB -- ["pharma", "hpc", "ff"]
- `source_type` enum: distributor, manufacturer
- `graduation_year` int NULL -- from LinkedIn scraper
- `estimated_age` int NULL
- `retirement_tier` enum: tier_1, tier_2, tier_3, active -- 60+, 55-59, 50-54, <50
- `contact_score` int -- 0-15 (both=15, email=10, linkedin=5, none=0)
- `title_score` int -- 0-15 (former/retired=15, director=12, territory=10, procurement=8, manager=5)
- `source_score` int -- 0-10 (distributor=10, manufacturer=5)
- `geo_score` int -- 0-5 (priority1=5, priority2=3, other=0)
- `retirement_bonus` int -- 0-30 (tier1=30, tier2=20, tier3=10, active=0)
- `final_score` int -- sum of above, max 75
- `status` enum: new, contacted, interested, converted, rejected
- `converted_contact_id` FK -> sales_contact NULL
- `found_at` timestamptz
- `last_contacted_at` timestamptz

**`market_rep_company_link`** (many-to-many: reps cover target companies)
- `id` UUID PK
- `rep_id` FK -> market_rep_candidate
- `company_id` FK -> market_company
- `facility_id` FK -> market_facility NULL -- nearest facility used for distance
- `distance_km` numeric(8,2) -- Haversine from rep to nearest facility
- `match_score` numeric(5,2) -- composite: distance + vertical + seniority + company size
- `is_primary` bool -- recommended top rep for this company
- `created_at` timestamptz

**`market_rep_outreach`** (tracks recruitment touchpoints)
- `id` UUID PK
- `rep_id` FK -> market_rep_candidate
- `channel` enum: email, linkedin, phone, whatsapp
- `action` varchar(50) -- "sequence_enrolled", "linkedin_profile_opened", "replied", "call_scheduled", "note_added"
- `details` text
- `performed_by` FK -> user
- `performed_at` timestamptz

### Pipeline tables

**`market_source_run`** (tracks each adapter run)
- `id` UUID PK
- `source_type` varchar(50) -- "fda_decrs", "ema_article57", "apollo_org", etc.
- `started_at` timestamptz
- `completed_at` timestamptz NULL
- `status` enum: running, completed, failed
- `rows_fetched` int
- `rows_new` int
- `rows_updated` int
- `error_message` text NULL

**`market_candidate`** (pre-dedup staging, preserved indefinitely)
- `id` UUID PK
- `source_run_id` FK -> market_source_run
- `source_type` varchar(50)
- `raw_name` varchar(500)
- `raw_address` text
- `raw_country` varchar(100)
- `raw_payload` JSONB
- `resolved_company_id` FK -> market_company NULL
- `resolved_facility_id` FK -> market_facility NULL
- `resolution_method` varchar(30) -- "exact_name", "fuzzy_90", "domain_match", "license_match", "manual"
- `resolution_score` numeric(5,2)

**`market_coverage_snapshot`** (tracks progress toward 100%)
- `id` UUID PK
- `snapshot_date` date
- `vertical` enum: pharma, hpc, ff
- `tier` enum: tier_1, tier_2, tier_3
- `country` varchar(3)
- `companies_count` int
- `facilities_count` int
- `chemistry_edges_count` int
- `confirmed_edges_count` int
- `source_types_active` JSONB

## Rep scoring (from chemrep-finder, 3 BUs only)

### Scoring formula (max 75)

```
TITLE RELEVANCE (max 15)
  15 = former, retired, ex-, consultant, advisor, independent
  12 = sales director, VP sales, commercial director, head of sales, CCO, SVP sales
  10 = territory manager, regional manager, national manager, BD director
   8 = purchasing director, procurement director, sourcing director, VP procurement
   5 = account manager, sales manager, key account, buyer, purchasing manager
   0 = other

CONTACT AVAILABILITY (max 15)
  15 = email + LinkedIn
  10 = email only
   5 = LinkedIn only
   0 = none (rejected from pipeline)

SOURCE TYPE (max 10)
  10 = works at distributor/agency
   5 = works at manufacturer
   0 = other

GEOGRAPHY (max 5)
   5 = Priority 1 (US, Germany, UK, France, Netherlands)
   3 = Priority 2 (Japan, China, India, Italy, Spain, Brazil, Mexico, Korea, Australia, Canada)
   0 = other

RETIREMENT BONUS (max 30)
  30 = Tier 1 (age 60+, approaching retirement -- highest priority as independent RA candidates)
  20 = Tier 2 (age 55-59)
  10 = Tier 3 (age 50-54)
   0 = Active (under 50)

QUALIFIED THRESHOLD = 40
```

### BU-specific Apollo title filters

**Pharma:** Sales Director, VP Sales, Vice President Sales, Commercial Director, Business Development Director, API Sales Manager, Pharma Sales Manager, Territory Manager, Regional Sales Manager, Purchasing Director, Procurement Manager, Sourcing Manager

**HPC:** Sales Director, VP Sales, Commercial Director, Cosmetic Sales Manager, Personal Care Sales, Beauty Sales Director, Key Account Manager, Business Development Manager, Purchasing Manager, Procurement Director

**F&F:** Sales Director, VP Sales, Commercial Director, Fragrance Sales Manager, Flavor Sales Manager, Aroma Chemicals Sales, Account Director, Business Development Manager, Purchasing Manager, Procurement Director

**All BUs (highest value):** former, retired, ex-, consultant, advisor, independent (score 15 -- these people already have relationships and may be available as independent agents)

### Exclude titles (filtered out before scoring)

intern, trainee, assistant, coordinator, associate, junior, entry, analyst, engineer, scientist, technician, operator, hr, human resources, finance, accounting, it, information technology, software, developer, legal, compliance, quality, regulatory, lab, laboratory, research, r&d

## Pipeline flow

### Step 1: Source ingestion (backend, scheduled)

Each regulator adapter runs on schedule, fetches from its source, writes to `market_source_run` (log) and `market_candidate` (raw rows). Adapters are independent and parallelizable.

Refresh cadence:
- Regulator adapters: monthly
- News/trade press RSS: daily
- Patent search: weekly
- Apollo org search: weekly, budget-gated
- Apollo people search (rep finder): on-demand or weekly
- Apify leads-finder: on-demand, cost-controlled

### Step 2: Normalize + geocode (backend, after Step 1)

For each market_candidate row:
1. Standardize company name (strip Ltd/Inc/Pvt/GmbH, normalize unicode)
2. Standardize country to ISO alpha-3
3. Parse address into city/state/country
4. Geocode to lat/lng via Nominatim (cache aggressively, 1 req/sec)
5. Classify vertical (pharma/hpc/ff) from source context
6. Classify facility_type from regulator fields

### Step 3: Entity resolution (backend, after Step 2)

**Deferred to implementation time.** The exact matching/dedup criteria will be designed when we have real data from the first adapter runs and can see actual duplicates. The schema supports resolution via market_candidate.resolved_company_id / resolution_method / resolution_score, and the candidate layer is preserved so resolution can be re-run.

Likely approach: exact domain match first, then fuzzy name + country, but the thresholds and pass structure need real data to calibrate. Manual review queue for ambiguous cases is in the frontend (Pipeline Admin screen).

### Step 4: Chemistry extraction (backend, PHASE 2 -- nice to have)

This step is NOT on the critical path. The main flow is: regulators -> companies -> reps -> outreach. Chemistry extraction from secondary sources (patents, news, job postings) is a parallel enrichment track that improves lead quality but does not block the core pipeline.

**Critical path (Step 4a -- part of Phase 1):**
- Regulator labels only: DailyMed SPL active+inactive ingredients, EMA compositions, FEMA GRAS substance->family, INCI disclosure -> confidence = CONFIRMED
- This data comes directly from the regulator adapters in Step 1 -- it's parsed during ingestion, not a separate step.

**Phase 2 enrichment (Step 4b -- nice to have, parallel track):**
- Patents: USPTO/EPO/IPO full-text search for our CAS numbers, extract assignee + chemistry claims -> CONFIRMED (additive only, never disqualifying)
- News/trade press: RSS items -> LLM extraction of company + chemistry mentions -> PROBABLE
- Job postings: Apollo title/keyword signals -> PROBABLE

These run independently and add chemistry edges to already-mapped companies. They never block promotion or rep finding.

### Step 5: Apollo org search (backend, scheduled)

For companies missing firmographics, use org search keys to get employee_count, revenue, industry, locations, description, tags, logo. Updates market_company fields.

### Step 6: Coverage snapshot (backend, nightly)

Per (vertical x tier x country): count companies, facilities, edges, confirmed edges. Write to market_coverage_snapshot. Dashboard reads this.

### Step 7: Rep finder (backend, on-demand or scheduled)

For each target region with mapped companies:
1. Apollo `/mixed_people/api_search` (free key via `APOLLO_PEOPLE_SEARCH_KEY` env var): find people by title + location + industry. Returns names + titles + company info. No contact details.
2. Feed company domains from step 1 into Apify `code_crafter~leads-finder` ($1.5/1K): returns verified email, personal_email, linkedin URL, mobile_number, company phone.
3. Optionally: feed LinkedIn URLs into Apify `harvestapi/linkedin-profile-scraper` ($0.004/profile): returns graduation_year for retirement tier scoring.
4. Score each rep candidate (max 75). Write to market_rep_candidate.

### Step 8: Rep-company linkage (backend, after Step 7)

For each rep candidate: Haversine distance to every target company facility within 200 miles (~322 km). Score = f(distance, vertical match, seniority, distributor size). Write to market_rep_company_link (many-to-many).

### Step 9: Promotion + outreach (backend API + frontend)

**Company promotion:**
- Rule: chemistry_edge.confidence >= probable AND family_id in our active families AND not existing customer AND not already promoted AND target country
- Action: create sales_distributor row, set market_company.promoted_to_sales_at, link back via sales_distributor_id
- Event: "market.company_promoted" -> matching engine scores -> outreach sequence

**Rep recruitment:**
- Enroll in email sequence (existing outreach module)
- LinkedIn link-out with logging (open linkedin.com/in/{slug} in new tab, log action to market_rep_outreach)
- Rep converts -> sales_contact (source=chemrep, type=rep_agent) -> linked to assigned companies -> DA/invoice attribution to rep

## Frontend screens

All 8 screens sit under `/market/*` in the ARECHS frontend.

### 1. Coverage Dashboard (`/market`)

Summary cards: total companies, facilities, chemistry edges (with MTD deltas). Coverage heatmap table: vertical x tier with percentage bars. Country breakdown for Tier 1. Pipeline health table: source runs with last-run timestamp, status, rows.

### 2+3. Company Explorer (`/market/companies`) — MASTER-DETAIL, SINGLE PAGE

Two panels, no page navigation:

**Left panel: Company list + filters**
- Filters at top: vertical, tier, country, chemistry family/molecule, confidence band (>= probable), promotion status, existing customer (hide)
- Toggle: [List view] / [Map view] (Leaflet)
- Sortable table: company name, country, vertical, sites count, chemistry edges count, best confidence
- Click a company to load right panel (no page change)
- Bulk actions: [Export CSV] [Promote selected]

**Right panel: Company detail (slides in on selection)**
- Header: company name, country, verticals, employee count, revenue, website, LinkedIn
- Status badge: promoted/not promoted, existing customer yes/no
- Tabs within the panel:
  - **Facilities:** cards per facility (name, location, type, GMP status, chemistry edge count)
  - **Chemistry:** per-edge cards showing molecule/family, confidence, usage context, evidence trail (source type icon + URL + excerpt)
  - **Licenses:** table of regulatory registrations
  - **People:** names + titles from Apollo (no email/phone -- "run Apify enrichment for contact details")
- [Promote to Sales] button at top of panel

### 4. Chemistry Explorer (`/market/chemistry`)

Family cards with edge counts. Click family -> molecule list with CAS numbers. Click molecule -> company table filtered to that molecule. Filters: country, vertical, confidence band. Coverage stat: "487 known buyers of methyl salicylate. Currently selling to 43 (8.8%). Not yet promoted: 332 (68.2%)."

### 5. Promotion Queue (`/market/promote`)

Companies meeting promotion rules but not yet promoted. Configurable rule display (editable thresholds). Approve/dismiss per company or bulk. After promotion: creates sales_distributor, triggers matching engine.

### 6+7. Rep Finder (`/market/reps`) — SINGLE PAGE, 3 PANELS

One screen, no page navigation. Three panels side-by-side:

**Left panel: Rep list + search**
- Search form at top: chemistry family, region/country, radius (default 200mi), vertical, title keywords
- Results below: rep name, title, company, location, score, retirement tier badge, status
- Click a rep to load center + right panels (no page change)
- Bulk actions at bottom: [Enroll selected in email sequence]

**Center panel: Rep detail + companies**
- Selected rep: name, title, company, location, email, phone, LinkedIn
- Score breakdown (title + contact + source + geo + retirement = total)
- Companies covered: scrollable list with distance + chemistry + confidence per company
- Outreach history: chronological log (email sent, LinkedIn viewed, replied, notes)
- Action buttons: [Enroll in sequence] [Add note]

**LinkedIn sub-page (page-in-page, within the center panel)**
- When user clicks [Connect on LinkedIn] in the center panel, the center panel content slides/transitions to show the Playwright browser view -- like navigating to a sub-page within the same panel.
- The LinkedIn browser fills the center panel area. Left panel (rep list) stays visible so user can switch reps without navigating away.
- A [Back to Rep Detail] button at the top returns to the rep info view.
- User interacts with LinkedIn natively within this embedded sub-page: click Connect, type message, browse the profile.
- Actions auto-logged to market_rep_outreach.
- First-time: shows LinkedIn login flow; cookies persist after.

Layout flow:
```
┌──────────┬───────────────────────────────────┐
│ Rep List │  Rep Detail (default)              │
│          │    name, score, companies, history  │
│  click   │    [Connect on LinkedIn] button     │
│  a rep   │                                    │
│  to load ├───────────────────────────────────┤
│  detail  │  LinkedIn sub-page (after click)   │
│          │    [< Back to Rep Detail]          │
│          │    ┌─────────────────────────────┐ │
│          │    │ Playwright LinkedIn browser  │ │
│          │    │ (live, interactive)          │ │
│          │    │                              │ │
│          │    │ profile / Connect / Message  │ │
│          │    └─────────────────────────────┘ │
└──────────┴───────────────────────────────────┘
```

The team never leaves the /market/reps page. Search on the left, review + act in the center, LinkedIn connects happen in-place.

### 8. Pipeline Admin (`/market/pipeline`)

Source run history table (market_source_run). Trigger manual re-run buttons per source. Entity resolution review queue: 80-89% fuzzy matches needing human confirm/reject. Apify cost tracker: credits used this month, leads enriched, estimated cost.

## LinkedIn integration (Playwright)

LinkedIn blocks iframes (X-Frame-Options: deny). We use Playwright to run a real browser instance server-side, streamed to the frontend as a live panel.

### How it works

1. **Backend sidecar:** A Playwright (Chromium) process runs on the server with a persistent browser context (stores LinkedIn cookies across sessions). Uses `playwright-stealth` plugin to avoid detection.
2. **First-time setup:** User logs into LinkedIn once through the Playwright browser (rendered in the ARECHS panel). Cookies persist in the persistent context directory.
3. **Usage flow:** User clicks "Connect on LinkedIn" for a rep -> backend navigates Playwright to `linkedin.com/in/{slug}` -> frontend renders the live browser view in a right-side panel via CDP (Chrome DevTools Protocol) screenshot streaming or websocket-based frame relay.
4. **User interacts natively:** Click "Connect", type a personalized message, accept -- all within the ARECHS page. No tab switching. Playwright just drives navigation; the human does the clicking.
5. **Logging:** Every LinkedIn action is logged to `market_rep_outreach` (channel=linkedin, action=linkedin_connect_sent / linkedin_message_sent / linkedin_profile_viewed).

### Risks and mitigations

- **LinkedIn bot detection:** Playwright-stealth patches common fingerprints. Actions are human-initiated (not automated clicking), which reduces risk. Rate-limit to human-realistic speeds.
- **Session expiry:** LinkedIn sessions last ~30 days. Re-auth prompt when cookies expire.
- **Scaling:** One Playwright instance per concurrent user. For a team of 5-10 sales reps, this is fine. Not designed for 100+ concurrent users.

## Integration with existing ARECHS modules

### market -> sales (promotion)

market_company (confirmed chemistry, target country, not existing customer) -> promote -> sales_distributor (active prospect). Back-link: market_company.sales_distributor_id. Event: "market.company_promoted" for future event bus.

### market -> outreach (rep recruitment)

market_rep_candidate (scored >= 40, has email) -> enroll in outreach sequence (email). Uses existing outreach module: OutSequence, OutSequenceEnrollment, OutSendLog. Rep recruitment sequences are tagged source=chemrep to separate from customer outreach.

### market -> sales_contact (rep conversion)

Rep converts -> create sales_contact (source_system="chemrep", contact_type="rep_agent"). Link to market_rep_candidate.converted_contact_id. Rep's assigned companies (from market_rep_company_link) transfer to sales_contact metadata for tracking introductions.

### No org_node_id on market tables

Market map is company-wide (RMCPL+SCPL+CETL all see the same universe). Org-node filtering only enters at the sales_distributor promotion stage.

## Design decisions

1. **Separate module, not extension of sales_distributor.** Market map is reference/universe data (large, slow-moving, analytical). Sales distributor is working-set data (small, live, transactional). Different access patterns, update cadences, ownership.

2. **Raw layer preserved indefinitely.** market_candidate rows are never deleted. If entity resolution logic improves, re-run against preserved candidates without re-fetching sources.

3. **Chemistry edge attaches to facility, not company.** Procurement authority sits at plant level (especially in India pharma + CMO models). Company-level view is just GROUP BY company_id.

4. **Confidence on the edge, not the evidence.** Multiple evidence records support one edge. Confidence is the aggregate: one DailyMed SPL = confirmed; two job postings = probable; vertical match only = possible.

5. **is_existing_customer populated by nightly join.** Match against sales_contact.company_name / email domain. Prevents outreach to existing customers.

6. **Rep scoring ported verbatim from chemrep-finder.** Retirement tier bonus (+30 for 60+) is a strategic differentiator. Former/retired/consultant titles score highest (15) because they're most likely to become independent RAs.

7. **Apify cost is controlled.** Leads-finder runs are on-demand, not scheduled. Each run logged with cost. Monthly budget threshold configurable. Apollo is unlimited (free search keys).
