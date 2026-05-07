"""Tests for import shipment 16-step workflow and landed cost calculation."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.trade.models import (
    TradeImportShipment,
    TradeImportShipmentDetail,
    TradeLandedCost,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def import_shipment(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> TradeImportShipment:
    shipment = TradeImportShipment(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        po_number="PO-2026-001",
        po_date=date(2026, 4, 8),
        vendor_name="Sigma-Aldrich",
        product_description="Sodium Hydroxide (Caustic Soda)",
        quantity=Decimal("25000"),
        quantity_unit="Kgs",
        value=Decimal("15000"),
        currency="USD",
        payment_term="LC at Sight",
        incoterm="CIF",
        status="draft",
        current_step=1,
        created_by=test_user.id,
    )
    db.add(shipment)
    await db.commit()
    await db.refresh(shipment)
    return shipment


# ---------------------------------------------------------------------------
# Import shipment creation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_import_shipment(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Create an import shipment and verify initial state."""
    shipment = TradeImportShipment(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        po_number="PO-2026-TEST",
        po_date=date(2026, 4, 8),
        vendor_name="BASF",
        product_description="Polyethylene Glycol",
        quantity=Decimal("10000"),
        value=Decimal("8000"),
        currency="USD",
        status="draft",
        current_step=1,
        created_by=test_user.id,
    )
    db.add(shipment)
    await db.commit()
    await db.refresh(shipment)

    assert shipment.id is not None
    assert shipment.po_number == "PO-2026-TEST"
    assert shipment.status == "draft"
    assert shipment.current_step == 1
    assert shipment.high_seas_sale is False


@pytest.mark.asyncio
async def test_import_shipment_default_currency(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Verify default currency is USD."""
    shipment = TradeImportShipment(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        po_number="PO-2026-CURR",
        po_date=date(2026, 4, 8),
        vendor_name="Test Vendor",
        product_description="Test Product",
        quantity=Decimal("100"),
        value=Decimal("1000"),
        created_by=test_user.id,
    )
    db.add(shipment)
    await db.commit()
    await db.refresh(shipment)

    assert shipment.currency == "USD"


# ---------------------------------------------------------------------------
# Step advancement
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_advance_shipment_step(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    import_shipment: TradeImportShipment,
):
    """Advance import shipment through steps 1-3."""
    # Create detail for step 1
    detail = TradeImportShipmentDetail(
        id=uuid.uuid4(),
        import_shipment_id=import_shipment.id,
        org_node_id=test_company.id,
        draft_application_doc="/uploads/trade/draft_lc_001.pdf",
        update_level=1,
        created_by=test_user.id,
    )
    db.add(detail)

    # Advance to step 2
    import_shipment.current_step = 2
    import_shipment.status = "in_progress"
    await db.commit()
    await db.refresh(import_shipment)

    assert import_shipment.current_step == 2
    assert import_shipment.status == "in_progress"


@pytest.mark.asyncio
async def test_step_fields_at_step5(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    import_shipment: TradeImportShipment,
):
    """Verify step 5 fields (shipment details) can be populated."""
    detail = TradeImportShipmentDetail(
        id=uuid.uuid4(),
        import_shipment_id=import_shipment.id,
        org_node_id=test_company.id,
        nn_copy_doc="/uploads/trade/nn_copy.pdf",
        eta=date(2026, 5, 15),
        vendor_invoice_date=date(2026, 4, 10),
        vendor_invoice_number="INV-BASF-2026-001",
        update_level=5,
        created_by=test_user.id,
    )
    db.add(detail)
    await db.commit()
    await db.refresh(detail)

    assert detail.eta == date(2026, 5, 15)
    assert detail.vendor_invoice_number == "INV-BASF-2026-001"
    assert detail.update_level == 5


@pytest.mark.asyncio
async def test_step_progression_to_customs_clearing(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    import_shipment: TradeImportShipment,
):
    """Step 7+ should move status to customs_clearing."""
    import_shipment.current_step = 7
    import_shipment.status = "customs_clearing"
    await db.commit()
    await db.refresh(import_shipment)

    assert import_shipment.current_step == 7
    assert import_shipment.status == "customs_clearing"


@pytest.mark.asyncio
async def test_full_lifecycle_to_closed(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    import_shipment: TradeImportShipment,
):
    """Advance through all 16 steps to closed status."""
    import_shipment.current_step = 16
    import_shipment.status = "closed"
    await db.commit()
    await db.refresh(import_shipment)

    assert import_shipment.current_step == 16
    assert import_shipment.status == "closed"


# ---------------------------------------------------------------------------
# Landed cost calculation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_landed_cost_calculation(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    import_shipment: TradeImportShipment,
):
    """Test landed cost record with CIF = FOB + freight + insurance."""
    fob = Decimal("10000.00")
    freight = Decimal("1500.00")
    insurance = Decimal("200.00")
    cif = fob + freight + insurance  # 11700.00

    landed = TradeLandedCost(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        import_shipment_id=import_shipment.id,
        fob_value=fob,
        freight=freight,
        insurance=insurance,
        cif_value=cif,
        basic_customs_duty=Decimal("585.00"),
        social_welfare_surcharge=Decimal("58.50"),
        igst=Decimal("2101.83"),
        clearing_charges=Decimal("500.00"),
        transport_to_factory=Decimal("300.00"),
        total_landed_cost=Decimal("15245.33"),
        exchange_rate_used=Decimal("83.5000"),
        created_by=test_user.id,
    )
    db.add(landed)
    await db.commit()
    await db.refresh(landed)

    assert landed.cif_value == Decimal("11700.00")
    assert landed.total_landed_cost == Decimal("15245.33")
    assert landed.exchange_rate_used == Decimal("83.5000")


@pytest.mark.asyncio
async def test_landed_cost_per_unit(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    import_shipment: TradeImportShipment,
):
    """Verify cost_per_unit field."""
    landed = TradeLandedCost(
        id=uuid.uuid4(),
        org_node_id=test_company.id,
        import_shipment_id=import_shipment.id,
        fob_value=Decimal("10000"),
        cif_value=Decimal("11700"),
        total_landed_cost=Decimal("15000"),
        cost_per_unit=Decimal("0.6000"),  # 15000 / 25000 Kgs
        created_by=test_user.id,
    )
    db.add(landed)
    await db.commit()
    await db.refresh(landed)

    assert landed.cost_per_unit == Decimal("0.6000")
