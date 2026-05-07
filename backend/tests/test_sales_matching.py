"""Tests for Sales distributor matching engine: haversine distance, scoring, dedup."""

import uuid
import math

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.sales.models import SalesDistributor, SalesMatch


# --------------------------------------------------------------------------
# Haversine distance (unit test, no DB needed)
# --------------------------------------------------------------------------

def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine formula to calculate distance in km between two lat/lon points.
    Duplicated here from matching_service to test independently.
    """
    R = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


class TestHaversine:
    def test_same_point_is_zero(self):
        assert haversine(40.7128, -74.0060, 40.7128, -74.0060) == 0.0

    def test_known_distance_nyc_to_london(self):
        """NYC to London is roughly 5570 km."""
        dist = haversine(40.7128, -74.0060, 51.5074, -0.1278)
        assert 5500 < dist < 5700

    def test_short_distance(self):
        """Two points ~1 km apart in Mumbai."""
        dist = haversine(19.0760, 72.8777, 19.0850, 72.8777)
        assert 0.5 < dist < 2.0


# --------------------------------------------------------------------------
# Match model tests (require DB)
# --------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_match_creation(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Test creating a SalesMatch record with scores."""
    distributor = SalesDistributor(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        company_name="Test Distributor",
        country="US",
    )
    db.add(distributor)
    await db.flush()

    match = SalesMatch(
        org_node_id=test_company.id,
        created_by=test_user.id,
        product_ref="Polyamine X",
        distributor_id=distributor.id,
        total_score=85.5,
        category_score=30.0,
        geography_score=25.0,
        website_score=20.0,
        freshness_score=10.5,
        distance_km=150.0,
        match_reasons=["category_match", "geographic_proximity"],
        status="pending",
    )
    db.add(match)
    await db.commit()
    await db.refresh(match)

    assert match.id is not None
    assert match.total_score == 85.5
    assert match.status == "pending"
    assert "category_match" in match.match_reasons


@pytest.mark.asyncio
async def test_match_unique_constraint(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Product + distributor combination must be unique."""
    distributor = SalesDistributor(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        company_name="Unique Test Dist",
    )
    db.add(distributor)
    await db.flush()

    match1 = SalesMatch(
        org_node_id=test_company.id,
        product_ref="Product A",
        distributor_id=distributor.id,
        total_score=70.0,
    )
    db.add(match1)
    await db.commit()

    match2 = SalesMatch(
        org_node_id=test_company.id,
        product_ref="Product A",
        distributor_id=distributor.id,
        total_score=80.0,
    )
    db.add(match2)
    with pytest.raises(Exception):
        await db.commit()
    await db.rollback()


@pytest.mark.asyncio
async def test_match_different_products_same_distributor(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Different products for the same distributor should be allowed."""
    distributor = SalesDistributor(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        company_name="Multi Product Dist",
    )
    db.add(distributor)
    await db.flush()

    for product_name in ["Product X", "Product Y"]:
        match = SalesMatch(
            org_node_id=test_company.id,
            product_ref=product_name,
            distributor_id=distributor.id,
            total_score=75.0,
        )
        db.add(match)

    await db.commit()
    # Both should exist without error
