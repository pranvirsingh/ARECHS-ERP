"""Tests for Tally company mapping service and client factory."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.core.services.tally_service import (
    get_all_mappings,
    get_tally_bridge_url,
    get_tally_company_name,
    map_company_to_tally,
)
from app.core.tally_client import get_tally_client_for_company


# ---------------------------------------------------------------------------
# map_company_to_tally
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_map_company_to_tally_creates_mapping(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    mapping = await map_company_to_tally(
        db,
        org_node_id=test_company.id,
        tally_company_name="Rishabh Metals and Chemicals Pvt Ltd",
        tally_bridge_url="http://tally-bridge-chemicals:9090",
        mapped_by=test_user.id,
    )
    assert mapping.tally_company_name == "Rishabh Metals and Chemicals Pvt Ltd"
    assert mapping.tally_bridge_url == "http://tally-bridge-chemicals:9090"
    assert mapping.org_node_id == test_company.id
    assert mapping.mapped_by == test_user.id
    assert mapping.is_active is True


@pytest.mark.asyncio
async def test_map_company_to_tally_updates_existing(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    await map_company_to_tally(
        db,
        org_node_id=test_company.id,
        tally_company_name="Old Name",
        tally_bridge_url="http://localhost:9090",
        mapped_by=test_user.id,
    )
    updated = await map_company_to_tally(
        db,
        org_node_id=test_company.id,
        tally_company_name="New Name",
        tally_bridge_url="http://tally-bridge-rrepl:9091",
        mapped_by=test_user.id,
    )
    assert updated.tally_company_name == "New Name"
    assert updated.tally_bridge_url == "http://tally-bridge-rrepl:9091"

    # Should still be a single mapping, not two
    all_maps = await get_all_mappings(db)
    assert len(all_maps) == 1


# ---------------------------------------------------------------------------
# get_tally_company_name
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_tally_company_name(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    await map_company_to_tally(
        db, test_company.id, "Test Tally Company", mapped_by=test_user.id
    )
    name = await get_tally_company_name(db, test_company.id)
    assert name == "Test Tally Company"


@pytest.mark.asyncio
async def test_get_tally_company_name_unmapped(db: AsyncSession):
    name = await get_tally_company_name(db, uuid.uuid4())
    assert name is None


# ---------------------------------------------------------------------------
# get_tally_bridge_url
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_tally_bridge_url_chemicals(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    await map_company_to_tally(
        db,
        test_company.id,
        "RMCPL",
        tally_bridge_url="http://tally-bridge-chemicals:9090",
        mapped_by=test_user.id,
    )
    url = await get_tally_bridge_url(db, test_company.id)
    assert url == "http://tally-bridge-chemicals:9090"


@pytest.mark.asyncio
async def test_get_tally_bridge_url_rrepl(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    await map_company_to_tally(
        db,
        test_company.id,
        "RREPL",
        tally_bridge_url="http://tally-bridge-rrepl:9091",
        mapped_by=test_user.id,
    )
    url = await get_tally_bridge_url(db, test_company.id)
    assert url == "http://tally-bridge-rrepl:9091"


@pytest.mark.asyncio
async def test_get_tally_bridge_url_unmapped(db: AsyncSession):
    url = await get_tally_bridge_url(db, uuid.uuid4())
    assert url is None


# ---------------------------------------------------------------------------
# get_all_mappings
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_all_mappings_empty(db: AsyncSession):
    mappings = await get_all_mappings(db)
    assert mappings == []


@pytest.mark.asyncio
async def test_get_all_mappings_returns_all(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    # Create a second company
    second = OrgNode(
        id=uuid.uuid4(),
        node_type="company",
        name="Second Company",
        code="SEC",
        is_active=True,
    )
    db.add(second)
    await db.commit()
    await db.refresh(second)

    await map_company_to_tally(
        db,
        test_company.id,
        "Company A in Tally",
        tally_bridge_url="http://tally-bridge-chemicals:9090",
        mapped_by=test_user.id,
    )
    await map_company_to_tally(
        db,
        second.id,
        "Company B in Tally",
        tally_bridge_url="http://tally-bridge-rrepl:9091",
        mapped_by=test_user.id,
    )
    mappings = await get_all_mappings(db)
    assert len(mappings) == 2
    names = {m.tally_company_name for m in mappings}
    assert names == {"Company A in Tally", "Company B in Tally"}


# ---------------------------------------------------------------------------
# get_tally_client_for_company (factory)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_tally_client_for_company_returns_client(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    await map_company_to_tally(
        db,
        test_company.id,
        "RMCPL",
        tally_bridge_url="http://tally-bridge-chemicals:9090",
        mapped_by=test_user.id,
    )
    result = await get_tally_client_for_company(db, test_company.id)
    assert result is not None
    client, company_name = result
    assert company_name == "RMCPL"
    assert client.base_url == "http://tally-bridge-chemicals:9090"


@pytest.mark.asyncio
async def test_get_tally_client_for_company_unmapped(db: AsyncSession):
    result = await get_tally_client_for_company(db, uuid.uuid4())
    assert result is None
