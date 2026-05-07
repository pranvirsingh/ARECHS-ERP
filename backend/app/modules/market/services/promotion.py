"""Company promotion: market_company -> sales_distributor.

When a market_company is promoted, this service:
1. Creates a sales_distributor row with mapped fields
2. Sets market_company.promoted_to_sales_at
3. Links back via market_company.sales_distributor_id

Promotion rules (configurable, checked in qualify_for_promotion):
- At least one chemistry_edge with confidence >= 'probable'
- is_existing_customer = False
- promoted_to_sales_at IS NULL
- dismissed_at IS NULL
- Country in target countries list (if configured)
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCompany,
    MarketChemistryEdge,
    MarketFacility,
)

logger = logging.getLogger(__name__)

# Default promotion thresholds
DEFAULT_MIN_CONFIDENCE = "probable"  # probable or confirmed
DEFAULT_TARGET_COUNTRIES: list[str] | None = None  # None = all countries
CONFIDENCE_RANK = {"confirmed": 3, "probable": 2, "possible": 1}


async def get_promotion_config(db: AsyncSession) -> dict:
    """Read promotion rules from DB config or return defaults.

    Returns sensible defaults. A config table can be added later
    if the team wants UI-editable thresholds.
    """
    return {
        "min_confidence": DEFAULT_MIN_CONFIDENCE,
        "target_countries": DEFAULT_TARGET_COUNTRIES,
    }


async def qualify_for_promotion(
    db: AsyncSession,
    company: MarketCompany,
    config: dict | None = None,
) -> tuple[bool, str]:
    """Check if a company qualifies for promotion.

    Returns (qualified: bool, reason: str).
    """
    if company.promoted_to_sales_at is not None:
        return False, "already promoted"
    if company.dismissed_at is not None:
        return False, "dismissed"
    if company.is_existing_customer:
        return False, "existing customer"

    if config is None:
        config = await get_promotion_config(db)

    min_conf = config.get("min_confidence", DEFAULT_MIN_CONFIDENCE)
    min_rank = CONFIDENCE_RANK.get(min_conf, 2)
    target_countries = config.get("target_countries")

    if target_countries and company.country not in target_countries:
        return False, f"country {company.country} not in target list"

    # Check for at least one qualifying chemistry edge
    facility_ids_q = select(MarketFacility.id).where(
        MarketFacility.company_id == company.id
    )
    edge_q = select(func.count(MarketChemistryEdge.id)).where(
        MarketChemistryEdge.facility_id.in_(facility_ids_q),
        MarketChemistryEdge.confidence.in_(
            [k for k, v in CONFIDENCE_RANK.items() if v >= min_rank]
        ),
    )
    edge_count = (await db.execute(edge_q)).scalar() or 0
    if edge_count == 0:
        return False, "no qualifying chemistry edges"

    return True, "qualified"


async def promote_company(
    db: AsyncSession,
    company_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Promote a single market_company to sales_distributor.

    Args:
        db: async session
        company_id: market_company.id
        org_node_id: the org node for the new sales_distributor (from user context)
        user_id: the promoting user's ID

    Returns:
        dict with keys: success, company_id, distributor_id, reason
    """
    from app.modules.sales.models import SalesDistributor

    company = await db.get(MarketCompany, company_id)
    if not company:
        return {"success": False, "company_id": str(company_id), "reason": "company not found"}

    qualified, reason = await qualify_for_promotion(db, company)
    if not qualified:
        return {"success": False, "company_id": str(company_id), "reason": reason}

    # Map market_company fields to sales_distributor
    verticals_str = ", ".join(company.verticals) if company.verticals else None

    distributor = SalesDistributor(
        org_node_id=org_node_id,
        created_by=user_id,
        company_name=company.name,
        website=company.website,
        country=company.country,
        specialization=verticals_str,
        employee_count=(
            int(company.employee_count_range.split("-")[0])
            if company.employee_count_range and company.employee_count_range[0].isdigit()
            else None
        ),
        revenue_range=company.revenue_range,
        source_system="market_map",
        source_id=str(company.id),
        has_website=bool(company.website),
        is_active=True,
    )
    db.add(distributor)
    await db.flush()

    # Back-link
    company.promoted_to_sales_at = datetime.now(timezone.utc)
    company.sales_distributor_id = distributor.id

    await db.commit()
    await db.refresh(distributor)

    logger.info(
        "Promoted market_company %s (%s) -> sales_distributor %s",
        company.id, company.name, distributor.id,
    )
    return {
        "success": True,
        "company_id": str(company.id),
        "distributor_id": str(distributor.id),
        "reason": "promoted",
    }


async def bulk_promote(
    db: AsyncSession,
    company_ids: list[uuid.UUID],
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict]:
    """Promote multiple companies. Returns per-company result list."""
    results = []
    for cid in company_ids:
        result = await promote_company(db, cid, org_node_id, user_id)
        results.append(result)
    return results


async def dismiss_company(
    db: AsyncSession,
    company_id: uuid.UUID,
) -> dict:
    """Mark a company as dismissed (excluded from promotion queue)."""
    company = await db.get(MarketCompany, company_id)
    if not company:
        return {"success": False, "company_id": str(company_id), "reason": "company not found"}
    if company.promoted_to_sales_at is not None:
        return {"success": False, "company_id": str(company_id), "reason": "already promoted"}

    company.dismissed_at = datetime.now(timezone.utc)
    await db.commit()
    return {"success": True, "company_id": str(company_id), "reason": "dismissed"}


async def bulk_dismiss(
    db: AsyncSession,
    company_ids: list[uuid.UUID],
) -> list[dict]:
    """Dismiss multiple companies from the promotion queue."""
    results = []
    for cid in company_ids:
        result = await dismiss_company(db, cid)
        results.append(result)
    return results


async def undismiss_company(
    db: AsyncSession,
    company_id: uuid.UUID,
) -> dict:
    """Remove dismiss flag, returning company to the promotion queue."""
    company = await db.get(MarketCompany, company_id)
    if not company:
        return {"success": False, "company_id": str(company_id), "reason": "company not found"}
    company.dismissed_at = None
    await db.commit()
    return {"success": True, "company_id": str(company_id), "reason": "undismissed"}


async def list_promotable_companies(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 25,
    country: str | None = None,
    vertical: str | None = None,
) -> tuple[list[MarketCompany], int]:
    """List companies that meet promotion criteria but are not yet promoted/dismissed.

    This is the data source for the /market/promote queue page.
    """
    config = await get_promotion_config(db)
    min_conf = config.get("min_confidence", DEFAULT_MIN_CONFIDENCE)
    min_rank = CONFIDENCE_RANK.get(min_conf, 2)
    qualifying_confidences = [k for k, v in CONFIDENCE_RANK.items() if v >= min_rank]

    # Subquery: company IDs that have at least one qualifying chemistry edge
    edge_sq = (
        select(MarketFacility.company_id)
        .join(MarketChemistryEdge, MarketChemistryEdge.facility_id == MarketFacility.id)
        .where(MarketChemistryEdge.confidence.in_(qualifying_confidences))
        .distinct()
    )

    query = (
        select(MarketCompany)
        .where(
            MarketCompany.promoted_to_sales_at.is_(None),
            MarketCompany.dismissed_at.is_(None),
            MarketCompany.is_existing_customer.is_(False),
            MarketCompany.id.in_(edge_sq),
        )
    )

    if country:
        query = query.where(MarketCompany.country == country)
    if vertical:
        query = query.where(MarketCompany.verticals.contains([vertical]))

    target_countries = config.get("target_countries")
    if target_countries:
        query = query.where(MarketCompany.country.in_(target_countries))

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.order_by(MarketCompany.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return list(result.scalars().all()), total
