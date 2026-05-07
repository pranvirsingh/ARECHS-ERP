"""Pydantic schemas for tally_sync — bridge responses + admin API."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field


# === Bridge response schemas ===

class BridgeVoucher(BaseModel):
    """Voucher list item from /vouchers or /vouchers/delta."""
    master_id: str
    alter_id: int
    voucher_number: str
    type: str
    date: str  # YYYY-MM-DD
    party: str
    reference: str = ""
    narration: str = ""
    amount: float
    is_cancelled: bool = False


class BridgeInventoryEntry(BaseModel):
    stock_item: str
    quantity: str = ""
    rate: float = 0
    amount: float = 0
    godown: str = ""
    batch: str = ""


class BridgeLedgerEntry(BaseModel):
    ledger: str
    amount: float
    is_deemed_positive: bool


class BridgeVoucherDetail(BridgeVoucher):
    """Full voucher with line items + ledger entries."""
    inventory: list[BridgeInventoryEntry] = Field(default_factory=list)
    ledger_entries: list[BridgeLedgerEntry] = Field(default_factory=list)


class BridgeDeltaResponse(BaseModel):
    company: str
    voucher_type: str
    since_alter_id: int
    since_master_id: int = 0
    count: int
    max_alter_id: int
    max_master_id: int = 0
    vouchers: list[BridgeVoucher]


# === Admin API schemas ===

class TallySyncStateOut(BaseModel):
    org_node_id: uuid.UUID
    tally_company_key: str
    voucher_type: str
    last_alter_id: int
    last_sync_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    is_locked: bool


class TallyVoucherReviewOut(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    tally_company_key: str
    voucher_type: str
    tally_master_id: str
    tally_alter_id: int
    voucher_number: str | None
    voucher_date: date | None
    party: str | None
    amount: Decimal | None
    reference: str | None
    reason: str
    notes: str | None
    resolved_at: datetime | None
    resolution_action: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class TallyVoucherReviewResolution(BaseModel):
    action: Literal["manual_link", "create_da", "ignore", "reprocess"]
    target_id: uuid.UUID | None = None
    notes: str | None = None


class SyncRunResult(BaseModel):
    org_node_id: uuid.UUID
    voucher_type: str
    started_at: datetime
    ended_at: datetime
    pulled: int
    matched: int
    unmatched: int
    updated: int
    cancelled: int
    errors: int
    new_max_alter_id: int
    new_max_master_id: int = 0
