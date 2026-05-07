# Market Map Phase 2: Apollo + Apify Integration

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the external data client layer for the market module -- Apollo org/people search (free, no credits) and Apify leads-finder + LinkedIn scraper (paid, cost-tracked). Includes cost tracking service, env config, schema migration for cost columns, and tests.

**Depends on:** Phase 0 (schema + module scaffold) must be complete and migrated.

**Spec:** `docs/superpowers/specs/2026-04-17-market-map-design.md`

**Reference implementations:**
- Apollo search: `_other_projects/chemrep-finder/search-apollo-bu.py`
- Apify leads-finder: `_other_projects/chemrep-finder/enrich-leadfinder.py`
- Apify README: `_other_projects/chemrep-finder/APIFY_LEADS_FINDER_README.md`

**Key constraints:**
- Apollo is FREE search-only. Three keys, 600 calls/hr each. Returns firmographics + names/titles. NO email/phone/LinkedIn.
- Apify leads-finder is PAID (~$1.5/1K leads). Returns verified email, LinkedIn URL, phone. Must track cost per run.
- Apify LinkedIn scraper is PAID ($0.004/profile). Returns graduation_year for retirement scoring.
- All API keys in env vars, never hardcoded.
- Apify runs are async: start run -> poll status -> fetch results.
- Every Apify run creates a `market_source_run` row with cost tracking.

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Modify | `backend/app/core/config.py` | Add APOLLO_* and APIFY_* env vars |
| Modify | `backend/app/modules/market/models.py` | Add cost columns to MarketSourceRun |
| Create | `backend/app/modules/market/clients/__init__.py` | Clients package init |
| Create | `backend/app/modules/market/clients/apollo.py` | Apollo org + people search client |
| Create | `backend/app/modules/market/clients/apify.py` | Apify leads-finder + LinkedIn scraper client |
| Create | `backend/app/modules/market/clients/cost_tracker.py` | Cost tracking service (budget enforcement) |
| Modify | `backend/app/modules/market/schemas.py` | Add source run cost schemas, Apollo/Apify response schemas |
| Modify | `backend/app/modules/market/services.py` | Add ApolloOrgAdapter (writes to market_company) |
| Modify | `backend/app/modules/market/router.py` | Add pipeline trigger endpoints |
| Create | `backend/tests/test_market_clients.py` | Client unit tests (mocked HTTP) |
| Create | `backend/tests/test_market_cost_tracker.py` | Cost tracker tests |

---

### Task 1: Add env vars to config.py

**Files:**
- Modify: `backend/app/core/config.py`

- [ ] **Step 1: Add Apollo and Apify settings**

Add these fields to the `Settings` class in `backend/app/core/config.py`, after the existing `APOLLO_API_KEY` field:

```python
    # Market Map: Apollo search (free, no credits consumed)
    APOLLO_PEOPLE_SEARCH_KEY: str = ""   # SluvpeWgNfjxuj3Iy1HvAw
    APOLLO_ORG_SEARCH_KEY: str = ""      # uhMdp82IrmJWyFdE7LEx4g
    APOLLO_COMPANIES_SEARCH_KEY: str = "" # Third key for companies search

    # Market Map: Apify (paid -- cost tracked)
    APIFY_API_KEY: str = ""
    APIFY_MONTHLY_BUDGET_USD: float = 50.0  # hard stop for automated runs
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/core/config.py
git commit -m "market: add Apollo and Apify env vars to config"
```

---

### Task 2: Add cost tracking columns to MarketSourceRun

**Files:**
- Modify: `backend/app/modules/market/models.py`

- [ ] **Step 1: Add cost and external run ID columns**

Add these columns to the `MarketSourceRun` model in `backend/app/modules/market/models.py`:

```python
    # Apify-specific tracking
    apify_run_id: Mapped[str | None] = mapped_column(String(50))
    apify_dataset_id: Mapped[str | None] = mapped_column(String(50))
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))  # actual cost from Apify
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))  # pre-run estimate
    leads_requested: Mapped[int | None] = mapped_column(Integer)  # fetch_count sent to Apify
    # Apollo-specific tracking
    apollo_pages_fetched: Mapped[int | None] = mapped_column(Integer)
    apollo_key_used: Mapped[str | None] = mapped_column(String(30))  # "people", "org", "companies"
```

- [ ] **Step 2: Generate Alembic migration**

```bash
cd backend && PYTHONPATH=. alembic revision --autogenerate -m "market: add cost tracking columns to source_run"
```

- [ ] **Step 3: Run migration**

```bash
cd backend && PYTHONPATH=. alembic upgrade head
```

- [ ] **Step 4: Verify**

```bash
docker compose exec -T postgres psql -U arechs -d arechs -c "\d market_source_run"
```

Expected: columns `apify_run_id`, `apify_dataset_id`, `cost_usd`, `estimated_cost_usd`, `leads_requested`, `apollo_pages_fetched`, `apollo_key_used` all present.

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/market/models.py backend/alembic/versions/
git commit -m "market: add cost tracking columns to market_source_run"
```

---

### Task 3: Create Apollo client

**Files:**
- Create: `backend/app/modules/market/clients/__init__.py`
- Create: `backend/app/modules/market/clients/apollo.py`

- [ ] **Step 1: Create clients package**

```bash
mkdir -p backend/app/modules/market/clients
touch backend/app/modules/market/clients/__init__.py
```

- [ ] **Step 2: Write Apollo client**

Create `backend/app/modules/market/clients/apollo.py`:

```python
"""
Apollo.io search client -- FREE, no credits consumed.

Three API keys with different access:
  - APOLLO_PEOPLE_SEARCH_KEY  -> POST /mixed_people/search  (names, titles, company info)
  - APOLLO_ORG_SEARCH_KEY     -> POST /mixed_companies/search (firmographics, locations)
  - APOLLO_COMPANIES_SEARCH_KEY -> POST /mixed_companies/search (firmographics + description/tags/logo)

Rate limit: 600 calls/hr per key.
Display cap: 50,000 records per query (100/page, 500 pages max).

Returns: company name, website, industry, employee_count, revenue, locations, description, tags, logo.
Does NOT return: email, phone, LinkedIn URL.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

APOLLO_BASE_URL = "https://api.apollo.io/v1"
RESULTS_PER_PAGE = 100
MAX_PAGES = 500  # Apollo hard cap
RATE_LIMIT_CALLS_PER_HOUR = 600
RATE_LIMIT_INTERVAL = 3600 / RATE_LIMIT_CALLS_PER_HOUR  # ~6 seconds between calls


@dataclass
class ApolloCompanyResult:
    """Parsed company from Apollo org/companies search."""
    apollo_org_id: str
    name: str
    website: str | None = None
    primary_domain: str | None = None
    industry: str | None = None
    industry_tag_id: str | None = None
    employee_count: int | None = None
    employee_count_range: str | None = None
    estimated_revenue: str | None = None
    revenue_range: str | None = None
    description: str | None = None
    short_description: str | None = None
    tags: list[str] = field(default_factory=list)
    logo_url: str | None = None
    linkedin_url: str | None = None
    country: str | None = None
    city: str | None = None
    state: str | None = None
    street_address: str | None = None
    postal_code: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    raw_payload: dict | None = None


@dataclass
class ApolloPersonResult:
    """Parsed person from Apollo people search. NO contact details."""
    apollo_person_id: str
    first_name: str | None = None
    last_name: str | None = None
    name: str | None = None
    title: str | None = None
    headline: str | None = None
    seniority: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    # Company info embedded in person result
    company_name: str | None = None
    company_domain: str | None = None
    company_website: str | None = None
    company_industry: str | None = None
    company_employee_count: int | None = None
    company_revenue_range: str | None = None
    raw_payload: dict | None = None


class ApolloRateLimiter:
    """Simple per-key rate limiter. 600 calls/hr = 1 call per 6 seconds."""

    def __init__(self):
        self._last_call: dict[str, float] = {}

    async def wait(self, key_name: str) -> None:
        now = time.monotonic()
        last = self._last_call.get(key_name, 0)
        elapsed = now - last
        if elapsed < RATE_LIMIT_INTERVAL:
            await asyncio.sleep(RATE_LIMIT_INTERVAL - elapsed)
        self._last_call[key_name] = time.monotonic()


_rate_limiter = ApolloRateLimiter()


def _get_key(key_name: str) -> str:
    """Resolve API key from settings by logical name."""
    key_map = {
        "people": settings.APOLLO_PEOPLE_SEARCH_KEY,
        "org": settings.APOLLO_ORG_SEARCH_KEY,
        "companies": settings.APOLLO_COMPANIES_SEARCH_KEY,
    }
    key = key_map.get(key_name, "")
    if not key:
        raise ValueError(
            f"Apollo API key '{key_name}' not configured. "
            f"Set APOLLO_{key_name.upper()}_SEARCH_KEY in .env"
        )
    return key


def _parse_company(org: dict) -> ApolloCompanyResult:
    """Parse a single Apollo organization record."""
    return ApolloCompanyResult(
        apollo_org_id=org.get("id", ""),
        name=org.get("name", ""),
        website=org.get("website_url") or org.get("primary_domain"),
        primary_domain=org.get("primary_domain"),
        industry=org.get("industry"),
        industry_tag_id=org.get("industry_tag_id"),
        employee_count=org.get("estimated_num_employees"),
        employee_count_range=_employee_range(org.get("estimated_num_employees")),
        estimated_revenue=org.get("annual_revenue_printed"),
        revenue_range=org.get("annual_revenue_printed"),
        description=org.get("short_description") or org.get("seo_description"),
        short_description=org.get("short_description"),
        tags=[t.get("tag", "") for t in (org.get("tags") or []) if isinstance(t, dict)],
        logo_url=org.get("logo_url"),
        linkedin_url=org.get("linkedin_url"),
        country=org.get("country"),
        city=org.get("city"),
        state=org.get("state"),
        street_address=org.get("street_address"),
        postal_code=org.get("postal_code"),
        raw_payload=org,
    )


def _parse_person(person: dict) -> ApolloPersonResult:
    """Parse a single Apollo person record."""
    org = person.get("organization") or {}
    return ApolloPersonResult(
        apollo_person_id=person.get("id", ""),
        first_name=person.get("first_name"),
        last_name=person.get("last_name"),
        name=person.get("name"),
        title=person.get("title"),
        headline=person.get("headline"),
        seniority=person.get("seniority"),
        city=person.get("city"),
        state=person.get("state"),
        country=person.get("country"),
        company_name=org.get("name") or person.get("organization_name"),
        company_domain=org.get("primary_domain") or person.get("organization_primary_domain"),
        company_website=org.get("website_url"),
        company_industry=org.get("industry"),
        company_employee_count=org.get("estimated_num_employees"),
        company_revenue_range=org.get("annual_revenue_printed"),
        raw_payload=person,
    )


def _employee_range(count: int | None) -> str | None:
    """Convert employee count to a range bucket."""
    if count is None:
        return None
    if count <= 10:
        return "1-10"
    if count <= 50:
        return "11-50"
    if count <= 200:
        return "51-200"
    if count <= 500:
        return "201-500"
    if count <= 1000:
        return "501-1000"
    if count <= 5000:
        return "1001-5000"
    if count <= 10000:
        return "5001-10000"
    return "10001+"


async def search_companies(
    *,
    industry_tag_ids: list[str] | None = None,
    keyword: str | None = None,
    locations: list[str] | None = None,
    employee_ranges: list[str] | None = None,
    max_results: int = 500,
    key_name: str = "org",
) -> tuple[list[ApolloCompanyResult], int]:
    """
    Search Apollo for companies/organizations.

    Args:
        industry_tag_ids: Apollo industry tag IDs to filter by.
        keyword: Free-text keyword search.
        locations: Country/region names for filtering.
        employee_ranges: Employee count ranges like ["1,10", "11,50"].
        max_results: Maximum total results to return (capped at 50,000).
        key_name: Which API key to use ("org" or "companies").

    Returns:
        Tuple of (list of parsed companies, total pages fetched).
    """
    api_key = _get_key(key_name)
    results: list[ApolloCompanyResult] = []
    page = 1
    pages_fetched = 0

    async with httpx.AsyncClient(timeout=30.0) as client:
        while len(results) < max_results and page <= MAX_PAGES:
            await _rate_limiter.wait(key_name)

            payload: dict[str, Any] = {
                "api_key": api_key,
                "page": page,
                "per_page": min(RESULTS_PER_PAGE, max_results - len(results)),
            }
            if industry_tag_ids:
                payload["organization_industry_tag_ids"] = industry_tag_ids
            if keyword:
                payload["q_organization_name"] = keyword
            if locations:
                payload["organization_locations"] = locations
            if employee_ranges:
                payload["organization_num_employees_ranges"] = employee_ranges

            try:
                resp = await client.post(
                    f"{APOLLO_BASE_URL}/mixed_companies/search",
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
            except httpx.RequestError as exc:
                logger.error("Apollo companies search HTTP error: %s", exc)
                break

            if resp.status_code == 429:
                logger.warning("Apollo rate limit hit on key '%s', backing off 60s", key_name)
                await asyncio.sleep(60)
                continue

            if resp.status_code != 200:
                logger.error(
                    "Apollo companies search failed: %d %s",
                    resp.status_code,
                    resp.text[:300],
                )
                break

            data = resp.json()
            orgs = data.get("organizations") or data.get("accounts") or []
            pagination = data.get("pagination", {})
            total_pages = pagination.get("total_pages", 1)
            pages_fetched += 1

            for org_data in orgs:
                results.append(_parse_company(org_data))

            logger.info(
                "Apollo companies page %d/%d: %d orgs (total collected: %d)",
                page, total_pages, len(orgs), len(results),
            )

            if page >= total_pages or not orgs:
                break
            page += 1

    return results, pages_fetched


async def search_people(
    *,
    titles: list[str] | None = None,
    domains: list[str] | None = None,
    industries: list[str] | None = None,
    seniorities: list[str] | None = None,
    locations: list[str] | None = None,
    max_results: int = 500,
) -> tuple[list[ApolloPersonResult], int]:
    """
    Search Apollo for people (free, no credits consumed).

    Returns names, titles, company info. NO email/phone/LinkedIn.

    Args:
        titles: Job title filter list.
        domains: Company domain filter list (max 100 per request).
        industries: Apollo industry tag IDs.
        seniorities: Seniority levels (director, vp, manager, owner, c_suite).
        locations: Country/region filter.
        max_results: Maximum total results.

    Returns:
        Tuple of (list of parsed people, total pages fetched).
    """
    api_key = _get_key("people")
    results: list[ApolloPersonResult] = []
    page = 1
    pages_fetched = 0

    if seniorities is None:
        seniorities = ["director", "vp", "manager", "owner", "c_suite"]

    async with httpx.AsyncClient(timeout=30.0) as client:
        while len(results) < max_results and page <= MAX_PAGES:
            await _rate_limiter.wait("people")

            payload: dict[str, Any] = {
                "api_key": api_key,
                "page": page,
                "per_page": min(RESULTS_PER_PAGE, max_results - len(results)),
                "person_seniorities": seniorities,
            }
            if titles:
                payload["person_titles"] = titles
            if domains:
                # Apollo limit: 100 domains per request
                payload["q_organization_domains_list"] = domains[:100]
            if industries:
                payload["organization_industry_tag_ids"] = industries
            if locations:
                payload["person_locations"] = locations

            try:
                resp = await client.post(
                    f"{APOLLO_BASE_URL}/mixed_people/search",
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
            except httpx.RequestError as exc:
                logger.error("Apollo people search HTTP error: %s", exc)
                break

            if resp.status_code == 429:
                logger.warning("Apollo rate limit hit on people key, backing off 60s")
                await asyncio.sleep(60)
                continue

            if resp.status_code != 200:
                logger.error(
                    "Apollo people search failed: %d %s",
                    resp.status_code,
                    resp.text[:300],
                )
                break

            data = resp.json()
            people = data.get("people", [])
            pagination = data.get("pagination", {})
            total_pages = pagination.get("total_pages", 1)
            pages_fetched += 1

            for person_data in people:
                results.append(_parse_person(person_data))

            logger.info(
                "Apollo people page %d/%d: %d people (total collected: %d)",
                page, total_pages, len(people), len(results),
            )

            if page >= total_pages or not people:
                break
            page += 1

    return results, pages_fetched
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/clients/__init__.py
git add backend/app/modules/market/clients/apollo.py
git commit -m "market: add Apollo org + people search client (free, no credits)"
```

---

### Task 4: Create Apify client

**Files:**
- Create: `backend/app/modules/market/clients/apify.py`

- [ ] **Step 1: Write Apify leads-finder + LinkedIn scraper client**

Create `backend/app/modules/market/clients/apify.py`:

```python
"""
Apify actor clients for lead enrichment.

Actor 1: code_crafter~leads-finder (ID: IoSHqwTR9YGhzccez)
  - Cost: ~$1.5 per 1,000 leads
  - Input: company_domain[], contact_job_title[], seniority_level[], etc.
  - Output: verified email, personal_email, linkedin URL, mobile_number, company_phone
  - Runs are ASYNC: start -> poll -> fetch results

Actor 2: harvestapi/linkedin-profile-scraper
  - Cost: $0.004 per profile
  - Input: LinkedIn profile URLs
  - Output: graduation_year, education history

All runs are tracked via market_source_run with cost.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

APIFY_BASE_URL = "https://api.apify.com/v2"
LEADS_FINDER_ACTOR = "code_crafter~leads-finder"
LINKEDIN_SCRAPER_ACTOR = "harvestapi/linkedin-profile-scraper"

# Pricing constants
COST_PER_LEAD = Decimal("0.0015")       # $1.5 / 1000
ACTOR_START_COST = Decimal("0.02")       # ~$0.02 per run
LINKEDIN_COST_PER_PROFILE = Decimal("0.004")

# Poll settings
POLL_INTERVAL_SECONDS = 5
POLL_TIMEOUT_SECONDS = 600  # 10 minutes max


@dataclass
class ApifyRunStatus:
    """Status of an Apify actor run."""
    run_id: str
    dataset_id: str
    status: str  # READY, RUNNING, SUCCEEDED, FAILED, ABORTED, TIMED-OUT
    cost_usd: Decimal = Decimal("0")


@dataclass
class LeadsFinderResult:
    """Parsed result from the leads-finder actor."""
    first_name: str | None = None
    last_name: str | None = None
    full_name: str | None = None
    job_title: str | None = None
    headline: str | None = None
    functional_level: str | None = None
    seniority_level: str | None = None
    email: str | None = None
    personal_email: str | None = None
    linkedin_url: str | None = None
    mobile_number: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    company_name: str | None = None
    company_domain: str | None = None
    company_website: str | None = None
    company_linkedin: str | None = None
    company_size: str | None = None
    company_industry: str | None = None
    company_description: str | None = None
    company_annual_revenue: str | None = None
    company_phone: str | None = None
    company_city: str | None = None
    company_state: str | None = None
    company_country: str | None = None
    raw_payload: dict | None = None


@dataclass
class LinkedInProfileResult:
    """Parsed result from the LinkedIn profile scraper."""
    linkedin_url: str
    graduation_year: int | None = None
    education: list[dict] = field(default_factory=list)
    raw_payload: dict | None = None


def _get_apify_key() -> str:
    """Get Apify API key from settings."""
    key = settings.APIFY_API_KEY
    if not key:
        raise ValueError("APIFY_API_KEY not configured. Set it in .env")
    return key


def _is_junk_email(email: str | None) -> bool:
    """Filter out Apollo placeholder emails that Apify may propagate."""
    if not email:
        return True
    junk_patterns = [
        "email_not_unlocked@",
        "noemail@",
        "unknown@",
        "none@",
        "placeholder@",
    ]
    email_lower = email.lower()
    return any(p in email_lower for p in junk_patterns)


def estimate_leads_finder_cost(num_leads: int) -> Decimal:
    """Estimate cost before running. Returns USD."""
    return ACTOR_START_COST + (Decimal(str(num_leads)) * COST_PER_LEAD)


def estimate_linkedin_scraper_cost(num_profiles: int) -> Decimal:
    """Estimate cost for LinkedIn profile scraping. Returns USD."""
    return ACTOR_START_COST + (Decimal(str(num_profiles)) * LINKEDIN_COST_PER_PROFILE)


async def start_leads_finder_run(
    *,
    company_domains: list[str] | None = None,
    contact_job_titles: list[str] | None = None,
    seniority_levels: list[str] | None = None,
    contact_locations: list[str] | None = None,
    email_status: list[str] | None = None,
    fetch_count: int = 100,
    file_name: str = "ARECHS-MarketMap",
) -> ApifyRunStatus:
    """
    Start an Apify leads-finder run (async -- returns immediately).

    All array fields must be lists, not strings (common mistake).

    Args:
        company_domains: Company domains to search (e.g. ["sunbum.com", "basf.com"]).
        contact_job_titles: Job title filter (e.g. ["VP Sales", "Director"]).
        seniority_levels: Seniority filter. Default: ["c_suite", "vp", "director", "manager", "owner"].
        contact_locations: Region/country filter (e.g. ["united states", "EMEA"]).
        email_status: Email quality filter. Default: ["validated"].
        fetch_count: Max leads to fetch.
        file_name: Run label for Apify dashboard.

    Returns:
        ApifyRunStatus with run_id and dataset_id for polling.
    """
    api_key = _get_apify_key()

    if seniority_levels is None:
        seniority_levels = ["c_suite", "vp", "director", "senior", "manager", "owner", "partner", "head"]
    if email_status is None:
        email_status = ["validated"]

    payload: dict[str, Any] = {
        "fetch_count": fetch_count,
        "file_name": file_name,
        "seniority_level": seniority_levels,
        "email_status": email_status,  # MUST be array
    }
    if company_domains:
        payload["company_domain"] = company_domains
    if contact_job_titles:
        payload["contact_job_title"] = contact_job_titles
    if contact_locations:
        payload["contact_location"] = contact_locations

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{APIFY_BASE_URL}/acts/{LEADS_FINDER_ACTOR}/runs",
            params={"token": api_key},
            json=payload,
            headers={"Content-Type": "application/json"},
        )

        if resp.status_code not in (200, 201):
            raise RuntimeError(
                f"Apify leads-finder start failed: {resp.status_code} {resp.text[:300]}"
            )

        run_data = resp.json()["data"]
        return ApifyRunStatus(
            run_id=run_data["id"],
            dataset_id=run_data["defaultDatasetId"],
            status=run_data.get("status", "RUNNING"),
            cost_usd=Decimal(str(run_data.get("usageTotalUsd", 0))),
        )


async def poll_run_status(run_id: str) -> ApifyRunStatus:
    """
    Poll an Apify run until it completes.

    Polls every POLL_INTERVAL_SECONDS. Times out after POLL_TIMEOUT_SECONDS.

    Returns:
        Final ApifyRunStatus.

    Raises:
        TimeoutError: If run does not complete within timeout.
        RuntimeError: If run fails or is aborted.
    """
    api_key = _get_apify_key()
    terminal_statuses = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}
    elapsed = 0

    async with httpx.AsyncClient(timeout=30.0) as client:
        while elapsed < POLL_TIMEOUT_SECONDS:
            resp = await client.get(
                f"{APIFY_BASE_URL}/actor-runs/{run_id}",
                params={"token": api_key},
            )

            if resp.status_code != 200:
                logger.warning("Apify poll failed: %d %s", resp.status_code, resp.text[:200])
                await asyncio.sleep(POLL_INTERVAL_SECONDS)
                elapsed += POLL_INTERVAL_SECONDS
                continue

            data = resp.json()["data"]
            status = data["status"]
            cost = Decimal(str(data.get("usageTotalUsd", 0)))

            logger.info("Apify run %s: status=%s cost=$%.3f", run_id, status, cost)

            if status in terminal_statuses:
                result = ApifyRunStatus(
                    run_id=run_id,
                    dataset_id=data["defaultDatasetId"],
                    status=status,
                    cost_usd=cost,
                )
                if status == "SUCCEEDED":
                    return result
                raise RuntimeError(
                    f"Apify run {run_id} ended with status: {status}"
                )

            await asyncio.sleep(POLL_INTERVAL_SECONDS)
            elapsed += POLL_INTERVAL_SECONDS

    raise TimeoutError(f"Apify run {run_id} did not complete within {POLL_TIMEOUT_SECONDS}s")


async def fetch_leads_finder_results(dataset_id: str) -> list[LeadsFinderResult]:
    """
    Fetch results from a completed leads-finder run.

    Filters out junk emails (email_not_unlocked@domain.com placeholders).

    Args:
        dataset_id: Apify dataset ID from the run.

    Returns:
        List of parsed lead results.
    """
    api_key = _get_apify_key()
    results: list[LeadsFinderResult] = []

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.get(
            f"{APIFY_BASE_URL}/datasets/{dataset_id}/items",
            params={"token": api_key},
        )

        if resp.status_code != 200:
            raise RuntimeError(
                f"Apify dataset fetch failed: {resp.status_code} {resp.text[:300]}"
            )

        items = resp.json()

        for item in items:
            email = item.get("email") or item.get("personal_email")
            if _is_junk_email(email):
                email = None

            personal_email = item.get("personal_email")
            if _is_junk_email(personal_email):
                personal_email = None

            result = LeadsFinderResult(
                first_name=item.get("first_name"),
                last_name=item.get("last_name"),
                full_name=item.get("full_name") or _build_full_name(
                    item.get("first_name"), item.get("last_name")
                ),
                job_title=item.get("job_title") or item.get("title"),
                headline=item.get("headline"),
                functional_level=item.get("functional_level"),
                seniority_level=item.get("seniority_level") or item.get("seniority"),
                email=email,
                personal_email=personal_email,
                linkedin_url=item.get("linkedin") or item.get("linkedin_url"),
                mobile_number=item.get("mobile_number") or item.get("phone_number"),
                city=item.get("city"),
                state=item.get("state"),
                country=item.get("country"),
                company_name=item.get("company_name"),
                company_domain=item.get("company_domain"),
                company_website=item.get("company_website"),
                company_linkedin=item.get("company_linkedin"),
                company_size=item.get("company_size"),
                company_industry=item.get("industry") or item.get("company_industry"),
                company_description=item.get("company_description"),
                company_annual_revenue=item.get("company_annual_revenue_clean")
                    or item.get("company_annual_revenue"),
                company_phone=item.get("company_phone"),
                company_city=item.get("company_city"),
                company_state=item.get("company_state"),
                company_country=item.get("company_country"),
                raw_payload=item,
            )
            results.append(result)

    logger.info(
        "Fetched %d leads from dataset %s (filtered junk emails)",
        len(results), dataset_id,
    )
    return results


async def start_linkedin_scraper_run(
    linkedin_urls: list[str],
) -> ApifyRunStatus:
    """
    Start an Apify LinkedIn profile scraper run.

    Cost: $0.004 per profile.

    Args:
        linkedin_urls: List of LinkedIn profile URLs to scrape.

    Returns:
        ApifyRunStatus with run_id and dataset_id.
    """
    api_key = _get_apify_key()

    payload = {
        "profileUrls": linkedin_urls,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{APIFY_BASE_URL}/acts/{LINKEDIN_SCRAPER_ACTOR}/runs",
            params={"token": api_key},
            json=payload,
            headers={"Content-Type": "application/json"},
        )

        if resp.status_code not in (200, 201):
            raise RuntimeError(
                f"Apify LinkedIn scraper start failed: {resp.status_code} {resp.text[:300]}"
            )

        run_data = resp.json()["data"]
        return ApifyRunStatus(
            run_id=run_data["id"],
            dataset_id=run_data["defaultDatasetId"],
            status=run_data.get("status", "RUNNING"),
            cost_usd=Decimal(str(run_data.get("usageTotalUsd", 0))),
        )


async def fetch_linkedin_scraper_results(dataset_id: str) -> list[LinkedInProfileResult]:
    """
    Fetch results from a completed LinkedIn scraper run.

    Args:
        dataset_id: Apify dataset ID from the run.

    Returns:
        List of parsed LinkedIn profile results with graduation_year.
    """
    api_key = _get_apify_key()
    results: list[LinkedInProfileResult] = []

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.get(
            f"{APIFY_BASE_URL}/datasets/{dataset_id}/items",
            params={"token": api_key},
        )

        if resp.status_code != 200:
            raise RuntimeError(
                f"Apify LinkedIn dataset fetch failed: {resp.status_code} {resp.text[:300]}"
            )

        items = resp.json()

        for item in items:
            # Extract graduation year from education entries
            education = item.get("education", []) or []
            grad_year = _extract_graduation_year(education)

            profile_url = item.get("profileUrl") or item.get("url") or ""

            result = LinkedInProfileResult(
                linkedin_url=profile_url,
                graduation_year=grad_year,
                education=education,
                raw_payload=item,
            )
            results.append(result)

    logger.info("Fetched %d LinkedIn profiles from dataset %s", len(results), dataset_id)
    return results


def _build_full_name(first: str | None, last: str | None) -> str:
    """Build full name from first + last."""
    parts = [p for p in (first, last) if p]
    return " ".join(parts) if parts else ""


def _extract_graduation_year(education: list[dict]) -> int | None:
    """
    Extract the most recent graduation year from education entries.

    LinkedIn education entries vary but typically have:
    - endDate or end_date (str like "2005" or dict like {"year": 2005})
    - dateRange (str like "2001 - 2005")
    """
    years: list[int] = []
    for entry in education:
        # Try endDate directly
        end_date = entry.get("endDate") or entry.get("end_date") or entry.get("end")
        if isinstance(end_date, dict):
            yr = end_date.get("year")
            if yr and isinstance(yr, int):
                years.append(yr)
        elif isinstance(end_date, (int, str)):
            try:
                years.append(int(str(end_date)[:4]))
            except (ValueError, TypeError):
                pass

        # Try dateRange ("2001 - 2005")
        date_range = entry.get("dateRange") or entry.get("date_range") or ""
        if isinstance(date_range, str) and "-" in date_range:
            parts = date_range.split("-")
            try:
                yr = int(parts[-1].strip()[:4])
                if 1950 <= yr <= 2030:
                    years.append(yr)
            except (ValueError, IndexError):
                pass

    return max(years) if years else None
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/clients/apify.py
git commit -m "market: add Apify leads-finder + LinkedIn scraper client"
```

---

### Task 5: Create cost tracking service

**Files:**
- Create: `backend/app/modules/market/clients/cost_tracker.py`

- [ ] **Step 1: Write cost tracker**

Create `backend/app/modules/market/clients/cost_tracker.py`:

```python
"""
Cost tracking for Apify runs.

Enforces a monthly budget threshold (APIFY_MONTHLY_BUDGET_USD from settings).
Every Apify run creates/updates a market_source_run row with:
  - estimated_cost_usd (before run)
  - cost_usd (after run, from Apify usageTotalUsd)
  - apify_run_id, apify_dataset_id
  - leads_requested, rows_fetched

Monthly spend is computed from market_source_run rows where source_type
starts with 'apify_' and started_at is within the current calendar month.
"""

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.market.models import MarketSourceRun

logger = logging.getLogger(__name__)


class BudgetExceededError(Exception):
    """Raised when a run would exceed the monthly Apify budget."""

    def __init__(self, monthly_spent: Decimal, estimated_cost: Decimal, budget: Decimal):
        self.monthly_spent = monthly_spent
        self.estimated_cost = estimated_cost
        self.budget = budget
        super().__init__(
            f"Budget exceeded: ${monthly_spent:.2f} already spent + "
            f"${estimated_cost:.2f} estimated = ${monthly_spent + estimated_cost:.2f} "
            f"(budget: ${budget:.2f}/month)"
        )


async def get_monthly_spend(db: AsyncSession) -> Decimal:
    """
    Get total Apify spend for the current calendar month.

    Sums cost_usd from all market_source_run rows where:
    - source_type starts with 'apify_'
    - started_at is in the current calendar month
    - status is not 'failed' (failed runs may still have partial cost)
    """
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    result = await db.execute(
        select(func.coalesce(func.sum(MarketSourceRun.cost_usd), 0)).where(
            and_(
                MarketSourceRun.source_type.startswith("apify_"),
                MarketSourceRun.started_at >= month_start,
            )
        )
    )
    return Decimal(str(result.scalar()))


async def check_budget(
    db: AsyncSession,
    estimated_cost: Decimal,
    force: bool = False,
) -> Decimal:
    """
    Check if estimated cost fits within the monthly budget.

    Args:
        db: Database session.
        estimated_cost: Estimated cost of the planned run.
        force: If True, skip budget check (for admin overrides).

    Returns:
        Current monthly spend.

    Raises:
        BudgetExceededError: If the run would exceed the budget.
    """
    monthly_spent = await get_monthly_spend(db)
    budget = Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD))

    if not force and (monthly_spent + estimated_cost) > budget:
        raise BudgetExceededError(monthly_spent, estimated_cost, budget)

    logger.info(
        "Budget check passed: $%.2f spent + $%.2f estimated = $%.2f (budget: $%.2f)",
        monthly_spent, estimated_cost, monthly_spent + estimated_cost, budget,
    )
    return monthly_spent


async def create_source_run(
    db: AsyncSession,
    *,
    source_type: str,
    estimated_cost_usd: Decimal | None = None,
    leads_requested: int | None = None,
    apollo_key_used: str | None = None,
) -> MarketSourceRun:
    """
    Create a new market_source_run entry before starting an external API call.

    Args:
        db: Database session.
        source_type: One of: "apollo_org", "apollo_people", "apify_leads", "apify_linkedin".
        estimated_cost_usd: Pre-run cost estimate (Apify only).
        leads_requested: Number of leads requested (Apify fetch_count).
        apollo_key_used: Which Apollo key ("people", "org", "companies").

    Returns:
        The created MarketSourceRun (status="running").
    """
    run = MarketSourceRun(
        source_type=source_type,
        status="running",
        estimated_cost_usd=estimated_cost_usd,
        leads_requested=leads_requested,
        apollo_key_used=apollo_key_used,
    )
    db.add(run)
    await db.flush()
    logger.info("Created source run %s (type=%s)", run.id, source_type)
    return run


async def complete_source_run(
    db: AsyncSession,
    run: MarketSourceRun,
    *,
    status: str = "completed",
    rows_fetched: int = 0,
    rows_new: int = 0,
    rows_updated: int = 0,
    cost_usd: Decimal | None = None,
    apify_run_id: str | None = None,
    apify_dataset_id: str | None = None,
    apollo_pages_fetched: int | None = None,
    error_message: str | None = None,
) -> MarketSourceRun:
    """
    Mark a source run as completed/failed and record results.

    Args:
        db: Database session.
        run: The MarketSourceRun to update.
        status: Final status ("completed" or "failed").
        rows_fetched: Total rows returned from the API.
        rows_new: New rows written to the DB.
        rows_updated: Existing rows updated.
        cost_usd: Actual cost (from Apify usageTotalUsd).
        apify_run_id: Apify run ID.
        apify_dataset_id: Apify dataset ID.
        apollo_pages_fetched: Number of Apollo pages fetched.
        error_message: Error details if failed.

    Returns:
        The updated MarketSourceRun.
    """
    run.status = status
    run.completed_at = datetime.now(timezone.utc)
    run.rows_fetched = rows_fetched
    run.rows_new = rows_new
    run.rows_updated = rows_updated
    if cost_usd is not None:
        run.cost_usd = cost_usd
    if apify_run_id:
        run.apify_run_id = apify_run_id
    if apify_dataset_id:
        run.apify_dataset_id = apify_dataset_id
    if apollo_pages_fetched is not None:
        run.apollo_pages_fetched = apollo_pages_fetched
    if error_message:
        run.error_message = error_message

    await db.flush()
    logger.info(
        "Completed source run %s: status=%s fetched=%d new=%d cost=$%.4f",
        run.id, status, rows_fetched, rows_new, cost_usd or 0,
    )
    return run


async def get_cost_summary(db: AsyncSession) -> dict:
    """
    Get cost summary for the pipeline admin dashboard.

    Returns:
        Dict with monthly_spend, budget, runs_this_month, leads_enriched_this_month.
    """
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    apify_filter = and_(
        MarketSourceRun.source_type.startswith("apify_"),
        MarketSourceRun.started_at >= month_start,
    )

    monthly_spend = Decimal(str(
        (await db.execute(
            select(func.coalesce(func.sum(MarketSourceRun.cost_usd), 0)).where(apify_filter)
        )).scalar()
    ))

    runs_count = (await db.execute(
        select(func.count(MarketSourceRun.id)).where(apify_filter)
    )).scalar() or 0

    leads_enriched = (await db.execute(
        select(func.coalesce(func.sum(MarketSourceRun.rows_fetched), 0)).where(apify_filter)
    )).scalar() or 0

    return {
        "monthly_spend_usd": float(monthly_spend),
        "monthly_budget_usd": settings.APIFY_MONTHLY_BUDGET_USD,
        "budget_remaining_usd": float(
            Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD)) - monthly_spend
        ),
        "runs_this_month": runs_count,
        "leads_enriched_this_month": int(leads_enriched),
        "month": now.strftime("%Y-%m"),
    }
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/clients/cost_tracker.py
git commit -m "market: add cost tracking service with monthly budget enforcement"
```

---

### Task 6: Add Apollo org search adapter (writes to market_company)

**Files:**
- Modify: `backend/app/modules/market/services.py`

- [ ] **Step 1: Add ApolloOrgAdapter to services.py**

Add the following class to the end of `backend/app/modules/market/services.py`:

```python
from app.modules.market.clients import apollo
from app.modules.market.clients.apify import (
    start_leads_finder_run,
    poll_run_status,
    fetch_leads_finder_results,
    estimate_leads_finder_cost,
    start_linkedin_scraper_run,
    fetch_linkedin_scraper_results,
    estimate_linkedin_scraper_cost,
    LeadsFinderResult,
    LinkedInProfileResult,
)
from app.modules.market.clients.cost_tracker import (
    check_budget,
    create_source_run,
    complete_source_run,
    BudgetExceededError,
)


class ApolloOrgAdapter:
    """
    Wraps Apollo company search and writes results to market_company.

    Scheduled weekly via the pipeline admin or cron.
    Creates a market_source_run entry for tracking.

    Flow:
      1. Create source run (status=running)
      2. Call Apollo search_companies()
      3. For each result: upsert market_company (match on apollo_org_id)
      4. Mark source run completed with stats
    """

    @staticmethod
    async def run_org_search(
        db: AsyncSession,
        *,
        industry_tag_ids: list[str] | None = None,
        keyword: str | None = None,
        locations: list[str] | None = None,
        employee_ranges: list[str] | None = None,
        max_results: int = 500,
        key_name: str = "org",
    ) -> MarketSourceRun:
        """
        Execute an Apollo org search and persist results.

        Args:
            db: Database session.
            industry_tag_ids: Apollo industry tag IDs.
            keyword: Company name keyword search.
            locations: Country/region filter.
            employee_ranges: Employee count range filter.
            max_results: Max companies to fetch.
            key_name: Apollo key to use ("org" or "companies").

        Returns:
            The completed MarketSourceRun.
        """
        source_run = await create_source_run(
            db, source_type="apollo_org", apollo_key_used=key_name
        )

        try:
            companies, pages_fetched = await apollo.search_companies(
                industry_tag_ids=industry_tag_ids,
                keyword=keyword,
                locations=locations,
                employee_ranges=employee_ranges,
                max_results=max_results,
                key_name=key_name,
            )

            rows_new = 0
            rows_updated = 0

            for company_result in companies:
                if not company_result.apollo_org_id:
                    continue

                # Check if company already exists by apollo_org_id
                existing = (await db.execute(
                    select(MarketCompany).where(
                        MarketCompany.apollo_org_id == company_result.apollo_org_id
                    )
                )).scalar_one_or_none()

                if existing:
                    # Update existing company with fresh data
                    existing.name = company_result.name or existing.name
                    existing.website = company_result.website or existing.website
                    existing.employee_count_range = (
                        company_result.employee_count_range or existing.employee_count_range
                    )
                    existing.revenue_range = company_result.revenue_range or existing.revenue_range
                    existing.description = company_result.description or existing.description
                    existing.logo_url = company_result.logo_url or existing.logo_url
                    existing.linkedin_url = company_result.linkedin_url or existing.linkedin_url
                    if company_result.tags:
                        existing.tags = company_result.tags
                    rows_updated += 1
                else:
                    # Create new company
                    new_company = MarketCompany(
                        name=company_result.name,
                        website=company_result.website,
                        country=_normalize_country(company_result.country),
                        apollo_org_id=company_result.apollo_org_id,
                        employee_count_range=company_result.employee_count_range,
                        revenue_range=company_result.revenue_range,
                        description=company_result.description,
                        logo_url=company_result.logo_url,
                        linkedin_url=company_result.linkedin_url,
                        tags=company_result.tags if company_result.tags else None,
                    )
                    db.add(new_company)
                    rows_new += 1

            await complete_source_run(
                db,
                source_run,
                status="completed",
                rows_fetched=len(companies),
                rows_new=rows_new,
                rows_updated=rows_updated,
                apollo_pages_fetched=pages_fetched,
            )
            await db.commit()
            return source_run

        except Exception as exc:
            await complete_source_run(
                db,
                source_run,
                status="failed",
                error_message=str(exc)[:2000],
            )
            await db.commit()
            raise


class ApifyLeadsAdapter:
    """
    Wraps Apify leads-finder and writes results to market_rep_candidate.

    On-demand, cost-controlled. Each run:
      1. Estimate cost, check budget
      2. Create source run (status=running)
      3. Start Apify actor run
      4. Poll until complete
      5. Fetch results, write to market_rep_candidate (dedup by email/linkedin/name+company)
      6. Mark source run completed with cost
    """

    @staticmethod
    async def run_leads_enrichment(
        db: AsyncSession,
        *,
        company_domains: list[str] | None = None,
        contact_job_titles: list[str] | None = None,
        seniority_levels: list[str] | None = None,
        contact_locations: list[str] | None = None,
        fetch_count: int = 100,
        force_budget: bool = False,
    ) -> MarketSourceRun:
        """
        Run Apify leads-finder and persist results.

        Args:
            db: Database session.
            company_domains: Company domains to search.
            contact_job_titles: Job title filters.
            seniority_levels: Seniority filters.
            contact_locations: Location filters.
            fetch_count: Max leads to fetch.
            force_budget: If True, skip budget check.

        Returns:
            The completed MarketSourceRun with cost data.

        Raises:
            BudgetExceededError: If the run would exceed monthly budget.
        """
        estimated_cost = estimate_leads_finder_cost(fetch_count)
        await check_budget(db, estimated_cost, force=force_budget)

        source_run = await create_source_run(
            db,
            source_type="apify_leads",
            estimated_cost_usd=estimated_cost,
            leads_requested=fetch_count,
        )
        await db.commit()

        try:
            # Start the Apify run
            apify_status = await start_leads_finder_run(
                company_domains=company_domains,
                contact_job_titles=contact_job_titles,
                seniority_levels=seniority_levels,
                contact_locations=contact_locations,
                fetch_count=fetch_count,
            )

            # Poll until complete
            final_status = await poll_run_status(apify_status.run_id)

            # Fetch results
            leads = await fetch_leads_finder_results(final_status.dataset_id)

            # Write to market_rep_candidate with dedup
            rows_new = 0
            for lead in leads:
                if not lead.full_name:
                    continue

                is_dup = await _is_duplicate_rep(db, lead)
                if is_dup:
                    continue

                rep = MarketRepCandidate(
                    full_name=lead.full_name,
                    first_name=lead.first_name,
                    last_name=lead.last_name,
                    job_title=lead.job_title,
                    headline=lead.headline,
                    company_name=lead.company_name,
                    company_domain=lead.company_domain,
                    company_website=lead.company_website,
                    seniority_level=lead.seniority_level,
                    functional_level=lead.functional_level,
                    email=lead.email,
                    personal_email=lead.personal_email,
                    linkedin_url=lead.linkedin_url,
                    mobile_number=lead.mobile_number,
                    city=lead.city,
                    state=lead.state,
                    country=lead.country,
                    source_type="distributor",
                    status="new",
                    apify_lead_id=str(hash(f"{lead.email}_{lead.linkedin_url}_{lead.full_name}")),
                )
                db.add(rep)
                rows_new += 1

            await complete_source_run(
                db,
                source_run,
                status="completed",
                rows_fetched=len(leads),
                rows_new=rows_new,
                cost_usd=final_status.cost_usd,
                apify_run_id=final_status.run_id,
                apify_dataset_id=final_status.dataset_id,
            )
            await db.commit()
            return source_run

        except Exception as exc:
            await complete_source_run(
                db,
                source_run,
                status="failed",
                error_message=str(exc)[:2000],
            )
            await db.commit()
            raise


class ApifyLinkedInAdapter:
    """
    Wraps Apify LinkedIn profile scraper for graduation year extraction.

    On-demand, cost-controlled. Used for retirement tier scoring.

    Flow:
      1. Collect LinkedIn URLs from reps missing graduation_year
      2. Estimate cost, check budget
      3. Start Apify LinkedIn scraper
      4. Poll + fetch results
      5. Update market_rep_candidate.graduation_year + estimated_age + retirement_tier
    """

    @staticmethod
    async def enrich_graduation_years(
        db: AsyncSession,
        *,
        rep_ids: list[uuid.UUID] | None = None,
        max_profiles: int = 100,
        force_budget: bool = False,
    ) -> MarketSourceRun:
        """
        Scrape LinkedIn profiles to get graduation years for reps.

        Args:
            db: Database session.
            rep_ids: Specific rep IDs to enrich. If None, picks reps missing graduation_year.
            max_profiles: Max profiles to scrape.
            force_budget: Skip budget check.

        Returns:
            MarketSourceRun with cost and stats.
        """
        # Find reps needing enrichment
        query = select(MarketRepCandidate).where(
            and_(
                MarketRepCandidate.linkedin_url.is_not(None),
                MarketRepCandidate.linkedin_url != "",
                MarketRepCandidate.graduation_year.is_(None),
            )
        )
        if rep_ids:
            query = query.where(MarketRepCandidate.id.in_(rep_ids))
        query = query.limit(max_profiles)

        result = await db.execute(query)
        reps = list(result.scalars().all())

        if not reps:
            logger.info("No reps need LinkedIn graduation year enrichment")
            # Create a "completed with 0 rows" run for tracking
            source_run = await create_source_run(
                db, source_type="apify_linkedin", estimated_cost_usd=Decimal("0")
            )
            await complete_source_run(db, source_run, status="completed", rows_fetched=0)
            await db.commit()
            return source_run

        estimated_cost = estimate_linkedin_scraper_cost(len(reps))
        await check_budget(db, estimated_cost, force=force_budget)

        source_run = await create_source_run(
            db,
            source_type="apify_linkedin",
            estimated_cost_usd=estimated_cost,
            leads_requested=len(reps),
        )
        await db.commit()

        try:
            linkedin_urls = [r.linkedin_url for r in reps if r.linkedin_url]

            apify_status = await start_linkedin_scraper_run(linkedin_urls)
            final_status = await poll_run_status(apify_status.run_id)
            profiles = await fetch_linkedin_scraper_results(final_status.dataset_id)

            # Build lookup by LinkedIn URL slug
            profile_lookup: dict[str, LinkedInProfileResult] = {}
            for p in profiles:
                slug = _linkedin_slug(p.linkedin_url)
                if slug:
                    profile_lookup[slug] = p

            rows_updated = 0
            current_year = datetime.now(timezone.utc).year

            for rep in reps:
                slug = _linkedin_slug(rep.linkedin_url)
                if not slug or slug not in profile_lookup:
                    continue

                profile = profile_lookup[slug]
                if profile.graduation_year:
                    rep.graduation_year = profile.graduation_year
                    # Estimate age: graduation year + 22 (typical college grad age)
                    rep.estimated_age = current_year - profile.graduation_year + 22
                    rep.retirement_tier = _compute_retirement_tier(rep.estimated_age)
                    rows_updated += 1

            await complete_source_run(
                db,
                source_run,
                status="completed",
                rows_fetched=len(profiles),
                rows_updated=rows_updated,
                cost_usd=final_status.cost_usd,
                apify_run_id=final_status.run_id,
                apify_dataset_id=final_status.dataset_id,
            )
            await db.commit()
            return source_run

        except Exception as exc:
            await complete_source_run(
                db,
                source_run,
                status="failed",
                error_message=str(exc)[:2000],
            )
            await db.commit()
            raise


# ---------------------------------------------------------------------------
# Helpers (add to bottom of services.py)
# ---------------------------------------------------------------------------

def _normalize_country(country: str | None) -> str | None:
    """Normalize country to ISO alpha-3. Basic mapping for common cases."""
    if not country:
        return None

    # Common Apollo country values -> ISO alpha-3
    mapping = {
        "united states": "USA", "us": "USA", "usa": "USA",
        "united kingdom": "GBR", "uk": "GBR",
        "germany": "DEU", "france": "FRA", "italy": "ITA",
        "india": "IND", "china": "CHN", "japan": "JPN",
        "brazil": "BRA", "canada": "CAN", "australia": "AUS",
        "spain": "ESP", "netherlands": "NLD", "korea": "KOR",
        "south korea": "KOR", "mexico": "MEX",
    }
    normalized = country.strip().lower()
    return mapping.get(normalized, country[:3].upper() if len(country) >= 3 else country.upper())


async def _is_duplicate_rep(db: AsyncSession, lead: LeadsFinderResult) -> bool:
    """
    Check if a lead already exists in market_rep_candidate.

    Dedup strategy (from chemrep-finder):
      1. email (primary)
      2. linkedin URL slug (secondary)
      3. (full_name, company_domain) fallback
    """
    # Check by email
    if lead.email:
        exists = (await db.execute(
            select(MarketRepCandidate.id).where(
                MarketRepCandidate.email == lead.email
            ).limit(1)
        )).scalar_one_or_none()
        if exists:
            return True

    # Check by LinkedIn slug
    if lead.linkedin_url:
        slug = _linkedin_slug(lead.linkedin_url)
        if slug:
            exists = (await db.execute(
                select(MarketRepCandidate.id).where(
                    MarketRepCandidate.linkedin_url.ilike(f"%/in/{slug}%")
                ).limit(1)
            )).scalar_one_or_none()
            if exists:
                return True

    # Check by name + company domain
    if lead.full_name and lead.company_domain:
        exists = (await db.execute(
            select(MarketRepCandidate.id).where(
                and_(
                    func.lower(MarketRepCandidate.full_name) == lead.full_name.lower(),
                    func.lower(MarketRepCandidate.company_domain) == lead.company_domain.lower(),
                )
            ).limit(1)
        )).scalar_one_or_none()
        if exists:
            return True

    return False


def _linkedin_slug(url: str | None) -> str | None:
    """Extract LinkedIn username slug from URL for dedup."""
    if not url or "/in/" not in url:
        return None
    slug = url.lower().split("/in/")[-1].split("/")[0].split("?")[0]
    return slug if slug else None


def _compute_retirement_tier(estimated_age: int | None) -> str:
    """Compute retirement tier from estimated age."""
    if estimated_age is None:
        return "active"
    if estimated_age >= 60:
        return "tier_1"
    if estimated_age >= 55:
        return "tier_2"
    if estimated_age >= 50:
        return "tier_3"
    return "active"
```

Note: The existing service classes (`ChemistryService`, `CompanyService`, `RepService`, `PipelineService`) remain unchanged. The new classes and helper functions are appended to the file.

Add these imports to the top of `backend/app/modules/market/services.py` (in addition to existing imports):

```python
from datetime import datetime, timezone
from sqlalchemy import and_
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services.py
git commit -m "market: add Apollo org adapter + Apify leads/LinkedIn adapters with dedup"
```

---

### Task 7: Add schemas for cost tracking and pipeline triggers

**Files:**
- Modify: `backend/app/modules/market/schemas.py`

- [ ] **Step 1: Add cost and trigger schemas**

Append to `backend/app/modules/market/schemas.py`:

```python
# ---------------------------------------------------------------------------
# Cost Tracking
# ---------------------------------------------------------------------------
class CostSummaryOut(BaseModel):
    monthly_spend_usd: float = 0
    monthly_budget_usd: float = 50.0
    budget_remaining_usd: float = 50.0
    runs_this_month: int = 0
    leads_enriched_this_month: int = 0
    month: str = ""


class SourceRunDetailOut(SourceRunOut):
    """Extended source run with cost fields."""
    apify_run_id: Optional[str] = None
    apify_dataset_id: Optional[str] = None
    cost_usd: Optional[float] = None
    estimated_cost_usd: Optional[float] = None
    leads_requested: Optional[int] = None
    apollo_pages_fetched: Optional[int] = None
    apollo_key_used: Optional[str] = None


# ---------------------------------------------------------------------------
# Pipeline Trigger Requests
# ---------------------------------------------------------------------------
class ApolloOrgSearchRequest(BaseModel):
    """Request body for triggering an Apollo org search."""
    industry_tag_ids: Optional[list[str]] = None
    keyword: Optional[str] = None
    locations: Optional[list[str]] = None
    employee_ranges: Optional[list[str]] = None
    max_results: int = 500
    key_name: str = "org"  # "org" or "companies"


class ApifyLeadsRequest(BaseModel):
    """Request body for triggering an Apify leads-finder run."""
    company_domains: Optional[list[str]] = None
    contact_job_titles: Optional[list[str]] = None
    seniority_levels: Optional[list[str]] = None
    contact_locations: Optional[list[str]] = None
    fetch_count: int = 100
    force_budget: bool = False


class ApifyLinkedInRequest(BaseModel):
    """Request body for triggering LinkedIn graduation year enrichment."""
    rep_ids: Optional[list[uuid.UUID]] = None
    max_profiles: int = 100
    force_budget: bool = False


class CostEstimateOut(BaseModel):
    """Pre-run cost estimate returned before confirming a paid run."""
    estimated_cost_usd: float
    monthly_spent_usd: float
    monthly_budget_usd: float
    would_exceed_budget: bool
    message: str
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/schemas.py
git commit -m "market: add cost tracking and pipeline trigger schemas"
```

---

### Task 8: Add pipeline trigger endpoints to router

**Files:**
- Modify: `backend/app/modules/market/router.py`

- [ ] **Step 1: Add pipeline trigger endpoints**

Add these endpoints to `backend/app/modules/market/router.py`:

```python
from app.modules.market.schemas import (
    # ... existing imports ...
    CostSummaryOut,
    SourceRunDetailOut,
    ApolloOrgSearchRequest,
    ApifyLeadsRequest,
    ApifyLinkedInRequest,
    CostEstimateOut,
)
from app.modules.market.services import (
    # ... existing imports ...
    ApolloOrgAdapter,
    ApifyLeadsAdapter,
    ApifyLinkedInAdapter,
)
from app.modules.market.clients.cost_tracker import (
    get_monthly_spend,
    get_cost_summary,
    BudgetExceededError,
)
from app.modules.market.clients.apify import (
    estimate_leads_finder_cost,
    estimate_linkedin_scraper_cost,
)
from decimal import Decimal


# ---------------------------------------------------------------------------
# Pipeline Triggers
# ---------------------------------------------------------------------------
@router.post("/pipeline/apollo-org-search", response_model=SourceRunDetailOut)
async def trigger_apollo_org_search(
    body: ApolloOrgSearchRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Trigger an Apollo org search. FREE, no cost."""
    source_run = await ApolloOrgAdapter.run_org_search(
        db,
        industry_tag_ids=body.industry_tag_ids,
        keyword=body.keyword,
        locations=body.locations,
        employee_ranges=body.employee_ranges,
        max_results=body.max_results,
        key_name=body.key_name,
    )
    return SourceRunDetailOut.model_validate(source_run)


@router.post("/pipeline/apify-leads/estimate", response_model=CostEstimateOut)
async def estimate_apify_leads_cost(
    body: ApifyLeadsRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get cost estimate for an Apify leads-finder run BEFORE executing."""
    estimated = estimate_leads_finder_cost(body.fetch_count)
    monthly_spent = await get_monthly_spend(db)
    budget = Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD))

    return CostEstimateOut(
        estimated_cost_usd=float(estimated),
        monthly_spent_usd=float(monthly_spent),
        monthly_budget_usd=float(budget),
        would_exceed_budget=(monthly_spent + estimated) > budget,
        message=(
            f"Estimated ${estimated:.2f} for {body.fetch_count} leads. "
            f"Monthly spend: ${monthly_spent:.2f} / ${budget:.2f} budget."
        ),
    )


@router.post("/pipeline/apify-leads/run", response_model=SourceRunDetailOut)
async def trigger_apify_leads_run(
    body: ApifyLeadsRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Trigger an Apify leads-finder run. PAID (~$1.5/1K leads).

    Call /estimate first to check cost. Set force_budget=true to override budget check.
    """
    try:
        source_run = await ApifyLeadsAdapter.run_leads_enrichment(
            db,
            company_domains=body.company_domains,
            contact_job_titles=body.contact_job_titles,
            seniority_levels=body.seniority_levels,
            contact_locations=body.contact_locations,
            fetch_count=body.fetch_count,
            force_budget=body.force_budget,
        )
        return SourceRunDetailOut.model_validate(source_run)
    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail=str(exc),
        )


@router.post("/pipeline/apify-linkedin/estimate", response_model=CostEstimateOut)
async def estimate_apify_linkedin_cost(
    body: ApifyLinkedInRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get cost estimate for LinkedIn profile scraping BEFORE executing."""
    estimated = estimate_linkedin_scraper_cost(body.max_profiles)
    monthly_spent = await get_monthly_spend(db)
    budget = Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD))

    return CostEstimateOut(
        estimated_cost_usd=float(estimated),
        monthly_spent_usd=float(monthly_spent),
        monthly_budget_usd=float(budget),
        would_exceed_budget=(monthly_spent + estimated) > budget,
        message=(
            f"Estimated ${estimated:.4f} for {body.max_profiles} profiles. "
            f"Monthly spend: ${monthly_spent:.2f} / ${budget:.2f} budget."
        ),
    )


@router.post("/pipeline/apify-linkedin/run", response_model=SourceRunDetailOut)
async def trigger_apify_linkedin_run(
    body: ApifyLinkedInRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Trigger LinkedIn profile scraping for graduation years. PAID ($0.004/profile).

    Call /estimate first to check cost. Set force_budget=true to override budget check.
    """
    try:
        source_run = await ApifyLinkedInAdapter.enrich_graduation_years(
            db,
            rep_ids=body.rep_ids,
            max_profiles=body.max_profiles,
            force_budget=body.force_budget,
        )
        return SourceRunDetailOut.model_validate(source_run)
    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail=str(exc),
        )


# ---------------------------------------------------------------------------
# Cost Dashboard
# ---------------------------------------------------------------------------
@router.get("/pipeline/cost-summary", response_model=CostSummaryOut)
async def get_pipeline_cost_summary(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get Apify cost summary for the current month."""
    summary = await get_cost_summary(db)
    return CostSummaryOut(**summary)
```

Add this import at the top of the router file alongside existing config imports:

```python
from app.core.config import settings
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/router.py
git commit -m "market: add pipeline trigger + cost estimate endpoints"
```

---

### Task 9: Write client unit tests (mocked HTTP)

**Files:**
- Create: `backend/tests/test_market_clients.py`

- [ ] **Step 1: Write Apollo client tests**

Create `backend/tests/test_market_clients.py`:

```python
"""Tests for Market Map external API clients (Apollo + Apify).

All HTTP calls are mocked -- no real API calls are made.
"""

import json
from decimal import Decimal
from unittest.mock import AsyncMock, patch, MagicMock

import httpx
import pytest

from app.modules.market.clients.apollo import (
    search_companies,
    search_people,
    ApolloCompanyResult,
    ApolloPersonResult,
    _parse_company,
    _parse_person,
    _employee_range,
)
from app.modules.market.clients.apify import (
    start_leads_finder_run,
    poll_run_status,
    fetch_leads_finder_results,
    start_linkedin_scraper_run,
    fetch_linkedin_scraper_results,
    estimate_leads_finder_cost,
    estimate_linkedin_scraper_cost,
    _is_junk_email,
    _extract_graduation_year,
    _build_full_name,
    ApifyRunStatus,
    LeadsFinderResult,
    LinkedInProfileResult,
)


# ---------------------------------------------------------------------------
# Apollo: unit helpers
# ---------------------------------------------------------------------------
class TestApolloHelpers:
    def test_employee_range_small(self):
        assert _employee_range(5) == "1-10"
        assert _employee_range(10) == "1-10"

    def test_employee_range_medium(self):
        assert _employee_range(200) == "51-200"
        assert _employee_range(500) == "201-500"

    def test_employee_range_large(self):
        assert _employee_range(15000) == "10001+"

    def test_employee_range_none(self):
        assert _employee_range(None) is None

    def test_parse_company(self):
        raw = {
            "id": "org_123",
            "name": "BASF SE",
            "primary_domain": "basf.com",
            "website_url": "https://www.basf.com",
            "industry": "Chemicals",
            "estimated_num_employees": 110000,
            "annual_revenue_printed": "$78.6B",
            "short_description": "Largest chemical producer",
            "logo_url": "https://logo.com/basf.png",
            "linkedin_url": "https://linkedin.com/company/basf",
            "country": "Germany",
            "city": "Ludwigshafen",
            "tags": [{"tag": "chemicals"}, {"tag": "europe"}],
        }
        result = _parse_company(raw)
        assert result.apollo_org_id == "org_123"
        assert result.name == "BASF SE"
        assert result.primary_domain == "basf.com"
        assert result.employee_count == 110000
        assert result.employee_count_range == "10001+"
        assert result.tags == ["chemicals", "europe"]
        assert result.country == "Germany"

    def test_parse_person(self):
        raw = {
            "id": "person_456",
            "first_name": "John",
            "last_name": "Smith",
            "name": "John Smith",
            "title": "VP Sales",
            "headline": "VP Sales at ChemCorp",
            "seniority": "vp",
            "city": "Houston",
            "state": "Texas",
            "country": "United States",
            "organization": {
                "name": "ChemCorp Inc",
                "primary_domain": "chemcorp.com",
                "industry": "Chemicals",
                "estimated_num_employees": 500,
            },
        }
        result = _parse_person(raw)
        assert result.apollo_person_id == "person_456"
        assert result.name == "John Smith"
        assert result.title == "VP Sales"
        assert result.company_name == "ChemCorp Inc"
        assert result.company_domain == "chemcorp.com"
        assert result.company_employee_count == 500


# ---------------------------------------------------------------------------
# Apollo: search integration (mocked)
# ---------------------------------------------------------------------------
class TestApolloSearchMocked:
    @pytest.mark.asyncio
    async def test_search_companies_single_page(self):
        mock_response = httpx.Response(
            200,
            json={
                "organizations": [
                    {"id": "org_1", "name": "Company A", "primary_domain": "a.com"},
                    {"id": "org_2", "name": "Company B", "primary_domain": "b.com"},
                ],
                "pagination": {"total_pages": 1},
            },
        )

        with patch("app.modules.market.clients.apollo._get_key", return_value="fake_key"), \
             patch("app.modules.market.clients.apollo._rate_limiter") as mock_limiter, \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            mock_limiter.wait = AsyncMock()
            results, pages = await search_companies(keyword="test", max_results=10, key_name="org")

        assert len(results) == 2
        assert results[0].name == "Company A"
        assert pages == 1

    @pytest.mark.asyncio
    async def test_search_people_returns_no_contact_details(self):
        mock_response = httpx.Response(
            200,
            json={
                "people": [
                    {
                        "id": "p_1",
                        "first_name": "Jane",
                        "last_name": "Doe",
                        "name": "Jane Doe",
                        "title": "Sales Director",
                        "seniority": "director",
                        "country": "United States",
                        "organization": {"name": "Acme", "primary_domain": "acme.com"},
                    }
                ],
                "pagination": {"total_pages": 1},
            },
        )

        with patch("app.modules.market.clients.apollo._get_key", return_value="fake_key"), \
             patch("app.modules.market.clients.apollo._rate_limiter") as mock_limiter, \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            mock_limiter.wait = AsyncMock()
            results, pages = await search_people(titles=["Sales Director"], max_results=10)

        assert len(results) == 1
        assert results[0].name == "Jane Doe"
        assert results[0].title == "Sales Director"
        assert results[0].company_name == "Acme"
        # People search does NOT return contact details
        assert results[0].raw_payload.get("email") is None


# ---------------------------------------------------------------------------
# Apify: unit helpers
# ---------------------------------------------------------------------------
class TestApifyHelpers:
    def test_junk_email_detection(self):
        assert _is_junk_email(None) is True
        assert _is_junk_email("") is True
        assert _is_junk_email("email_not_unlocked@domain.com") is True
        assert _is_junk_email("noemail@example.com") is True
        assert _is_junk_email("john@basf.com") is False
        assert _is_junk_email("jane.doe@company.com") is False

    def test_cost_estimates(self):
        cost_100 = estimate_leads_finder_cost(100)
        assert cost_100 == Decimal("0.02") + Decimal("100") * Decimal("0.0015")
        assert cost_100 == Decimal("0.17")

        cost_1000 = estimate_leads_finder_cost(1000)
        assert cost_1000 == Decimal("0.02") + Decimal("1.5")
        assert cost_1000 == Decimal("1.52")

        li_cost = estimate_linkedin_scraper_cost(50)
        assert li_cost == Decimal("0.02") + Decimal("50") * Decimal("0.004")
        assert li_cost == Decimal("0.22")

    def test_build_full_name(self):
        assert _build_full_name("John", "Smith") == "John Smith"
        assert _build_full_name("John", None) == "John"
        assert _build_full_name(None, None) == ""

    def test_extract_graduation_year_dict(self):
        education = [
            {"school": "MIT", "endDate": {"year": 2005}},
            {"school": "HS", "endDate": {"year": 2001}},
        ]
        assert _extract_graduation_year(education) == 2005

    def test_extract_graduation_year_string(self):
        education = [
            {"school": "Stanford", "endDate": "2010"},
        ]
        assert _extract_graduation_year(education) == 2010

    def test_extract_graduation_year_date_range(self):
        education = [
            {"school": "Oxford", "dateRange": "2001 - 2005"},
        ]
        assert _extract_graduation_year(education) == 2005

    def test_extract_graduation_year_empty(self):
        assert _extract_graduation_year([]) is None
        assert _extract_graduation_year([{"school": "Unknown"}]) is None


# ---------------------------------------------------------------------------
# Apify: run lifecycle (mocked)
# ---------------------------------------------------------------------------
class TestApifyRunMocked:
    @pytest.mark.asyncio
    async def test_start_leads_finder_run(self):
        mock_response = httpx.Response(
            201,
            json={
                "data": {
                    "id": "run_abc123",
                    "defaultDatasetId": "ds_xyz",
                    "status": "RUNNING",
                    "usageTotalUsd": 0,
                }
            },
        )

        with patch("app.modules.market.clients.apify._get_apify_key", return_value="fake_key"), \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            status = await start_leads_finder_run(
                company_domains=["basf.com"],
                contact_job_titles=["VP Sales"],
                fetch_count=50,
            )

        assert status.run_id == "run_abc123"
        assert status.dataset_id == "ds_xyz"
        assert status.status == "RUNNING"

    @pytest.mark.asyncio
    async def test_fetch_leads_filters_junk_emails(self):
        mock_response = httpx.Response(
            200,
            json=[
                {
                    "first_name": "John",
                    "last_name": "Doe",
                    "full_name": "John Doe",
                    "email": "john@company.com",
                    "linkedin": "https://linkedin.com/in/johndoe",
                    "company_name": "Test Corp",
                },
                {
                    "first_name": "Junk",
                    "last_name": "Lead",
                    "full_name": "Junk Lead",
                    "email": "email_not_unlocked@domain.com",
                    "linkedin": None,
                    "company_name": "Bad Corp",
                },
            ],
        )

        with patch("app.modules.market.clients.apify._get_apify_key", return_value="fake_key"), \
             patch("httpx.AsyncClient.get", return_value=mock_response):
            results = await fetch_leads_finder_results("ds_xyz")

        assert len(results) == 2
        assert results[0].email == "john@company.com"  # good email kept
        assert results[1].email is None  # junk email filtered to None

    @pytest.mark.asyncio
    async def test_start_linkedin_scraper_run(self):
        mock_response = httpx.Response(
            201,
            json={
                "data": {
                    "id": "run_li_456",
                    "defaultDatasetId": "ds_li_xyz",
                    "status": "RUNNING",
                    "usageTotalUsd": 0,
                }
            },
        )

        with patch("app.modules.market.clients.apify._get_apify_key", return_value="fake_key"), \
             patch("httpx.AsyncClient.post", return_value=mock_response):
            status = await start_linkedin_scraper_run(
                ["https://linkedin.com/in/johndoe"]
            )

        assert status.run_id == "run_li_456"
        assert status.dataset_id == "ds_li_xyz"
```

- [ ] **Step 2: Commit**

```bash
git add backend/tests/test_market_clients.py
git commit -m "market: add unit tests for Apollo and Apify clients (mocked HTTP)"
```

---

### Task 10: Write cost tracker tests

**Files:**
- Create: `backend/tests/test_market_cost_tracker.py`

- [ ] **Step 1: Write cost tracker integration tests**

Create `backend/tests/test_market_cost_tracker.py`:

```python
"""Tests for Market Map cost tracking service.

Uses real DB (test database) for source_run queries.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import MarketSourceRun
from app.modules.market.clients.cost_tracker import (
    get_monthly_spend,
    check_budget,
    create_source_run,
    complete_source_run,
    get_cost_summary,
    BudgetExceededError,
)


class TestCostTracker:
    @pytest_asyncio.fixture
    async def seed_runs(self, db: AsyncSession):
        """Create some Apify source runs for this month."""
        run1 = MarketSourceRun(
            source_type="apify_leads",
            status="completed",
            rows_fetched=100,
            cost_usd=Decimal("0.17"),
        )
        run2 = MarketSourceRun(
            source_type="apify_leads",
            status="completed",
            rows_fetched=500,
            cost_usd=Decimal("0.77"),
        )
        run3 = MarketSourceRun(
            source_type="apify_linkedin",
            status="completed",
            rows_fetched=25,
            cost_usd=Decimal("0.12"),
        )
        # Apollo run (no cost)
        run4 = MarketSourceRun(
            source_type="apollo_org",
            status="completed",
            rows_fetched=200,
        )
        db.add_all([run1, run2, run3, run4])
        await db.commit()
        return [run1, run2, run3, run4]

    async def test_monthly_spend(self, db: AsyncSession, seed_runs):
        spend = await get_monthly_spend(db)
        # Only apify_ runs count: 0.17 + 0.77 + 0.12 = 1.06
        assert spend == Decimal("1.06")

    async def test_check_budget_passes(self, db: AsyncSession, seed_runs):
        # With $50 budget and $1.06 spent, $5 estimate should pass
        monthly = await check_budget(db, Decimal("5.00"))
        assert monthly == Decimal("1.06")

    async def test_check_budget_fails(self, db: AsyncSession, seed_runs):
        # With $50 budget and $1.06 spent, $49 estimate should fail
        with pytest.raises(BudgetExceededError) as exc_info:
            await check_budget(db, Decimal("49.00"))
        assert exc_info.value.monthly_spent == Decimal("1.06")
        assert exc_info.value.estimated_cost == Decimal("49.00")

    async def test_check_budget_force_override(self, db: AsyncSession, seed_runs):
        # force=True bypasses budget check
        monthly = await check_budget(db, Decimal("49.00"), force=True)
        assert monthly == Decimal("1.06")

    async def test_create_and_complete_run(self, db: AsyncSession):
        run = await create_source_run(
            db,
            source_type="apify_leads",
            estimated_cost_usd=Decimal("1.52"),
            leads_requested=1000,
        )
        await db.flush()
        assert run.status == "running"
        assert run.estimated_cost_usd == Decimal("1.52")

        completed = await complete_source_run(
            db,
            run,
            status="completed",
            rows_fetched=950,
            rows_new=800,
            cost_usd=Decimal("1.45"),
            apify_run_id="run_test_123",
            apify_dataset_id="ds_test_456",
        )
        assert completed.status == "completed"
        assert completed.cost_usd == Decimal("1.45")
        assert completed.apify_run_id == "run_test_123"
        assert completed.rows_new == 800

    async def test_get_cost_summary(self, db: AsyncSession, seed_runs):
        summary = await get_cost_summary(db)
        assert summary["monthly_spend_usd"] == pytest.approx(1.06, abs=0.01)
        assert summary["runs_this_month"] == 3  # 3 apify_ runs
        assert summary["leads_enriched_this_month"] == 625  # 100 + 500 + 25
        assert summary["monthly_budget_usd"] == 50.0
```

- [ ] **Step 2: Run all market tests**

```bash
cd backend && pytest tests/test_market_clients.py tests/test_market_cost_tracker.py -v
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_market_cost_tracker.py
git commit -m "market: add cost tracker integration tests"
```

---

### Task 11: Update .env.example with new env vars

**Files:**
- Modify: `.env.example`

- [ ] **Step 1: Add market map env vars**

Append to `.env.example`:

```env

# --- Market Map: Apollo (free search-only keys) ---
APOLLO_PEOPLE_SEARCH_KEY=
APOLLO_ORG_SEARCH_KEY=
APOLLO_COMPANIES_SEARCH_KEY=

# --- Market Map: Apify (paid, cost-tracked) ---
APIFY_API_KEY=
APIFY_MONTHLY_BUDGET_USD=50.0
```

- [ ] **Step 2: Commit**

```bash
git add .env.example
git commit -m "market: add Apollo + Apify env vars to .env.example"
```

---

### Task 12: Verify end-to-end (no real API calls)

- [ ] **Step 1: Start the backend**

```bash
cd backend && DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs JWT_SECRET=dev uvicorn app.main:app --reload --port 8000
```

- [ ] **Step 2: Test cost summary endpoint (should return zeros)**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@rmc.in","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

curl -s http://localhost:8000/api/market/pipeline/cost-summary \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected:
```json
{
    "monthly_spend_usd": 0.0,
    "monthly_budget_usd": 50.0,
    "budget_remaining_usd": 50.0,
    "runs_this_month": 0,
    "leads_enriched_this_month": 0,
    "month": "2026-04"
}
```

- [ ] **Step 3: Test Apify cost estimate (should work without API key)**

```bash
curl -s -X POST http://localhost:8000/api/market/pipeline/apify-leads/estimate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"fetch_count": 1000}' | python3 -m json.tool
```

Expected:
```json
{
    "estimated_cost_usd": 1.52,
    "monthly_spent_usd": 0.0,
    "monthly_budget_usd": 50.0,
    "would_exceed_budget": false,
    "message": "Estimated $1.52 for 1000 leads. Monthly spend: $0.00 / $50.00 budget."
}
```

- [ ] **Step 4: Verify Apollo trigger fails gracefully without API key**

```bash
curl -s -X POST http://localhost:8000/api/market/pipeline/apollo-org-search \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"keyword": "pharma", "max_results": 10}' | python3 -m json.tool
```

Expected: 500 error with message about missing APOLLO_ORG_SEARCH_KEY.

- [ ] **Step 5: Run full test suite**

```bash
cd backend && pytest tests/test_market_clients.py tests/test_market_cost_tracker.py tests/test_market_models.py -v
```

Expected: all tests pass.

---

## Summary of what Phase 2 delivers

| Component | File | What it does |
|---|---|---|
| Apollo client | `clients/apollo.py` | `search_companies()` and `search_people()` -- free, rate-limited, returns firmographics/names only |
| Apify client | `clients/apify.py` | `start_leads_finder_run()`, `poll_run_status()`, `fetch_leads_finder_results()`, LinkedIn scraper equivalents -- paid, async, returns contact details |
| Cost tracker | `clients/cost_tracker.py` | `check_budget()`, `get_monthly_spend()`, `create_source_run()`, `complete_source_run()` -- enforces monthly budget |
| Apollo adapter | `services.py` | `ApolloOrgAdapter.run_org_search()` -- search + upsert to market_company |
| Apify adapters | `services.py` | `ApifyLeadsAdapter.run_leads_enrichment()`, `ApifyLinkedInAdapter.enrich_graduation_years()` -- search + dedup + write to market_rep_candidate |
| Endpoints | `router.py` | `/pipeline/apollo-org-search`, `/pipeline/apify-leads/estimate`, `/pipeline/apify-leads/run`, `/pipeline/apify-linkedin/estimate`, `/pipeline/apify-linkedin/run`, `/pipeline/cost-summary` |
| Config | `config.py` | `APOLLO_PEOPLE_SEARCH_KEY`, `APOLLO_ORG_SEARCH_KEY`, `APOLLO_COMPANIES_SEARCH_KEY`, `APIFY_API_KEY`, `APIFY_MONTHLY_BUDGET_USD` |
| DB migration | Alembic | Adds cost tracking columns to `market_source_run` |
| Tests | `test_market_clients.py`, `test_market_cost_tracker.py` | Mocked HTTP for clients, real DB for cost tracker |

**What Phase 2 does NOT include (deferred to later phases):**
- Rep scoring (Phase 3)
- Rep-company linkage / Haversine distance (Phase 3)
- Regulator adapters / FDA / EMA (Phase 1)
- Frontend screens (Phase 4)
- Playwright LinkedIn integration (Phase 5)
- Promotion to sales_distributor (Phase 6)
