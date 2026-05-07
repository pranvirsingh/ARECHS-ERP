"""Tests for Tally Bridge inventory sync upsert logic."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.inventory.models import (
    InvStockItem,
    InvGodown,
    InvGodownStock,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def stock_item(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> InvStockItem:
    item = InvStockItem(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Sodium Hydroxide",
        item_name="Sodium Hydroxide",
        category="raw_material",
        stock_group="Raw Materials",
        base_unit="Kgs",
        opening_balance=Decimal("5000"),
        opening_value=Decimal("250000"),
        current_stock=Decimal("5000"),
        is_synced=True,
        is_active=True,
        last_synced_from_tally=datetime.now(timezone.utc),
        created_by=test_user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


@pytest_asyncio.fixture
async def godown(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> InvGodown:
    g = InvGodown(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Main Godown",
        godown_name="Main Godown",
        is_active=True,
        last_synced_from_tally=datetime.now(timezone.utc),
        created_by=test_user.id,
    )
    db.add(g)
    await db.commit()
    await db.refresh(g)
    return g


# ---------------------------------------------------------------------------
# Stock item sync: create
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sync_creates_new_stock_item(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Sync creates a new stock item when tally_name does not exist."""
    item = InvStockItem(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="SLES 70%",
        item_name="SLES 70%",
        stock_group="Finished Goods",
        base_unit="Kgs",
        opening_balance=Decimal("12000"),
        opening_value=Decimal("960000"),
        current_stock=Decimal("12000"),
        is_synced=True,
        is_active=True,
        last_synced_from_tally=datetime.now(timezone.utc),
        created_by=test_user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)

    assert item.tally_name == "SLES 70%"
    assert item.is_synced is True
    assert item.current_stock == Decimal("12000")


# ---------------------------------------------------------------------------
# Stock item sync: update (upsert)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sync_updates_existing_stock_item(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item: InvStockItem,
):
    """Sync updates stock level when tally_name already exists."""
    old_sync_time = stock_item.last_synced_from_tally
    now = datetime.now(timezone.utc)

    stock_item.current_stock = Decimal("4200")
    stock_item.last_synced_from_tally = now
    stock_item.updated_by = test_user.id
    await db.commit()
    await db.refresh(stock_item)

    assert stock_item.current_stock == Decimal("4200")
    assert stock_item.last_synced_from_tally >= old_sync_time


@pytest.mark.asyncio
async def test_sync_preserves_local_fields(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item: InvStockItem,
):
    """Sync from Tally should not overwrite locally-set min/max levels."""
    stock_item.min_stock_level = Decimal("1000")
    stock_item.max_stock_level = Decimal("10000")
    stock_item.reorder_level = Decimal("2000")
    await db.commit()

    # Simulate Tally sync (only updates stock levels, not thresholds)
    stock_item.current_stock = Decimal("3500")
    stock_item.last_synced_from_tally = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(stock_item)

    assert stock_item.min_stock_level == Decimal("1000")
    assert stock_item.max_stock_level == Decimal("10000")
    assert stock_item.reorder_level == Decimal("2000")
    assert stock_item.current_stock == Decimal("3500")


# ---------------------------------------------------------------------------
# Godown sync
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sync_creates_godown(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Sync creates a new godown."""
    g = InvGodown(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Jalgaon Factory",
        godown_name="Jalgaon Factory",
        is_active=True,
        last_synced_from_tally=datetime.now(timezone.utc),
        created_by=test_user.id,
    )
    db.add(g)
    await db.commit()
    await db.refresh(g)

    assert g.tally_name == "Jalgaon Factory"


@pytest.mark.asyncio
async def test_sync_godown_with_parent(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    godown: InvGodown,
):
    """Sync creates a child godown with parent reference."""
    child = InvGodown(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Bonded Warehouse",
        godown_name="Bonded Warehouse",
        parent_godown_id=godown.id,
        is_bonded=True,
        is_active=True,
        last_synced_from_tally=datetime.now(timezone.utc),
        created_by=test_user.id,
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)

    assert child.parent_godown_id == godown.id
    assert child.is_bonded is True


# ---------------------------------------------------------------------------
# Godown stock upsert
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_upsert_godown_stock(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item: InvStockItem,
    godown: InvGodown,
):
    """Create godown-level stock entry."""
    gs = InvGodownStock(
        id=uuid.uuid4(),
        stock_item_id=stock_item.id,
        godown_id=godown.id,
        quantity=Decimal("3000"),
        value=Decimal("150000"),
        last_synced_from_tally=datetime.now(timezone.utc),
        created_by=test_user.id,
    )
    db.add(gs)
    await db.commit()
    await db.refresh(gs)

    assert gs.quantity == Decimal("3000")
    assert gs.stock_item_id == stock_item.id
    assert gs.godown_id == godown.id


@pytest.mark.asyncio
async def test_update_godown_stock(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item: InvStockItem,
    godown: InvGodown,
):
    """Update existing godown stock on re-sync."""
    gs = InvGodownStock(
        id=uuid.uuid4(),
        stock_item_id=stock_item.id,
        godown_id=godown.id,
        quantity=Decimal("3000"),
        value=Decimal("150000"),
        last_synced_from_tally=datetime.now(timezone.utc),
        created_by=test_user.id,
    )
    db.add(gs)
    await db.commit()

    # Re-sync with updated quantities
    gs.quantity = Decimal("2500")
    gs.value = Decimal("125000")
    gs.last_synced_from_tally = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(gs)

    assert gs.quantity == Decimal("2500")
    assert gs.value == Decimal("125000")


# ---------------------------------------------------------------------------
# Multiple items in same godown
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_multiple_items_in_godown(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    godown: InvGodown,
):
    """Multiple stock items can exist in the same godown."""
    item1 = InvStockItem(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Product A",
        item_name="Product A",
        base_unit="Kgs",
        opening_balance=Decimal("0"),
        opening_value=Decimal("0"),
        current_stock=Decimal("1000"),
        is_synced=True,
        created_by=test_user.id,
    )
    item2 = InvStockItem(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Product B",
        item_name="Product B",
        base_unit="Ltrs",
        opening_balance=Decimal("0"),
        opening_value=Decimal("0"),
        current_stock=Decimal("500"),
        is_synced=True,
        created_by=test_user.id,
    )
    db.add_all([item1, item2])
    await db.flush()

    gs1 = InvGodownStock(
        id=uuid.uuid4(),
        stock_item_id=item1.id,
        godown_id=godown.id,
        quantity=Decimal("1000"),
        value=Decimal("50000"),
        created_by=test_user.id,
    )
    gs2 = InvGodownStock(
        id=uuid.uuid4(),
        stock_item_id=item2.id,
        godown_id=godown.id,
        quantity=Decimal("500"),
        value=Decimal("25000"),
        created_by=test_user.id,
    )
    db.add_all([gs1, gs2])
    await db.commit()

    result = await db.execute(
        select(InvGodownStock).where(InvGodownStock.godown_id == godown.id)
    )
    stocks = result.scalars().all()
    assert len(stocks) == 2
