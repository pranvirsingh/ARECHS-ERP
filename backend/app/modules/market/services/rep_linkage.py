"""Rep-company linkage service.

For each rep candidate, finds all target companies with at least one facility
within 200mi (321.869 km) of the rep's location. Creates market_rep_company_link
rows with distance and match_score.

Match score components:
  - Distance proximity (0-40): closer = better. 0 km = 40, 322 km = 0 (linear)
  - Vertical alignment (0-25): rep's vertical_fit intersects company verticals
  - Seniority (0-20): director/vp=20, manager=15, other=10
  - Company size (0-15): 10K+ employees=15, 1K-10K=10, <1K=5, unknown=0
"""

import logging
import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCompany,
    MarketFacility,
    MarketRepCandidate,
    MarketRepCompanyLink,
)
from app.modules.market.services.geo import (
    haversine_km,
    find_nearest_facility,
    RADIUS_200MI_KM,
)

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------------
# Employee count range -> size score
# -------------------------------------------------------------------------
EMPLOYEE_SIZE_SCORE: dict[str, int] = {
    "10001+": 15,
    "5001-10000": 15,
    "1001-5000": 10,
    "501-1000": 10,
    "201-500": 5,
    "51-200": 5,
    "11-50": 5,
    "1-10": 0,
}

SENIORITY_SCORE: dict[str, int] = {
    "c_suite": 20,
    "vp": 20,
    "director": 20,
    "manager": 15,
    "owner": 20,
}


def compute_match_score(
    distance_km: float,
    rep_verticals: Optional[list[str]],
    company_verticals: Optional[list[str]],
    seniority_level: Optional[str],
    employee_count_range: Optional[str],
) -> float:
    """Compute the composite match score for a rep-company pairing.

    Args:
        distance_km: Distance from rep to nearest facility in km.
        rep_verticals: Rep's vertical_fit list, e.g. ["pharma", "hpc"].
        company_verticals: Company's verticals list.
        seniority_level: Rep's seniority level string.
        employee_count_range: Company's employee count range string.

    Returns:
        Match score as float (0-100 scale).
    """
    # Distance proximity: 0 km -> 40 pts, 322 km -> 0 pts (linear)
    distance_pts = max(0.0, 40.0 * (1.0 - distance_km / RADIUS_200MI_KM))

    # Vertical alignment: 25 pts if any overlap, 0 otherwise
    vertical_pts = 0.0
    if rep_verticals and company_verticals:
        rep_set = set(v.lower() for v in rep_verticals if v)
        comp_set = set(v.lower() for v in company_verticals if v)
        if rep_set & comp_set:
            vertical_pts = 25.0

    # Seniority
    seniority_pts = SENIORITY_SCORE.get((seniority_level or "").lower(), 10)

    # Company size
    size_pts = EMPLOYEE_SIZE_SCORE.get(employee_count_range or "", 0)

    return round(distance_pts + vertical_pts + seniority_pts + size_pts, 2)


async def link_rep_to_companies(
    db: AsyncSession,
    rep: MarketRepCandidate,
    radius_km: float = RADIUS_200MI_KM,
) -> list[MarketRepCompanyLink]:
    """Find all target companies within radius of a rep and create link rows.

    Skips if the rep has no coordinates. For each company, uses the nearest
    facility for distance calculation.

    Args:
        db: Async database session.
        rep: The rep candidate to link.
        radius_km: Search radius in km (default 200mi).

    Returns:
        List of newly created MarketRepCompanyLink objects (flushed, not committed).
    """
    if rep.latitude is None or rep.longitude is None:
        logger.warning("Rep %s (%s) has no coordinates, skipping linkage", rep.id, rep.full_name)
        return []

    rep_lat = float(rep.latitude)
    rep_lon = float(rep.longitude)

    # Load all geocoded facilities
    result = await db.execute(
        select(MarketFacility)
        .where(MarketFacility.latitude.is_not(None))
        .where(MarketFacility.longitude.is_not(None))
    )
    all_facilities = result.scalars().all()

    # Build facility dicts for the geo search
    fac_dicts = [
        {
            "id": f.id,
            "company_id": f.company_id,
            "latitude": float(f.latitude),
            "longitude": float(f.longitude),
        }
        for f in all_facilities
    ]

    # Find facilities within radius
    nearby = find_nearest_facility(rep_lat, rep_lon, fac_dicts, radius_km)

    if not nearby:
        return []

    # Group by company: keep only the nearest facility per company
    nearest_per_company: dict[uuid.UUID, dict] = {}
    for fac in nearby:
        cid = fac["company_id"]
        if cid not in nearest_per_company:
            nearest_per_company[cid] = fac

    # Load company data for match scoring
    company_ids = list(nearest_per_company.keys())
    companies_result = await db.execute(
        select(MarketCompany).where(MarketCompany.id.in_(company_ids))
    )
    companies_by_id = {c.id: c for c in companies_result.scalars().all()}

    # Delete existing links for this rep (idempotent re-run)
    existing = await db.execute(
        select(MarketRepCompanyLink).where(MarketRepCompanyLink.rep_id == rep.id)
    )
    for old_link in existing.scalars().all():
        await db.delete(old_link)
    await db.flush()

    # Create new links
    links: list[MarketRepCompanyLink] = []
    best_score = -1.0
    best_link: Optional[MarketRepCompanyLink] = None

    for cid, fac_info in nearest_per_company.items():
        company = companies_by_id.get(cid)
        if company is None:
            continue

        match = compute_match_score(
            distance_km=fac_info["distance_km"],
            rep_verticals=rep.vertical_fit if isinstance(rep.vertical_fit, list) else None,
            company_verticals=company.verticals if isinstance(company.verticals, list) else None,
            seniority_level=rep.seniority_level,
            employee_count_range=company.employee_count_range,
        )

        link = MarketRepCompanyLink(
            rep_id=rep.id,
            company_id=cid,
            facility_id=fac_info["id"],
            distance_km=Decimal(str(fac_info["distance_km"])),
            match_score=Decimal(str(match)),
            is_primary=False,
        )
        db.add(link)
        links.append(link)

        if match > best_score:
            best_score = match
            best_link = link

    # Mark the best match as primary
    if best_link is not None:
        best_link.is_primary = True

    await db.flush()

    logger.info(
        "Linked rep %s (%s) to %d companies within %.0f km",
        rep.id, rep.full_name, len(links), radius_km,
    )
    return links
