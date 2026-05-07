"""Market Map adapter services that wrap external API clients and persist results."""

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import MarketCompany, MarketRepCandidate, MarketSourceRun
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

logger = logging.getLogger(__name__)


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
                    state_province=lead.state,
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
# Helpers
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
