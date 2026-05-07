"""Rep finder orchestrator.

Combines: Apollo people search -> Apify leads-finder -> scoring -> linkage.
Creates market_rep_candidate + market_rep_company_link rows.

This module orchestrates the full discovery-to-scoring pipeline. Each external
call (Apollo, Apify) is wrapped to be independently testable/mockable.

Cost tracking:
  - Apollo people search: FREE (search-only keys)
  - Apify leads-finder: ~$1.5 per 1,000 leads
  - Apify LinkedIn scraper: ~$0.004 per profile
"""

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketRepCandidate,
    MarketSourceRun,
)
from app.modules.market.services.title_classifier import (
    is_excluded_title,
    get_bu_title_filters,
)
from app.modules.market.services.rep_scoring import (
    score_rep,
    estimate_age,
    determine_retirement_tier,
    QUALIFIED_THRESHOLD,
)
from app.modules.market.services.rep_linkage import link_rep_to_companies

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------------
# Dedup helpers
# -------------------------------------------------------------------------
def _normalize_email(email: Optional[str]) -> Optional[str]:
    """Lowercase and strip an email. Returns None for junk/placeholder emails."""
    if not email:
        return None
    email = email.strip().lower()
    # Filter Apify/Apollo placeholder emails
    if "email_not_unlocked" in email:
        return None
    if "@" not in email:
        return None
    return email


def _extract_linkedin_slug(url: Optional[str]) -> Optional[str]:
    """Extract the LinkedIn username slug from a URL."""
    if not url or "/in/" not in url:
        return None
    slug = url.split("/in/")[-1].split("/")[0].split("?")[0].strip().lower()
    return slug if slug else None


async def _get_existing_identifiers(db: AsyncSession) -> tuple[set[str], set[str], set[str]]:
    """Load existing rep emails, LinkedIn slugs, and Apollo person IDs for dedup.

    Returns:
        Tuple of (emails_set, linkedin_slugs_set, apollo_ids_set).
    """
    result = await db.execute(
        select(
            MarketRepCandidate.email,
            MarketRepCandidate.linkedin_url,
            MarketRepCandidate.apollo_person_id,
        )
    )
    rows = result.all()

    emails = set()
    slugs = set()
    apollo_ids = set()

    for email, li_url, apollo_id in rows:
        norm = _normalize_email(email)
        if norm:
            emails.add(norm)
        slug = _extract_linkedin_slug(li_url)
        if slug:
            slugs.add(slug)
        if apollo_id:
            apollo_ids.add(apollo_id)

    return emails, slugs, apollo_ids


def is_duplicate(
    email: Optional[str],
    linkedin_url: Optional[str],
    apollo_person_id: Optional[str],
    existing_emails: set[str],
    existing_slugs: set[str],
    existing_apollo_ids: set[str],
) -> bool:
    """Check if a candidate is a duplicate of an existing rep.

    Dedup order: email (primary) -> LinkedIn slug (secondary) ->
    apollo_person_id (tertiary).
    """
    norm_email = _normalize_email(email)
    if norm_email and norm_email in existing_emails:
        return True

    slug = _extract_linkedin_slug(linkedin_url)
    if slug and slug in existing_slugs:
        return True

    if apollo_person_id and apollo_person_id in existing_apollo_ids:
        return True

    return False


# -------------------------------------------------------------------------
# Candidate creation from raw enrichment data
# -------------------------------------------------------------------------
def build_rep_from_enrichment(
    raw: dict,
    source_run_id: uuid.UUID,
) -> Optional[MarketRepCandidate]:
    """Build a MarketRepCandidate from raw Apify leads-finder / Apollo output.

    Expected raw dict keys (from Apify leads-finder output):
      - full_name, first_name, last_name
      - job_title, headline
      - company_name, company_domain, company_website
      - seniority_level, functional_level
      - email, personal_email, linkedin_url, mobile_number
      - city, state_province, country
      - latitude, longitude
      - source_type ("distributor" or "manufacturer")
      - vertical_fit (list of strings)
      - apollo_person_id (optional, from Apollo discovery)
      - apify_lead_id (optional, from Apify run)
      - graduation_year (optional, from LinkedIn scraper)

    Returns:
        MarketRepCandidate instance (not yet added to session), or None if
        the candidate should be excluded (bad title).
    """
    title = raw.get("job_title", "") or ""
    headline = raw.get("headline", "") or ""

    # Filter excluded titles
    if is_excluded_title(title, headline):
        return None

    # Score
    scores = score_rep(
        email=raw.get("email"),
        linkedin_url=raw.get("linkedin_url"),
        title=title,
        headline=headline,
        source_type=raw.get("source_type", ""),
        country=raw.get("country", ""),
        graduation_year=raw.get("graduation_year"),
    )

    rep = MarketRepCandidate(
        apollo_person_id=raw.get("apollo_person_id"),
        apify_lead_id=raw.get("apify_lead_id"),
        full_name=raw.get("full_name", "Unknown"),
        first_name=raw.get("first_name"),
        last_name=raw.get("last_name"),
        job_title=title,
        headline=headline,
        company_name=raw.get("company_name"),
        company_domain=raw.get("company_domain"),
        company_website=raw.get("company_website"),
        seniority_level=raw.get("seniority_level"),
        functional_level=raw.get("functional_level"),
        email=raw.get("email"),
        personal_email=raw.get("personal_email"),
        linkedin_url=raw.get("linkedin_url"),
        mobile_number=raw.get("mobile_number"),
        city=raw.get("city"),
        state_province=raw.get("state_province"),
        country=raw.get("country"),
        latitude=Decimal(str(raw["latitude"])) if raw.get("latitude") is not None else None,
        longitude=Decimal(str(raw["longitude"])) if raw.get("longitude") is not None else None,
        vertical_fit=raw.get("vertical_fit"),
        source_type=raw.get("source_type"),
        graduation_year=raw.get("graduation_year"),
        estimated_age=scores["estimated_age"],
        retirement_tier=scores["retirement_tier"],
        contact_score=scores["contact_score"],
        title_score=scores["title_score"],
        source_score=scores["source_score"],
        geo_score=scores["geo_score"],
        retirement_bonus=scores["retirement_bonus"],
        final_score=scores["final_score"],
        status="new",
        found_at=datetime.now(timezone.utc),
    )
    return rep


# -------------------------------------------------------------------------
# Orchestrator
# -------------------------------------------------------------------------
async def ingest_rep_batch(
    db: AsyncSession,
    raw_candidates: list[dict],
    source_type: str = "apify_leads",
    run_linkage: bool = True,
    radius_km: float = 321.869,
) -> dict:
    """Ingest a batch of raw rep candidates: dedup, score, persist, link.

    This is the main entry point called after Apollo + Apify data is fetched.
    The actual API calls to Apollo/Apify are handled by separate adapter
    modules (Phase 2). This function handles everything after data arrives.

    Args:
        db: Async database session.
        raw_candidates: List of raw candidate dicts (see build_rep_from_enrichment).
        source_type: Source identifier for the source_run log.
        run_linkage: If True, run rep-company linkage after scoring.
        radius_km: Linkage radius in km (default 200mi).

    Returns:
        Dict with counts: total, excluded, duplicated, created, qualified, linked.
    """
    # Start a source run
    source_run = MarketSourceRun(
        source_type=source_type,
        status="running",
        rows_fetched=len(raw_candidates),
    )
    db.add(source_run)
    await db.flush()

    # Load existing identifiers for dedup
    existing_emails, existing_slugs, existing_apollo_ids = await _get_existing_identifiers(db)

    stats = {
        "total": len(raw_candidates),
        "excluded": 0,
        "duplicated": 0,
        "created": 0,
        "qualified": 0,
        "linked": 0,
    }

    new_reps: list[MarketRepCandidate] = []

    for raw in raw_candidates:
        # Build and score (also filters excluded titles)
        rep = build_rep_from_enrichment(raw, source_run.id)
        if rep is None:
            stats["excluded"] += 1
            continue

        # Dedup
        if is_duplicate(
            rep.email, rep.linkedin_url, rep.apollo_person_id,
            existing_emails, existing_slugs, existing_apollo_ids,
        ):
            stats["duplicated"] += 1
            continue

        # Track for in-batch dedup
        norm_email = _normalize_email(rep.email)
        if norm_email:
            existing_emails.add(norm_email)
        slug = _extract_linkedin_slug(rep.linkedin_url)
        if slug:
            existing_slugs.add(slug)
        if rep.apollo_person_id:
            existing_apollo_ids.add(rep.apollo_person_id)

        db.add(rep)
        new_reps.append(rep)
        stats["created"] += 1
        if rep.final_score >= QUALIFIED_THRESHOLD:
            stats["qualified"] += 1

    await db.flush()

    # Run linkage for new reps
    if run_linkage:
        for rep in new_reps:
            links = await link_rep_to_companies(db, rep, radius_km)
            stats["linked"] += len(links)

    # Update source run
    source_run.status = "completed"
    source_run.completed_at = datetime.now(timezone.utc)
    source_run.rows_new = stats["created"]
    source_run.rows_updated = 0
    await db.flush()

    logger.info(
        "Rep ingestion complete: %d total, %d excluded, %d duped, %d created (%d qualified), %d links",
        stats["total"], stats["excluded"], stats["duplicated"],
        stats["created"], stats["qualified"], stats["linked"],
    )

    return stats
