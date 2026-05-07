"""Tally sync state + dead-letter review models."""
from __future__ import annotations

import uuid
from datetime import datetime, date
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base


class TallySyncState(Base):
    __tablename__ = "tally_sync_state"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False
    )
    tally_company_key: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    voucher_type: Mapped[str] = mapped_column(String(50), nullable=False)
    last_alter_id: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "org_node_id",
            "tally_company_key",
            "voucher_type",
            name="ux_tally_sync_state_node_company_type",
        ),
    )


class TallyVoucherReview(Base):
    __tablename__ = "tally_voucher_review"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id", ondelete="CASCADE"), nullable=False
    )
    tally_company_key: Mapped[str] = mapped_column(String(20), nullable=False)
    voucher_type: Mapped[str] = mapped_column(String(50), nullable=False)
    tally_master_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tally_alter_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    voucher_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    voucher_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    party: Mapped[str | None] = mapped_column(String(255), nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    voucher_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(String(50), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    resolution_action: Mapped[str | None] = mapped_column(String(50), nullable=True)
    resolution_target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "org_node_id",
            "tally_company_key",
            "tally_master_id",
            name="ux_tally_voucher_review_node_master",
        ),
    )
