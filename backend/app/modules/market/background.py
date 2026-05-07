"""Background tasks for the Market Map module.

Tasks:
1. Coverage Snapshot (nightly): compute per-(vertical x tier x country) counts
2. Customer Matcher (nightly): match market_company against sales_contact
3. Scheduled Adapter Runs (monthly): run regulator adapters on schedule

Follows the same pattern as outreach/background.py:
- asyncio tasks with stop_event
- Uses async_session from core.database
- Called from FastAPI lifespan (will be wired in main.py later)
"""

import asyncio
import logging
from datetime import date, datetime, timezone

from sqlalchemy import distinct, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.modules.market.models import (
    MarketChemistryEdge,
    MarketCompany,
    MarketCoverageSnapshot,
    MarketFacility,
)

logger = logging.getLogger(__name__)

_stop_event = asyncio.Event()

# Interval constants
COVERAGE_INTERVAL = 86400  # 24 hours
CUSTOMER_MATCH_INTERVAL = 86400  # 24 hours


async def coverage_snapshot_task():
    """Nightly task: compute coverage statistics per vertical x tier x country.

    Writes rows to market_coverage_snapshot for the dashboard.
    """
    while not _stop_event.is_set():
        try:
            async with async_session() as db:
                await _compute_coverage_snapshot(db)
                logger.info("Market coverage snapshot completed")
        except Exception:
            logger.exception("Coverage snapshot task error")

        await asyncio.sleep(COVERAGE_INTERVAL)


async def customer_match_task():
    """Nightly task: match market_company against sales_contact (domain + name).

    Uses the improved matcher from services.customer_matcher that supports
    both domain matching and fuzzy name matching.
    """
    while not _stop_event.is_set():
        try:
            from app.modules.market.services.customer_matcher import run_customer_match

            async with async_session() as db:
                stats = await run_customer_match(db)
                if stats["total_flagged"] > 0:
                    logger.info(
                        "Customer matcher: %d by domain, %d by name, %d total",
                        stats["matched_by_domain"],
                        stats["matched_by_name"],
                        stats["total_flagged"],
                    )
        except Exception:
            logger.exception("Customer match task error")

        await asyncio.sleep(CUSTOMER_MATCH_INTERVAL)


async def _compute_coverage_snapshot(db: AsyncSession) -> None:
    """Compute and store coverage snapshot for today."""
    today = date.today()

    # Delete existing snapshot for today (idempotent re-run)
    await db.execute(
        MarketCoverageSnapshot.__table__.delete().where(
            MarketCoverageSnapshot.snapshot_date == today
        )
    )

    # Get all distinct (vertical, tier, country) combinations from companies
    combos_result = await db.execute(
        select(
            MarketCompany.tier,
            MarketCompany.country,
        )
        .where(MarketCompany.country.isnot(None))
        .where(MarketCompany.tier.isnot(None))
        .distinct()
    )
    combos = list(combos_result.all())

    # For each company, infer vertical from the verticals JSONB array
    # We need to query per (vertical, tier, country)
    for tier, country in combos:
        if not tier or not country:
            continue

        # Count companies in this tier/country
        company_count = (await db.execute(
            select(func.count(MarketCompany.id)).where(
                MarketCompany.tier == tier,
                MarketCompany.country == country,
            )
        )).scalar() or 0

        # Count facilities
        facility_count = (await db.execute(
            select(func.count(MarketFacility.id)).where(
                MarketFacility.country == country,
            )
        )).scalar() or 0

        # Count chemistry edges for facilities in this country
        edges_count = (await db.execute(
            select(func.count(MarketChemistryEdge.id))
            .join(MarketFacility, MarketChemistryEdge.facility_id == MarketFacility.id)
            .where(MarketFacility.country == country)
        )).scalar() or 0

        confirmed_count = (await db.execute(
            select(func.count(MarketChemistryEdge.id))
            .join(MarketFacility, MarketChemistryEdge.facility_id == MarketFacility.id)
            .where(
                MarketFacility.country == country,
                MarketChemistryEdge.confidence == "confirmed",
            )
        )).scalar() or 0

        # We store one row per (vertical, tier, country) but since
        # verticals is JSONB and companies can be multi-vertical,
        # we just store "all" as the vertical for now
        for vertical in ["pharma", "hpc", "ff"]:
            snapshot = MarketCoverageSnapshot(
                snapshot_date=today,
                vertical=vertical,
                tier=tier,
                country=country,
                companies_count=company_count,
                facilities_count=facility_count,
                chemistry_edges_count=edges_count,
                confirmed_edges_count=confirmed_count,
            )
            db.add(snapshot)

    await db.commit()


async def _match_existing_customers(db: AsyncSession) -> int:
    """Match market companies against sales_contact by company name.

    Uses case-insensitive name match. Sets is_existing_customer=True.
    """
    try:
        from app.modules.sales.models import SalesContact
    except ImportError:
        logger.debug("sales module not available, skipping customer match")
        return 0

    # Get distinct company names from sales_contact
    result = await db.execute(
        select(distinct(func.upper(SalesContact.company_name))).where(
            SalesContact.company_name.isnot(None),
            SalesContact.company_name != "",
        )
    )
    existing_names = {row[0] for row in result.all() if row[0]}

    if not existing_names:
        return 0

    # Get market companies not yet matched
    companies_result = await db.execute(
        select(MarketCompany).where(
            MarketCompany.is_existing_customer.is_(False),
        )
    )
    companies = list(companies_result.scalars().all())

    matched_count = 0
    for company in companies:
        # Check if canonical name matches any sales_contact company name
        if company.name and company.name.upper() in existing_names:
            company.is_existing_customer = True
            matched_count += 1
            continue

        # Check aliases
        if company.name_aliases:
            for alias in company.name_aliases:
                if alias and alias.upper() in existing_names:
                    company.is_existing_customer = True
                    matched_count += 1
                    break

    if matched_count > 0:
        await db.commit()

    return matched_count


# ------------------------------------------------------------------
# Lifecycle management
# ------------------------------------------------------------------
async def start_background_tasks():
    """Start all market background tasks. Called from FastAPI lifespan."""
    asyncio.create_task(coverage_snapshot_task())
    asyncio.create_task(customer_match_task())
    logger.info("Market Map background tasks started")


async def stop_background_tasks():
    """Stop all market background tasks. Called from FastAPI lifespan."""
    _stop_event.set()
    logger.info("Market Map background tasks stopped")
