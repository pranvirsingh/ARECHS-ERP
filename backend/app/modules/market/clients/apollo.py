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
