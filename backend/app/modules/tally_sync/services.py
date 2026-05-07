"""Sync orchestrator: pull -> match -> write -> cursor update.

Architecture:
  - One TallyLink row per Tally voucher pulled (cross-ref to ARECHS row).
  - One ops_invoice row per matched/orphaned sales voucher.
  - Cancellations: invoice.status='cancelled' + tally_link.tally_is_cancelled=true.
  - voucher_data (full payload) lives on tally_link, not on ops_invoice.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.org import OrgNode
from app.core.models.tally_xml import TallyLink
from app.modules.operations.models import OpsInvoice
from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.matchers import MatchReason, match_sales_voucher
from app.modules.tally_sync.models import TallySyncState, TallyVoucherReview
from app.modules.tally_sync.schemas import (
    BridgeVoucher,
    BridgeVoucherDetail,
    SyncRunResult,
)

logger = logging.getLogger(__name__)


def _parse_date(s: str | None) -> date | None:
    """Parse YYYY-MM-DD bridge date string -> date object. None on empty/invalid."""
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None


async def _get_or_create_state(
    db: AsyncSession,
    org_node_id: uuid.UUID,
    tally_company_key: str,
    voucher_type: str,
) -> TallySyncState:
    q = select(TallySyncState).where(
        TallySyncState.org_node_id == org_node_id,
        TallySyncState.tally_company_key == tally_company_key,
        TallySyncState.voucher_type == voucher_type,
    )
    state = (await db.execute(q)).scalar_one_or_none()
    if state:
        return state
    state = TallySyncState(
        org_node_id=org_node_id,
        tally_company_key=tally_company_key,
        voucher_type=voucher_type,
        last_alter_id=0,
    )
    db.add(state)
    await db.flush()
    return state


async def _upsert_review(
    db: AsyncSession,
    *,
    org_node_id: uuid.UUID,
    tally_company_key: str,
    voucher_type: str,
    voucher: BridgeVoucher,
    detail: BridgeVoucherDetail,
    reason: str,
    notes: str | None,
):
    payload = detail.model_dump()
    voucher_date = _parse_date(voucher.date)
    stmt = pg_insert(TallyVoucherReview).values(
        org_node_id=org_node_id,
        tally_company_key=tally_company_key,
        voucher_type=voucher_type,
        tally_master_id=voucher.master_id,
        tally_alter_id=voucher.alter_id,
        voucher_number=voucher.voucher_number or None,
        voucher_date=voucher_date,
        party=voucher.party or None,
        amount=Decimal(str(voucher.amount)),
        reference=voucher.reference or None,
        voucher_data=payload,
        reason=reason,
        notes=notes,
    ).on_conflict_do_update(
        constraint="ux_tally_voucher_review_node_master",
        set_={
            "tally_alter_id": voucher.alter_id,
            "voucher_data": payload,
            "reason": reason,
            "notes": notes,
        },
        where=TallyVoucherReview.resolved_at.is_(None),
    )
    await db.execute(stmt)


def _build_tally_link(
    *,
    org_node_id: uuid.UUID,
    arechs_table: str,
    arechs_id: uuid.UUID,
    voucher: BridgeVoucher,
    detail: BridgeVoucherDetail,
    match_method: str,
    match_confidence: str,
) -> TallyLink:
    return TallyLink(
        id=uuid.uuid4(),
        org_node_id=org_node_id,
        arechs_table=arechs_table,
        arechs_id=arechs_id,
        tally_voucher_type=voucher.type,
        tally_voucher_number=voucher.voucher_number or None,
        tally_date=_parse_date(voucher.date),
        tally_amount=f"{voucher.amount:.2f}",
        tally_party_ledger=voucher.party or None,
        tally_narration=voucher.narration or None,
        tally_master_id=voucher.master_id,
        tally_alter_id=voucher.alter_id,
        tally_reference=voucher.reference or None,
        tally_is_cancelled=voucher.is_cancelled,
        voucher_data=detail.model_dump(),
        match_method=match_method,
        match_confidence=match_confidence,
    )


async def _update_existing_link(
    db: AsyncSession,
    link_id: uuid.UUID,
    voucher: BridgeVoucher,
    detail: BridgeVoucherDetail,
):
    link_q = select(TallyLink).where(TallyLink.id == link_id)
    link = (await db.execute(link_q)).scalar_one()
    link.tally_alter_id = voucher.alter_id
    link.tally_is_cancelled = voucher.is_cancelled
    link.voucher_data = detail.model_dump()
    link.tally_narration = voucher.narration or link.tally_narration
    link.tally_amount = f"{voucher.amount:.2f}"
    return link


async def sync_one_company_voucher_type(
    db: AsyncSession,
    org_node_id: uuid.UUID,
    tally_company_key: str,
    voucher_type: str,
    bridge_client: BridgeClient,
    batch_limit: int = 500,
    since_master_id_override: int | None = None,
) -> SyncRunResult:
    """Pull delta from bridge, match each voucher, persist results, advance cursor.

    `since_master_id_override` is used by the backfill script to paginate by
    master_id (in-memory cursor). The DB sync_state only tracks last_alter_id;
    backfill carries master_id locally across iterations.
    """
    started = datetime.now(timezone.utc)
    state = await _get_or_create_state(db, org_node_id, tally_company_key, voucher_type)

    pulled = matched = unmatched = updated = cancelled = errors = 0
    new_max_alter_id = state.last_alter_id
    new_max_master_id = since_master_id_override or 0

    def _mid_int(s: str) -> int:
        try:
            return int(s)
        except (ValueError, TypeError):
            return 0

    try:
        delta = await bridge_client.get_delta(
            company=tally_company_key,
            voucher_type=voucher_type,
            since_alter_id=state.last_alter_id,
            limit=batch_limit,
            since_master_id=since_master_id_override or 0,
        )
    except Exception as e:
        state.last_error = str(e)
        state.last_sync_at = started
        await db.commit()
        logger.exception("Failed to pull delta from bridge")
        return SyncRunResult(
            org_node_id=org_node_id, voucher_type=voucher_type,
            started_at=started, ended_at=datetime.now(timezone.utc),
            pulled=0, matched=0, unmatched=0, updated=0, cancelled=0, errors=1,
            new_max_alter_id=state.last_alter_id,
            new_max_master_id=new_max_master_id,
        )

    pulled = delta.count

    for voucher in delta.vouchers:
        try:
            detail = await bridge_client.get_voucher_detail(
                company=tally_company_key, master_id=voucher.master_id
            )

            mr = await match_sales_voucher(db, org_node_id=org_node_id, voucher=voucher)

            # Re-sync path
            if mr.reason == MatchReason.MATCHED_EXISTING_INVOICE and mr.tally_link_id:
                await _update_existing_link(db, mr.tally_link_id, voucher, detail)
                if mr.invoice_id:
                    inv_q = select(OpsInvoice).where(OpsInvoice.id == mr.invoice_id)
                    inv = (await db.execute(inv_q)).scalar_one()
                    inv.in_tally = True
                    if voucher.is_cancelled and inv.status != "cancelled":
                        inv.status = "cancelled"
                        cancelled += 1
                    else:
                        updated += 1
                else:
                    updated += 1

            # Clean match path
            elif mr.reason == MatchReason.MATCHED_BY_REFERENCE:
                inv = OpsInvoice(
                    id=uuid.uuid4(),
                    org_node_id=org_node_id,
                    dispatch_advice_id=mr.dispatch_advice_id,
                    invoice_number=voucher.voucher_number or f"TALLY-{voucher.master_id[:12]}",
                    invoice_date=_parse_date(voucher.date) or datetime.now(timezone.utc).date(),
                    total_amount=Decimal(str(voucher.amount)),
                    status="cancelled" if voucher.is_cancelled else "active",
                    in_tally=True,
                    created_from_tally=True,
                )
                db.add(inv)
                await db.flush()
                db.add(_build_tally_link(
                    org_node_id=org_node_id,
                    arechs_table="ops_invoice",
                    arechs_id=inv.id,
                    voucher=voucher,
                    detail=detail,
                    match_method="reference",
                    match_confidence="high",
                ))
                if voucher.is_cancelled:
                    cancelled += 1
                else:
                    matched += 1

            # Unmatched paths
            else:
                await _upsert_review(
                    db,
                    org_node_id=org_node_id,
                    tally_company_key=tally_company_key,
                    voucher_type=voucher_type,
                    voucher=voucher,
                    detail=detail,
                    reason=mr.reason.value,
                    notes=mr.notes,
                )
                # CONFLICT: don't create invoice. Others: orphan invoice + link.
                if mr.reason != MatchReason.CONFLICT:
                    inv = OpsInvoice(
                        id=uuid.uuid4(),
                        org_node_id=org_node_id,
                        dispatch_advice_id=None,
                        invoice_number=voucher.voucher_number or f"TALLY-ORPHAN-{voucher.master_id[:12]}",
                        invoice_date=_parse_date(voucher.date) or datetime.now(timezone.utc).date(),
                        total_amount=Decimal(str(voucher.amount)),
                        status="cancelled" if voucher.is_cancelled else "active",
                        in_tally=True,
                        created_from_tally=True,
                    )
                    db.add(inv)
                    await db.flush()
                    db.add(_build_tally_link(
                        org_node_id=org_node_id,
                        arechs_table="ops_invoice",
                        arechs_id=inv.id,
                        voucher=voucher,
                        detail=detail,
                        match_method="orphan",
                        match_confidence="low",
                    ))
                unmatched += 1

            new_max_alter_id = max(new_max_alter_id, voucher.alter_id)
            new_max_master_id = max(new_max_master_id, _mid_int(voucher.master_id))

        except Exception:
            errors += 1
            logger.exception("Voucher %s failed", voucher.master_id)

    state.last_alter_id = new_max_alter_id
    state.last_sync_at = datetime.now(timezone.utc)
    if errors == 0:
        state.last_success_at = state.last_sync_at
        state.last_error = None
    else:
        state.last_error = f"{errors} voucher errors in last run"

    await db.commit()

    return SyncRunResult(
        org_node_id=org_node_id, voucher_type=voucher_type,
        started_at=started, ended_at=datetime.now(timezone.utc),
        pulled=pulled, matched=matched, unmatched=unmatched,
        updated=updated, cancelled=cancelled, errors=errors,
        new_max_alter_id=new_max_alter_id,
        new_max_master_id=new_max_master_id,
    )


VOUCHER_KINDS = (
    "Sales",
    "Purchase",
    "Receipt",
    "Payment",
    "Journal",
    "Contra",
    "Debit Note",
    "Credit Note",
)


def _company_keys_for(node: OrgNode) -> list[str]:
    """Return tally_company_keys array, falling back to single legacy key."""
    keys = list(node.tally_company_keys or [])
    if keys:
        return keys
    if node.tally_company_key:
        return [node.tally_company_key]
    return []


async def sync_all_companies_sales(db: AsyncSession, bridge_client: BridgeClient) -> list[SyncRunResult]:
    """Iterate every (org_node, tally_company_key) pair and sync Sales vouchers."""
    q = select(OrgNode)
    nodes = (await db.execute(q)).scalars().all()

    results: list[SyncRunResult] = []
    for node in nodes:
        for key in _company_keys_for(node):
            try:
                r = await sync_one_company_voucher_type(
                    db,
                    org_node_id=node.id,
                    tally_company_key=key,
                    voucher_type="Sales",
                    bridge_client=bridge_client,
                )
                results.append(r)
            except Exception:
                logger.exception("Sync failed for %s", key)
    return results


async def sync_all_companies_all_kinds(
    db: AsyncSession,
    bridge_client: BridgeClient,
    voucher_kinds: tuple[str, ...] = VOUCHER_KINDS,
    batch_limit: int = 500,
) -> list[SyncRunResult]:
    """Sync every voucher kind for every (org_node, tally_company_key) pair."""
    q = select(OrgNode)
    nodes = (await db.execute(q)).scalars().all()

    results: list[SyncRunResult] = []
    for node in nodes:
        for key in _company_keys_for(node):
            for kind in voucher_kinds:
                try:
                    r = await sync_one_company_voucher_type(
                        db,
                        org_node_id=node.id,
                        tally_company_key=key,
                        voucher_type=kind,
                        bridge_client=bridge_client,
                        batch_limit=batch_limit,
                    )
                    results.append(r)
                except Exception:
                    logger.exception("Sync failed for %s/%s", key, kind)
    return results
