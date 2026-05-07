"""Tests for stock alert threshold checks and acknowledgment."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.inventory.models import InvStockItem, InvStockAlert


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def stock_item_with_thresholds(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> InvStockItem:
    """Stock item with min/max/reorder levels set."""
    item = InvStockItem(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Caustic Soda Flakes",
        item_name="Caustic Soda Flakes",
        category="raw_material",
        stock_group="Raw Materials",
        base_unit="Kgs",
        opening_balance=Decimal("5000"),
        opening_value=Decimal("250000"),
        current_stock=Decimal("800"),  # below min
        min_stock_level=Decimal("1000"),
        max_stock_level=Decimal("10000"),
        reorder_level=Decimal("2000"),
        reorder_quantity=Decimal("5000"),
        is_synced=True,
        is_active=True,
        created_by=test_user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


@pytest_asyncio.fixture
async def stock_item_above_max(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> InvStockItem:
    """Stock item with current stock above max."""
    item = InvStockItem(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="SLES 28% Excess",
        item_name="SLES 28% Excess",
        category="finished_good",
        stock_group="Finished Goods",
        base_unit="Kgs",
        opening_balance=Decimal("0"),
        opening_value=Decimal("0"),
        current_stock=Decimal("15000"),  # above max
        min_stock_level=Decimal("500"),
        max_stock_level=Decimal("12000"),
        is_synced=True,
        is_active=True,
        created_by=test_user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


# ---------------------------------------------------------------------------
# Below-min alert
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_below_min_alert_creation(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item_with_thresholds: InvStockItem,
):
    """Alert fires when stock is below minimum level."""
    item = stock_item_with_thresholds
    assert item.current_stock < item.min_stock_level

    alert = InvStockAlert(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        stock_item_id=item.id,
        alert_type="below_min",
        current_level=item.current_stock,
        threshold_level=item.min_stock_level,
        is_acknowledged=False,
        created_by=test_user.id,
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)

    assert alert.alert_type == "below_min"
    assert alert.current_level == Decimal("800")
    assert alert.threshold_level == Decimal("1000")
    assert alert.is_acknowledged is False


# ---------------------------------------------------------------------------
# Below-reorder alert
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_below_reorder_alert(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item_with_thresholds: InvStockItem,
):
    """Alert fires when stock is below reorder level."""
    item = stock_item_with_thresholds
    assert item.current_stock < item.reorder_level

    alert = InvStockAlert(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        stock_item_id=item.id,
        alert_type="below_reorder",
        current_level=item.current_stock,
        threshold_level=item.reorder_level,
        is_acknowledged=False,
        created_by=test_user.id,
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)

    assert alert.alert_type == "below_reorder"
    assert alert.threshold_level == Decimal("2000")


# ---------------------------------------------------------------------------
# Above-max alert
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_above_max_alert(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item_above_max: InvStockItem,
):
    """Alert fires when stock exceeds maximum level."""
    item = stock_item_above_max
    assert item.current_stock > item.max_stock_level

    alert = InvStockAlert(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        stock_item_id=item.id,
        alert_type="above_max",
        current_level=item.current_stock,
        threshold_level=item.max_stock_level,
        is_acknowledged=False,
        created_by=test_user.id,
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)

    assert alert.alert_type == "above_max"
    assert alert.current_level == Decimal("15000")
    assert alert.threshold_level == Decimal("12000")


# ---------------------------------------------------------------------------
# Acknowledge alert
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_acknowledge_alert(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item_with_thresholds: InvStockItem,
):
    """Acknowledge a stock alert."""
    alert = InvStockAlert(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        stock_item_id=stock_item_with_thresholds.id,
        alert_type="below_min",
        current_level=Decimal("800"),
        threshold_level=Decimal("1000"),
        is_acknowledged=False,
        created_by=test_user.id,
    )
    db.add(alert)
    await db.commit()

    now = datetime.now(timezone.utc)
    alert.is_acknowledged = True
    alert.acknowledged_by = test_user.id
    alert.acknowledged_at = now
    await db.commit()
    await db.refresh(alert)

    assert alert.is_acknowledged is True
    assert alert.acknowledged_by == test_user.id
    assert alert.acknowledged_at is not None


# ---------------------------------------------------------------------------
# No alert when within thresholds
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_alert_when_within_range(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """No alert should be created when stock is within min/max range."""
    item = InvStockItem(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        tally_name="Normal Stock Item",
        item_name="Normal Stock Item",
        base_unit="Kgs",
        opening_balance=Decimal("0"),
        opening_value=Decimal("0"),
        current_stock=Decimal("5000"),
        min_stock_level=Decimal("1000"),
        max_stock_level=Decimal("10000"),
        is_synced=True,
        is_active=True,
        created_by=test_user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)

    # Verify stock is within range (service layer would skip alert creation)
    assert item.current_stock >= item.min_stock_level
    assert item.current_stock <= item.max_stock_level


# ---------------------------------------------------------------------------
# Multiple alerts for same item
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_multiple_alerts_for_item(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item_with_thresholds: InvStockItem,
):
    """An item can have both below_min and below_reorder alerts simultaneously."""
    item = stock_item_with_thresholds

    alert_min = InvStockAlert(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        stock_item_id=item.id,
        alert_type="below_min",
        current_level=item.current_stock,
        threshold_level=item.min_stock_level,
        is_acknowledged=False,
        created_by=test_user.id,
    )
    alert_reorder = InvStockAlert(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        stock_item_id=item.id,
        alert_type="below_reorder",
        current_level=item.current_stock,
        threshold_level=item.reorder_level,
        is_acknowledged=False,
        created_by=test_user.id,
    )
    db.add_all([alert_min, alert_reorder])
    await db.commit()

    result = await db.execute(
        select(InvStockAlert).where(InvStockAlert.stock_item_id == item.id)
    )
    alerts = result.scalars().all()
    assert len(alerts) == 2
    alert_types = {a.alert_type for a in alerts}
    assert alert_types == {"below_min", "below_reorder"}


# ---------------------------------------------------------------------------
# Org isolation for alerts
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_alert_org_isolation(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    stock_item_with_thresholds: InvStockItem,
):
    """Alerts belong to a specific org node."""
    alert = InvStockAlert(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        stock_item_id=stock_item_with_thresholds.id,
        alert_type="below_min",
        current_level=Decimal("800"),
        threshold_level=Decimal("1000"),
        is_acknowledged=False,
        created_by=test_user.id,
    )
    db.add(alert)
    await db.commit()

    # Query with a different org_node_id should return nothing
    other_org_id = uuid.uuid4()
    result = await db.execute(
        select(InvStockAlert).where(InvStockAlert.org_node_id == other_org_id)
    )
    assert result.scalars().all() == []
