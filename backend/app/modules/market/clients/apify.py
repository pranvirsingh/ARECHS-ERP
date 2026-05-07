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
        seniority_levels = [
            "c_suite", "vp", "director", "senior",
            "manager", "owner", "partner", "head",
        ]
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
                company_annual_revenue=(
                    item.get("company_annual_revenue_clean")
                    or item.get("company_annual_revenue")
                ),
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
