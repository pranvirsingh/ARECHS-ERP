"""Distributor matching engine. Ported from MPS Commercial MatchingService.

Multi-factor scoring (100-point scale):
  - Category match:    40 points (fuzzy match product category vs distributor specialization)
  - Geography/Distance: 30 points (Haversine distance from target market)
  - Website presence:  15 points (has_website, enrichment quality)
  - Data freshness:    15 points (how recently scraped/enriched)

Changes from MPS:
  - Uses SalesDistributor model instead of Distributor
  - Uses cross-module product reference (string) instead of FK
  - Async SQLAlchemy instead of sync
  - Results stored in sales_match table
"""

import logging
import math
import uuid
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Optional

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sales.models import SalesDistributor, SalesMatch

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Scoring weights (must sum to 100)
# ---------------------------------------------------------------------------
CATEGORY_WEIGHT = 40
GEOGRAPHY_WEIGHT = 30
WEBSITE_WEIGHT = 15
FRESHNESS_WEIGHT = 15

# Geography thresholds (km)
DISTANCE_PERFECT = 50       # Full points within 50 km
DISTANCE_GOOD = 200         # 75% of points within 200 km
DISTANCE_ACCEPTABLE = 500   # 50% of points within 500 km
DISTANCE_MAX = 2000         # 0 points beyond 2000 km

# Freshness thresholds (days since last enrichment)
FRESHNESS_PERFECT = 30      # Full points if enriched within 30 days
FRESHNESS_GOOD = 90         # 75% within 90 days
FRESHNESS_STALE = 180       # 50% within 180 days
FRESHNESS_MAX = 365         # 0 points beyond 365 days


class MatchingService:
    """Scores distributors against a product/market query and persists results."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # -------------------------------------------------------------------
    # Public API
    # -------------------------------------------------------------------

    async def run_matching(
        self,
        product_ref: str,
        product_category: str,
        target_lat: Optional[float] = None,
        target_lng: Optional[float] = None,
        org_node_ids: Optional[list[uuid.UUID]] = None,
        target_industries: Optional[list[str]] = None,
        limit: int = 50,
        replace_existing: bool = True,
    ) -> list[SalesMatch]:
        """Run matching for a product against all active distributors.

        Args:
            product_ref: Product name or cross-module reference string.
            product_category: Category to match against distributor specialization.
            target_lat: Latitude of the target market (for geography scoring).
            target_lng: Longitude of the target market (for geography scoring).
            org_node_ids: Restrict distributors to these org nodes.
            target_industries: Optional list of target industries for bonus scoring.
            limit: Max number of matches to return/store.
            replace_existing: If True, delete existing matches for this product_ref
                before inserting new ones.

        Returns:
            List of SalesMatch records sorted by total_score descending.
        """
        if org_node_ids is None:
            org_node_ids = []

        # Fetch all active distributors in scope
        query = select(SalesDistributor).where(
            SalesDistributor.is_active.is_(True),
        )
        if org_node_ids:
            query = query.where(SalesDistributor.org_node_id.in_(org_node_ids))

        result = await self.db.execute(query)
        distributors = list(result.scalars().all())

        if not distributors:
            logger.warning("No active distributors found for matching")
            return []

        logger.info(
            "Running matching for product_ref=%s against %d distributors",
            product_ref, len(distributors),
        )

        # Score each distributor
        scored: list[tuple[SalesDistributor, dict]] = []
        for dist in distributors:
            scores = self._calculate_score(
                product_category=product_category,
                target_lat=target_lat,
                target_lng=target_lng,
                target_industries=target_industries,
                distributor=dist,
            )
            scored.append((dist, scores))

        # Sort by total score descending, take top N
        scored.sort(key=lambda x: x[1]["total"], reverse=True)
        top = scored[:limit]

        # Optionally clear old matches for this product
        if replace_existing:
            await self.db.execute(
                delete(SalesMatch).where(SalesMatch.product_ref == product_ref)
            )

        # Persist
        matches: list[SalesMatch] = []
        for dist, scores in top:
            match = SalesMatch(
                org_node_id=dist.org_node_id,
                product_ref=product_ref,
                distributor_id=dist.id,
                total_score=scores["total"],
                category_score=scores["category"],
                geography_score=scores["geography"],
                website_score=scores["website"],
                freshness_score=scores["freshness"],
                distance_km=scores.get("distance_km"),
                match_reasons=scores.get("reasons", []),
                status="pending",
            )
            self.db.add(match)
            matches.append(match)

        await self.db.commit()

        logger.info(
            "Matching complete: %d matches stored (top score: %.1f, lowest: %.1f)",
            len(matches),
            matches[0].total_score if matches else 0,
            matches[-1].total_score if matches else 0,
        )
        return matches

    # -------------------------------------------------------------------
    # Scoring engine
    # -------------------------------------------------------------------

    def _calculate_score(
        self,
        product_category: str,
        target_lat: Optional[float],
        target_lng: Optional[float],
        target_industries: Optional[list[str]],
        distributor: SalesDistributor,
    ) -> dict:
        """Calculate multi-factor match score for a single distributor."""
        reasons: list[str] = []

        # 1. Category score (40 points)
        cat_score = self._score_category(product_category, distributor, reasons)

        # 2. Geography score (30 points)
        geo_score, distance_km = self._score_geography(
            target_lat, target_lng, distributor, reasons,
        )

        # 3. Website / enrichment score (15 points)
        web_score = self._score_website(distributor, reasons)

        # 4. Freshness score (15 points)
        fresh_score = self._score_freshness(distributor, reasons)

        # Bonus: industry overlap (up to 5 bonus points, capped at 100 total)
        industry_bonus = self._score_industry_overlap(
            target_industries, distributor, reasons,
        )

        total = min(cat_score + geo_score + web_score + fresh_score + industry_bonus, 100.0)

        return {
            "total": round(total, 2),
            "category": round(cat_score, 2),
            "geography": round(geo_score, 2),
            "website": round(web_score, 2),
            "freshness": round(fresh_score, 2),
            "distance_km": round(distance_km, 1) if distance_km is not None else None,
            "reasons": reasons,
        }

    def _score_category(
        self,
        product_category: str,
        dist: SalesDistributor,
        reasons: list[str],
    ) -> float:
        """Score based on fuzzy match of product category vs distributor specialization.

        Checks: specialization text, key_products list, industry_category, product_type.
        """
        if not product_category:
            return 0.0

        cat_lower = product_category.lower()
        best_ratio = 0.0

        # Check specialization (free text)
        if dist.specialization:
            ratio = SequenceMatcher(None, cat_lower, dist.specialization.lower()).ratio()
            best_ratio = max(best_ratio, ratio)

            # Substring match bonus
            if cat_lower in dist.specialization.lower():
                best_ratio = max(best_ratio, 0.85)

        # Check key_products list
        if dist.key_products:
            for product in dist.key_products:
                if isinstance(product, str):
                    r = SequenceMatcher(None, cat_lower, product.lower()).ratio()
                    best_ratio = max(best_ratio, r)
                    if cat_lower in product.lower() or product.lower() in cat_lower:
                        best_ratio = max(best_ratio, 0.90)

        # Check industry_category
        if dist.industry_category:
            r = SequenceMatcher(None, cat_lower, dist.industry_category.lower()).ratio()
            best_ratio = max(best_ratio, r)

        # Check product_type for broad match
        if dist.product_type and dist.product_type.lower() in ("specialty", "both"):
            best_ratio = max(best_ratio, 0.3)

        score = best_ratio * CATEGORY_WEIGHT

        if best_ratio >= 0.8:
            reasons.append(f"Strong category match ({best_ratio:.0%})")
        elif best_ratio >= 0.5:
            reasons.append(f"Partial category match ({best_ratio:.0%})")

        return score

    def _score_geography(
        self,
        target_lat: Optional[float],
        target_lng: Optional[float],
        dist: SalesDistributor,
        reasons: list[str],
    ) -> tuple[float, Optional[float]]:
        """Score based on Haversine distance from target market."""
        if target_lat is None or target_lng is None:
            # No target location, give partial credit if distributor has location
            if dist.latitude and dist.longitude:
                reasons.append("Distributor has known location")
                return GEOGRAPHY_WEIGHT * 0.4, None
            return 0.0, None

        if not dist.latitude or not dist.longitude:
            return 0.0, None

        distance = haversine_distance(target_lat, target_lng, dist.latitude, dist.longitude)

        if distance <= DISTANCE_PERFECT:
            score = GEOGRAPHY_WEIGHT
            reasons.append(f"Within {distance:.0f} km of target")
        elif distance <= DISTANCE_GOOD:
            score = GEOGRAPHY_WEIGHT * 0.75
            reasons.append(f"{distance:.0f} km from target (good proximity)")
        elif distance <= DISTANCE_ACCEPTABLE:
            score = GEOGRAPHY_WEIGHT * 0.50
            reasons.append(f"{distance:.0f} km from target (acceptable)")
        elif distance <= DISTANCE_MAX:
            # Linear decay from 50% to 0%
            fraction = 1.0 - (distance - DISTANCE_ACCEPTABLE) / (DISTANCE_MAX - DISTANCE_ACCEPTABLE)
            score = GEOGRAPHY_WEIGHT * 0.50 * max(fraction, 0)
        else:
            score = 0.0

        return score, distance

    def _score_website(
        self,
        dist: SalesDistributor,
        reasons: list[str],
    ) -> float:
        """Score based on website presence and enrichment quality."""
        score = 0.0

        if dist.has_website:
            score += WEBSITE_WEIGHT * 0.4
            reasons.append("Has website")

        if dist.enriched:
            score += WEBSITE_WEIGHT * 0.3
            reasons.append("Enriched data available")

        confidence = (dist.enrichment_confidence or "").lower()
        if confidence == "high":
            score += WEBSITE_WEIGHT * 0.3
        elif confidence == "medium":
            score += WEBSITE_WEIGHT * 0.2
        elif confidence == "low":
            score += WEBSITE_WEIGHT * 0.1

        if dist.certifications and len(dist.certifications) > 0:
            score = min(score + WEBSITE_WEIGHT * 0.1, WEBSITE_WEIGHT)
            reasons.append(f"{len(dist.certifications)} certifications")

        return min(score, WEBSITE_WEIGHT)

    def _score_freshness(
        self,
        dist: SalesDistributor,
        reasons: list[str],
    ) -> float:
        """Score based on how recently the distributor data was enriched/scraped."""
        ref_date = dist.enriched_at or dist.scraped_at
        if not ref_date:
            # Never enriched: small base score if they have any data
            if dist.company_name:
                return FRESHNESS_WEIGHT * 0.1
            return 0.0

        now = datetime.now(timezone.utc)
        if ref_date.tzinfo is None:
            ref_date = ref_date.replace(tzinfo=timezone.utc)

        days_old = (now - ref_date).days

        if days_old <= FRESHNESS_PERFECT:
            score = FRESHNESS_WEIGHT
            reasons.append("Recently enriched")
        elif days_old <= FRESHNESS_GOOD:
            score = FRESHNESS_WEIGHT * 0.75
        elif days_old <= FRESHNESS_STALE:
            score = FRESHNESS_WEIGHT * 0.50
        elif days_old <= FRESHNESS_MAX:
            fraction = 1.0 - (days_old - FRESHNESS_STALE) / (FRESHNESS_MAX - FRESHNESS_STALE)
            score = FRESHNESS_WEIGHT * 0.50 * max(fraction, 0)
        else:
            score = 0.0

        return score

    def _score_industry_overlap(
        self,
        target_industries: Optional[list[str]],
        dist: SalesDistributor,
        reasons: list[str],
    ) -> float:
        """Bonus points for target industry overlap (up to 5 bonus points)."""
        if not target_industries or not dist.target_industries:
            return 0.0

        target_set = {t.lower() for t in target_industries}
        dist_set = {t.lower() for t in dist.target_industries if isinstance(t, str)}

        overlap = target_set & dist_set
        if not overlap:
            return 0.0

        # Up to 5 bonus points based on overlap ratio
        overlap_ratio = len(overlap) / len(target_set)
        bonus = 5.0 * overlap_ratio
        reasons.append(f"Industry overlap: {', '.join(overlap)}")
        return bonus


# ---------------------------------------------------------------------------
# Haversine helper
# ---------------------------------------------------------------------------

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points on Earth (km) using the Haversine formula."""
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.asin(math.sqrt(a))
    return 6371 * c  # Earth radius in km
