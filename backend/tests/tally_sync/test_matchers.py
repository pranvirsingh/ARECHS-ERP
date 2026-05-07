"""Tests for voucher matcher."""
import pytest

from app.modules.tally_sync.matchers import (
    MatchReason,
    MatchResult,
    match_sales_voucher,
)
from app.modules.tally_sync.schemas import BridgeVoucher


def make_voucher(
    reference="RM-090-2627",
    amount=100000.0,
    party="Aarti Drugs Limited",
    is_cancelled=False,
    master_id="abc123",
    alter_id=1041,
):
    return BridgeVoucher(
        master_id=master_id,
        alter_id=alter_id,
        voucher_number="RM2627/0073",
        type="Sales",
        date="2026-04-15",
        party=party,
        reference=reference,
        narration="",
        amount=amount,
        is_cancelled=is_cancelled,
    )


@pytest.mark.asyncio
async def test_match_by_reference_to_existing_da(db, da_factory):
    """Sales voucher REFERENCE matches an existing DA with no invoice -> matched."""
    da = await da_factory(manual_id="RM-090-2627")
    v = make_voucher(reference="RM-090-2627")

    result = await match_sales_voucher(db, org_node_id=da.org_node_id, voucher=v)

    assert isinstance(result, MatchResult)
    assert result.reason == MatchReason.MATCHED_BY_REFERENCE
    assert result.dispatch_advice_id == da.id
    assert result.dead_letter is False


@pytest.mark.asyncio
async def test_unmatched_when_reference_empty(db, sample_org_node):
    v = make_voucher(reference="")

    result = await match_sales_voucher(db, org_node_id=sample_org_node.id, voucher=v)

    assert result.reason == MatchReason.NO_REFERENCE
    assert result.dispatch_advice_id is None
    assert result.dead_letter is True


@pytest.mark.asyncio
async def test_unmatched_when_reference_not_found(db, sample_org_node):
    v = make_voucher(reference="NONEXISTENT-XYZ")

    result = await match_sales_voucher(db, org_node_id=sample_org_node.id, voucher=v)

    assert result.reason == MatchReason.REF_NOT_FOUND
    assert result.dispatch_advice_id is None
    assert result.dead_letter is True


@pytest.mark.asyncio
async def test_conflict_when_da_already_has_invoice_without_tally_link(
    db, da_factory, invoice_factory
):
    """DA already has an invoice but no TallyLink for our master_id -> conflict."""
    da = await da_factory(manual_id="RM-090-2627")
    await invoice_factory(dispatch_advice_id=da.id, invoice_number="EXISTING-001")
    v = make_voucher(reference="RM-090-2627", master_id="abc123")

    result = await match_sales_voucher(db, org_node_id=da.org_node_id, voucher=v)

    assert result.reason == MatchReason.CONFLICT
    assert result.dead_letter is True
    assert "abc123" in (result.notes or "")


@pytest.mark.asyncio
async def test_idempotent_when_existing_tally_link(
    db, da_factory, invoice_factory, tally_link_factory
):
    """A TallyLink already exists for this master_id -> MATCHED_EXISTING_INVOICE."""
    da = await da_factory(manual_id="RM-090-2627")
    inv = await invoice_factory(dispatch_advice_id=da.id, invoice_number="RM2627/0073")
    link = await tally_link_factory(
        arechs_table="ops_invoice",
        arechs_id=inv.id,
        tally_master_id="abc123",
        tally_alter_id=1000,
    )
    v = make_voucher(reference="RM-090-2627", master_id="abc123")

    result = await match_sales_voucher(db, org_node_id=da.org_node_id, voucher=v)

    assert result.reason == MatchReason.MATCHED_EXISTING_INVOICE
    assert result.invoice_id == inv.id
    assert result.tally_link_id == link.id
    assert result.dead_letter is False
