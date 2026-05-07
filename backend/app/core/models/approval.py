import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class ApprovalChainConfig(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "approval_chain_config"

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    entity_type: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    steps = relationship("ApprovalStep", back_populates="chain", order_by="ApprovalStep.step_order")


class ApprovalStep(Base, UUIDMixin):
    __tablename__ = "approval_step"

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_chain_config.id")
    )
    step_order: Mapped[int] = mapped_column(Integer)
    approver_type: Mapped[str] = mapped_column(String(50))  # specific_user, reports_to, role, org_node_head
    approver_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    can_skip: Mapped[bool] = mapped_column(Boolean, default=False)
    timeout_hours: Mapped[int | None] = mapped_column(Integer)
    chain = relationship("ApprovalChainConfig", back_populates="steps")


class ApprovalInstance(Base, UUIDMixin):
    __tablename__ = "approval_instance"

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_chain_config.id")
    )
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(50), default="pending")  # pending, approved, rejected, escalated
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actions = relationship("ApprovalAction", back_populates="instance", order_by="ApprovalAction.acted_at")


class ApprovalAction(Base, UUIDMixin):
    __tablename__ = "approval_action"

    instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_instance.id")
    )
    step_order: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(50))  # approved, rejected, escalated, skipped
    acted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    remarks: Mapped[str | None] = mapped_column(Text)
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    instance = relationship("ApprovalInstance", back_populates="actions")
