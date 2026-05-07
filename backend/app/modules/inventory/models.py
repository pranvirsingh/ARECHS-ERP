# backend/app/modules/inventory/models.py
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class InvStockItem(Base, UUIDMixin, TimestampMixin):
    """
    Stock item. Synced from Tally (1,150+ items) via Tally Bridge read API.
    Additional local fields for ARECHS-specific tracking.
    """
    __tablename__ = "inv_stock_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    tally_name: Mapped[Optional[str]] = mapped_column(
        String(255), index=True
    )  # Exact name in Tally
    item_code: Mapped[Optional[str]] = mapped_column(
        String(50), unique=True, index=True
    )
    item_name: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[Optional[str]] = mapped_column(
        String(100)
    )  # raw_material, finished_good, packing_material, consumable, spare_part
    stock_group: Mapped[Optional[str]] = mapped_column(
        String(255)
    )  # Tally stock group
    stock_category: Mapped[Optional[str]] = mapped_column(
        String(255)
    )  # Tally stock category
    base_unit: Mapped[Optional[str]] = mapped_column(String(20))  # Kgs, Ltrs, Nos, etc.
    alternate_unit: Mapped[Optional[str]] = mapped_column(String(20))
    conversion_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 6))
    hsn_code: Mapped[Optional[str]] = mapped_column(String(20))
    gst_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(15, 3), default=0)
    opening_value: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    current_stock: Mapped[Decimal] = mapped_column(Numeric(15, 3), default=0)
    min_stock_level: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 3))
    max_stock_level: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 3))
    reorder_level: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 3))
    reorder_quantity: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 3))
    last_synced_from_tally: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    is_synced: Mapped[bool] = mapped_column(
        Boolean, default=False
    )  # True if from Tally sync
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    godown_stocks = relationship("InvGodownStock", back_populates="stock_item")
    alerts = relationship("InvStockAlert", back_populates="stock_item")


class InvGodown(Base, UUIDMixin, TimestampMixin):
    """
    Godown/warehouse location. Synced from Tally (1,121+ godowns).
    """
    __tablename__ = "inv_godown"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    tally_name: Mapped[Optional[str]] = mapped_column(
        String(255), index=True
    )  # Exact name in Tally
    godown_code: Mapped[Optional[str]] = mapped_column(
        String(50), unique=True, index=True
    )
    godown_name: Mapped[str] = mapped_column(String(255))
    parent_godown_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_godown.id")
    )  # Tally godowns can be nested
    address: Mapped[Optional[str]] = mapped_column(Text)
    city: Mapped[Optional[str]] = mapped_column(String(100))
    state: Mapped[Optional[str]] = mapped_column(String(100))
    capacity: Mapped[Optional[str]] = mapped_column(String(100))
    godown_type: Mapped[Optional[str]] = mapped_column(
        String(30)
    )  # main, sub, bonded, cold_storage, open_yard, engineering
    is_bonded: Mapped[bool] = mapped_column(Boolean, default=False)
    contact_person: Mapped[Optional[str]] = mapped_column(String(255))
    contact_phone: Mapped[Optional[str]] = mapped_column(String(20))
    last_synced_from_tally: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    parent = relationship("InvGodown", remote_side="InvGodown.id")
    godown_stocks = relationship("InvGodownStock", back_populates="godown")


class InvGodownStock(Base, UUIDMixin, TimestampMixin):
    """Stock level of a specific item in a specific godown."""
    __tablename__ = "inv_godown_stock"

    stock_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_stock_item.id"), index=True
    )
    godown_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_godown.id"), index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 3), default=0)
    value: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    last_synced_from_tally: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    stock_item = relationship("InvStockItem", back_populates="godown_stocks")
    godown = relationship("InvGodown", back_populates="godown_stocks")


class InvStockTransfer(Base, UUIDMixin, TimestampMixin):
    """Stock transfer between godowns."""
    __tablename__ = "inv_stock_transfer"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    transfer_number: Mapped[str] = mapped_column(
        String(50), unique=True, index=True
    )
    transfer_date: Mapped[date] = mapped_column(Date)
    stock_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_stock_item.id"), index=True
    )
    from_godown_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_godown.id")
    )
    to_godown_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_godown.id")
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    status: Mapped[str] = mapped_column(
        String(20), default="pending"
    )  # pending, approved, in_transit, received, cancelled
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    received_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    received_date: Mapped[Optional[date]] = mapped_column(Date)
    received_qty: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 3))
    remarks: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class InvStockAlert(Base, UUIDMixin, TimestampMixin):
    """Stock level alerts (min/max violations)."""
    __tablename__ = "inv_stock_alert"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    stock_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_stock_item.id"), index=True
    )
    alert_type: Mapped[str] = mapped_column(
        String(20)
    )  # below_min, above_max, below_reorder
    current_level: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    threshold_level: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    is_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    stock_item = relationship("InvStockItem", back_populates="alerts")


class InvEquipment(Base, UUIDMixin, TimestampMixin):
    """
    Equipment tracking (IT equipment, machinery).
    Source: New Erp/WebApplication3/Panel/EquipmentRequest.aspx.cs
    """
    __tablename__ = "inv_equipment"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    equipment_code: Mapped[Optional[str]] = mapped_column(
        String(50), unique=True, index=True
    )
    equipment_name: Mapped[str] = mapped_column(String(255))
    category: Mapped[Optional[str]] = mapped_column(String(100))
    sub_category: Mapped[Optional[str]] = mapped_column(String(100))
    brand: Mapped[Optional[str]] = mapped_column(String(100))
    model: Mapped[Optional[str]] = mapped_column(String(100))
    serial_number: Mapped[Optional[str]] = mapped_column(String(100))
    purchase_date: Mapped[Optional[date]] = mapped_column(Date)
    purchase_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2))
    warranty_expiry: Mapped[Optional[date]] = mapped_column(Date)
    amc_expiry: Mapped[Optional[date]] = mapped_column(Date)
    condition: Mapped[str] = mapped_column(
        String(20), default="good"
    )  # new, good, fair, poor, decommissioned
    location: Mapped[Optional[str]] = mapped_column(String(255))
    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    notes: Mapped[Optional[str]] = mapped_column(Text)
    configuration: Mapped[Optional[dict]] = mapped_column(
        JSONB
    )  # Flexible config fields (RAM, HDD, processor, etc.)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class InvAsset(Base, UUIDMixin, TimestampMixin):
    """
    IT asset allocation and tracking.
    Source: New Erp/WebApplication3/Panel/AdminAddEmployeeAsset.aspx.cs
    """
    __tablename__ = "inv_asset"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    equipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inv_equipment.id"), index=True
    )
    assigned_to: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    assigned_date: Mapped[date] = mapped_column(Date)
    returned_date: Mapped[Optional[date]] = mapped_column(Date)
    return_condition: Mapped[Optional[str]] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(
        String(20), default="active"
    )  # active, returned, lost, damaged
    remarks: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class InvInward(Base, UUIDMixin, TimestampMixin):
    """Goods receipt at stores against a PO schedule. Source: Alpha ERP t_Inward"""
    __tablename__ = "inv_inward"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    po_detail_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # ref to proc_po_item
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    raw_material_name: Mapped[str | None] = mapped_column(String(255))
    mi_no: Mapped[str | None] = mapped_column(String(100), index=True)  # Material Inward number
    po_date: Mapped[date | None] = mapped_column(Date)
    no_of_batches: Mapped[int | None] = mapped_column(Integer)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    inward_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="received")

    batches = relationship("InvInwardBatch", back_populates="inward", cascade="all, delete-orphan")
    legacy_inward_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class InvInwardBatch(Base, UUIDMixin, TimestampMixin):
    """Bag/lot tracking per inward receipt. Source: Alpha ERP t_InwardBatch"""
    __tablename__ = "inv_inward_batch"

    inward_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("inv_inward.id"), index=True)
    bag_no_from: Mapped[int | None] = mapped_column(Integer)
    bag_no_to: Mapped[int | None] = mapped_column(Integer)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    lot_number: Mapped[str | None] = mapped_column(String(100))

    inward = relationship("InvInward", back_populates="batches")
    legacy_inward_batch_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class InvIndentType(Base, UUIDMixin, TimestampMixin):
    """Master lookup for indent types. Source: Alpha ERP Mst_IndentTypes"""
    __tablename__ = "inv_indent_type"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
