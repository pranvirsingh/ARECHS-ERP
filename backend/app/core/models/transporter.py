import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class Transporter(Base, UUIDMixin, TimestampMixin):
    """Shared transporter master used by Operations, Procurement, and Inventory."""
    __tablename__ = "transporter"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    contact_person: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    gst_no: Mapped[str | None] = mapped_column(String(50))
    pan_no: Mapped[str | None] = mapped_column(String(50))
    contract_details: Mapped[str | None] = mapped_column(Text)
    vehicle_types: Mapped[str | None] = mapped_column(String(500))  # comma-separated
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    branches = relationship("TransporterBranch", back_populates="transporter", cascade="all, delete-orphan")

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class TransporterBranch(Base, UUIDMixin, TimestampMixin):
    """Branch office of a transporter."""
    __tablename__ = "transporter_branch"

    transporter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transporter.id"), index=True
    )
    branch_name: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    contact_person: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))

    transporter = relationship("Transporter", back_populates="branches")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
