"""Tests for the sync orchestrator."""
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.modules.tally_sync.schemas import (
    BridgeDeltaResponse,
    BridgeVoucher,
    BridgeVoucherDetail,
    BridgeInventoryEntry,
    BridgeLedgerEntry,
)
from app.modules.tally_sync.services import sync_one_company_voucher_type


def _make_delta(vouchers):
    return BridgeDeltaResponse(
        company="RMCPL",
        voucher_type="Sales",
        since_alter_id=0,
        count=len(vouchers),
        max_alter_id=max((v.alter_id for v in vouchers), default=0),
        vouchers=vouchers,
    )


def _make_detail(master_id="abc123", alter_id=1041, reference="RM-090-2627", is_cancelled=False):
    return BridgeVoucherDetail(
        master_id=master_id,
        alter_id=alter_id,
        voucher_number="RM2627/0073",
        type="Sales",
        date="2026-04-15",
        party="Aarti Drugs Limited",
        reference=reference,
        narration="",
        amount=100000.0,
        is_cancelled=is_cancelled,
        inventory=[
            BridgeInventoryEntry(stock_item="Product A", quantity="10 KGS", rate=10000.0, amount=100000.0, godown="Main", batch=""),
        ],
        ledger_entries=[
            BridgeLedgerEntry(ledger="Aarti Drugs Limited", amount=-100000.0, is_deemed_positive=False),
            BridgeLedgerEntry(ledger="Sales Account", amount=100000.0, is_deemed_positive=True),
        ],
    )


@pytest.mark.asyncio
async def test_matched_voucher_creates_invoice_and_tally_link(db, da_factory, sample_org_node):
    da = await da_factory(manual_id="RM-090-2627")
    v = BridgeVoucher(
        master_id="abc123", alter_id=1041, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="Aarti Drugs Limited",
        reference="RM-090-2627", narration="", amount=100000.0, is_cancelled=False,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    mock_client.get_voucher_detail.return_value = _make_detail()

    result = await sync_one_company_voucher_type(
        db,
        org_node_id=sample_org_node.id,
        tally_company_key="RMCPL",
        voucher_type="Sales",
        bridge_client=mock_client,
    )

    assert result.pulled == 1
    assert result.matched == 1
    assert result.unmatched == 0
    assert result.new_max_alter_id == 1041

    from app.core.models.tally_xml import TallyLink
    from app.modules.operations.models import OpsInvoice
    link = (await db.execute(
        select(TallyLink).where(TallyLink.tally_master_id == "abc123")
    )).scalar_one()
    assert link.arechs_table == "ops_invoice"
    assert link.tally_alter_id == 1041
    assert link.match_method == "reference"
    assert link.match_confidence == "high"
    assert link.voucher_data is not None
    assert link.voucher_data["inventory"]

    inv = (await db.execute(
        select(OpsInvoice).where(OpsInvoice.id == link.arechs_id)
    )).scalar_one()
    assert inv.dispatch_advice_id == da.id
    assert inv.in_tally is True
    assert inv.created_from_tally is True
    assert inv.status == "active"


@pytest.mark.asyncio
async def test_unmatched_voucher_creates_review_row_and_orphan_invoice(db, sample_org_node):
    v = BridgeVoucher(
        master_id="abc999", alter_id=2000, voucher_number="RM2627/0099",
        type="Sales", date="2026-04-15", party="Unknown Party",
        reference="NONEXISTENT", narration="", amount=50000.0, is_cancelled=False,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    mock_client.get_voucher_detail.return_value = _make_detail(
        master_id="abc999", alter_id=2000, reference="NONEXISTENT"
    )

    result = await sync_one_company_voucher_type(
        db,
        org_node_id=sample_org_node.id,
        tally_company_key="RMCPL",
        voucher_type="Sales",
        bridge_client=mock_client,
    )

    assert result.unmatched == 1

    from app.modules.tally_sync.models import TallyVoucherReview
    from app.core.models.tally_xml import TallyLink
    from app.modules.operations.models import OpsInvoice
    review = (await db.execute(
        select(TallyVoucherReview).where(TallyVoucherReview.tally_master_id == "abc999")
    )).scalar_one()
    assert review.reason == "ref_not_found"
    assert review.resolved_at is None

    link = (await db.execute(
        select(TallyLink).where(TallyLink.tally_master_id == "abc999")
    )).scalar_one()
    assert link.match_method == "orphan"
    assert link.match_confidence == "low"

    inv = (await db.execute(
        select(OpsInvoice).where(OpsInvoice.id == link.arechs_id)
    )).scalar_one()
    assert inv.dispatch_advice_id is None
    assert inv.created_from_tally is True


@pytest.mark.asyncio
async def test_cancelled_voucher_marks_invoice_cancelled(
    db, da_factory, invoice_factory, tally_link_factory, sample_org_node
):
    da = await da_factory(manual_id="RM-090-2627")
    inv = await invoice_factory(
        dispatch_advice_id=da.id, invoice_number="RM2627/0073", in_tally=True,
    )
    await tally_link_factory(
        arechs_table="ops_invoice",
        arechs_id=inv.id,
        tally_master_id="abc123",
        tally_alter_id=1041,
        tally_voucher_type="Sales",
    )
    v = BridgeVoucher(
        master_id="abc123", alter_id=1042, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="Aarti Drugs Limited",
        reference="RM-090-2627", narration="", amount=100000.0, is_cancelled=True,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    detail = _make_detail(alter_id=1042, is_cancelled=True)
    mock_client.get_voucher_detail.return_value = detail

    result = await sync_one_company_voucher_type(
        db,
        org_node_id=sample_org_node.id,
        tally_company_key="RMCPL",
        voucher_type="Sales",
        bridge_client=mock_client,
    )

    assert result.cancelled == 1
    await db.refresh(inv)
    assert inv.status == "cancelled"

    from app.core.models.tally_xml import TallyLink
    link = (await db.execute(
        select(TallyLink).where(TallyLink.tally_master_id == "abc123")
    )).scalar_one()
    assert link.tally_is_cancelled is True
    assert link.tally_alter_id == 1042


@pytest.mark.asyncio
async def test_cursor_advances_after_successful_run(db, sample_org_node, da_factory):
    await da_factory(manual_id="RM-090-2627")
    v = BridgeVoucher(
        master_id="abc123", alter_id=1041, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="X", reference="RM-090-2627",
        narration="", amount=100000.0, is_cancelled=False,
    )

    mock_client = AsyncMock()
    mock_client.get_delta.return_value = _make_delta([v])
    mock_client.get_voucher_detail.return_value = _make_detail()

    await sync_one_company_voucher_type(
        db, sample_org_node.id, "RMCPL", "Sales", mock_client
    )

    from app.modules.tally_sync.models import TallySyncState
    state = (await db.execute(
        select(TallySyncState).where(
            TallySyncState.org_node_id == sample_org_node.id,
            TallySyncState.voucher_type == "Sales",
        )
    )).scalar_one()
    assert state.last_alter_id == 1041
    assert state.last_success_at is not None
    assert state.last_error is None
