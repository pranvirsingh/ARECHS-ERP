"""Pure async functions to match Tally vouchers to ARECHS rows.

No DB writes — returns a MatchResult that the caller acts on.

Matching architecture: existing TallyLink table is the canonical Tally<->ARECHS
cross-ref. We look up by (org_node_id, tally_master_id) on tally_link to detect
re-syncs, then by DispatchAdvice.manual_id to find the parent DA.
"""
from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.tally_xml import TallyLink
from app.modules.operations.models import DispatchAdvice, OpsInvoice
from app.modules.tally_sync.schemas import BridgeVoucher


class MatchReason(str, enum.Enum):
    MATCHED_BY_REFERENCE = "matched_by_reference"
    MATCHED_EXISTING_INVOICE = "matched_existing_invoice"
    NO_REFERENCE = "no_reference"
    REF_NOT_FOUND = "ref_not_found"
    CONFLICT = "conflict"


@dataclass
class MatchResult:
    reason: MatchReason
    dispatch_advice_id: uuid.UUID | None = None
    invoice_id: uuid.UUID | None = None
    tally_link_id: uuid.UUID | None = None
    dead_letter: bool = False
    notes: str | None = None


async def match_sales_voucher(
    db: AsyncSession,
    org_node_id: uuid.UUID,
    voucher: BridgeVoucher,
) -> MatchResult:
    """Match a Tally Sales voucher to an existing ARECHS DA / invoice.

    Strategy:
      1. If (org_node_id, tally_master_id) already has a TallyLink row ->
         MATCHED_EXISTING_INVOICE (idempotent re-sync; caller updates).
      2. If REFERENCE empty -> NO_REFERENCE, dead-letter.
      3. If REFERENCE matches DispatchAdvice.manual_id in same org_node:
           a. DA has no invoice yet -> MATCHED_BY_REFERENCE (caller creates invoice + link).
           b. DA already has invoice(s) but none link this master_id -> CONFLICT, dead-letter.
      4. REFERENCE doesn't match any DA -> REF_NOT_FOUND, dead-letter.
    """
    # 1. Existing-link check (idempotent re-sync)
    link_q = select(TallyLink).where(
        TallyLink.org_node_id == org_node_id,
        TallyLink.tally_master_id == voucher.master_id,
    )
    existing_link = (await db.execute(link_q)).scalar_one_or_none()
    if existing_link is not None:
        return MatchResult(
            reason=MatchReason.MATCHED_EXISTING_INVOICE,
            invoice_id=(
                existing_link.arechs_id
                if existing_link.arechs_table == "ops_invoice"
                else None
            ),
            tally_link_id=existing_link.id,
        )

    # 2. Reference empty
    if not voucher.reference.strip():
        return MatchResult(reason=MatchReason.NO_REFERENCE, dead_letter=True)

    # 3. Reference -> DA lookup
    da_q = select(DispatchAdvice).where(
        DispatchAdvice.org_node_id == org_node_id,
        DispatchAdvice.manual_id == voucher.reference.strip(),
    )
    da = (await db.execute(da_q)).scalar_one_or_none()
    if da is None:
        return MatchResult(
            reason=MatchReason.REF_NOT_FOUND,
            dead_letter=True,
            notes=f"No DA found with manual_id={voucher.reference!r}",
        )

    inv_q = select(OpsInvoice).where(OpsInvoice.dispatch_advice_id == da.id)
    invoices = (await db.execute(inv_q)).scalars().all()

    if not invoices:
        return MatchResult(
            reason=MatchReason.MATCHED_BY_REFERENCE,
            dispatch_advice_id=da.id,
        )

    # DA has invoice(s) but none linked to this master_id (we already checked Step 1).
    return MatchResult(
        reason=MatchReason.CONFLICT,
        dispatch_advice_id=da.id,
        invoice_id=invoices[0].id,
        dead_letter=True,
        notes=(
            f"DA {da.manual_id} already has {len(invoices)} invoice(s); "
            f"none linked to Tally master_id={voucher.master_id!r}. "
            f"Existing invoice IDs: {[str(i.id) for i in invoices]}"
        ),
    )
