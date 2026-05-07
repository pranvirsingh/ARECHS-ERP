# backend/app/modules/procurement/models.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class Indent(Base, UUIDMixin, TimestampMixin):
    """
    Material indent / purchase requisition.
    Source: Alpha ERP t_Indents (INDENT_ID, INDENT_NO, CC_ID, IS_LOCAL_INDENT,
            INDENT_TYPE_ID, INDENT_FOR_ID, UNIT, TOTAL_REQ_QNTY, PURPOSE,
            TO_BE_PURCHASE_QNTY, INDENT_STATUS)
    """
    __tablename__ = "proc_indent"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    indent_no: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    indent_type: Mapped[str | None] = mapped_column(String(50))  # raw_material, consumable, spare, etc.
    indent_for: Mapped[str | None] = mapped_column(String(255))
    item_description: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(20))
    total_req_qty: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    to_be_purchase_qty: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    purpose: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), default="normal")  # low, normal, high, urgent
    is_local_indent: Mapped[bool] = mapped_column(Boolean, default=True)
    cost_centre_id: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30), default="draft")
    # draft -> pending_approval -> approved -> converted_to_po | rejected
    lead_time: Mapped[int | None] = mapped_column(Integer)  # Days
    indenter_name: Mapped[str | None] = mapped_column(String(255))
    indent_date: Mapped[date | None] = mapped_column(Date)
    department_id: Mapped[str | None] = mapped_column(String(50))
    department_name: Mapped[str | None] = mapped_column(String(255))
    special_remark: Mapped[str | None] = mapped_column(Text)
    is_final_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    project_name: Mapped[str | None] = mapped_column(String(255))
    customer_name: Mapped[str | None] = mapped_column(String(255))

    legacy_indent_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    purchase_orders = relationship("PurchaseOrder", back_populates="indent")
    items = relationship("IndentItem", back_populates="indent", cascade="all, delete-orphan")


class PurchaseOrder(Base, UUIDMixin, TimestampMixin):
    """
    Purchase order, optionally linked to an indent.
    Source: Alpha ERP t_POEntry (PO_ENTRY_ID, INDENT_ID, SUPPLIER_ID, PO_NO, PO_DATE)
    """
    __tablename__ = "proc_purchase_order"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    indent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proc_indent.id")
    )
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proc_vendor.id"), index=True
    )
    po_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    po_date: Mapped[date] = mapped_column(Date, default=date.today)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    terms_and_conditions: Mapped[str | None] = mapped_column(Text)
    delivery_address: Mapped[str | None] = mapped_column(Text)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    # draft -> pending_approval -> approved -> partially_received -> fully_received -> closed
    basic_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    gst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    other_charges: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    department: Mapped[str | None] = mapped_column(String(255))
    vendor_email: Mapped[str | None] = mapped_column(String(255))
    credit_period: Mapped[int | None] = mapped_column(Integer)  # Days
    is_approved_vendor: Mapped[bool] = mapped_column(Boolean, default=False)
    is_management_approval_required: Mapped[bool] = mapped_column(Boolean, default=False)
    vendor_registration_number: Mapped[str | None] = mapped_column(String(100))
    attached_docs_checklist: Mapped[str | None] = mapped_column(Text)
    comparative_path: Mapped[str | None] = mapped_column(String(500))
    six_months_trend_path: Mapped[str | None] = mapped_column(String(500))
    technical_assessment_path: Mapped[str | None] = mapped_column(String(500))
    coa_path: Mapped[str | None] = mapped_column(String(500))
    po_approval_path: Mapped[str | None] = mapped_column(String(500))
    po_file_path: Mapped[str | None] = mapped_column(String(500))
    doer_name: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(100))
    price_per_unit_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    capacity_of_pm_litre: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    weight_of_pm: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    resin_price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    freight_per_barrel: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    conversion_cost_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    cost_per_kg_briquette: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    calories_per_kg_briquette: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    chosen_option: Mapped[str | None] = mapped_column(String(100))
    approval_received: Mapped[str | None] = mapped_column(String(100))
    approval_received_on: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    upload_document_1: Mapped[str | None] = mapped_column(String(500))
    upload_document_2: Mapped[str | None] = mapped_column(String(500))

    legacy_po_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    indent = relationship("Indent", back_populates="purchase_orders")
    vendor = relationship("Vendor", back_populates="purchase_orders")
    items = relationship("POItem", back_populates="purchase_order")
    grns = relationship("GoodsReceiptNote", back_populates="purchase_order")


class POItem(Base, UUIDMixin, TimestampMixin):
    """
    Line item on a purchase order.
    Source: Alpha ERP t_PODetails (PO_DETAIL_ID, PO_ENTRY_ID, SCHEDULE_DATE,
            QUANTITY, EXP_DT_OF_DELIVERY, IS_INWARD, REMARK)
    """
    __tablename__ = "proc_po_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proc_purchase_order.id"), index=True
    )
    item_description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    total_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    expected_delivery: Mapped[date | None] = mapped_column(Date)
    remark: Mapped[str | None] = mapped_column(Text)
    is_received: Mapped[bool] = mapped_column(Boolean, default=False)
    received_qty: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    item_name: Mapped[str | None] = mapped_column(String(255))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    per_unit_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    discount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    unit: Mapped[str | None] = mapped_column(String(50))
    uom: Mapped[str | None] = mapped_column(String(50))
    indent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_indent.id"))
    indent_no: Mapped[str | None] = mapped_column(String(50))
    specifications: Mapped[str | None] = mapped_column(Text)
    last_purchase_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    stock_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    purchase_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    required_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    indent_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    annexture: Mapped[str | None] = mapped_column(Text)
    cgst: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    sgst: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    legacy_po_detail_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    purchase_order = relationship("PurchaseOrder", back_populates="items")


class Vendor(Base, UUIDMixin, TimestampMixin):
    """
    Supplier / vendor master.
    Source: Alpha ERP t_Supplier (37+ fields: SUPPLIER_ID through RECORD_INSERT_DATE)
    """
    __tablename__ = "proc_vendor"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    company_name: Mapped[str] = mapped_column(String(255), index=True)
    vendor_type: Mapped[str | None] = mapped_column(String(50))  # raw_material, consumable, service, etc.
    address: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(255))
    website: Mapped[str | None] = mapped_column(String(255))
    gstin: Mapped[str | None] = mapped_column(String(20))
    pan: Mapped[str | None] = mapped_column(String(20))
    bank_name: Mapped[str | None] = mapped_column(String(255))
    bank_account: Mapped[str | None] = mapped_column(String(50))
    contact_name: Mapped[str | None] = mapped_column(String(255))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    contact_phone: Mapped[str | None] = mapped_column(String(50))
    tally_ledger_name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    vendor_name: Mapped[str | None] = mapped_column(String(255))  # Individual name (company_name already exists)
    business_type: Mapped[str | None] = mapped_column(String(100))
    billing_address: Mapped[str | None] = mapped_column(Text)
    shipping_address: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    ifsc_swift_code: Mapped[str | None] = mapped_column(String(50))
    vendor_category: Mapped[str | None] = mapped_column(String(100))
    contract_validity: Mapped[str | None] = mapped_column(String(100))
    approval_status: Mapped[str | None] = mapped_column(String(50))
    iso_certification: Mapped[str | None] = mapped_column(String(255))
    registration_type: Mapped[str | None] = mapped_column(String(100))
    msme_udyam_reg: Mapped[str | None] = mapped_column(String(100))
    legal_documents: Mapped[str | None] = mapped_column(String(500))
    is_evaluation_done: Mapped[bool] = mapped_column(Boolean, default=False)
    # Vendor evaluation fields
    sample_collected: Mapped[bool] = mapped_column(Boolean, default=False)
    sample_tested: Mapped[bool] = mapped_column(Boolean, default=False)
    documentation_done: Mapped[bool] = mapped_column(Boolean, default=False)
    site_audit_done: Mapped[bool] = mapped_column(Boolean, default=False)
    evaluation_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    legacy_supplier_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    purchase_orders = relationship("PurchaseOrder", back_populates="vendor")
    ratings = relationship("VendorRating", back_populates="vendor")


class GoodsReceiptNote(Base, UUIDMixin, TimestampMixin):
    """
    Goods Receipt Note (inward entry).
    Source: Alpha ERP t_Inward (INWARD_ID, PO_DETAIL_ID, RAW_MATERIAL_ID,
            MI_NO, PO_DATE, NO_OF_BATCHES, QUANTITY)
    """
    __tablename__ = "proc_grn"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    grn_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proc_purchase_order.id"), index=True
    )
    po_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proc_po_item.id")
    )
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    no_of_batches: Mapped[int | None] = mapped_column(Integer)
    receipt_date: Mapped[date] = mapped_column(Date, default=date.today)
    inspection_status: Mapped[str] = mapped_column(String(30), default="pending")
    # pending -> accepted -> rejected -> partial
    remarks: Mapped[str | None] = mapped_column(Text)
    manufacture_lot_no: Mapped[str | None] = mapped_column(String(100))
    transporter_name: Mapped[str | None] = mapped_column(String(255))
    lr_no: Mapped[str | None] = mapped_column(String(100))
    lr_date: Mapped[date | None] = mapped_column(Date)
    supplier_manufacturer_name: Mapped[str | None] = mapped_column(String(255))
    vehicle_no: Mapped[str | None] = mapped_column(String(50))
    quantity_challan_no: Mapped[str | None] = mapped_column(String(100))
    department_name: Mapped[str | None] = mapped_column(String(255))
    receiver_name: Mapped[str | None] = mapped_column(String(255))
    amount_rs: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    is_department_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    invoice_copy_path: Mapped[str | None] = mapped_column(String(500))
    freight_mode: Mapped[str | None] = mapped_column(String(100))
    stores_person: Mapped[str | None] = mapped_column(String(255))
    material_category: Mapped[str | None] = mapped_column(String(100))
    imi_number: Mapped[str | None] = mapped_column(String(100))
    # Document paths
    eway_bill_path: Mapped[str | None] = mapped_column(String(500))
    tanker_cleaning_path: Mapped[str | None] = mapped_column(String(500))
    lr_copy_path: Mapped[str | None] = mapped_column(String(500))
    coa_path: Mapped[str | None] = mapped_column(String(500))
    indent_po_path: Mapped[str | None] = mapped_column(String(500))
    weightment_slip_path: Mapped[str | None] = mapped_column(String(500))
    transporter_bill_path: Mapped[str | None] = mapped_column(String(500))
    delivery_challan_path: Mapped[str | None] = mapped_column(String(500))

    legacy_inward_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    purchase_order = relationship("PurchaseOrder", back_populates="grns")
    items = relationship("GRNItem", back_populates="grn", cascade="all, delete-orphan")


class CostSheet(Base, UUIDMixin, TimestampMixin):
    """
    Product cost sheet (pricing configuration).
    Source: Alpha ERP t_CostConfig (FINISHED_GOOD_COST, MINIMUM_SELLING_PRIZE,
            LIST_PRIZE, RECOMMENDED_SELLING)
          + t_ConfigOfOtherCost (POWER_AND_FUEL, LABOR, PACKING, OTHER_OVERHEAD)
    """
    __tablename__ = "proc_cost_sheet"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    product_id: Mapped[str | None] = mapped_column(String(50), index=True)
    product_name: Mapped[str | None] = mapped_column(String(255))
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    raw_material_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    power_and_fuel: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    labor: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    packing_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    other_overhead: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    finished_good_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    minimum_selling_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    list_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    recommended_selling_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    effective_date: Mapped[date] = mapped_column(Date, default=date.today)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class VendorRating(Base, UUIDMixin, TimestampMixin):
    """
    Periodic vendor performance rating.
    """
    __tablename__ = "proc_vendor_rating"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("proc_vendor.id"), index=True
    )
    rating_period: Mapped[str] = mapped_column(String(20))  # e.g. 2026-Q1
    delivery_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quality_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    price_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    overall_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    remarks: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    vendor = relationship("Vendor", back_populates="ratings")


class IndentItem(Base, UUIDMixin, TimestampMixin):
    """Indent line item. Legacy: IndentDashBoardClass IndentItemID records."""
    __tablename__ = "proc_indent_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    indent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_indent.id"), index=True)
    item_name: Mapped[str | None] = mapped_column(String(255))
    item_specifications: Mapped[str | None] = mapped_column(Text)
    required_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(50))

    indent = relationship("Indent", back_populates="items")
    legacy_indent_item_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class GRNItem(Base, UUIDMixin, TimestampMixin):
    """GRN line item with qty tracking. Source: GoodReceiveClass GRNItemInsertClass."""
    __tablename__ = "proc_grn_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    grn_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_grn.id"), index=True)
    item_id: Mapped[str | None] = mapped_column(String(50))
    item_name: Mapped[str | None] = mapped_column(String(255))
    po_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    shipped_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    billed_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    received_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    accepted_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    pending_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    uom: Mapped[str | None] = mapped_column(String(50))
    imi_lot_size: Mapped[str | None] = mapped_column(String(100))
    imi_number: Mapped[str | None] = mapped_column(String(100))
    item_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    grn = relationship("GoodsReceiptNote", back_populates="items")
    lots = relationship("GRNItemLot", back_populates="grn_item", cascade="all, delete-orphan")
    legacy_grn_item_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class GRNItemLot(Base, UUIDMixin, TimestampMixin):
    """GRN lot tracking per item. Source: GoodReceiveClass GRNItemLotInsertClass."""
    __tablename__ = "proc_grn_item_lot"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    grn_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_grn_item.id"), index=True)
    lot_number: Mapped[str | None] = mapped_column(String(100))
    lot_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    imi_number: Mapped[str | None] = mapped_column(String(100))

    grn_item = relationship("GRNItem", back_populates="lots")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class QualityInspection(Base, UUIDMixin, TimestampMixin):
    """QC inspection for received goods. Source: QualityControlClass.vb"""
    __tablename__ = "proc_quality_inspection"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    grn_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_grn.id"))
    imi_number: Mapped[str | None] = mapped_column(String(100))
    quality_approval: Mapped[str | None] = mapped_column(String(50))  # approved, rejected, partial
    department: Mapped[str | None] = mapped_column(String(255))
    approved_by: Mapped[str | None] = mapped_column(String(255))
    imi_copy_file_path: Mapped[str | None] = mapped_column(String(500))
    remarks: Mapped[str | None] = mapped_column(Text)

    items = relationship("QualityInspectionItem", back_populates="inspection", cascade="all, delete-orphan")
    legacy_qc_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class QualityInspectionItem(Base, UUIDMixin, TimestampMixin):
    """QC inspection line item."""
    __tablename__ = "proc_quality_inspection_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    inspection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_quality_inspection.id"), index=True)
    item_name: Mapped[str | None] = mapped_column(String(255))
    received_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    approved_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    pending_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    uom: Mapped[str | None] = mapped_column(String(50))

    inspection = relationship("QualityInspection", back_populates="items")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class GoodsAcceptance(Base, UUIDMixin, TimestampMixin):
    """Store acceptance after QC. Source: GoodsAcceptanceClass.vb"""
    __tablename__ = "proc_goods_acceptance"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    grn_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_grn.id"))
    imi_number: Mapped[str | None] = mapped_column(String(100))
    po_number: Mapped[str | None] = mapped_column(String(100))
    stores_person: Mapped[str | None] = mapped_column(String(255))
    remarks: Mapped[str | None] = mapped_column(Text)

    items = relationship("GoodsAcceptanceItem", back_populates="acceptance", cascade="all, delete-orphan")
    legacy_acceptance_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class GoodsAcceptanceItem(Base, UUIDMixin, TimestampMixin):
    """Goods acceptance line item."""
    __tablename__ = "proc_goods_acceptance_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    acceptance_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_goods_acceptance.id"), index=True)
    store_items: Mapped[str | None] = mapped_column(String(255))
    uom: Mapped[str | None] = mapped_column(String(50))
    accepted_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    store_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    pending_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))

    acceptance = relationship("GoodsAcceptance", back_populates="items")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class RejectedMaterialReturn(Base, UUIDMixin, TimestampMixin):
    """Rejected goods return to vendor. Source: RejectedMaterialReturnClass.vb"""
    __tablename__ = "proc_rejected_return"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    grn_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_grn.id"))
    po_number: Mapped[str | None] = mapped_column(String(100))
    imi_number: Mapped[str | None] = mapped_column(String(100))
    vendor_name: Mapped[str | None] = mapped_column(String(255))
    item_name: Mapped[str | None] = mapped_column(String(255))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    goods_returned: Mapped[bool] = mapped_column(Boolean, default=False)
    transport_name: Mapped[str | None] = mapped_column(String(255))
    lr_no: Mapped[str | None] = mapped_column(String(100))
    lr_date: Mapped[date | None] = mapped_column(Date)
    remarks: Mapped[str | None] = mapped_column(Text)

    items = relationship("RejectedReturnItem", back_populates="rejected_return", cascade="all, delete-orphan")
    legacy_rejected_return_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class RejectedReturnItem(Base, UUIDMixin, TimestampMixin):
    """Item-level detail for rejected material return."""
    __tablename__ = "proc_rejected_return_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    rejected_return_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_rejected_return.id"), index=True)
    item_name: Mapped[str | None] = mapped_column(String(255))
    received_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    approved_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    reject_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    uom: Mapped[str | None] = mapped_column(String(50))

    rejected_return = relationship("RejectedMaterialReturn", back_populates="items")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class BillApproval(Base, UUIDMixin, TimestampMixin):
    """Invoice/bill verification and approval. Source: BillApprovalClass.vb"""
    __tablename__ = "proc_bill_approval"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_purchase_order.id"))
    po_number: Mapped[str | None] = mapped_column(String(100))
    vendor_name: Mapped[str | None] = mapped_column(String(255))
    tally_entry_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    bill_status: Mapped[str] = mapped_column(String(50), default="pending")
    uploaded_file_path: Mapped[str | None] = mapped_column(String(500))
    final_payable_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    basic_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    gst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    other_charges: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    amount_deductions: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    bill_approval_by: Mapped[str | None] = mapped_column(String(255))
    doer_name: Mapped[str | None] = mapped_column(String(255))
    remark: Mapped[str | None] = mapped_column(Text)
    imi_number: Mapped[str | None] = mapped_column(String(100))
    payment_mode: Mapped[str | None] = mapped_column(String(50))
    cheque_option: Mapped[str | None] = mapped_column(String(50))
    # Checklist statuses
    invoice_copy_status: Mapped[str | None] = mapped_column(String(50))
    po_qty_rate_status: Mapped[str | None] = mapped_column(String(50))
    indent_copy_status: Mapped[str | None] = mapped_column(String(50))
    tally_entry_status: Mapped[str | None] = mapped_column(String(50))
    advance_status: Mapped[str | None] = mapped_column(String(50))
    debit_note_status: Mapped[str | None] = mapped_column(String(50))
    gst_hold_status: Mapped[str | None] = mapped_column(String(50))
    retention_status: Mapped[str | None] = mapped_column(String(50))
    grn_status: Mapped[str | None] = mapped_column(String(50))

    approval_instance_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("approval_instance.id"))
    legacy_bill_approval_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class PaymentApproval(Base, UUIDMixin, TimestampMixin):
    """Payment authorization step. Source: PaymentApprovalClass.vb"""
    __tablename__ = "proc_payment_approval"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    bill_approval_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_bill_approval.id"))
    po_number: Mapped[str | None] = mapped_column(String(100))
    bill_invoice_no: Mapped[str | None] = mapped_column(String(100))
    bill_invoice_date: Mapped[date | None] = mapped_column(Date)
    payment_status: Mapped[str] = mapped_column(String(50), default="pending")
    payment_mode: Mapped[str | None] = mapped_column(String(50))
    cheque_no: Mapped[str | None] = mapped_column(String(100))
    cheque_date: Mapped[date | None] = mapped_column(Date)
    approve_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    check_hand_over_to: Mapped[str | None] = mapped_column(String(255))
    doer_name: Mapped[str | None] = mapped_column(String(255))
    remarks: Mapped[str | None] = mapped_column(Text)

    approval_instance_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("approval_instance.id"))
    legacy_payment_approval_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class MDChequeApproval(Base, UUIDMixin, TimestampMixin):
    """MD-level cheque signing. Source: TrackingPaymentChequesClass.vb"""
    __tablename__ = "proc_md_cheque_approval"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    bill_approval_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_bill_approval.id"))
    po_number: Mapped[str | None] = mapped_column(String(100))
    payment_mode: Mapped[str | None] = mapped_column(String(50))
    cheque_number: Mapped[str | None] = mapped_column(String(100))
    cheque_signed_date: Mapped[date | None] = mapped_column(Date)
    signed_by_md: Mapped[bool] = mapped_column(Boolean, default=False)
    doer_name: Mapped[str | None] = mapped_column(String(255))
    remarks: Mapped[str | None] = mapped_column(Text)

    legacy_md_check_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class ChequeHandover(Base, UUIDMixin, TimestampMixin):
    """Physical cheque handover. Source: CheckHandoverClass.vb"""
    __tablename__ = "proc_cheque_handover"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    bill_approval_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_bill_approval.id"))
    po_number: Mapped[str | None] = mapped_column(String(100))
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    cheque_number: Mapped[str | None] = mapped_column(String(100))
    cheque_date: Mapped[date | None] = mapped_column(Date)
    date_of_handover: Mapped[date | None] = mapped_column(Date)
    doer_name: Mapped[str | None] = mapped_column(String(255))
    remarks: Mapped[str | None] = mapped_column(Text)

    legacy_cheque_handover_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class EntryReleasePayment(Base, UUIDMixin, TimestampMixin):
    """Bank entry and payment release. Source: EntryReleasePaymentClass.vb"""
    __tablename__ = "proc_entry_release_payment"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    bill_approval_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_bill_approval.id"))
    po_number: Mapped[str | None] = mapped_column(String(100))
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    cheque_number: Mapped[str | None] = mapped_column(String(100))
    cheque_status: Mapped[str | None] = mapped_column(String(50))
    bank_entry_date: Mapped[date | None] = mapped_column(Date)
    acknowledgment_file_path: Mapped[str | None] = mapped_column(String(500))
    doer_name: Mapped[str | None] = mapped_column(String(255))
    remarks: Mapped[str | None] = mapped_column(Text)

    legacy_payment_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class FreightApproval(Base, UUIDMixin, TimestampMixin):
    """Freight cost approval for inward goods. Source: FrightApprovalClass.vb"""
    __tablename__ = "proc_freight_approval"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    grn_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_grn.id"))
    freight_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    bill_copy_path: Mapped[str | None] = mapped_column(String(500))
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class SupplierFollowUp(Base, UUIDMixin, TimestampMixin):
    """Supplier delivery follow-up tracking. Source: FollowUpFormClass.vb"""
    __tablename__ = "proc_supplier_follow_up"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("proc_purchase_order.id"))
    po_number: Mapped[str | None] = mapped_column(String(100))
    follow_up_done: Mapped[bool] = mapped_column(Boolean, default=False)
    delivery_info: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class ProcurementHelpTicket(Base, UUIDMixin, TimestampMixin):
    """Issue tracking for procurement. Source: HelpTicket.vb"""
    __tablename__ = "proc_help_ticket"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    ticket_no: Mapped[str | None] = mapped_column(String(50), index=True)
    ticket_raised_by: Mapped[str | None] = mapped_column(String(255))
    assign_to: Mapped[str | None] = mapped_column(String(255))
    issue: Mapped[str | None] = mapped_column(Text)
    ticket_raise_remark: Mapped[str | None] = mapped_column(Text)
    reference_no: Mapped[str | None] = mapped_column(String(100))
    vendor_transporter_name: Mapped[str | None] = mapped_column(String(255))
    ticket_attachment_path: Mapped[str | None] = mapped_column(String(500))
    ticket_status: Mapped[str] = mapped_column(String(50), default="open")
    ticket_resolved_remark: Mapped[str | None] = mapped_column(Text)
    is_ticket_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    ticket_closed_remark: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    legacy_help_ticket_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
