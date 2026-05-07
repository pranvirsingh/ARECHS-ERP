# backend/app/modules/trade/models.py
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


class TradeImportShipment(Base, UUIDMixin, TimestampMixin):
    """
    Import shipment record. Consolidates Alpha ERP t_POImport.
    Source: Alpha ERP/Import/AddImport.aspx.vb
    """
    __tablename__ = "trade_import_shipment"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    po_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    po_date: Mapped[date] = mapped_column(Date)
    vendor_name: Mapped[str] = mapped_column(String(255))
    vendor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )  # FK to procurement vendor when available
    product_description: Mapped[str] = mapped_column(String(500))
    product_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )  # FK to procurement product when available
    vendor_sales_contact: Mapped[Optional[str]] = mapped_column(String(100))
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    quantity_unit: Mapped[Optional[str]] = mapped_column(String(20))
    value: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    payment_term: Mapped[Optional[str]] = mapped_column(String(100))
    incoterm: Mapped[Optional[str]] = mapped_column(String(20))  # FOB, CIF, CFR, etc.
    high_seas_sale: Mapped[bool] = mapped_column(Boolean, default=False)
    sales_contract_date: Mapped[Optional[date]] = mapped_column(Date)
    status: Mapped[str] = mapped_column(
        String(30), default="draft"
    )  # draft, in_progress, customs_clearing, delivered, closed
    current_step: Mapped[int] = mapped_column(
        Integer, default=1
    )  # 1-16 step workflow from Alpha ERP
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    lc = relationship("TradeLc", back_populates="import_shipment", uselist=False)
    details = relationship(
        "TradeImportShipmentDetail", back_populates="import_shipment"
    )
    documents = relationship("TradeCustomsDoc", back_populates="import_shipment")


class TradeImportShipmentDetail(Base, UUIDMixin, TimestampMixin):
    """
    Import shipment workflow detail. Consolidates Alpha ERP t_POImportDetails.
    Tracks the 16-step import lifecycle.
    Source: Alpha ERP/Import/AddImportDetails.aspx.vb (UpdateLevel 1-16)
    """
    __tablename__ = "trade_import_shipment_detail"

    import_shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_import_shipment.id"), index=True
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )

    # Step 1: Draft LC application (Purchase Executive)
    draft_application_doc: Mapped[Optional[str]] = mapped_column(String(500))

    # Step 2: Supplier approved LC (Purchase Manager)
    supplier_approved_lc_doc: Mapped[Optional[str]] = mapped_column(String(500))

    # Step 3: Transmitted LC copy (Finance Manager)
    transmitted_lc_copy_doc: Mapped[Optional[str]] = mapped_column(String(500))

    # Step 4: Supplier confirmation LC received (Purchase Executive)
    supplier_confirmation_lc_received: Mapped[bool] = mapped_column(
        Boolean, default=False
    )
    estimated_dispatch_date: Mapped[Optional[date]] = mapped_column(Date)

    # Step 5: Shipment details (Finance Manager)
    nn_copy_doc: Mapped[Optional[str]] = mapped_column(String(500))
    eta: Mapped[Optional[date]] = mapped_column(Date)
    vendor_invoice_date: Mapped[Optional[date]] = mapped_column(Date)
    vendor_invoice_number: Mapped[Optional[str]] = mapped_column(String(100))

    # Step 6: Document retired (Finance Manager)
    document_retired: Mapped[bool] = mapped_column(Boolean, default=False)

    # Step 7: ADC/NOC (Purchase Executive)
    duty_clearing_mechanism_doc: Mapped[Optional[str]] = mapped_column(String(500))
    adc_submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    adc_approval: Mapped[bool] = mapped_column(Boolean, default=False)

    # Step 8: Filed BE (Purchase Manager)
    filed_be_doc: Mapped[Optional[str]] = mapped_column(String(500))

    # Step 9: Duty payment challan (Account Executive)
    duty_payment_challan_doc: Mapped[Optional[str]] = mapped_column(String(500))

    # Step 10: DO collection (Purchase Executive)
    duty_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    docs_submitted_to_cha: Mapped[bool] = mapped_column(Boolean, default=False)
    retained_copy_of_bl: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_shipping_co_bill: Mapped[bool] = mapped_column(Boolean, default=False)
    given_bond: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_sd: Mapped[bool] = mapped_column(Boolean, default=False)
    do_received: Mapped[bool] = mapped_column(Boolean, default=False)

    # Step 11: Shipping bill + transport (Purchase Executive)
    shipping_bill_doc: Mapped[Optional[str]] = mapped_column(String(500))
    eway_bill_doc: Mapped[Optional[str]] = mapped_column(String(500))
    transporter_name: Mapped[Optional[str]] = mapped_column(String(255))
    transport_date: Mapped[Optional[date]] = mapped_column(Date)
    empty_letter_date: Mapped[Optional[date]] = mapped_column(Date)

    # Step 12: Container return (Logistic Manager)
    factory_distribution_date: Mapped[Optional[date]] = mapped_column(Date)
    container_return_confirmation: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    # Step 13: Invoicing/destuffing (Stores Manager)
    destuffing_date: Mapped[Optional[date]] = mapped_column(Date)
    invoicing_qty: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 3))
    damage: Mapped[bool] = mapped_column(Boolean, default=False)

    # Step 14: Bond consignment (Excise Manager)
    high_seas: Mapped[bool] = mapped_column(Boolean, default=False)
    space_availability_received: Mapped[Optional[str]] = mapped_column(String(255))
    rewarehousing_certificate: Mapped[Optional[str]] = mapped_column(String(255))

    # Step 15: Pending bond (Purchase Executive)
    triple_bond_submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    rewarehousing_certificate_received: Mapped[bool] = mapped_column(
        Boolean, default=False
    )
    triple_bond_received: Mapped[bool] = mapped_column(Boolean, default=False)

    # Step 16: Pending ex-bond (Excise Manager)
    bonding_interest_free_date: Mapped[Optional[date]] = mapped_column(Date)
    custom_duty_clearing_mechanism: Mapped[Optional[str]] = mapped_column(String(100))
    bonding_if_date: Mapped[Optional[date]] = mapped_column(Date)
    bonding_date: Mapped[Optional[date]] = mapped_column(Date)

    update_level: Mapped[int] = mapped_column(Integer, default=1)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    import_shipment = relationship(
        "TradeImportShipment", back_populates="details"
    )


class TradeExportShipment(Base, UUIDMixin, TimestampMixin):
    """Export shipment record. From FMS export sheet logic."""
    __tablename__ = "trade_export_shipment"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    export_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    export_date: Mapped[date] = mapped_column(Date)
    buyer_name: Mapped[str] = mapped_column(String(255))
    buyer_country: Mapped[Optional[str]] = mapped_column(String(100))
    product_description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 3))
    quantity_unit: Mapped[Optional[str]] = mapped_column(String(20))
    value: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    incoterm: Mapped[Optional[str]] = mapped_column(String(20))
    payment_term: Mapped[Optional[str]] = mapped_column(String(100))
    shipping_bill_number: Mapped[Optional[str]] = mapped_column(String(100))
    shipping_bill_date: Mapped[Optional[date]] = mapped_column(Date)
    port_of_loading: Mapped[Optional[str]] = mapped_column(String(100))
    port_of_discharge: Mapped[Optional[str]] = mapped_column(String(100))
    vessel_name: Mapped[Optional[str]] = mapped_column(String(255))
    bl_number: Mapped[Optional[str]] = mapped_column(String(100))
    bl_date: Mapped[Optional[date]] = mapped_column(Date)
    hts_code: Mapped[Optional[str]] = mapped_column(String(20))
    hsn_code: Mapped[Optional[str]] = mapped_column(String(20))
    duty_drawback_claimed: Mapped[bool] = mapped_column(Boolean, default=False)
    duty_drawback_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 2))
    status: Mapped[str] = mapped_column(
        String(30), default="draft"
    )  # draft, shipped, delivered, closed
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    documents = relationship("TradeCustomsDoc", back_populates="export_shipment")


class TradeLc(Base, UUIDMixin, TimestampMixin):
    """Letter of Credit tracking."""
    __tablename__ = "trade_lc"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    import_shipment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_import_shipment.id"), index=True
    )
    lc_number: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    lc_date: Mapped[date] = mapped_column(Date)
    lc_type: Mapped[str] = mapped_column(
        String(30)
    )  # sight, usance, deferred, standby
    issuing_bank: Mapped[str] = mapped_column(String(255))
    advising_bank: Mapped[Optional[str]] = mapped_column(String(255))
    beneficiary: Mapped[str] = mapped_column(String(255))
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    expiry_date: Mapped[date] = mapped_column(Date)
    latest_shipment_date: Mapped[Optional[date]] = mapped_column(Date)
    tolerance_percent: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    status: Mapped[str] = mapped_column(
        String(30), default="draft"
    )  # draft, transmitted, confirmed, utilized, expired, cancelled
    amendment_count: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    import_shipment = relationship("TradeImportShipment", back_populates="lc")


class TradeHtsClassification(Base, UUIDMixin, TimestampMixin):
    """
    HTS/HSN tariff classification record.
    Source: MPS Commercial/hts-hsn-classification/src/classifiers/hts_detector.py
    AI-powered classification using CAS lookup, Trade API, Annex matching, and keyword patterns.
    """
    __tablename__ = "trade_hts_classification"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    product_name: Mapped[str] = mapped_column(String(500), index=True)
    cas_number: Mapped[Optional[str]] = mapped_column(String(50))
    grade: Mapped[Optional[str]] = mapped_column(String(100))
    applications: Mapped[Optional[str]] = mapped_column(Text)
    hts_code: Mapped[Optional[str]] = mapped_column(String(20), index=True)
    hts_description: Mapped[Optional[str]] = mapped_column(Text)
    hsn_code: Mapped[Optional[str]] = mapped_column(String(20), index=True)
    hsn_description: Mapped[Optional[str]] = mapped_column(Text)
    duty_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 4))
    classification_method: Mapped[Optional[str]] = mapped_column(
        String(50)
    )  # cas_lookup, trade_api, annex_match, keyword, manual, ai_openai
    confidence_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    rationale: Mapped[Optional[str]] = mapped_column(Text)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ai_candidates: Mapped[Optional[dict]] = mapped_column(
        JSONB
    )  # Store all candidate results from multi-method detection

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class TradeCustomsDoc(Base, UUIDMixin, TimestampMixin):
    """Customs documentation tracking."""
    __tablename__ = "trade_customs_doc"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    import_shipment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_import_shipment.id"), index=True
    )
    export_shipment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_export_shipment.id"), index=True
    )
    doc_type: Mapped[str] = mapped_column(
        String(50)
    )  # bill_of_lading, invoice, packing_list, certificate_of_origin, insurance, bill_of_entry, shipping_bill, eway_bill, lc_draft, duty_challan
    doc_number: Mapped[Optional[str]] = mapped_column(String(100))
    doc_date: Mapped[Optional[date]] = mapped_column(Date)
    file_path: Mapped[Optional[str]] = mapped_column(String(500))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    import_shipment = relationship(
        "TradeImportShipment", back_populates="documents"
    )
    export_shipment = relationship(
        "TradeExportShipment", back_populates="documents"
    )


class TradeExportInvoice(Base, UUIDMixin, TimestampMixin):
    """Export invoice (proforma/commercial) linked to export shipment.
    Source: Alpha ERP Exports/Invoice.aspx, Exports/InvoiceDA.aspx"""
    __tablename__ = "trade_export_invoice"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    export_shipment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("trade_export_shipment.id"))
    invoice_number: Mapped[str] = mapped_column(String(100), index=True)
    invoice_date: Mapped[date | None] = mapped_column(Date)
    invoice_type: Mapped[str | None] = mapped_column(String(50))  # proforma, commercial, final
    buyer_name: Mapped[str | None] = mapped_column(String(255))
    buyer_address: Mapped[str | None] = mapped_column(Text)
    buyer_country: Mapped[str | None] = mapped_column(String(100))
    currency: Mapped[str | None] = mapped_column(String(10))
    total_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    fob_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    freight: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    insurance: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    cif_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    terms_of_payment: Mapped[str | None] = mapped_column(String(255))
    file_path: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(30), default="draft")

    items = relationship("TradeExportInvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class TradeExportInvoiceItem(Base, UUIDMixin, TimestampMixin):
    """Line item on an export invoice."""
    __tablename__ = "trade_export_invoice_item"

    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("trade_export_invoice.id"), index=True)
    product_name: Mapped[str | None] = mapped_column(String(255))
    hsn_code: Mapped[str | None] = mapped_column(String(50))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(50))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    invoice = relationship("TradeExportInvoice", back_populates="items")


class TradeForexRate(Base, UUIDMixin, TimestampMixin):
    """Daily forex rate reference."""
    __tablename__ = "trade_forex_rate"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    currency_from: Mapped[str] = mapped_column(String(3), index=True)  # USD, EUR, GBP
    currency_to: Mapped[str] = mapped_column(String(3), default="INR")
    rate_date: Mapped[date] = mapped_column(Date, index=True)
    buying_rate: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    selling_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4))
    rbi_reference_rate: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4))
    source: Mapped[Optional[str]] = mapped_column(String(50))  # manual, rbi, bank

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class TradeLandedCost(Base, UUIDMixin, TimestampMixin):
    """Landed cost calculation for import shipments."""
    __tablename__ = "trade_landed_cost"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    import_shipment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_import_shipment.id"), index=True
    )
    fob_value: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    freight: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    insurance: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    cif_value: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    basic_customs_duty: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    social_welfare_surcharge: Mapped[Decimal] = mapped_column(
        Numeric(15, 2), default=0
    )
    igst: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    compensation_cess: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    clearing_charges: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    transport_to_factory: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    other_charges: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)
    total_landed_cost: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    cost_per_unit: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 4))
    exchange_rate_used: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 4))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
