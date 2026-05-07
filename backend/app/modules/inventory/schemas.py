"""Inventory module Pydantic schemas.

Request/response models for stock items, godowns, stock transfers, alerts,
equipment, and asset allocations.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel


# --------------------------------------------------------------------------
# Stock Item
# --------------------------------------------------------------------------

class StockItemUpdate(BaseModel):
    item_code: Optional[str] = None
    item_name: Optional[str] = None
    category: Optional[str] = None
    base_unit: Optional[str] = None
    alternate_unit: Optional[str] = None
    conversion_factor: Optional[Decimal] = None
    hsn_code: Optional[str] = None
    gst_rate: Optional[Decimal] = None
    min_stock_level: Optional[Decimal] = None
    max_stock_level: Optional[Decimal] = None
    reorder_level: Optional[Decimal] = None
    reorder_quantity: Optional[Decimal] = None
    is_active: Optional[bool] = None


class StockItemResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    tally_name: Optional[str] = None
    item_code: Optional[str] = None
    item_name: str
    category: Optional[str] = None
    stock_group: Optional[str] = None
    stock_category: Optional[str] = None
    base_unit: Optional[str] = None
    alternate_unit: Optional[str] = None
    conversion_factor: Optional[Decimal] = None
    hsn_code: Optional[str] = None
    gst_rate: Optional[Decimal] = None
    opening_balance: Decimal = Decimal("0")
    opening_value: Decimal = Decimal("0")
    current_stock: Decimal = Decimal("0")
    min_stock_level: Optional[Decimal] = None
    max_stock_level: Optional[Decimal] = None
    reorder_level: Optional[Decimal] = None
    reorder_quantity: Optional[Decimal] = None
    last_synced_from_tally: Optional[datetime] = None
    is_synced: bool = False
    is_active: bool = True
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class StockItemList(BaseModel):
    items: list[StockItemResponse]
    total: int
    page: int
    page_size: int


# --------------------------------------------------------------------------
# Godown
# --------------------------------------------------------------------------

class GodownResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    tally_name: Optional[str] = None
    godown_code: Optional[str] = None
    godown_name: str
    parent_godown_id: Optional[uuid.UUID] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    capacity: Optional[str] = None
    godown_type: Optional[str] = None
    is_bonded: bool = False
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    last_synced_from_tally: Optional[datetime] = None
    is_active: bool = True
    created_at: datetime

    class Config:
        from_attributes = True


class GodownDetailResponse(GodownResponse):
    """Godown with its stock levels."""
    stocks: list["GodownStockResponse"] = []


# --------------------------------------------------------------------------
# Godown Stock
# --------------------------------------------------------------------------

class GodownStockResponse(BaseModel):
    id: uuid.UUID
    stock_item_id: uuid.UUID
    godown_id: uuid.UUID
    item_name: Optional[str] = None
    godown_name: Optional[str] = None
    quantity: Decimal = Decimal("0")
    value: Decimal = Decimal("0")
    last_synced_from_tally: Optional[datetime] = None

    class Config:
        from_attributes = True


class GodownStockList(BaseModel):
    items: list[GodownStockResponse]
    total: int
    page: int
    page_size: int


# --------------------------------------------------------------------------
# Stock Transfer
# --------------------------------------------------------------------------

class StockTransferCreate(BaseModel):
    stock_item_id: uuid.UUID
    from_godown_id: uuid.UUID
    to_godown_id: uuid.UUID
    quantity: Decimal
    transfer_date: date
    remarks: Optional[str] = None


class StockTransferReceive(BaseModel):
    received_qty: Decimal
    remarks: Optional[str] = None


class StockTransferResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    transfer_number: str
    transfer_date: date
    stock_item_id: uuid.UUID
    from_godown_id: uuid.UUID
    to_godown_id: uuid.UUID
    quantity: Decimal
    status: str
    approved_by: Optional[uuid.UUID] = None
    received_by: Optional[uuid.UUID] = None
    received_date: Optional[date] = None
    received_qty: Optional[Decimal] = None
    remarks: Optional[str] = None
    created_by: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Stock Alert
# --------------------------------------------------------------------------

class StockAlertResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    stock_item_id: uuid.UUID
    item_name: Optional[str] = None
    alert_type: str
    current_level: Decimal
    threshold_level: Decimal
    is_acknowledged: bool = False
    acknowledged_by: Optional[uuid.UUID] = None
    acknowledged_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Equipment
# --------------------------------------------------------------------------

class EquipmentCreate(BaseModel):
    equipment_code: Optional[str] = None
    equipment_name: str
    category: Optional[str] = None
    sub_category: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    purchase_date: Optional[date] = None
    purchase_cost: Optional[Decimal] = None
    warranty_expiry: Optional[date] = None
    amc_expiry: Optional[date] = None
    condition: str = "good"
    location: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None
    configuration: Optional[dict] = None


class EquipmentUpdate(BaseModel):
    equipment_name: Optional[str] = None
    category: Optional[str] = None
    sub_category: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    purchase_date: Optional[date] = None
    purchase_cost: Optional[Decimal] = None
    warranty_expiry: Optional[date] = None
    amc_expiry: Optional[date] = None
    condition: Optional[str] = None
    location: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None
    configuration: Optional[dict] = None


class EquipmentResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    equipment_code: Optional[str] = None
    equipment_name: str
    category: Optional[str] = None
    sub_category: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    purchase_date: Optional[date] = None
    purchase_cost: Optional[Decimal] = None
    warranty_expiry: Optional[date] = None
    amc_expiry: Optional[date] = None
    condition: str = "good"
    location: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None
    configuration: Optional[dict] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Asset Allocation
# --------------------------------------------------------------------------

class AssetCreate(BaseModel):
    equipment_id: uuid.UUID
    assigned_to: uuid.UUID
    assigned_date: date
    remarks: Optional[str] = None


class AssetReturnRequest(BaseModel):
    return_condition: str = "good"
    remarks: Optional[str] = None


class AssetResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    equipment_id: uuid.UUID
    assigned_to: uuid.UUID
    assigned_date: date
    returned_date: Optional[date] = None
    return_condition: Optional[str] = None
    status: str = "active"
    remarks: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Tally Sync
# --------------------------------------------------------------------------

class TallySyncResponse(BaseModel):
    """Response after triggering or completing a Tally sync."""
    status: str
    message: str
    stock_items: Optional[dict] = None
    godowns: Optional[dict] = None
    godown_stock: Optional[dict] = None


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

class InventoryDashboard(BaseModel):
    total_stock_items: int = 0
    active_stock_items: int = 0
    total_godowns: int = 0
    active_alerts: int = 0
    pending_transfers: int = 0
    total_equipment: int = 0
    low_stock_items: int = 0


# Rebuild forward refs for nested models
GodownDetailResponse.model_rebuild()
