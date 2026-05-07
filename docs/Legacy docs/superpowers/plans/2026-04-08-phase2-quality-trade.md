# ARECHS Phase 2: Quality & Trade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build three HIGH priority modules: trade compliance, quality management, and inventory with Tally sync.

**Architecture:** Three modules under `backend/app/modules/` following Phase 0 patterns. Quality module has strong cross-module dependency on Production (batch data). Inventory syncs bidirectionally with Tally via Bridge API (read-only in Phase 1).

**Tech Stack:** Same as Phase 0. Depends on Phase 0 + Phase 1 (Production module needed for batch references in Quality).

**Spec:** `docs/superpowers/specs/2026-04-08-arechs-unified-erp-design.md` (Modules 4-6)

---

## Prerequisites

- Phase 0 complete: Docker, PostgreSQL, auth, RBAC, approval engine, Tally Bridge
- Phase 1 complete: Production module (`prod_batch` table exists for Quality cross-references)
- Tally Bridge running with read endpoints for stock items and godowns
- Add `reportlab>=4.1.0` to `backend/requirements.txt` (used for COA and trade document PDF generation)

---

## File Map

### Module 4: Trade (Import/Export)

```
backend/app/modules/trade/
├── __init__.py
├── api.py              # Public interface for other modules
├── router.py           # HTTP endpoints (/api/trade/...)
├── models.py           # SQLAlchemy models (trade_ prefixed)
├── schemas.py          # Pydantic request/response schemas
└── services.py         # Business logic (shipment lifecycle, LC tracking)
# DEFERRED: hts_service.py - AI-powered HTS/HSN classification engine
# The TradeHtsClassification table exists for future use.
# When ready, port the multi-method classifier from MPS Commercial/hts-hsn-classification/.

backend/migrations/data/
└── 010_trade_imports.py           # Migrate Alpha ERP t_POImport + t_POImportDetails
# DEFERRED: 011_trade_hts_classifications.py - Migrate when HTS classification is activated

frontend/app/(app)/trade/
├── page.tsx                       # Trade dashboard
├── imports/
│   ├── page.tsx                   # Import shipment list
│   ├── new/page.tsx               # Create import shipment
│   └── [id]/page.tsx              # Import shipment detail (multi-step workflow)
├── exports/
│   ├── page.tsx                   # Export shipment list
│   ├── new/page.tsx               # Create export shipment
│   └── [id]/page.tsx              # Export shipment detail
├── lc/
│   ├── page.tsx                   # LC tracking list
│   └── [id]/page.tsx              # LC detail
├── customs/page.tsx               # Customs documents
└── forex/page.tsx                 # Forex rate management
# DEFERRED: hts/ pages removed. HTS/HSN classification is deferred.
# The trade_hts_classification table exists for future use.
# When ready, port the multi-method classifier from MPS Commercial/hts-hsn-classification/.

backend/tests/
├── test_trade_shipment.py
└── test_trade_lc.py
```

### Module 5: Quality (QA/QC/R&D)

```
backend/app/modules/quality/
├── __init__.py
├── api.py              # Public interface (get_batch_status, get_coa, etc.)
├── router.py           # HTTP endpoints (/api/quality/...)
├── models.py           # SQLAlchemy models (qc_ prefixed)
├── schemas.py          # Pydantic request/response schemas
├── services.py         # Business logic (batch approval, COA generation)
└── coa_service.py      # Certificate of Analysis PDF generation

backend/migrations/data/
├── 012_quality_specifications.py  # Migrate t_ProductSpecification, t_FactorySpecifications, etc.
├── 013_quality_batch_tests.py     # Migrate batch test data from Alpha ERP
├── 014_quality_complaints.py      # Migrate t_CustomerComplaint2
└── 015_quality_rd_projects.py     # Migrate t_RDProject

frontend/app/(app)/quality/
├── page.tsx                       # Quality dashboard
├── batch-testing/
│   ├── page.tsx                   # Batch test list (pending/approved/rejected)
│   └── [id]/page.tsx              # Batch test detail + approve/reject
├── specifications/
│   ├── page.tsx                   # Specification list
│   ├── product/page.tsx           # Product specifications
│   ├── factory/page.tsx           # Factory specifications
│   ├── marketing/page.tsx         # Marketing specifications
│   └── raw-material/page.tsx      # Raw material specifications
├── coa/
│   ├── page.tsx                   # COA list
│   └── [id]/page.tsx              # COA detail + PDF generation
├── complaints/
│   ├── page.tsx                   # Customer complaint list
│   ├── new/page.tsx               # File new complaint
│   └── [id]/page.tsx              # Complaint detail + CAPA tracking
├── non-conformance/
│   ├── page.tsx                   # NC list
│   └── [id]/page.tsx              # NC detail + CAPA
├── pds-msds/
│   ├── page.tsx                   # PDS/MSDS document list
│   └── new/page.tsx               # Upload PDS/MSDS
├── research/
│   ├── page.tsx                   # R&D project list
│   ├── new/page.tsx               # Create project
│   └── [id]/page.tsx              # Project detail + comments + close
└── vendor-quality/page.tsx        # Vendor quality ratings

backend/tests/
├── test_quality_batch_approval.py
├── test_quality_coa.py
├── test_quality_complaint.py
└── test_quality_nc_capa.py
```

### Module 6: Inventory & Warehouse

```
backend/app/modules/inventory/
├── __init__.py
├── api.py              # Public interface (get_stock_level, check_availability, etc.)
├── router.py           # HTTP endpoints (/api/inventory/...)
├── models.py           # SQLAlchemy models (inv_ prefixed)
├── schemas.py          # Pydantic request/response schemas
├── services.py         # Business logic (stock management, alerts)
└── tally_sync.py       # Tally Bridge sync for stock items and godowns

backend/migrations/data/
├── 016_inventory_stock_items.py   # Initial sync from Tally (1,150 items)
├── 017_inventory_godowns.py       # Initial sync from Tally (1,121 godowns)
└── 018_inventory_equipment.py     # Migrate New ERP Tbl_Equipment_Request + Tbl_EmployeeAsset

frontend/app/(app)/inventory/
├── page.tsx                       # Inventory dashboard (stock levels, alerts)
├── stock-items/
│   ├── page.tsx                   # Stock item list (synced from Tally)
│   └── [id]/page.tsx              # Stock item detail
├── godowns/
│   ├── page.tsx                   # Godown/warehouse list
│   └── [id]/page.tsx              # Godown detail with stock levels
├── transfers/
│   ├── page.tsx                   # Stock transfer list
│   └── new/page.tsx               # Create stock transfer
├── alerts/page.tsx                # Min/max stock alerts
├── equipment/
│   ├── page.tsx                   # Equipment list
│   ├── request/page.tsx           # Equipment request form
│   └── [id]/page.tsx              # Equipment detail
└── assets/
    ├── page.tsx                   # IT asset list
    └── [id]/page.tsx              # Asset detail + allocation history

backend/tests/
├── test_inventory_stock.py
├── test_inventory_tally_sync.py
├── test_inventory_transfer.py
└── test_inventory_alerts.py
```

---

## Task 1: Module 4 - Trade Models

**Files:**
- Create: `backend/app/modules/trade/__init__.py`
- Create: `backend/app/modules/trade/models.py`

**Old system references:**
- Alpha ERP import: `Alpha ERP/Import/AddImport.aspx.vb` (POImport fields: PONumber, PODate, VendorName, Product, Quantity, Value, PaymentTermID, INCOTerms, HighSeasSale, SalesContractDate)
- Alpha ERP import details: `Alpha ERP/Import/AddImportDetails.aspx.vb` (16-step UpdateLevel workflow with LC, shipping, customs, bonding stages)
- Alpha ERP DAL: `Alpha ERP/App_Code/DAL/` (POImport, POImportDetails classes)
- HTS classification: `MPS Commercial/hts-hsn-classification/src/classifiers/hts_detector.py` (CAS-based, Trade API, Annex matching, keyword pattern)

- [ ] **Step 1: Create trade module init**

```python
# backend/app/modules/trade/__init__.py
```

- [ ] **Step 2: Create trade models**

```python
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
```

---

## Task 2: Module 5 - Quality Models

**Files:**
- Create: `backend/app/modules/quality/__init__.py`
- Create: `backend/app/modules/quality/models.py`

**Old system references:**
- Quality Control specs: `Alpha ERP/App_Code/DAL/QualityControl/FactorySpecification.vb` (t_FactorySpecifications: PROD_SPECIFICATION_ID, PARAMETER_ID, RANGE_FROM, RANGE_TO, RANGE_RULE)
- Product specs: `Alpha ERP/App_Code/DAL/QualityControl/ProductSpecification.vb` (t_ProductSpecification: FP_CODE, PARAMETER_FOR_FACTORY_SPECIFICATION, SHELF_LIFE_INMONTH, SPECIAL_INSTRUCTION_ID)
- Marketing specs: `Alpha ERP/App_Code/DAL/QualityControl/MarketingSpecification.vb` (t_MarketingSpecifications: FP_CODE_ID, FG_CODE_ID, PARAMETER_ID, RANGE_FROM, RANGE_TO, RANGE_RULE, SPECIAL_INSTRUCTIONS_ID)
- Raw material specs: `Alpha ERP/App_Code/DAL/QualityControl/RawMaterialSpecification.vb` (t_RawMaterialSpecifications: RAW_MATERIAL_ID, PARAMETER_FOR_FACTORY_SPECIFICATION, SHELF_LIFE_INMONTH)
- Raw factory specs: `Alpha ERP/App_Code/DAL/QualityControl/RawFactorySpecification.vb` (t_RawFactorySpecifications: RAW_MATERIAL_SPECIFICATION_ID, PARAMETER_ID, RANGE_FROM, RANGE_TO, RANGE_RULE)
- QA batch approval: `Alpha ERP/QA/ApproveBatches.aspx.vb` (BatchNoI.GetBatchQAApproval, UpdateIsQAApproved, approve/reject/COA flow)
- Customer complaints: `Alpha ERP/QA/CustomerComplaints.aspx.vb` (CustomerComplaint2: ComplaintNo, ComplaintFrom, ComplaintCategory, ComplaintToDept, ComplaintType, ProductName, CustomerName, BatchNo, InvestigationStartDate/EndDate, IdentificationCause, CorrectiveActions, PreventiveActions, Conclusion, IsClosed)
- PDS/MSDS docs: `Alpha ERP/QA/AddProductDataSheet.aspx.vb` (PDSDocument, MSDSDocument file uploads by product code)
- R&D projects: `Alpha ERP/Research/AddRDProjects.aspx.vb` (RDProject: ProjectName, Duration, PriorityLevel, Product, ProjectDivisionID, ProjectManagerID, ChemistID, Consultant, StartDate, CompletionDate)
- COA generation: `Alpha ERP/RawMaterials/COA_RawMaterial.aspx.vb` (COA.GetBatches, redirects to COAQcMarketing.aspx with batch ID and IP classification)
- Parameters master: `Alpha ERP/App_Code/DAL/QualityControl/` references `Mst_Parameter` table (PARAMETER_NAME, PARAMETER_UNIT, PARAMTER_TEXT_METHOD, PARAMTER_VALUE_CONTAINING)

- [ ] **Step 1: Create quality module init**

```python
# backend/app/modules/quality/__init__.py
```

- [ ] **Step 2: Create quality models**

```python
# backend/app/modules/quality/models.py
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


class QcParameter(Base, UUIDMixin, TimestampMixin):
    """
    Quality test parameter master.
    Source: Alpha ERP Mst_Parameter (PARAMETER_NAME, PARAMETER_UNIT, PARAMTER_TEXT_METHOD, PARAMTER_VALUE_CONTAINING)
    """
    __tablename__ = "qc_parameter"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    parameter_name: Mapped[str] = mapped_column(String(255), index=True)
    parameter_unit: Mapped[Optional[str]] = mapped_column(String(50))
    test_method: Mapped[Optional[str]] = mapped_column(String(255))
    is_text_value: Mapped[bool] = mapped_column(
        Boolean, default=False
    )  # Maps to PARAMTER_VALUE_CONTAINING
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class QcSpecification(Base, UUIDMixin, TimestampMixin):
    """
    Product specification header. Consolidates t_ProductSpecification.
    Source: Alpha ERP/App_Code/DAL/QualityControl/ProductSpecification.vb
    """
    __tablename__ = "qc_specification"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    product_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )  # FK to procurement product
    fp_code: Mapped[Optional[str]] = mapped_column(
        String(20), index=True
    )  # Legacy FP code from Alpha ERP
    spec_type: Mapped[str] = mapped_column(
        String(30)
    )  # factory, marketing, raw_material
    shelf_life_months: Mapped[Optional[int]] = mapped_column(Integer)
    special_instructions: Mapped[Optional[str]] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    parameters = relationship("QcSpecificationParameter", back_populates="specification")


class QcSpecificationParameter(Base, UUIDMixin, TimestampMixin):
    """
    Parameter values within a specification.
    Consolidates t_FactorySpecifications, t_MarketingSpecifications, t_RawFactorySpecifications.
    Source: Alpha ERP/App_Code/DAL/QualityControl/FactorySpecification.vb
    """
    __tablename__ = "qc_specification_parameter"

    specification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_specification.id"), index=True
    )
    parameter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_parameter.id"), index=True
    )
    range_from: Mapped[Optional[str]] = mapped_column(String(50))
    range_to: Mapped[Optional[str]] = mapped_column(String(50))
    range_rule: Mapped[Optional[str]] = mapped_column(
        String(20)
    )  # between, min, max, exact, nmt (not more than), nlt (not less than)
    text_value: Mapped[Optional[str]] = mapped_column(String(500))

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    specification = relationship("QcSpecification", back_populates="parameters")
    parameter = relationship("QcParameter")


class QcBatchTest(Base, UUIDMixin, TimestampMixin):
    """
    Batch test record linking a production batch to QC test results.
    Source: Alpha ERP/QA/ApproveBatches.aspx.vb
    Cross-module: reads batch data from production.api.get_batch()
    """
    __tablename__ = "qc_batch_test"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )  # References prod_batch.id via production.api (no FK across modules)
    batch_number: Mapped[str] = mapped_column(
        String(50), index=True
    )  # Denormalized for display
    specification_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_specification.id")
    )
    location: Mapped[Optional[str]] = mapped_column(
        String(10)
    )  # L=Lab, P=Plant (from Alpha ERP)
    test_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())
    status: Mapped[str] = mapped_column(
        String(20), default="pending"
    )  # pending, approved, rejected, on_hold
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    approval_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_qa_approved: Mapped[bool] = mapped_column(
        Boolean, default=False
    )  # Separate QA approval after QC
    qa_approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    qa_approval_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text)
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    test_results = relationship("QcBatchTestResult", back_populates="batch_test")
    coa = relationship("QcCoa", back_populates="batch_test", uselist=False)


class QcBatchTestResult(Base, UUIDMixin, TimestampMixin):
    """Individual parameter test result within a batch test."""
    __tablename__ = "qc_batch_test_result"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_test_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_batch_test.id"), index=True
    )
    parameter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_parameter.id")
    )
    observed_value: Mapped[Optional[str]] = mapped_column(String(100))
    numeric_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(15, 6))
    is_within_spec: Mapped[Optional[bool]] = mapped_column(Boolean)
    remarks: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    batch_test = relationship("QcBatchTest", back_populates="test_results")
    parameter = relationship("QcParameter")


class QcCoa(Base, UUIDMixin, TimestampMixin):
    """
    Certificate of Analysis.
    Source: Alpha ERP/RawMaterials/COA_RawMaterial.aspx.vb + EXPORTS/COAQcMarketing.aspx
    """
    __tablename__ = "qc_coa"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    batch_test_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_batch_test.id"), unique=True, index=True
    )
    coa_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    generation_date: Mapped[date] = mapped_column(Date)
    pdf_path: Mapped[Optional[str]] = mapped_column(String(500))
    is_printed: Mapped[bool] = mapped_column(Boolean, default=False)
    printed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    printed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    customer_name: Mapped[Optional[str]] = mapped_column(String(255))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    batch_test = relationship("QcBatchTest", back_populates="coa")


class QcNonConformance(Base, UUIDMixin, TimestampMixin):
    """Non-conformance report (NCR)."""
    __tablename__ = "qc_non_conformance"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    nc_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    batch_test_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_batch_test.id"), index=True
    )
    nc_type: Mapped[str] = mapped_column(
        String(30)
    )  # product, process, raw_material, customer_complaint
    severity: Mapped[str] = mapped_column(
        String(20), default="minor"
    )  # minor, major, critical
    description: Mapped[str] = mapped_column(Text)
    root_cause: Mapped[Optional[str]] = mapped_column(Text)
    detected_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    detected_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(
        String(20), default="open"
    )  # open, investigating, resolved, closed
    disposition: Mapped[Optional[str]] = mapped_column(
        String(30)
    )  # rework, scrap, use_as_is, return_to_vendor, downgrade
    closed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    closed_date: Mapped[Optional[date]] = mapped_column(Date)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    capas = relationship("QcCapa", back_populates="non_conformance")


class QcCapa(Base, UUIDMixin, TimestampMixin):
    """
    Corrective and Preventive Action (CAPA).
    Source: Derived from CustomerComplaints fields: CorrectiveActions, PreventiveActions
    """
    __tablename__ = "qc_capa"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    capa_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    nc_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_non_conformance.id"), index=True
    )
    complaint_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_customer_complaint.id"), index=True
    )
    capa_type: Mapped[str] = mapped_column(String(20))  # corrective, preventive
    description: Mapped[str] = mapped_column(Text)
    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    status: Mapped[str] = mapped_column(
        String(20), default="open"
    )  # open, in_progress, completed, verified, closed
    effectiveness_check: Mapped[Optional[str]] = mapped_column(Text)
    completed_date: Mapped[Optional[date]] = mapped_column(Date)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    non_conformance = relationship("QcNonConformance", back_populates="capas")


class QcCustomerComplaint(Base, UUIDMixin, TimestampMixin):
    """
    Customer complaint tracking.
    Source: Alpha ERP/QA/CustomerComplaints.aspx.vb (CustomerComplaint2 class)
    """
    __tablename__ = "qc_customer_complaint"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    complaint_number: Mapped[str] = mapped_column(
        String(20), unique=True, index=True
    )  # RC001, RC002, etc.
    complaint_from: Mapped[str] = mapped_column(String(255))
    complaint_from_email: Mapped[Optional[str]] = mapped_column(String(255))
    complaint_category: Mapped[Optional[str]] = mapped_column(
        String(50)
    )  # internal, external
    complaint_to_dept: Mapped[Optional[str]] = mapped_column(String(500))
    complaint_type: Mapped[Optional[str]] = mapped_column(String(500))
    product_name: Mapped[Optional[str]] = mapped_column(String(255))
    customer_name: Mapped[Optional[str]] = mapped_column(String(255))
    received_on: Mapped[Optional[date]] = mapped_column(Date)
    batch_number: Mapped[Optional[str]] = mapped_column(String(50))
    batch_qty: Mapped[Optional[int]] = mapped_column(Integer)
    complaint_qty: Mapped[Optional[int]] = mapped_column(Integer)
    mfg_date: Mapped[Optional[date]] = mapped_column(Date)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date)
    investigation_start_date: Mapped[Optional[date]] = mapped_column(Date)
    investigation_end_date: Mapped[Optional[date]] = mapped_column(Date)
    complaint_details: Mapped[Optional[str]] = mapped_column(Text)
    remarks_stores: Mapped[Optional[str]] = mapped_column(Text)
    remarks_qc: Mapped[Optional[str]] = mapped_column(Text)
    remarks_production: Mapped[Optional[str]] = mapped_column(Text)
    identification_cause: Mapped[Optional[str]] = mapped_column(Text)
    corrective_actions: Mapped[Optional[str]] = mapped_column(Text)
    preventive_actions: Mapped[Optional[str]] = mapped_column(Text)
    conclusion: Mapped[Optional[str]] = mapped_column(Text)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    closed_date: Mapped[Optional[date]] = mapped_column(Date)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    capas = relationship(
        "QcCapa", back_populates="complaint",
        foreign_keys="QcCapa.complaint_id"
    )


class QcPdsMsds(Base, UUIDMixin, TimestampMixin):
    """
    Product Data Sheet and Material Safety Data Sheet management.
    Source: Alpha ERP/QA/AddProductDataSheet.aspx.vb
    """
    __tablename__ = "qc_pds_msds"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    product_code: Mapped[str] = mapped_column(String(20), index=True)
    product_name: Mapped[Optional[str]] = mapped_column(String(255))
    doc_type: Mapped[str] = mapped_column(String(10))  # pds, msds, ads
    file_path: Mapped[str] = mapped_column(String(500))
    file_name: Mapped[str] = mapped_column(String(255))
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class QcRdProject(Base, UUIDMixin, TimestampMixin):
    """
    R&D project tracking.
    Source: Alpha ERP/Research/AddRDProjects.aspx.vb
    """
    __tablename__ = "qc_rd_project"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    project_name: Mapped[str] = mapped_column(String(255))
    duration_days: Mapped[Optional[int]] = mapped_column(Integer)
    priority_level: Mapped[str] = mapped_column(
        String(20), default="medium"
    )  # low, medium, high, critical
    product: Mapped[Optional[str]] = mapped_column(String(255))
    division_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    project_manager_ids: Mapped[Optional[str]] = mapped_column(
        Text
    )  # Comma-separated user IDs (matching Alpha ERP pattern)
    chemist_ids: Mapped[Optional[str]] = mapped_column(Text)
    consultant: Mapped[Optional[str]] = mapped_column(Text)
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    completion_date: Mapped[Optional[date]] = mapped_column(Date)
    actual_completion_date: Mapped[Optional[date]] = mapped_column(Date)
    status: Mapped[str] = mapped_column(
        String(20), default="active"
    )  # active, completed, on_hold, cancelled
    close_reason: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    comments = relationship("QcRdProjectComment", back_populates="project")


class QcRdProjectComment(Base, UUIDMixin, TimestampMixin):
    """
    R&D project comments and feedback.
    Source: Alpha ERP/Research/AddProjectComments.aspx.vb, AddCommentFeedBack.aspx.vb
    """
    __tablename__ = "qc_rd_project_comment"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_rd_project.id"), index=True
    )
    comment_type: Mapped[str] = mapped_column(
        String(20), default="comment"
    )  # comment, feedback, milestone
    content: Mapped[str] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    project = relationship("QcRdProject", back_populates="comments")


class QcVendorRating(Base, UUIDMixin, TimestampMixin):
    """Vendor quality rating based on incoming material quality."""
    __tablename__ = "qc_vendor_rating"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    vendor_name: Mapped[str] = mapped_column(String(255), index=True)
    vendor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )  # FK to procurement vendor when available
    rating_period_start: Mapped[date] = mapped_column(Date)
    rating_period_end: Mapped[date] = mapped_column(Date)
    total_lots_received: Mapped[int] = mapped_column(Integer, default=0)
    lots_accepted: Mapped[int] = mapped_column(Integer, default=0)
    lots_rejected: Mapped[int] = mapped_column(Integer, default=0)
    quality_score: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 2)
    )  # 0-100
    delivery_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    overall_rating: Mapped[Optional[str]] = mapped_column(
        String(20)
    )  # excellent, good, acceptable, poor, critical
    remarks: Mapped[Optional[str]] = mapped_column(Text)

    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
```

---

## Task 3: Module 6 - Inventory Models

**Files:**
- Create: `backend/app/modules/inventory/__init__.py`
- Create: `backend/app/modules/inventory/models.py`

**Old system references:**
- New ERP inventory: `New Erp/WebApplication3/Panel/AdminAddExistingInventory.aspx.cs` (Division, Department, ProductGroup, ProductCategory, ProductSubCategory, ProductUom, ProductBrand, Location, AMC, Warranty)
- New ERP equipment: `New Erp/WebApplication3/Panel/EquipmentRequest.aspx.cs` (Tbl_Equipment_Request: Division, Department, ProductGroup, Category, SubCategory, RequestStatus)
- New ERP assets: `New Erp/WebApplication3/Panel/AdminAddEmployeeAsset.aspx.cs`, `EmployeeAssetDetails.aspx.cs`
- Alpha ERP inventory: `Alpha ERP/Inventory/MstInterface/Products.aspx.vb`, `ViewProducts.aspx.vb`
- Tally sync: Design spec says 1,150 stock items, 1,121 godowns synced via Tally Bridge read API

- [ ] **Step 1: Create inventory module init**

```python
# backend/app/modules/inventory/__init__.py
```

- [ ] **Step 2: Create inventory models**

```python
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
    )  # main, sub, bonded, cold_storage, open_yard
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
```

---

## Task 4: Trade Module Backend (Router + Services)

**Files:**
- Create: `backend/app/modules/trade/api.py`
- Create: `backend/app/modules/trade/schemas.py`
- Create: `backend/app/modules/trade/router.py`
- Create: `backend/app/modules/trade/services.py`

> **DEFERRED:** `hts_service.py` is not created in this phase. The `trade_hts_classification` table exists
> for future use. When ready, port the multi-method classifier from `MPS Commercial/hts-hsn-classification/`.

- [ ] **Step 1: Create trade public API**

```python
# backend/app/modules/trade/api.py
"""Public interface for the Trade module. Other modules import from here."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.trade.services import TradeService


async def get_import_shipment_status(
    db: AsyncSession, shipment_id: UUID
) -> dict | None:
    """Get import shipment status for cross-module queries."""
    svc = TradeService(db)
    return await svc.get_shipment_status(shipment_id)


async def get_import_shipment(
    db: AsyncSession, shipment_id: UUID
) -> dict | None:
    """Get full import shipment data for cross-module use (e.g. PDF generation)."""
    svc = TradeService(db)
    shipment = await svc.get_import_shipment(shipment_id)
    if not shipment:
        return None
    return {
        "id": shipment.id,
        "po_number": shipment.po_number,
        "vendor_name": shipment.vendor_name,
        "product_description": shipment.product_description,
        "quantity": shipment.quantity,
        "value": shipment.value,
        "currency": shipment.currency,
        "status": shipment.status,
        "current_step": shipment.current_step,
    }
```

- [ ] **Step 2: Create trade Pydantic schemas**

```python
# backend/app/modules/trade/schemas.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


# --- Import Shipment ---

class ImportShipmentCreate(BaseModel):
    po_number: str
    po_date: date
    vendor_name: str
    product_description: str
    vendor_sales_contact: str | None = None
    quantity: Decimal
    quantity_unit: str | None = None
    value: Decimal
    currency: str = "USD"
    payment_term: str | None = None
    incoterm: str | None = None
    high_seas_sale: bool = False
    sales_contract_date: date | None = None
    notes: str | None = None


class ImportShipmentUpdate(BaseModel):
    vendor_name: str | None = None
    product_description: str | None = None
    vendor_sales_contact: str | None = None
    quantity: Decimal | None = None
    quantity_unit: str | None = None
    value: Decimal | None = None
    currency: str | None = None
    payment_term: str | None = None
    incoterm: str | None = None
    high_seas_sale: bool | None = None
    sales_contract_date: date | None = None
    notes: str | None = None


class ImportShipmentResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    po_number: str
    po_date: date
    vendor_name: str
    product_description: str
    vendor_sales_contact: str | None
    quantity: Decimal
    quantity_unit: str | None
    value: Decimal
    currency: str
    payment_term: str | None
    incoterm: str | None
    high_seas_sale: bool
    sales_contract_date: date | None
    status: str
    current_step: int
    notes: str | None
    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True


class ImportShipmentListResponse(BaseModel):
    items: list[ImportShipmentResponse]
    total: int
    page: int
    page_size: int


class ImportStepAdvanceRequest(BaseModel):
    """Request to advance the import shipment to the next step.
    Fields are step-specific. Source: Alpha ERP/Import/AddImportDetails.aspx.vb (UpdateLevel 1-16)
    """
    step: int
    # Step 1: Draft LC application
    draft_application_doc: str | None = None
    # Step 2: Supplier approved LC
    supplier_approved_lc_doc: str | None = None
    # Step 3: Transmitted LC copy
    transmitted_lc_copy_doc: str | None = None
    # Step 4: Supplier confirmation
    supplier_confirmation_lc_received: bool | None = None
    estimated_dispatch_date: date | None = None
    # Step 5: Shipment details
    nn_copy_doc: str | None = None
    eta: date | None = None
    vendor_invoice_date: date | None = None
    vendor_invoice_number: str | None = None
    # Step 6: Document retired
    document_retired: bool | None = None
    # Step 7: ADC/NOC
    duty_clearing_mechanism_doc: str | None = None
    adc_submitted: bool | None = None
    adc_approval: bool | None = None
    # Step 8: Filed BE
    filed_be_doc: str | None = None
    # Step 9: Duty payment challan
    duty_payment_challan_doc: str | None = None
    # Step 10: DO collection
    duty_paid: bool | None = None
    docs_submitted_to_cha: bool | None = None
    retained_copy_of_bl: bool | None = None
    paid_shipping_co_bill: bool | None = None
    given_bond: bool | None = None
    paid_sd: bool | None = None
    do_received: bool | None = None
    # Step 11: Shipping bill + transport
    shipping_bill_doc: str | None = None
    eway_bill_doc: str | None = None
    transporter_name: str | None = None
    transport_date: date | None = None
    empty_letter_date: date | None = None
    # Step 12: Container return
    factory_distribution_date: date | None = None
    container_return_confirmation: bool | None = None
    # Step 13: Invoicing/destuffing
    destuffing_date: date | None = None
    invoicing_qty: Decimal | None = None
    damage: bool | None = None
    # Step 14: Bond consignment
    high_seas: bool | None = None
    space_availability_received: str | None = None
    rewarehousing_certificate: str | None = None
    # Step 15: Pending bond
    triple_bond_submitted: bool | None = None
    rewarehousing_certificate_received: bool | None = None
    triple_bond_received: bool | None = None
    # Step 16: Pending ex-bond
    bonding_interest_free_date: date | None = None
    custom_duty_clearing_mechanism: str | None = None
    bonding_if_date: date | None = None
    bonding_date: date | None = None


# --- Export Shipment ---

class ExportShipmentCreate(BaseModel):
    export_number: str
    export_date: date
    buyer_name: str
    buyer_country: str | None = None
    product_description: str
    quantity: Decimal
    quantity_unit: str | None = None
    value: Decimal
    currency: str = "USD"
    incoterm: str | None = None
    payment_term: str | None = None
    port_of_loading: str | None = None
    port_of_discharge: str | None = None
    hts_code: str | None = None
    hsn_code: str | None = None
    notes: str | None = None


class ExportShipmentUpdate(BaseModel):
    buyer_name: str | None = None
    buyer_country: str | None = None
    product_description: str | None = None
    quantity: Decimal | None = None
    value: Decimal | None = None
    currency: str | None = None
    incoterm: str | None = None
    payment_term: str | None = None
    shipping_bill_number: str | None = None
    shipping_bill_date: date | None = None
    port_of_loading: str | None = None
    port_of_discharge: str | None = None
    vessel_name: str | None = None
    bl_number: str | None = None
    bl_date: date | None = None
    hts_code: str | None = None
    hsn_code: str | None = None
    duty_drawback_claimed: bool | None = None
    duty_drawback_amount: Decimal | None = None
    status: str | None = None
    notes: str | None = None


class ExportShipmentResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    export_number: str
    export_date: date
    buyer_name: str
    buyer_country: str | None
    product_description: str
    quantity: Decimal
    quantity_unit: str | None
    value: Decimal
    currency: str
    incoterm: str | None
    payment_term: str | None
    shipping_bill_number: str | None
    shipping_bill_date: date | None
    port_of_loading: str | None
    port_of_discharge: str | None
    vessel_name: str | None
    bl_number: str | None
    bl_date: date | None
    hts_code: str | None
    hsn_code: str | None
    duty_drawback_claimed: bool
    duty_drawback_amount: Decimal | None
    status: str
    notes: str | None
    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True


class ExportShipmentListResponse(BaseModel):
    items: list[ExportShipmentResponse]
    total: int
    page: int
    page_size: int


# --- LC ---

class LcCreate(BaseModel):
    import_shipment_id: uuid.UUID | None = None
    lc_number: str
    lc_date: date
    lc_type: str  # sight, usance, deferred, standby
    issuing_bank: str
    advising_bank: str | None = None
    beneficiary: str
    amount: Decimal
    currency: str = "USD"
    expiry_date: date
    latest_shipment_date: date | None = None
    tolerance_percent: Decimal | None = None
    notes: str | None = None


class LcUpdate(BaseModel):
    lc_type: str | None = None
    issuing_bank: str | None = None
    advising_bank: str | None = None
    beneficiary: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    expiry_date: date | None = None
    latest_shipment_date: date | None = None
    tolerance_percent: Decimal | None = None
    status: str | None = None
    amendment_count: int | None = None
    notes: str | None = None


class LcResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    import_shipment_id: uuid.UUID | None
    lc_number: str
    lc_date: date
    lc_type: str
    issuing_bank: str
    advising_bank: str | None
    beneficiary: str
    amount: Decimal
    currency: str
    expiry_date: date
    latest_shipment_date: date | None
    tolerance_percent: Decimal | None
    status: str
    amendment_count: int
    notes: str | None
    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True


class LcListResponse(BaseModel):
    items: list[LcResponse]
    total: int
    page: int
    page_size: int


# --- Forex Rate ---

class ForexRateCreate(BaseModel):
    currency_from: str  # USD, EUR, GBP
    currency_to: str = "INR"
    rate_date: date
    buying_rate: Decimal
    selling_rate: Decimal | None = None
    rbi_reference_rate: Decimal | None = None
    source: str | None = None  # manual, rbi, bank


class ForexRateResponse(BaseModel):
    id: uuid.UUID
    currency_from: str
    currency_to: str
    rate_date: date
    buying_rate: Decimal
    selling_rate: Decimal | None
    rbi_reference_rate: Decimal | None
    source: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class ForexRateListResponse(BaseModel):
    items: list[ForexRateResponse]
    total: int
    page: int
    page_size: int


# --- Landed Cost ---

class LandedCostCalculateRequest(BaseModel):
    import_shipment_id: uuid.UUID | None = None
    fob_value: Decimal
    freight: Decimal = Decimal("0")
    insurance: Decimal = Decimal("0")
    basic_customs_duty: Decimal = Decimal("0")
    social_welfare_surcharge: Decimal = Decimal("0")
    igst: Decimal = Decimal("0")
    compensation_cess: Decimal = Decimal("0")
    clearing_charges: Decimal = Decimal("0")
    transport_to_factory: Decimal = Decimal("0")
    other_charges: Decimal = Decimal("0")
    exchange_rate_used: Decimal | None = None
    notes: str | None = None


class LandedCostResponse(BaseModel):
    id: uuid.UUID
    import_shipment_id: uuid.UUID | None
    fob_value: Decimal
    freight: Decimal
    insurance: Decimal
    cif_value: Decimal
    basic_customs_duty: Decimal
    social_welfare_surcharge: Decimal
    igst: Decimal
    compensation_cess: Decimal
    clearing_charges: Decimal
    transport_to_factory: Decimal
    other_charges: Decimal
    total_landed_cost: Decimal
    cost_per_unit: Decimal | None
    exchange_rate_used: Decimal | None
    notes: str | None

    class Config:
        from_attributes = True


# --- Customs Doc ---

class CustomsDocCreate(BaseModel):
    import_shipment_id: uuid.UUID | None = None
    export_shipment_id: uuid.UUID | None = None
    doc_type: str  # bill_of_lading, invoice, packing_list, etc.
    doc_number: str | None = None
    doc_date: date | None = None
    file_path: str | None = None
    notes: str | None = None


class CustomsDocResponse(BaseModel):
    id: uuid.UUID
    import_shipment_id: uuid.UUID | None
    export_shipment_id: uuid.UUID | None
    doc_type: str
    doc_number: str | None
    doc_date: date | None
    file_path: str | None
    notes: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class CustomsDocListResponse(BaseModel):
    items: list[CustomsDocResponse]
    total: int
    page: int
    page_size: int
```

- [ ] **Step 3: Create trade services**

```python
# backend/app/modules/trade/services.py
"""
Trade module business logic.
Source references:
  - Import lifecycle: Alpha ERP/Import/AddImportDetails.aspx.vb (16-step UpdateLevel workflow)
  - Import CRUD: Alpha ERP/Import/AddImport.aspx.vb
  - Role-per-step: Alpha ERP BackColour() method maps Designation -> UpdateLevel
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.trade.models import (
    TradeImportShipment, TradeImportShipmentDetail, TradeExportShipment,
    TradeLc, TradeCustomsDoc, TradeForexRate, TradeLandedCost,
)


# 16-step role mapping from Alpha ERP/Import/AddImportDetails.aspx.vb BackColour()
STEP_ROLE_MAP: dict[int, str] = {
    1: "Purchase Executive",
    2: "Purchase Manager",
    3: "Finance Manager",
    4: "Purchase Executive",
    5: "Finance Manager",
    6: "Finance Manager",
    7: "Purchase Executive",
    8: "Purchase Manager",
    9: "Account Executive",
    10: "Purchase Executive",
    11: "Purchase Executive",
    12: "Logistic Manager",
    13: "Stores Manager",
    14: "Excise Manager",
    15: "Purchase Executive",
    16: "Excise Manager",
}

STEP_FIELD_MAP: dict[int, list[str]] = {
    1: ["draft_application_doc"],
    2: ["supplier_approved_lc_doc"],
    3: ["transmitted_lc_copy_doc"],
    4: ["supplier_confirmation_lc_received", "estimated_dispatch_date"],
    5: ["nn_copy_doc", "eta", "vendor_invoice_date", "vendor_invoice_number"],
    6: ["document_retired"],
    7: ["duty_clearing_mechanism_doc", "adc_submitted", "adc_approval"],
    8: ["filed_be_doc"],
    9: ["duty_payment_challan_doc"],
    10: ["duty_paid", "docs_submitted_to_cha", "retained_copy_of_bl",
         "paid_shipping_co_bill", "given_bond", "paid_sd", "do_received"],
    11: ["shipping_bill_doc", "eway_bill_doc", "transporter_name",
         "transport_date", "empty_letter_date"],
    12: ["factory_distribution_date", "container_return_confirmation"],
    13: ["destuffing_date", "invoicing_qty", "damage"],
    14: ["high_seas", "space_availability_received", "rewarehousing_certificate"],
    15: ["triple_bond_submitted", "rewarehousing_certificate_received",
         "triple_bond_received"],
    16: ["bonding_interest_free_date", "custom_duty_clearing_mechanism",
         "bonding_if_date", "bonding_date"],
}


class TradeService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------ #
    # Import Shipments                                                     #
    # ------------------------------------------------------------------ #

    async def create_import_shipment(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeImportShipment:
        shipment = TradeImportShipment(
            org_node_id=org_node_id,
            status="draft",
            current_step=1,
            created_by=user_id,
            **data,
        )
        self.db.add(shipment)
        await self.db.flush()

        # Create detail record for the 16-step workflow
        detail = TradeImportShipmentDetail(
            import_shipment_id=shipment.id,
            org_node_id=org_node_id,
            update_level=1,
            created_by=user_id,
        )
        self.db.add(detail)
        await self.db.flush()
        return shipment

    async def get_import_shipment(
        self, shipment_id: uuid.UUID
    ) -> TradeImportShipment | None:
        result = await self.db.execute(
            select(TradeImportShipment)
            .where(TradeImportShipment.id == shipment_id)
            .options(
                selectinload(TradeImportShipment.details),
                selectinload(TradeImportShipment.lc),
                selectinload(TradeImportShipment.documents),
            )
        )
        return result.scalar_one_or_none()

    async def list_import_shipments(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeImportShipment], int]:
        query = select(TradeImportShipment).where(
            TradeImportShipment.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(TradeImportShipment.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeImportShipment.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_import_shipment(
        self, shipment_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> TradeImportShipment | None:
        shipment = await self.get_import_shipment(shipment_id)
        if not shipment or shipment.status not in ("draft",):
            return None
        for key, value in data.items():
            if value is not None:
                setattr(shipment, key, value)
        shipment.updated_by = user_id
        await self.db.flush()
        return shipment

    async def advance_import_step(
        self, shipment_id: uuid.UUID, step: int, step_data: dict, user_id: uuid.UUID
    ) -> TradeImportShipment | None:
        """Advance import shipment to the next step.
        Enforces sequential step advancement (cannot skip steps).
        Source: Alpha ERP/Import/AddImportDetails.aspx.vb - BackColour() + btn*_Click handlers
        """
        shipment = await self.get_import_shipment(shipment_id)
        if not shipment:
            return None

        # Enforce sequential: requested step must equal current step
        if step != shipment.current_step:
            return None

        if step < 1 or step > 16:
            return None

        # Get or create the detail record
        detail = shipment.details[0] if shipment.details else None
        if not detail:
            return None

        # Update only the fields allowed for this step
        allowed_fields = STEP_FIELD_MAP.get(step, [])
        for field_name in allowed_fields:
            if field_name in step_data and step_data[field_name] is not None:
                setattr(detail, field_name, step_data[field_name])

        # Advance to next step
        next_step = step + 1
        detail.update_level = next_step
        detail.updated_by = user_id

        shipment.current_step = next_step
        if next_step > 16:
            shipment.status = "closed"
            shipment.current_step = 16
        elif next_step > 10:
            shipment.status = "customs_clearing"
        elif next_step > 1:
            shipment.status = "in_progress"
        shipment.updated_by = user_id

        await self.db.flush()
        return shipment

    async def get_shipment_status(self, shipment_id: uuid.UUID) -> dict | None:
        """Cross-module: return lightweight status dict."""
        shipment = await self.get_import_shipment(shipment_id)
        if not shipment:
            return None
        return {
            "id": shipment.id,
            "po_number": shipment.po_number,
            "status": shipment.status,
            "current_step": shipment.current_step,
        }

    # ------------------------------------------------------------------ #
    # Export Shipments                                                      #
    # ------------------------------------------------------------------ #

    async def create_export_shipment(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeExportShipment:
        shipment = TradeExportShipment(
            org_node_id=org_node_id,
            status="draft",
            created_by=user_id,
            **data,
        )
        self.db.add(shipment)
        await self.db.flush()
        return shipment

    async def get_export_shipment(
        self, shipment_id: uuid.UUID
    ) -> TradeExportShipment | None:
        result = await self.db.execute(
            select(TradeExportShipment)
            .where(TradeExportShipment.id == shipment_id)
            .options(selectinload(TradeExportShipment.documents))
        )
        return result.scalar_one_or_none()

    async def list_export_shipments(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeExportShipment], int]:
        query = select(TradeExportShipment).where(
            TradeExportShipment.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(TradeExportShipment.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeExportShipment.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_export_shipment(
        self, shipment_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> TradeExportShipment | None:
        shipment = await self.get_export_shipment(shipment_id)
        if not shipment:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(shipment, key, value)
        shipment.updated_by = user_id
        await self.db.flush()
        return shipment

    # ------------------------------------------------------------------ #
    # LC Tracking                                                          #
    # ------------------------------------------------------------------ #

    async def create_lc(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeLc:
        lc = TradeLc(
            org_node_id=org_node_id,
            status="draft",
            created_by=user_id,
            **data,
        )
        self.db.add(lc)
        await self.db.flush()
        return lc

    async def get_lc(self, lc_id: uuid.UUID) -> TradeLc | None:
        result = await self.db.execute(
            select(TradeLc).where(TradeLc.id == lc_id)
        )
        return result.scalar_one_or_none()

    async def list_lcs(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeLc], int]:
        query = select(TradeLc).where(TradeLc.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(TradeLc.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeLc.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_lc(
        self, lc_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> TradeLc | None:
        lc = await self.get_lc(lc_id)
        if not lc:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(lc, key, value)
        lc.updated_by = user_id
        await self.db.flush()
        return lc

    # ------------------------------------------------------------------ #
    # Forex Rates                                                          #
    # ------------------------------------------------------------------ #

    async def create_forex_rate(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeForexRate:
        rate = TradeForexRate(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(rate)
        await self.db.flush()
        return rate

    async def list_forex_rates(
        self,
        org_node_ids: list[uuid.UUID],
        currency_from: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeForexRate], int]:
        query = select(TradeForexRate).where(
            TradeForexRate.org_node_id.in_(org_node_ids)
        )
        if currency_from:
            query = query.where(TradeForexRate.currency_from == currency_from)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeForexRate.rate_date.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_latest_forex_rates(
        self, org_node_ids: list[uuid.UUID]
    ) -> list[TradeForexRate]:
        """Get the most recent rate for each currency pair."""
        # Subquery for max date per currency_from
        sub = (
            select(
                TradeForexRate.currency_from,
                func.max(TradeForexRate.rate_date).label("max_date"),
            )
            .where(TradeForexRate.org_node_id.in_(org_node_ids))
            .group_by(TradeForexRate.currency_from)
            .subquery()
        )
        query = (
            select(TradeForexRate)
            .join(sub, and_(
                TradeForexRate.currency_from == sub.c.currency_from,
                TradeForexRate.rate_date == sub.c.max_date,
            ))
            .where(TradeForexRate.org_node_id.in_(org_node_ids))
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    # ------------------------------------------------------------------ #
    # Landed Cost                                                          #
    # ------------------------------------------------------------------ #

    async def calculate_landed_cost(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeLandedCost:
        cif_value = data["fob_value"] + data.get("freight", 0) + data.get("insurance", 0)
        total = (
            cif_value
            + data.get("basic_customs_duty", 0)
            + data.get("social_welfare_surcharge", 0)
            + data.get("igst", 0)
            + data.get("compensation_cess", 0)
            + data.get("clearing_charges", 0)
            + data.get("transport_to_factory", 0)
            + data.get("other_charges", 0)
        )

        # Compute cost per unit if we have a linked shipment
        cost_per_unit = None
        if data.get("import_shipment_id"):
            shipment = await self.get_import_shipment(data["import_shipment_id"])
            if shipment and shipment.quantity > 0:
                cost_per_unit = total / shipment.quantity

        lc = TradeLandedCost(
            org_node_id=org_node_id,
            cif_value=cif_value,
            total_landed_cost=total,
            cost_per_unit=cost_per_unit,
            created_by=user_id,
            **{k: v for k, v in data.items() if k != "import_shipment_id" or v is not None},
        )
        # Set import_shipment_id separately if present
        if data.get("import_shipment_id"):
            lc.import_shipment_id = data["import_shipment_id"]
        self.db.add(lc)
        await self.db.flush()
        return lc

    # ------------------------------------------------------------------ #
    # Customs Documents                                                    #
    # ------------------------------------------------------------------ #

    async def create_customs_doc(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeCustomsDoc:
        doc = TradeCustomsDoc(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(doc)
        await self.db.flush()
        return doc

    async def list_customs_docs(
        self,
        org_node_ids: list[uuid.UUID],
        import_shipment_id: uuid.UUID | None = None,
        export_shipment_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeCustomsDoc], int]:
        query = select(TradeCustomsDoc).where(
            TradeCustomsDoc.org_node_id.in_(org_node_ids)
        )
        if import_shipment_id:
            query = query.where(
                TradeCustomsDoc.import_shipment_id == import_shipment_id
            )
        if export_shipment_id:
            query = query.where(
                TradeCustomsDoc.export_shipment_id == export_shipment_id
            )

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeCustomsDoc.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Dashboard                                                            #
    # ------------------------------------------------------------------ #

    async def get_dashboard_stats(
        self, org_node_ids: list[uuid.UUID]
    ) -> dict:
        base = TradeImportShipment.org_node_id.in_(org_node_ids)

        active_imports = (await self.db.execute(
            select(func.count()).where(
                base,
                TradeImportShipment.status.in_(["draft", "in_progress", "customs_clearing"]),
            )
        )).scalar_one()

        active_exports = (await self.db.execute(
            select(func.count()).where(
                TradeExportShipment.org_node_id.in_(org_node_ids),
                TradeExportShipment.status.in_(["draft", "shipped"]),
            )
        )).scalar_one()

        active_lcs = (await self.db.execute(
            select(func.count()).where(
                TradeLc.org_node_id.in_(org_node_ids),
                TradeLc.status.in_(["draft", "transmitted", "confirmed"]),
            )
        )).scalar_one()

        return {
            "active_imports": active_imports,
            "active_exports": active_exports,
            "active_lcs": active_lcs,
        }
```

- [ ] **Step 4: Create trade router**

```python
# backend/app/modules/trade/router.py
import uuid
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes
from app.modules.trade.schemas import (
    ImportShipmentCreate, ImportShipmentUpdate, ImportShipmentResponse,
    ImportShipmentListResponse, ImportStepAdvanceRequest,
    ExportShipmentCreate, ExportShipmentUpdate, ExportShipmentResponse,
    ExportShipmentListResponse,
    LcCreate, LcUpdate, LcResponse, LcListResponse,
    ForexRateCreate, ForexRateResponse, ForexRateListResponse,
    LandedCostCalculateRequest, LandedCostResponse,
    CustomsDocCreate, CustomsDocResponse, CustomsDocListResponse,
)
from app.modules.trade.services import TradeService, STEP_ROLE_MAP

router = APIRouter(prefix="/api/trade", tags=["trade"])


# --- Import Shipments ---

@router.get("/imports", response_model=ImportShipmentListResponse)
async def list_import_shipments(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_import_shipments(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return ImportShipmentListResponse(
        items=[ImportShipmentResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/imports", response_model=ImportShipmentResponse, status_code=201)
async def create_import_shipment(
    data: ImportShipmentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    shipment = await svc.create_import_shipment(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return ImportShipmentResponse.model_validate(shipment)


@router.get("/imports/{shipment_id}", response_model=ImportShipmentResponse)
async def get_import_shipment(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    shipment = await svc.get_import_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Import shipment not found")
    return ImportShipmentResponse.model_validate(shipment)


@router.put("/imports/{shipment_id}", response_model=ImportShipmentResponse)
async def update_import_shipment(
    shipment_id: uuid.UUID,
    data: ImportShipmentUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    svc = TradeService(db)
    shipment = await svc.update_import_shipment(
        shipment_id, data.model_dump(exclude_unset=True), user.id
    )
    if not shipment:
        raise HTTPException(400, "Shipment not found or not in draft status")
    await db.commit()
    return ImportShipmentResponse.model_validate(shipment)


@router.patch("/imports/{shipment_id}/step", response_model=ImportShipmentResponse)
async def advance_import_step(
    shipment_id: uuid.UUID,
    data: ImportStepAdvanceRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    """Advance to the next step in the 16-step import workflow.
    Source: Alpha ERP/Import/AddImportDetails.aspx.vb BackColour() method.
    Each step is gated by designation/role in the Alpha ERP system.
    """
    svc = TradeService(db)
    step_data = data.model_dump(exclude_unset=True, exclude={"step"})
    shipment = await svc.advance_import_step(
        shipment_id, data.step, step_data, user.id
    )
    if not shipment:
        raise HTTPException(
            400,
            f"Cannot advance: shipment not found or current step is not {data.step}. "
            "Steps must be completed sequentially."
        )
    await db.commit()
    return ImportShipmentResponse.model_validate(shipment)


@router.get("/imports/{shipment_id}/pdf")
async def import_shipment_pdf(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    """Generate PDF summary for an import shipment."""
    from app.modules.trade.services import TradeService
    svc = TradeService(db)
    shipment = await svc.get_import_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Import shipment not found")

    pdf_bytes = _build_import_shipment_pdf(shipment)
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="import_{shipment.po_number}.pdf"'},
    )


def _build_import_shipment_pdf(shipment) -> bytes:
    """Build import shipment summary PDF using reportlab.
    Follows the same pattern as coa_service.py PDF generation.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from io import BytesIO as _BytesIO

    buf = _BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title2", parent=styles["Title"], fontSize=16)
    elements = []

    # Header
    elements.append(Paragraph("Import Shipment Summary", title_style))
    elements.append(Spacer(1, 10*mm))

    # Shipment details table
    detail_data = [
        ["PO Number", shipment.po_number],
        ["PO Date", str(shipment.po_date)],
        ["Vendor", shipment.vendor_name],
        ["Product", shipment.product_description],
        ["Quantity", f"{shipment.quantity} {shipment.quantity_unit or ''}"],
        ["Value", f"{shipment.currency} {shipment.value}"],
        ["Incoterm", shipment.incoterm or "N/A"],
        ["Payment Term", shipment.payment_term or "N/A"],
        ["High Seas Sale", "Yes" if shipment.high_seas_sale else "No"],
        ["Status", shipment.status],
        ["Current Step", f"{shipment.current_step} / 16"],
    ]
    detail_table = Table(detail_data, colWidths=[60*mm, 100*mm])
    detail_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.9)),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(detail_table)
    elements.append(Spacer(1, 10*mm))

    # Step progress
    if shipment.details:
        detail = shipment.details[0]
        elements.append(Paragraph("Workflow Progress", styles["Heading2"]))
        step_data = []
        step_data.append(["Step", "Description", "Status"])
        step_labels = {
            1: "Draft LC Application", 2: "Supplier Approved LC",
            3: "Transmitted LC Copy", 4: "Supplier Confirmation",
            5: "Shipment Details", 6: "Document Retired",
            7: "ADC/NOC", 8: "Filed BE",
            9: "Duty Payment Challan", 10: "DO Collection",
            11: "Shipping Bill + Transport", 12: "Container Return",
            13: "Invoicing/Destuffing", 14: "Bond Consignment",
            15: "Pending Bond", 16: "Pending Ex-Bond",
        }
        for s in range(1, 17):
            status_text = "Done" if s < shipment.current_step else (
                "Current" if s == shipment.current_step else "Pending"
            )
            step_data.append([str(s), step_labels.get(s, ""), status_text])

        step_table = Table(step_data, colWidths=[15*mm, 80*mm, 30*mm])
        step_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.5)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        elements.append(step_table)

    doc.build(elements)
    return buf.getvalue()


# --- Export Shipments ---

@router.get("/exports", response_model=ExportShipmentListResponse)
async def list_export_shipments(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_export_shipments(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return ExportShipmentListResponse(
        items=[ExportShipmentResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/exports", response_model=ExportShipmentResponse, status_code=201)
async def create_export_shipment(
    data: ExportShipmentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    shipment = await svc.create_export_shipment(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return ExportShipmentResponse.model_validate(shipment)


@router.get("/exports/{shipment_id}", response_model=ExportShipmentResponse)
async def get_export_shipment(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    shipment = await svc.get_export_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Export shipment not found")
    return ExportShipmentResponse.model_validate(shipment)


@router.put("/exports/{shipment_id}", response_model=ExportShipmentResponse)
async def update_export_shipment(
    shipment_id: uuid.UUID,
    data: ExportShipmentUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    svc = TradeService(db)
    shipment = await svc.update_export_shipment(
        shipment_id, data.model_dump(exclude_unset=True), user.id
    )
    if not shipment:
        raise HTTPException(404, "Export shipment not found")
    await db.commit()
    return ExportShipmentResponse.model_validate(shipment)


@router.get("/exports/{shipment_id}/pdf")
async def export_shipment_pdf(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    """Generate PDF summary for an export shipment with customs details.
    Follows the same reportlab pattern as _build_import_shipment_pdf.
    """
    svc = TradeService(db)
    shipment = await svc.get_export_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Export shipment not found")

    # Same reportlab pattern as import PDF: header, detail table, customs info
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    elements = []
    elements.append(Paragraph("Export Shipment Summary", styles["Title"]))
    elements.append(Spacer(1, 10*mm))

    detail_data = [
        ["Export Number", shipment.export_number],
        ["Date", str(shipment.export_date)],
        ["Buyer", shipment.buyer_name],
        ["Country", shipment.buyer_country or "N/A"],
        ["Product", shipment.product_description],
        ["Quantity", f"{shipment.quantity} {shipment.quantity_unit or ''}"],
        ["Value", f"{shipment.currency} {shipment.value}"],
        ["Shipping Bill", shipment.shipping_bill_number or "N/A"],
        ["BL Number", shipment.bl_number or "N/A"],
        ["Port of Loading", shipment.port_of_loading or "N/A"],
        ["Port of Discharge", shipment.port_of_discharge or "N/A"],
        ["HTS Code", shipment.hts_code or "N/A"],
        ["HSN Code", shipment.hsn_code or "N/A"],
        ["Drawback Claimed", "Yes" if shipment.duty_drawback_claimed else "No"],
        ["Status", shipment.status],
    ]
    t = Table(detail_data, colWidths=[60*mm, 100*mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.9)),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)
    doc.build(elements)
    pdf_bytes = buf.getvalue()

    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="export_{shipment.export_number}.pdf"'},
    )


# --- LC ---

@router.get("/lc", response_model=LcListResponse)
async def list_lcs(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_lcs(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return LcListResponse(
        items=[LcResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/lc", response_model=LcResponse, status_code=201)
async def create_lc(
    data: LcCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    lc = await svc.create_lc(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return LcResponse.model_validate(lc)


@router.get("/lc/{lc_id}", response_model=LcResponse)
async def get_lc(
    lc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    lc = await svc.get_lc(lc_id)
    if not lc:
        raise HTTPException(404, "LC not found")
    return LcResponse.model_validate(lc)


@router.put("/lc/{lc_id}", response_model=LcResponse)
async def update_lc(
    lc_id: uuid.UUID,
    data: LcUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    svc = TradeService(db)
    lc = await svc.update_lc(lc_id, data.model_dump(exclude_unset=True), user.id)
    if not lc:
        raise HTTPException(404, "LC not found")
    await db.commit()
    return LcResponse.model_validate(lc)


@router.get("/lc/{lc_id}/pdf")
async def lc_pdf(
    lc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    """Generate LC summary PDF. Same reportlab pattern as import/export PDFs."""
    svc = TradeService(db)
    lc = await svc.get_lc(lc_id)
    if not lc:
        raise HTTPException(404, "LC not found")

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    elements = []
    elements.append(Paragraph("Letter of Credit Summary", styles["Title"]))
    elements.append(Spacer(1, 10*mm))

    detail_data = [
        ["LC Number", lc.lc_number],
        ["LC Date", str(lc.lc_date)],
        ["Type", lc.lc_type],
        ["Issuing Bank", lc.issuing_bank],
        ["Advising Bank", lc.advising_bank or "N/A"],
        ["Beneficiary", lc.beneficiary],
        ["Amount", f"{lc.currency} {lc.amount}"],
        ["Expiry Date", str(lc.expiry_date)],
        ["Status", lc.status],
        ["Amendments", str(lc.amendment_count)],
    ]
    t = Table(detail_data, colWidths=[60*mm, 100*mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.9)),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)
    doc.build(elements)

    return StreamingResponse(
        BytesIO(buf.getvalue()),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="lc_{lc.lc_number}.pdf"'},
    )


# --- Customs Documents ---

@router.post("/customs-docs", response_model=CustomsDocResponse, status_code=201)
async def create_customs_doc(
    data: CustomsDocCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    doc = await svc.create_customs_doc(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return CustomsDocResponse.model_validate(doc)


@router.get("/customs-docs", response_model=CustomsDocListResponse)
async def list_customs_docs(
    import_shipment_id: uuid.UUID | None = None,
    export_shipment_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_customs_docs(
        org_nodes, import_shipment_id=import_shipment_id,
        export_shipment_id=export_shipment_id, page=page, page_size=page_size,
    )
    return CustomsDocListResponse(
        items=[CustomsDocResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- Forex Rates ---

@router.post("/forex", response_model=ForexRateResponse, status_code=201)
async def create_forex_rate(
    data: ForexRateCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    rate = await svc.create_forex_rate(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return ForexRateResponse.model_validate(rate)


@router.get("/forex", response_model=ForexRateListResponse)
async def list_forex_rates(
    currency_from: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_forex_rates(
        org_nodes, currency_from=currency_from, page=page, page_size=page_size
    )
    return ForexRateListResponse(
        items=[ForexRateResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/forex/latest", response_model=list[ForexRateResponse])
async def get_latest_forex_rates(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    rates = await svc.get_latest_forex_rates(org_nodes)
    return [ForexRateResponse.model_validate(r) for r in rates]


# --- Landed Cost ---

@router.post("/landed-cost/calculate", response_model=LandedCostResponse)
async def calculate_landed_cost(
    data: LandedCostCalculateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    lc = await svc.calculate_landed_cost(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return LandedCostResponse.model_validate(lc)


# --- Dashboard ---

@router.get("/dashboard")
async def trade_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    return await svc.get_dashboard_stats(org_nodes)
```

---

## Task 5: Quality Module Backend (Router + Services + COA)

**Files:**
- Create: `backend/app/modules/quality/api.py`
- Create: `backend/app/modules/quality/schemas.py`
- Create: `backend/app/modules/quality/router.py`
- Create: `backend/app/modules/quality/services.py`
- Create: `backend/app/modules/quality/coa_service.py`

- [ ] **Step 1: Create quality public API**

```python
# backend/app/modules/quality/api.py
"""Public interface for the Quality module. Other modules import from here."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.quality.services import QualityService


async def get_batch_test_status(db: AsyncSession, batch_id: UUID) -> dict | None:
    """Get QC/QA approval status for a production batch."""
    svc = QualityService(db)
    return await svc.get_batch_test_status(batch_id)


async def is_batch_approved(db: AsyncSession, batch_id: UUID) -> bool:
    """Check if a batch has passed both QC and QA approval."""
    svc = QualityService(db)
    return await svc.is_batch_fully_approved(batch_id)


async def get_coa_for_batch(db: AsyncSession, batch_id: UUID) -> dict | None:
    """Get Certificate of Analysis for a batch."""
    svc = QualityService(db)
    return await svc.get_coa(batch_id)
```

- [ ] **Step 2: Create quality Pydantic schemas**

```python
# backend/app/modules/quality/schemas.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


# --- Parameter ---

class ParameterCreate(BaseModel):
    parameter_name: str
    parameter_unit: str | None = None
    test_method: str | None = None
    is_text_value: bool = False


class ParameterResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    parameter_name: str
    parameter_unit: str | None
    test_method: str | None
    is_text_value: bool
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ParameterListResponse(BaseModel):
    items: list[ParameterResponse]
    total: int
    page: int
    page_size: int


# --- Specification ---

class SpecParameterCreate(BaseModel):
    parameter_id: uuid.UUID
    range_from: str | None = None
    range_to: str | None = None
    range_rule: str | None = None  # between, min, max, exact, nmt, nlt
    text_value: str | None = None


class SpecParameterResponse(BaseModel):
    id: uuid.UUID
    parameter_id: uuid.UUID
    range_from: str | None
    range_to: str | None
    range_rule: str | None
    text_value: str | None

    class Config:
        from_attributes = True


class SpecificationCreate(BaseModel):
    product_id: uuid.UUID | None = None
    fp_code: str | None = None
    spec_type: str  # factory, marketing, raw_material
    shelf_life_months: int | None = None
    special_instructions: str | None = None
    parameters: list[SpecParameterCreate] = []


class SpecificationResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    product_id: uuid.UUID | None
    fp_code: str | None
    spec_type: str
    shelf_life_months: int | None
    special_instructions: str | None
    is_active: bool
    parameters: list[SpecParameterResponse] = []
    created_at: datetime

    class Config:
        from_attributes = True


class SpecificationListResponse(BaseModel):
    items: list[SpecificationResponse]
    total: int
    page: int
    page_size: int


# --- Batch Test ---

class BatchTestCreate(BaseModel):
    batch_id: uuid.UUID
    batch_number: str
    specification_id: uuid.UUID | None = None
    location: str | None = None  # L=Lab, P=Plant


class BatchTestResultCreate(BaseModel):
    parameter_id: uuid.UUID
    observed_value: str | None = None
    numeric_value: Decimal | None = None
    remarks: str | None = None


class BatchTestResultResponse(BaseModel):
    id: uuid.UUID
    parameter_id: uuid.UUID
    observed_value: str | None
    numeric_value: Decimal | None
    is_within_spec: bool | None
    remarks: str | None

    class Config:
        from_attributes = True


class BatchTestResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    batch_id: uuid.UUID
    batch_number: str
    specification_id: uuid.UUID | None
    location: str | None
    test_date: date
    status: str
    approved_by: uuid.UUID | None
    approval_date: datetime | None
    is_qa_approved: bool
    qa_approved_by: uuid.UUID | None
    qa_approval_date: datetime | None
    rejection_reason: str | None
    notes: str | None
    test_results: list[BatchTestResultResponse] = []
    created_at: datetime

    class Config:
        from_attributes = True


class BatchTestListResponse(BaseModel):
    items: list[BatchTestResponse]
    total: int
    page: int
    page_size: int


class BatchTestResultsSubmitRequest(BaseModel):
    results: list[BatchTestResultCreate]


class BatchRejectRequest(BaseModel):
    rejection_reason: str


# --- COA ---

class CoaGenerateRequest(BaseModel):
    batch_test_id: uuid.UUID
    customer_name: str | None = None


class CoaResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    batch_test_id: uuid.UUID
    coa_number: str
    generation_date: date
    pdf_path: str | None
    is_printed: bool
    customer_name: str | None
    notes: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class CoaListResponse(BaseModel):
    items: list[CoaResponse]
    total: int
    page: int
    page_size: int


# --- Non-Conformance ---

class NonConformanceCreate(BaseModel):
    batch_test_id: uuid.UUID | None = None
    nc_type: str  # product, process, raw_material, customer_complaint
    severity: str = "minor"  # minor, major, critical
    description: str
    detected_date: date


class NonConformanceUpdate(BaseModel):
    root_cause: str | None = None
    status: str | None = None
    disposition: str | None = None  # rework, scrap, use_as_is, return_to_vendor, downgrade


class NonConformanceResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    nc_number: str
    batch_test_id: uuid.UUID | None
    nc_type: str
    severity: str
    description: str
    root_cause: str | None
    detected_by: uuid.UUID
    detected_date: date
    status: str
    disposition: str | None
    closed_by: uuid.UUID | None
    closed_date: date | None
    created_at: datetime

    class Config:
        from_attributes = True


class NonConformanceListResponse(BaseModel):
    items: list[NonConformanceResponse]
    total: int
    page: int
    page_size: int


# --- CAPA ---

class CapaCreate(BaseModel):
    nc_id: uuid.UUID | None = None
    complaint_id: uuid.UUID | None = None
    capa_type: str  # corrective, preventive
    description: str
    assigned_to: uuid.UUID | None = None
    due_date: date | None = None


class CapaUpdate(BaseModel):
    description: str | None = None
    assigned_to: uuid.UUID | None = None
    due_date: date | None = None
    status: str | None = None
    effectiveness_check: str | None = None
    completed_date: date | None = None


class CapaResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    capa_number: str
    nc_id: uuid.UUID | None
    complaint_id: uuid.UUID | None
    capa_type: str
    description: str
    assigned_to: uuid.UUID | None
    due_date: date | None
    status: str
    effectiveness_check: str | None
    completed_date: date | None
    created_at: datetime

    class Config:
        from_attributes = True


class CapaListResponse(BaseModel):
    items: list[CapaResponse]
    total: int
    page: int
    page_size: int


# --- Customer Complaint ---

class CustomerComplaintCreate(BaseModel):
    """Source: Alpha ERP/QA/CustomerComplaints.aspx.vb btnSave_Click"""
    complaint_from: str
    complaint_from_email: str | None = None
    complaint_category: str | None = None  # internal, external
    complaint_to_dept: str | None = None  # comma-separated departments
    complaint_type: str | None = None  # comma-separated types
    product_name: str | None = None
    customer_name: str | None = None
    received_on: date | None = None
    batch_number: str | None = None
    batch_qty: int | None = None
    complaint_qty: int | None = None
    mfg_date: date | None = None
    expiry_date: date | None = None
    complaint_details: str | None = None


class CustomerComplaintUpdate(BaseModel):
    investigation_start_date: date | None = None
    investigation_end_date: date | None = None
    remarks_stores: str | None = None
    remarks_qc: str | None = None
    remarks_production: str | None = None
    identification_cause: str | None = None
    corrective_actions: str | None = None
    preventive_actions: str | None = None
    conclusion: str | None = None


class CustomerComplaintResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    complaint_number: str
    complaint_from: str
    complaint_from_email: str | None
    complaint_category: str | None
    complaint_to_dept: str | None
    complaint_type: str | None
    product_name: str | None
    customer_name: str | None
    received_on: date | None
    batch_number: str | None
    batch_qty: int | None
    complaint_qty: int | None
    mfg_date: date | None
    expiry_date: date | None
    investigation_start_date: date | None
    investigation_end_date: date | None
    complaint_details: str | None
    remarks_stores: str | None
    remarks_qc: str | None
    remarks_production: str | None
    identification_cause: str | None
    corrective_actions: str | None
    preventive_actions: str | None
    conclusion: str | None
    is_closed: bool
    closed_by: uuid.UUID | None
    closed_date: date | None
    created_at: datetime

    class Config:
        from_attributes = True


class CustomerComplaintListResponse(BaseModel):
    items: list[CustomerComplaintResponse]
    total: int
    page: int
    page_size: int


# --- R&D Project ---

class RdProjectCreate(BaseModel):
    project_name: str
    duration_days: int | None = None
    priority_level: str = "medium"
    product: str | None = None
    division_id: uuid.UUID | None = None
    project_manager_ids: str | None = None
    chemist_ids: str | None = None
    consultant: str | None = None
    start_date: date | None = None
    completion_date: date | None = None


class RdProjectUpdate(BaseModel):
    project_name: str | None = None
    duration_days: int | None = None
    priority_level: str | None = None
    product: str | None = None
    start_date: date | None = None
    completion_date: date | None = None
    actual_completion_date: date | None = None
    status: str | None = None


class RdProjectCommentCreate(BaseModel):
    comment_type: str = "comment"  # comment, feedback, milestone
    content: str


class RdProjectResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    project_name: str
    duration_days: int | None
    priority_level: str
    product: str | None
    status: str
    start_date: date | None
    completion_date: date | None
    actual_completion_date: date | None
    close_reason: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class RdProjectListResponse(BaseModel):
    items: list[RdProjectResponse]
    total: int
    page: int
    page_size: int


# --- PDS/MSDS ---

class PdsMsdsUpload(BaseModel):
    product_code: str
    product_name: str | None = None
    doc_type: str  # pds, msds, ads
    file_path: str
    file_name: str


class PdsMsdsResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    product_code: str
    product_name: str | None
    doc_type: str
    file_path: str
    file_name: str
    version: int
    is_current: bool
    created_at: datetime

    class Config:
        from_attributes = True


class PdsMsdsListResponse(BaseModel):
    items: list[PdsMsdsResponse]
    total: int
    page: int
    page_size: int


# --- Vendor Rating ---

class VendorRatingCreate(BaseModel):
    vendor_name: str
    vendor_id: uuid.UUID | None = None
    rating_period_start: date
    rating_period_end: date
    total_lots_received: int = 0
    lots_accepted: int = 0
    lots_rejected: int = 0
    quality_score: Decimal | None = None
    delivery_score: Decimal | None = None
    overall_rating: str | None = None
    remarks: str | None = None


class VendorRatingResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    vendor_name: str
    vendor_id: uuid.UUID | None
    rating_period_start: date
    rating_period_end: date
    total_lots_received: int
    lots_accepted: int
    lots_rejected: int
    quality_score: Decimal | None
    delivery_score: Decimal | None
    overall_rating: str | None
    remarks: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class VendorRatingListResponse(BaseModel):
    items: list[VendorRatingResponse]
    total: int
    page: int
    page_size: int
```

- [ ] **Step 3: Create quality services**

```python
# backend/app/modules/quality/services.py
"""
Quality module business logic.
Source references:
  - Batch approval: Alpha ERP/QA/ApproveBatches.aspx.vb (UpdateIsQAApproved, COA2 command)
  - Customer complaints: Alpha ERP/QA/CustomerComplaints.aspx.vb (RC-number gen, department routing)
  - Spec compliance: Alpha ERP/App_Code/DAL/QualityControl/FactorySpecification.vb (RANGE_FROM, RANGE_TO, RANGE_RULE)
"""
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.quality.models import (
    QcParameter, QcSpecification, QcSpecificationParameter,
    QcBatchTest, QcBatchTestResult, QcCoa, QcNonConformance, QcCapa,
    QcCustomerComplaint, QcPdsMsds, QcRdProject, QcRdProjectComment,
    QcVendorRating,
)


class QualityService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------ #
    # Parameters                                                           #
    # ------------------------------------------------------------------ #

    async def create_parameter(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcParameter:
        param = QcParameter(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(param)
        await self.db.flush()
        return param

    async def list_parameters(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[QcParameter], int]:
        query = select(QcParameter).where(
            QcParameter.org_node_id.in_(org_node_ids),
            QcParameter.is_active.is_(True),
        )
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcParameter.parameter_name)
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Specifications                                                       #
    # ------------------------------------------------------------------ #

    async def create_specification(
        self, data: dict, parameters: list[dict],
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcSpecification:
        spec = QcSpecification(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(spec)
        await self.db.flush()

        for p_data in parameters:
            sp = QcSpecificationParameter(
                specification_id=spec.id,
                created_by=user_id,
                **p_data,
            )
            self.db.add(sp)
        await self.db.flush()
        return spec

    async def get_specification(self, spec_id: uuid.UUID) -> QcSpecification | None:
        result = await self.db.execute(
            select(QcSpecification)
            .where(QcSpecification.id == spec_id)
            .options(selectinload(QcSpecification.parameters))
        )
        return result.scalar_one_or_none()

    async def list_specifications(
        self,
        org_node_ids: list[uuid.UUID],
        spec_type: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcSpecification], int]:
        query = select(QcSpecification).where(
            QcSpecification.org_node_id.in_(org_node_ids),
            QcSpecification.is_active.is_(True),
        )
        if spec_type:
            query = query.where(QcSpecification.spec_type == spec_type)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcSpecification.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(QcSpecification.parameters))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Batch Testing - Two-Level Approval (QC then QA)                      #
    # Source: Alpha ERP/QA/ApproveBatches.aspx.vb                          #
    # ------------------------------------------------------------------ #

    async def create_batch_test(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcBatchTest:
        batch_test = QcBatchTest(
            org_node_id=org_node_id,
            status="pending",
            created_by=user_id,
            **data,
        )
        self.db.add(batch_test)
        await self.db.flush()
        return batch_test

    async def get_batch_test(self, batch_test_id: uuid.UUID) -> QcBatchTest | None:
        result = await self.db.execute(
            select(QcBatchTest)
            .where(QcBatchTest.id == batch_test_id)
            .options(
                selectinload(QcBatchTest.test_results),
                selectinload(QcBatchTest.coa),
            )
        )
        return result.scalar_one_or_none()

    async def list_batch_tests(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcBatchTest], int]:
        query = select(QcBatchTest).where(
            QcBatchTest.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(QcBatchTest.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcBatchTest.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(QcBatchTest.test_results))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def submit_test_results(
        self,
        batch_test_id: uuid.UUID,
        results: list[dict],
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> QcBatchTest | None:
        """Submit test results and auto-check spec compliance.
        Source: Alpha ERP/App_Code/DAL/QualityControl/FactorySpecification.vb
        range_rule: between, min, max, exact, nmt (not more than), nlt (not less than)
        """
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test:
            return None

        # Load specification parameters for compliance checking
        spec_params: dict[uuid.UUID, QcSpecificationParameter] = {}
        if batch_test.specification_id:
            spec = await self.get_specification(batch_test.specification_id)
            if spec:
                for sp in spec.parameters:
                    spec_params[sp.parameter_id] = sp

        for result_data in results:
            is_within_spec = self._check_compliance(
                result_data.get("numeric_value"),
                result_data.get("observed_value"),
                spec_params.get(result_data["parameter_id"]),
            )
            tr = QcBatchTestResult(
                org_node_id=org_node_id,
                batch_test_id=batch_test_id,
                is_within_spec=is_within_spec,
                created_by=user_id,
                **result_data,
            )
            self.db.add(tr)

        await self.db.flush()
        await self.db.refresh(batch_test, attribute_names=["test_results"])
        return batch_test

    def _check_compliance(
        self,
        numeric_value: Decimal | None,
        observed_value: str | None,
        spec_param: QcSpecificationParameter | None,
    ) -> bool | None:
        """Check if observed value is within specification range.
        Returns None if no spec to compare against.
        """
        if not spec_param:
            return None

        # Text comparison
        if spec_param.text_value and observed_value:
            return observed_value.strip().lower() == spec_param.text_value.strip().lower()

        if numeric_value is None:
            return None

        rule = (spec_param.range_rule or "").lower()
        try:
            range_from = Decimal(spec_param.range_from) if spec_param.range_from else None
            range_to = Decimal(spec_param.range_to) if spec_param.range_to else None
        except (InvalidOperation, TypeError):
            return None

        if rule == "between" and range_from is not None and range_to is not None:
            return range_from <= numeric_value <= range_to
        elif rule == "min" and range_from is not None:
            return numeric_value >= range_from
        elif rule in ("max", "nmt") and range_to is not None:
            return numeric_value <= range_to
        elif rule == "nlt" and range_from is not None:
            return numeric_value >= range_from
        elif rule == "exact" and range_from is not None:
            return numeric_value == range_from
        elif range_from is not None and range_to is not None:
            return range_from <= numeric_value <= range_to

        return None

    async def qc_approve_batch(
        self, batch_test_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcBatchTest | None:
        """QC manager approves batch. First level of two-level approval."""
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or batch_test.status != "pending":
            return None
        batch_test.status = "approved"
        batch_test.approved_by = user_id
        batch_test.approval_date = datetime.utcnow()
        batch_test.updated_by = user_id
        await self.db.flush()
        return batch_test

    async def qc_reject_batch(
        self, batch_test_id: uuid.UUID, rejection_reason: str, user_id: uuid.UUID
    ) -> QcBatchTest | None:
        """QC manager rejects batch. Auto-creates a non-conformance report."""
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or batch_test.status != "pending":
            return None
        batch_test.status = "rejected"
        batch_test.rejection_reason = rejection_reason
        batch_test.approved_by = user_id
        batch_test.approval_date = datetime.utcnow()
        batch_test.updated_by = user_id
        await self.db.flush()

        # Auto-create NC report on rejection
        nc_number = await self._generate_nc_number(batch_test.org_node_id)
        nc = QcNonConformance(
            org_node_id=batch_test.org_node_id,
            nc_number=nc_number,
            batch_test_id=batch_test.id,
            nc_type="product",
            severity="major",
            description=f"Batch {batch_test.batch_number} rejected: {rejection_reason}",
            detected_by=user_id,
            detected_date=date.today(),
            status="open",
            created_by=user_id,
        )
        self.db.add(nc)
        await self.db.flush()
        return batch_test

    async def qa_approve_batch(
        self, batch_test_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcBatchTest | None:
        """QA manager gives final approval. Second level.
        Source: Alpha ERP/QA/ApproveBatches.aspx.vb - Case "Approve" -> UpdateIsQAApproved()
        """
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or batch_test.status != "approved":
            return None
        batch_test.is_qa_approved = True
        batch_test.qa_approved_by = user_id
        batch_test.qa_approval_date = datetime.utcnow()
        batch_test.updated_by = user_id
        await self.db.flush()
        return batch_test

    async def get_batch_test_status(self, batch_id: uuid.UUID) -> dict | None:
        """Cross-module: get QC/QA status for a production batch."""
        result = await self.db.execute(
            select(QcBatchTest).where(QcBatchTest.batch_id == batch_id)
        )
        bt = result.scalar_one_or_none()
        if not bt:
            return None
        return {
            "batch_test_id": bt.id,
            "status": bt.status,
            "is_qa_approved": bt.is_qa_approved,
        }

    async def is_batch_fully_approved(self, batch_id: uuid.UUID) -> bool:
        """Cross-module: check if batch passed both QC and QA."""
        result = await self.db.execute(
            select(QcBatchTest).where(
                QcBatchTest.batch_id == batch_id,
                QcBatchTest.status == "approved",
                QcBatchTest.is_qa_approved.is_(True),
            )
        )
        return result.scalar_one_or_none() is not None

    # ------------------------------------------------------------------ #
    # COA                                                                  #
    # ------------------------------------------------------------------ #

    async def generate_coa(
        self, batch_test_id: uuid.UUID, customer_name: str | None,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCoa | None:
        """Generate COA record. Batch must be QA-approved."""
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or not batch_test.is_qa_approved:
            return None

        coa_number = await self._generate_coa_number(org_node_id)
        coa = QcCoa(
            org_node_id=org_node_id,
            batch_test_id=batch_test_id,
            coa_number=coa_number,
            generation_date=date.today(),
            customer_name=customer_name,
            created_by=user_id,
        )
        self.db.add(coa)
        await self.db.flush()

        # Generate PDF and store path
        from app.modules.quality.coa_service import generate_coa_pdf
        pdf_path = await generate_coa_pdf(self.db, coa, batch_test)
        coa.pdf_path = pdf_path
        await self.db.flush()
        return coa

    async def get_coa(self, batch_id: uuid.UUID) -> dict | None:
        """Cross-module: get COA for a batch."""
        result = await self.db.execute(
            select(QcCoa)
            .join(QcBatchTest, QcCoa.batch_test_id == QcBatchTest.id)
            .where(QcBatchTest.batch_id == batch_id)
        )
        coa = result.scalar_one_or_none()
        if not coa:
            return None
        return {"coa_id": coa.id, "coa_number": coa.coa_number, "pdf_path": coa.pdf_path}

    async def get_coa_by_id(self, coa_id: uuid.UUID) -> QcCoa | None:
        result = await self.db.execute(
            select(QcCoa).where(QcCoa.id == coa_id)
        )
        return result.scalar_one_or_none()

    async def list_coas(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcCoa], int]:
        query = select(QcCoa).where(QcCoa.org_node_id.in_(org_node_ids))
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcCoa.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Non-Conformance                                                      #
    # ------------------------------------------------------------------ #

    async def _generate_nc_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        result = await self.db.execute(
            select(func.count(QcNonConformance.id)).where(
                QcNonConformance.org_node_id == org_node_id,
                func.extract("year", QcNonConformance.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"NC-{today.strftime('%y')}-{seq:04d}"

    async def create_non_conformance(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcNonConformance:
        nc_number = await self._generate_nc_number(org_node_id)
        nc = QcNonConformance(
            org_node_id=org_node_id,
            nc_number=nc_number,
            detected_by=user_id,
            status="open",
            created_by=user_id,
            **data,
        )
        self.db.add(nc)
        await self.db.flush()
        return nc

    async def get_non_conformance(self, nc_id: uuid.UUID) -> QcNonConformance | None:
        result = await self.db.execute(
            select(QcNonConformance)
            .where(QcNonConformance.id == nc_id)
            .options(selectinload(QcNonConformance.capas))
        )
        return result.scalar_one_or_none()

    async def list_non_conformances(
        self,
        org_node_ids: list[uuid.UUID],
        batch_test_id: uuid.UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcNonConformance], int]:
        query = select(QcNonConformance).where(
            QcNonConformance.org_node_id.in_(org_node_ids)
        )
        if batch_test_id:
            query = query.where(QcNonConformance.batch_test_id == batch_test_id)
        if status:
            query = query.where(QcNonConformance.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcNonConformance.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_non_conformance(
        self, nc_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcNonConformance | None:
        nc = await self.get_non_conformance(nc_id)
        if not nc:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(nc, key, value)
        nc.updated_by = user_id
        if data.get("status") == "closed":
            nc.closed_by = user_id
            nc.closed_date = date.today()
        await self.db.flush()
        return nc

    # ------------------------------------------------------------------ #
    # CAPA                                                                 #
    # ------------------------------------------------------------------ #

    async def _generate_capa_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        result = await self.db.execute(
            select(func.count(QcCapa.id)).where(
                QcCapa.org_node_id == org_node_id,
                func.extract("year", QcCapa.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"CAPA-{today.strftime('%y')}-{seq:04d}"

    async def create_capa(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCapa:
        capa_number = await self._generate_capa_number(org_node_id)
        capa = QcCapa(
            org_node_id=org_node_id,
            capa_number=capa_number,
            status="open",
            created_by=user_id,
            **data,
        )
        self.db.add(capa)
        await self.db.flush()
        return capa

    async def list_capas(
        self,
        org_node_ids: list[uuid.UUID],
        nc_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcCapa], int]:
        query = select(QcCapa).where(QcCapa.org_node_id.in_(org_node_ids))
        if nc_id:
            query = query.where(QcCapa.nc_id == nc_id)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcCapa.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_capa(
        self, capa_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcCapa | None:
        result = await self.db.execute(
            select(QcCapa).where(QcCapa.id == capa_id)
        )
        capa = result.scalar_one_or_none()
        if not capa:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(capa, key, value)
        capa.updated_by = user_id
        await self.db.flush()
        return capa

    # ------------------------------------------------------------------ #
    # Customer Complaints                                                  #
    # Source: Alpha ERP/QA/CustomerComplaints.aspx.vb                      #
    # ------------------------------------------------------------------ #

    async def _generate_complaint_number(self, org_node_id: uuid.UUID) -> str:
        """Generate RC-prefixed complaint number matching Alpha ERP pattern.
        Source: CustomerComplaints.aspx.vb line 19:
          "RC" & (CustomerComplaint2.GetMaxCustomercomplaintID() + 1).PadLeft(3, "0")
        """
        result = await self.db.execute(
            select(func.count(QcCustomerComplaint.id)).where(
                QcCustomerComplaint.org_node_id == org_node_id
            )
        )
        seq = result.scalar_one() + 1
        return f"RC{seq:03d}"

    async def create_complaint(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCustomerComplaint:
        complaint_number = await self._generate_complaint_number(org_node_id)
        complaint = QcCustomerComplaint(
            org_node_id=org_node_id,
            complaint_number=complaint_number,
            is_closed=False,
            created_by=user_id,
            **data,
        )
        self.db.add(complaint)
        await self.db.flush()
        return complaint

    async def get_complaint(self, complaint_id: uuid.UUID) -> QcCustomerComplaint | None:
        result = await self.db.execute(
            select(QcCustomerComplaint)
            .where(QcCustomerComplaint.id == complaint_id)
            .options(selectinload(QcCustomerComplaint.capas))
        )
        return result.scalar_one_or_none()

    async def list_complaints(
        self,
        org_node_ids: list[uuid.UUID],
        is_closed: bool | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcCustomerComplaint], int]:
        query = select(QcCustomerComplaint).where(
            QcCustomerComplaint.org_node_id.in_(org_node_ids)
        )
        if is_closed is not None:
            query = query.where(QcCustomerComplaint.is_closed == is_closed)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcCustomerComplaint.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_complaint(
        self, complaint_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcCustomerComplaint | None:
        complaint = await self.get_complaint(complaint_id)
        if not complaint:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(complaint, key, value)
        complaint.updated_by = user_id
        await self.db.flush()
        return complaint

    async def close_complaint(
        self, complaint_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCustomerComplaint | None:
        complaint = await self.get_complaint(complaint_id)
        if not complaint or complaint.is_closed:
            return None
        complaint.is_closed = True
        complaint.closed_by = user_id
        complaint.closed_date = date.today()
        complaint.updated_by = user_id
        await self.db.flush()
        return complaint

    # ------------------------------------------------------------------ #
    # PDS/MSDS                                                             #
    # ------------------------------------------------------------------ #

    async def create_pds_msds(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcPdsMsds:
        doc = QcPdsMsds(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(doc)
        await self.db.flush()
        return doc

    async def list_pds_msds(
        self,
        org_node_ids: list[uuid.UUID],
        doc_type: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcPdsMsds], int]:
        query = select(QcPdsMsds).where(
            QcPdsMsds.org_node_id.in_(org_node_ids),
            QcPdsMsds.is_current.is_(True),
        )
        if doc_type:
            query = query.where(QcPdsMsds.doc_type == doc_type)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcPdsMsds.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # R&D Projects                                                         #
    # ------------------------------------------------------------------ #

    async def create_rd_project(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcRdProject:
        project = QcRdProject(
            org_node_id=org_node_id,
            status="active",
            created_by=user_id,
            **data,
        )
        self.db.add(project)
        await self.db.flush()
        return project

    async def get_rd_project(self, project_id: uuid.UUID) -> QcRdProject | None:
        result = await self.db.execute(
            select(QcRdProject)
            .where(QcRdProject.id == project_id)
            .options(selectinload(QcRdProject.comments))
        )
        return result.scalar_one_or_none()

    async def list_rd_projects(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcRdProject], int]:
        query = select(QcRdProject).where(
            QcRdProject.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(QcRdProject.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcRdProject.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_rd_project(
        self, project_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcRdProject | None:
        project = await self.get_rd_project(project_id)
        if not project:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(project, key, value)
        project.updated_by = user_id
        await self.db.flush()
        return project

    async def add_rd_comment(
        self, project_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcRdProjectComment | None:
        project = await self.get_rd_project(project_id)
        if not project:
            return None
        comment = QcRdProjectComment(
            project_id=project_id,
            created_by=user_id,
            **data,
        )
        self.db.add(comment)
        await self.db.flush()
        return comment

    async def close_rd_project(
        self, project_id: uuid.UUID, close_reason: str, user_id: uuid.UUID
    ) -> QcRdProject | None:
        project = await self.get_rd_project(project_id)
        if not project or project.status in ("completed", "cancelled"):
            return None
        project.status = "completed"
        project.close_reason = close_reason
        project.actual_completion_date = date.today()
        project.updated_by = user_id
        await self.db.flush()
        return project

    # ------------------------------------------------------------------ #
    # Vendor Ratings                                                       #
    # ------------------------------------------------------------------ #

    async def create_vendor_rating(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcVendorRating:
        rating = QcVendorRating(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(rating)
        await self.db.flush()
        return rating

    async def list_vendor_ratings(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcVendorRating], int]:
        query = select(QcVendorRating).where(
            QcVendorRating.org_node_id.in_(org_node_ids)
        )
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcVendorRating.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Dashboard                                                            #
    # ------------------------------------------------------------------ #

    async def get_dashboard_stats(self, org_node_ids: list[uuid.UUID]) -> dict:
        pending_batches = (await self.db.execute(
            select(func.count()).where(
                QcBatchTest.org_node_id.in_(org_node_ids),
                QcBatchTest.status == "pending",
            )
        )).scalar_one()

        open_ncs = (await self.db.execute(
            select(func.count()).where(
                QcNonConformance.org_node_id.in_(org_node_ids),
                QcNonConformance.status.in_(["open", "investigating"]),
            )
        )).scalar_one()

        open_complaints = (await self.db.execute(
            select(func.count()).where(
                QcCustomerComplaint.org_node_id.in_(org_node_ids),
                QcCustomerComplaint.is_closed.is_(False),
            )
        )).scalar_one()

        overdue_capas = (await self.db.execute(
            select(func.count()).where(
                QcCapa.org_node_id.in_(org_node_ids),
                QcCapa.status.in_(["open", "in_progress"]),
                QcCapa.due_date < date.today(),
            )
        )).scalar_one()

        return {
            "pending_batches": pending_batches,
            "open_non_conformances": open_ncs,
            "open_complaints": open_complaints,
            "overdue_capas": overdue_capas,
        }

    # ------------------------------------------------------------------ #
    # Number Generators                                                    #
    # ------------------------------------------------------------------ #

    async def _generate_coa_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        result = await self.db.execute(
            select(func.count(QcCoa.id)).where(
                QcCoa.org_node_id == org_node_id,
                func.extract("year", QcCoa.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"COA-{today.strftime('%y%m')}-{seq:04d}"
```

- [ ] **Step 4: Create COA PDF generation service**

```python
# backend/app/modules/quality/coa_service.py
"""
Certificate of Analysis PDF generation using reportlab.
Source: Alpha ERP/RawMaterials/COA_RawMaterial.aspx.vb + EXPORTS/COAQcMarketing.aspx
"""
import os
from datetime import date
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.quality.models import (
    QcBatchTest, QcBatchTestResult, QcCoa, QcSpecification,
    QcSpecificationParameter, QcParameter,
)


UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "/app/uploads")


async def generate_coa_pdf(
    db: AsyncSession, coa: QcCoa, batch_test: QcBatchTest
) -> str:
    """Generate COA PDF, save to disk, return file path."""
    # Fetch test results with parameter details
    results = await db.execute(
        select(QcBatchTestResult)
        .where(QcBatchTestResult.batch_test_id == batch_test.id)
        .options(selectinload(QcBatchTestResult.parameter))
    )
    test_results = list(results.scalars().all())

    # Fetch specification parameters if available
    spec_params: dict = {}
    if batch_test.specification_id:
        spec_result = await db.execute(
            select(QcSpecification)
            .where(QcSpecification.id == batch_test.specification_id)
            .options(selectinload(QcSpecification.parameters))
        )
        spec = spec_result.scalar_one_or_none()
        if spec:
            for sp in spec.parameters:
                spec_params[sp.parameter_id] = sp

    pdf_bytes = _build_coa_pdf(coa, batch_test, test_results, spec_params)

    # Save to disk
    coa_dir = os.path.join(UPLOAD_DIR, "coa")
    os.makedirs(coa_dir, exist_ok=True)
    file_name = f"{coa.coa_number}.pdf"
    file_path = os.path.join(coa_dir, file_name)
    with open(file_path, "wb") as f:
        f.write(pdf_bytes)

    return f"/uploads/coa/{file_name}"


def _build_coa_pdf(
    coa: QcCoa,
    batch_test: QcBatchTest,
    test_results: list[QcBatchTestResult],
    spec_params: dict,
) -> bytes:
    """Build the actual COA PDF using reportlab."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "COATitle", parent=styles["Title"], fontSize=18, spaceAfter=6 * mm
    )
    heading_style = ParagraphStyle(
        "COAHeading", parent=styles["Heading2"], fontSize=12, spaceAfter=4 * mm
    )
    normal_style = styles["Normal"]

    elements = []

    # --- Company Header ---
    elements.append(Paragraph("CERTIFICATE OF ANALYSIS", title_style))
    elements.append(Spacer(1, 4 * mm))

    # --- COA Info ---
    info_data = [
        ["COA Number:", coa.coa_number, "Date:", str(coa.generation_date)],
    ]
    info_table = Table(info_data, colWidths=[35 * mm, 55 * mm, 25 * mm, 55 * mm])
    info_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 4 * mm))

    # --- Batch Details ---
    elements.append(Paragraph("Product / Batch Details", heading_style))
    batch_data = [
        ["Batch Number:", batch_test.batch_number],
        ["Test Date:", str(batch_test.test_date)],
        ["Location:", batch_test.location or "N/A"],
    ]
    if coa.customer_name:
        batch_data.append(["Customer:", coa.customer_name])

    batch_table = Table(batch_data, colWidths=[45 * mm, 125 * mm])
    batch_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(batch_table)
    elements.append(Spacer(1, 6 * mm))

    # --- Parameter Comparison Table ---
    elements.append(Paragraph("Test Results", heading_style))

    header_row = ["Parameter", "Unit", "Specification", "Observed", "Result"]
    table_data = [header_row]

    for tr in test_results:
        param_name = tr.parameter.parameter_name if tr.parameter else "Unknown"
        param_unit = tr.parameter.parameter_unit if tr.parameter else ""

        # Build spec string from specification parameters
        spec_str = "N/A"
        sp = spec_params.get(tr.parameter_id)
        if sp:
            if sp.text_value:
                spec_str = sp.text_value
            elif sp.range_from and sp.range_to:
                spec_str = f"{sp.range_from} - {sp.range_to}"
            elif sp.range_from:
                spec_str = f"Min: {sp.range_from}"
            elif sp.range_to:
                spec_str = f"Max: {sp.range_to}"

        observed = tr.observed_value or (str(tr.numeric_value) if tr.numeric_value is not None else "N/A")

        result_str = ""
        if tr.is_within_spec is True:
            result_str = "PASS"
        elif tr.is_within_spec is False:
            result_str = "FAIL"
        else:
            result_str = "-"

        table_data.append([param_name, param_unit or "", spec_str, observed, result_str])

    col_widths = [50 * mm, 20 * mm, 40 * mm, 35 * mm, 25 * mm]
    param_table = Table(table_data, colWidths=col_widths)
    param_table.setStyle(TableStyle([
        # Header row
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.5)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        # Data rows
        ("FONTSIZE", (0, 1), (-1, -1), 8),
        ("ALIGN", (1, 1), (1, -1), "CENTER"),
        ("ALIGN", (3, 1), (4, -1), "CENTER"),
        # Grid
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)]),
        # Padding
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))

    # Highlight FAIL cells in red
    for row_idx in range(1, len(table_data)):
        if table_data[row_idx][4] == "FAIL":
            param_table.setStyle(TableStyle([
                ("TEXTCOLOR", (4, row_idx), (4, row_idx), colors.red),
                ("FONTNAME", (4, row_idx), (4, row_idx), "Helvetica-Bold"),
            ]))

    elements.append(param_table)
    elements.append(Spacer(1, 10 * mm))

    # --- Approval Signatures ---
    elements.append(Paragraph("Approvals", heading_style))
    sig_data = [
        ["QC Approved By:", str(batch_test.approved_by or ""), "Date:", str(batch_test.approval_date or "")],
        ["QA Approved By:", str(batch_test.qa_approved_by or ""), "Date:", str(batch_test.qa_approval_date or "")],
    ]
    sig_table = Table(sig_data, colWidths=[40 * mm, 50 * mm, 20 * mm, 60 * mm])
    sig_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(sig_table)

    doc.build(elements)
    return buf.getvalue()


def get_coa_pdf_bytes(coa: QcCoa) -> bytes | None:
    """Read a previously generated COA PDF from disk."""
    if not coa.pdf_path:
        return None
    # pdf_path is stored as /uploads/coa/COA-XXXX.pdf
    full_path = os.path.join(UPLOAD_DIR, coa.pdf_path.lstrip("/uploads/"))
    if not os.path.exists(full_path):
        return None
    with open(full_path, "rb") as f:
        return f.read()
```

- [ ] **Step 5: Create quality router**

```python
# backend/app/modules/quality/router.py
import uuid
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes
from app.modules.quality.schemas import (
    ParameterCreate, ParameterResponse, ParameterListResponse,
    SpecificationCreate, SpecificationResponse, SpecificationListResponse,
    BatchTestCreate, BatchTestResponse, BatchTestListResponse,
    BatchTestResultsSubmitRequest, BatchRejectRequest,
    CoaGenerateRequest, CoaResponse, CoaListResponse,
    NonConformanceCreate, NonConformanceUpdate, NonConformanceResponse,
    NonConformanceListResponse,
    CapaCreate, CapaUpdate, CapaResponse, CapaListResponse,
    CustomerComplaintCreate, CustomerComplaintUpdate, CustomerComplaintResponse,
    CustomerComplaintListResponse,
    PdsMsdsUpload, PdsMsdsResponse, PdsMsdsListResponse,
    RdProjectCreate, RdProjectUpdate, RdProjectCommentCreate,
    RdProjectResponse, RdProjectListResponse,
    VendorRatingCreate, VendorRatingResponse, VendorRatingListResponse,
)
from app.modules.quality.services import QualityService

router = APIRouter(prefix="/api/quality", tags=["quality"])


# --- Parameters ---

@router.post("/parameters", response_model=ParameterResponse, status_code=201)
async def create_parameter(
    data: ParameterCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    param = await svc.create_parameter(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return ParameterResponse.model_validate(param)


@router.get("/parameters", response_model=ParameterListResponse)
async def list_parameters(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_parameters(org_nodes, page=page, page_size=page_size)
    return ParameterListResponse(
        items=[ParameterResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- Specifications ---

@router.post("/specifications", response_model=SpecificationResponse, status_code=201)
async def create_specification(
    data: SpecificationCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    spec_data = data.model_dump(exclude_unset=True, exclude={"parameters"})
    params_data = [p.model_dump(exclude_unset=True) for p in data.parameters]
    spec = await svc.create_specification(
        spec_data, params_data, org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    await db.refresh(spec, attribute_names=["parameters"])
    return SpecificationResponse.model_validate(spec)


@router.get("/specifications", response_model=SpecificationListResponse)
async def list_specifications(
    spec_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_specifications(
        org_nodes, spec_type=spec_type, page=page, page_size=page_size
    )
    return SpecificationListResponse(
        items=[SpecificationResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/specifications/{spec_id}", response_model=SpecificationResponse)
async def get_specification(
    spec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    spec = await svc.get_specification(spec_id)
    if not spec:
        raise HTTPException(404, "Specification not found")
    return SpecificationResponse.model_validate(spec)


# --- Batch Tests ---

@router.post("/batch-tests", response_model=BatchTestResponse, status_code=201)
async def create_batch_test(
    data: BatchTestCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    bt = await svc.create_batch_test(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return BatchTestResponse.model_validate(bt)


@router.get("/batch-tests", response_model=BatchTestListResponse)
async def list_batch_tests(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_batch_tests(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return BatchTestListResponse(
        items=[BatchTestResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/batch-tests/{bt_id}", response_model=BatchTestResponse)
async def get_batch_test(
    bt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    bt = await svc.get_batch_test(bt_id)
    if not bt:
        raise HTTPException(404, "Batch test not found")
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/results", response_model=BatchTestResponse)
async def submit_test_results(
    bt_id: uuid.UUID,
    data: BatchTestResultsSubmitRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    results_data = [r.model_dump(exclude_unset=True) for r in data.results]
    bt = await svc.submit_test_results(
        bt_id, results_data, org_node_id=user.org_node_id, user_id=user.id
    )
    if not bt:
        raise HTTPException(404, "Batch test not found")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/approve", response_model=BatchTestResponse)
async def qc_approve_batch(
    bt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    bt = await svc.qc_approve_batch(bt_id, user.id)
    if not bt:
        raise HTTPException(400, "Batch test not found or not in pending status")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/reject", response_model=BatchTestResponse)
async def qc_reject_batch(
    bt_id: uuid.UUID,
    data: BatchRejectRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    bt = await svc.qc_reject_batch(bt_id, data.rejection_reason, user.id)
    if not bt:
        raise HTTPException(400, "Batch test not found or not in pending status")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/qa-approve", response_model=BatchTestResponse)
async def qa_approve_batch(
    bt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    """Second-level QA approval. Source: Alpha ERP ApproveBatches.aspx.vb Case 'Approve'"""
    svc = QualityService(db)
    bt = await svc.qa_approve_batch(bt_id, user.id)
    if not bt:
        raise HTTPException(400, "Batch test not found or not QC-approved yet")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


# --- COA ---

@router.post("/coa/generate", response_model=CoaResponse, status_code=201)
async def generate_coa(
    data: CoaGenerateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    coa = await svc.generate_coa(
        data.batch_test_id, data.customer_name,
        org_node_id=user.org_node_id, user_id=user.id,
    )
    if not coa:
        raise HTTPException(400, "Batch test not found or not QA-approved. COA requires full QC+QA approval.")
    await db.commit()
    return CoaResponse.model_validate(coa)


@router.get("/coa", response_model=CoaListResponse)
async def list_coas(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_coas(org_nodes, page=page, page_size=page_size)
    return CoaListResponse(
        items=[CoaResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/coa/{coa_id}", response_model=CoaResponse)
async def get_coa(
    coa_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    coa = await svc.get_coa_by_id(coa_id)
    if not coa:
        raise HTTPException(404, "COA not found")
    return CoaResponse.model_validate(coa)


@router.get("/coa/{coa_id}/pdf")
async def download_coa_pdf(
    coa_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    """Download COA PDF."""
    svc = QualityService(db)
    coa = await svc.get_coa_by_id(coa_id)
    if not coa:
        raise HTTPException(404, "COA not found")

    from app.modules.quality.coa_service import get_coa_pdf_bytes
    pdf_bytes = get_coa_pdf_bytes(coa)
    if not pdf_bytes:
        raise HTTPException(404, "COA PDF file not found on disk")
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{coa.coa_number}.pdf"'},
    )


# --- Non-Conformance ---

@router.post("/non-conformance", response_model=NonConformanceResponse, status_code=201)
async def create_non_conformance(
    data: NonConformanceCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    nc = await svc.create_non_conformance(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return NonConformanceResponse.model_validate(nc)


@router.get("/non-conformance", response_model=NonConformanceListResponse)
async def list_non_conformances(
    batch_test_id: uuid.UUID | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_non_conformances(
        org_nodes, batch_test_id=batch_test_id, status=status,
        page=page, page_size=page_size,
    )
    return NonConformanceListResponse(
        items=[NonConformanceResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/non-conformance/{nc_id}", response_model=NonConformanceResponse)
async def get_non_conformance(
    nc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    nc = await svc.get_non_conformance(nc_id)
    if not nc:
        raise HTTPException(404, "Non-conformance not found")
    return NonConformanceResponse.model_validate(nc)


@router.put("/non-conformance/{nc_id}", response_model=NonConformanceResponse)
async def update_non_conformance(
    nc_id: uuid.UUID,
    data: NonConformanceUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    nc = await svc.update_non_conformance(nc_id, data.model_dump(exclude_unset=True), user.id)
    if not nc:
        raise HTTPException(404, "Non-conformance not found")
    await db.commit()
    return NonConformanceResponse.model_validate(nc)


# --- CAPA ---

@router.post("/capa", response_model=CapaResponse, status_code=201)
async def create_capa(
    data: CapaCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    capa = await svc.create_capa(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return CapaResponse.model_validate(capa)


@router.get("/capa", response_model=CapaListResponse)
async def list_capas(
    nc_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_capas(
        org_nodes, nc_id=nc_id, page=page, page_size=page_size
    )
    return CapaListResponse(
        items=[CapaResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.put("/capa/{capa_id}", response_model=CapaResponse)
async def update_capa(
    capa_id: uuid.UUID,
    data: CapaUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    capa = await svc.update_capa(capa_id, data.model_dump(exclude_unset=True), user.id)
    if not capa:
        raise HTTPException(404, "CAPA not found")
    await db.commit()
    return CapaResponse.model_validate(capa)


# --- Customer Complaints ---

@router.post("/complaints", response_model=CustomerComplaintResponse, status_code=201)
async def create_complaint(
    data: CustomerComplaintCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    """Source: Alpha ERP/QA/CustomerComplaints.aspx.vb btnSave_Click
    Auto-generates RC-prefixed complaint number.
    """
    svc = QualityService(db)
    complaint = await svc.create_complaint(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return CustomerComplaintResponse.model_validate(complaint)


@router.get("/complaints", response_model=CustomerComplaintListResponse)
async def list_complaints(
    is_closed: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_complaints(
        org_nodes, is_closed=is_closed, page=page, page_size=page_size
    )
    return CustomerComplaintListResponse(
        items=[CustomerComplaintResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/complaints/{complaint_id}", response_model=CustomerComplaintResponse)
async def get_complaint(
    complaint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    complaint = await svc.get_complaint(complaint_id)
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    return CustomerComplaintResponse.model_validate(complaint)


@router.put("/complaints/{complaint_id}", response_model=CustomerComplaintResponse)
async def update_complaint(
    complaint_id: uuid.UUID,
    data: CustomerComplaintUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    complaint = await svc.update_complaint(
        complaint_id, data.model_dump(exclude_unset=True), user.id
    )
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    await db.commit()
    return CustomerComplaintResponse.model_validate(complaint)


@router.post("/complaints/{complaint_id}/close", response_model=CustomerComplaintResponse)
async def close_complaint(
    complaint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    complaint = await svc.close_complaint(complaint_id, user.id)
    if not complaint:
        raise HTTPException(400, "Complaint not found or already closed")
    await db.commit()
    return CustomerComplaintResponse.model_validate(complaint)


# --- PDS/MSDS ---

@router.post("/pds-msds", response_model=PdsMsdsResponse, status_code=201)
async def create_pds_msds(
    data: PdsMsdsUpload,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    doc = await svc.create_pds_msds(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return PdsMsdsResponse.model_validate(doc)


@router.get("/pds-msds", response_model=PdsMsdsListResponse)
async def list_pds_msds(
    doc_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_pds_msds(
        org_nodes, doc_type=doc_type, page=page, page_size=page_size
    )
    return PdsMsdsListResponse(
        items=[PdsMsdsResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- R&D Projects ---

@router.post("/research/projects", response_model=RdProjectResponse, status_code=201)
async def create_rd_project(
    data: RdProjectCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    project = await svc.create_rd_project(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return RdProjectResponse.model_validate(project)


@router.get("/research/projects", response_model=RdProjectListResponse)
async def list_rd_projects(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_rd_projects(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return RdProjectListResponse(
        items=[RdProjectResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/research/projects/{project_id}", response_model=RdProjectResponse)
async def get_rd_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    project = await svc.get_rd_project(project_id)
    if not project:
        raise HTTPException(404, "R&D project not found")
    return RdProjectResponse.model_validate(project)


@router.put("/research/projects/{project_id}", response_model=RdProjectResponse)
async def update_rd_project(
    project_id: uuid.UUID,
    data: RdProjectUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    project = await svc.update_rd_project(
        project_id, data.model_dump(exclude_unset=True), user.id
    )
    if not project:
        raise HTTPException(404, "R&D project not found")
    await db.commit()
    return RdProjectResponse.model_validate(project)


@router.post("/research/projects/{project_id}/comments")
async def add_rd_comment(
    project_id: uuid.UUID,
    data: RdProjectCommentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    comment = await svc.add_rd_comment(
        project_id, data.model_dump(exclude_unset=True), user.id
    )
    if not comment:
        raise HTTPException(404, "R&D project not found")
    await db.commit()
    return {"status": "comment_added", "id": comment.id}


@router.post("/research/projects/{project_id}/close", response_model=RdProjectResponse)
async def close_rd_project(
    project_id: uuid.UUID,
    close_reason: str = "",
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    project = await svc.close_rd_project(project_id, close_reason, user.id)
    if not project:
        raise HTTPException(400, "Project not found or already closed")
    await db.commit()
    return RdProjectResponse.model_validate(project)


# --- Vendor Ratings ---

@router.post("/vendor-ratings", response_model=VendorRatingResponse, status_code=201)
async def create_vendor_rating(
    data: VendorRatingCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    rating = await svc.create_vendor_rating(
        data.model_dump(exclude_unset=True),
        org_node_id=user.org_node_id, user_id=user.id,
    )
    await db.commit()
    return VendorRatingResponse.model_validate(rating)


@router.get("/vendor-ratings", response_model=VendorRatingListResponse)
async def list_vendor_ratings(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_vendor_ratings(
        org_nodes, page=page, page_size=page_size
    )
    return VendorRatingListResponse(
        items=[VendorRatingResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- Dashboard ---

@router.get("/dashboard")
async def quality_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    return await svc.get_dashboard_stats(org_nodes)
```

---

## Task 6: Inventory Module Backend (Router + Services + Tally Sync)

**Files:**
- Create: `backend/app/modules/inventory/api.py`
- Create: `backend/app/modules/inventory/schemas.py`
- Create: `backend/app/modules/inventory/router.py`
- Create: `backend/app/modules/inventory/services.py`
- Create: `backend/app/modules/inventory/tally_sync.py`

- [ ] **Step 1: Create inventory public API**

```python
# backend/app/modules/inventory/api.py
"""Public interface for the Inventory module. Other modules import from here."""
from uuid import UUID
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inventory.services import InventoryService


async def get_stock_level(
    db: AsyncSession, item_id: UUID, godown_id: UUID | None = None
) -> Decimal:
    """Get current stock level for an item, optionally in a specific godown."""
    svc = InventoryService(db)
    return await svc.get_stock_level(item_id, godown_id)


async def check_availability(
    db: AsyncSession, item_id: UUID, quantity: Decimal
) -> bool:
    """Check if sufficient stock is available."""
    svc = InventoryService(db)
    return await svc.check_availability(item_id, quantity)
```

- [ ] **Step 2: Create inventory Pydantic schemas**

- [ ] **Step 3: Create inventory router**

Routes:
```
# Stock Items
GET    /api/inventory/stock-items/            # List stock items (paginated, filtered)
GET    /api/inventory/stock-items/{id}        # Get stock item detail
PUT    /api/inventory/stock-items/{id}        # Update stock item (min/max levels)
POST   /api/inventory/stock-items/sync        # Trigger Tally sync for stock items

# Godowns
GET    /api/inventory/godowns/                # List godowns
GET    /api/inventory/godowns/{id}            # Get godown detail with stock levels
POST   /api/inventory/godowns/sync            # Trigger Tally sync for godowns

# Godown Stock
GET    /api/inventory/godown-stock/           # List stock by godown
POST   /api/inventory/godown-stock/sync       # Trigger Tally sync for godown stock

# Stock Transfers
POST   /api/inventory/transfers/              # Create stock transfer
GET    /api/inventory/transfers/              # List transfers
GET    /api/inventory/transfers/{id}          # Get transfer detail
POST   /api/inventory/transfers/{id}/approve  # Approve transfer
POST   /api/inventory/transfers/{id}/receive  # Mark transfer received

# Alerts
GET    /api/inventory/alerts/                 # List active alerts
POST   /api/inventory/alerts/{id}/acknowledge # Acknowledge alert
POST   /api/inventory/alerts/check            # Run alert check now

# Equipment
POST   /api/inventory/equipment/              # Create equipment
GET    /api/inventory/equipment/              # List equipment
GET    /api/inventory/equipment/{id}          # Get equipment detail
PUT    /api/inventory/equipment/{id}          # Update equipment

# Assets
POST   /api/inventory/assets/                 # Assign asset to employee
GET    /api/inventory/assets/                 # List asset allocations
POST   /api/inventory/assets/{id}/return      # Return asset

# Dashboard
GET    /api/inventory/dashboard               # Inventory dashboard stats
```

- [ ] **Step 4: Create inventory services**

Key business flows:
1. **Stock level management**: Track stock across godowns. Aggregate views per item or per godown.
2. **Min/max alerts**: Background task checks stock levels against configured thresholds. Creates alert records and fires notifications via the core notification system.
3. **Stock transfers**: Create transfer request, approve, mark in-transit, receive at destination with quantity verification. Update godown stock levels on receipt.

- [ ] **Step 5: Create Tally sync service**

```python
# backend/app/modules/inventory/tally_sync.py
"""
Sync stock items, godowns, and stock levels from Tally Bridge.
Uses app.core.tally_client to call Tally Bridge read endpoints.
Runs as a background task on startup and repeats every 15 minutes.
"""
import asyncio
import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.core.config import settings
from app.core.tally_client import TallyClient
from app.modules.inventory.models import InvStockItem, InvGodown, InvGodownStock

logger = logging.getLogger(__name__)

# System user UUID for automated sync operations
SYSTEM_USER_ID = "00000000-0000-0000-0000-000000000001"


async def sync_stock_items_from_tally(
    db: AsyncSession, tally_company: str, org_node_id: str
) -> dict:
    """Fetch stock items from Tally Bridge and upsert into inv_stock_item.
    Matches by tally_name. Creates new or updates existing records.
    """
    client = TallyClient(base_url=settings.TALLY_BRIDGE_URL)
    items = await client.get_stock_items(company=tally_company)

    created_count = 0
    updated_count = 0

    for item_data in items:
        tally_name = item_data.get("name", "")
        result = await db.execute(
            select(InvStockItem).where(
                InvStockItem.tally_name == tally_name,
                InvStockItem.org_node_id == org_node_id,
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.stock_group = item_data.get("stock_group")
            existing.stock_category = item_data.get("stock_category")
            existing.base_unit = item_data.get("base_unit")
            existing.opening_balance = item_data.get("opening_balance", 0)
            existing.opening_value = item_data.get("opening_value", 0)
            existing.hsn_code = item_data.get("hsn_code")
            existing.gst_rate = item_data.get("gst_rate")
            existing.last_synced_from_tally = datetime.utcnow()
            existing.is_synced = True
            updated_count += 1
        else:
            new_item = InvStockItem(
                org_node_id=org_node_id,
                tally_name=tally_name,
                item_name=tally_name,
                stock_group=item_data.get("stock_group"),
                stock_category=item_data.get("stock_category"),
                base_unit=item_data.get("base_unit"),
                opening_balance=item_data.get("opening_balance", 0),
                opening_value=item_data.get("opening_value", 0),
                hsn_code=item_data.get("hsn_code"),
                gst_rate=item_data.get("gst_rate"),
                last_synced_from_tally=datetime.utcnow(),
                is_synced=True,
                created_by=SYSTEM_USER_ID,
            )
            db.add(new_item)
            created_count += 1

    await db.flush()
    return {"synced_count": len(items), "created_count": created_count, "updated_count": updated_count}


async def sync_godowns_from_tally(
    db: AsyncSession, tally_company: str, org_node_id: str
) -> dict:
    """Fetch godowns from Tally Bridge and upsert into inv_godown."""
    client = TallyClient(base_url=settings.TALLY_BRIDGE_URL)
    godowns = await client.get_godowns(company=tally_company)

    created_count = 0
    updated_count = 0
    # First pass: create/update godowns without parent linkage
    godown_map: dict[str, InvGodown] = {}

    for gd_data in godowns:
        tally_name = gd_data.get("name", "")
        result = await db.execute(
            select(InvGodown).where(
                InvGodown.tally_name == tally_name,
                InvGodown.org_node_id == org_node_id,
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.last_synced_from_tally = datetime.utcnow()
            godown_map[tally_name] = existing
            updated_count += 1
        else:
            new_gd = InvGodown(
                org_node_id=org_node_id,
                tally_name=tally_name,
                godown_name=tally_name,
                last_synced_from_tally=datetime.utcnow(),
                created_by=SYSTEM_USER_ID,
            )
            db.add(new_gd)
            await db.flush()
            godown_map[tally_name] = new_gd
            created_count += 1

    # Second pass: link parent godowns
    for gd_data in godowns:
        parent_name = gd_data.get("parent")
        if parent_name and parent_name in godown_map:
            tally_name = gd_data.get("name", "")
            if tally_name in godown_map:
                godown_map[tally_name].parent_godown_id = godown_map[parent_name].id

    await db.flush()
    return {"synced_count": len(godowns), "created_count": created_count, "updated_count": updated_count}


async def run_full_tally_sync():
    """Run a full sync for all companies with Tally mappings.
    Called by the background scheduler.
    """
    from app.core.models.tally import TallyCompanyMap

    async with async_session() as db:
        try:
            result = await db.execute(
                select(TallyCompanyMap).where(TallyCompanyMap.is_active.is_(True))
            )
            mappings = result.scalars().all()

            for mapping in mappings:
                logger.info(
                    f"Syncing Tally company '{mapping.tally_company_name}' "
                    f"for org_node {mapping.org_node_id}"
                )
                try:
                    stock_result = await sync_stock_items_from_tally(
                        db, mapping.tally_company_name, str(mapping.org_node_id)
                    )
                    godown_result = await sync_godowns_from_tally(
                        db, mapping.tally_company_name, str(mapping.org_node_id)
                    )
                    await db.commit()
                    logger.info(
                        f"Tally sync complete for {mapping.tally_company_name}: "
                        f"stock={stock_result}, godowns={godown_result}"
                    )
                except Exception as e:
                    logger.error(f"Tally sync failed for {mapping.tally_company_name}: {e}")
                    await db.rollback()

        except Exception as e:
            logger.error(f"Tally sync scheduler error: {e}")


async def tally_sync_scheduler():
    """Background task that runs Tally sync every 15 minutes."""
    while True:
        logger.info("Starting scheduled Tally sync...")
        await run_full_tally_sync()
        await asyncio.sleep(15 * 60)  # 15 minutes
```

Register the scheduler in `backend/app/main.py`:

```python
# Add to backend/app/main.py (after router mounting)
import asyncio
from app.modules.inventory.tally_sync import tally_sync_scheduler

@app.on_event("startup")
async def start_tally_sync():
    """Start Tally sync background task on application startup."""
    asyncio.create_task(tally_sync_scheduler())
```

---

## Task 7: Data Migration Scripts

**Files:**
- Create: `backend/migrations/data/010_trade_imports.py`
- Create: `backend/migrations/data/012_quality_specifications.py`
- Create: `backend/migrations/data/013_quality_batch_tests.py`
- Create: `backend/migrations/data/014_quality_complaints.py`
- Create: `backend/migrations/data/015_quality_rd_projects.py`
- Create: `backend/migrations/data/016_inventory_stock_items.py`

- [ ] **Step 1: Trade import migration**

Source: Alpha ERP SQL Server (`203.115.112.61:1433`)
```
Source Table -> Target Table mapping:
  t_POImport -> trade_import_shipment
    PONumber -> po_number
    PODate -> po_date
    VendorName -> vendor_name
    Product -> product_description
    VendorSalesContactNumber -> vendor_sales_contact
    Quantity -> quantity
    Value -> value
    PaymentTermID -> payment_term (lookup from Mst_PaymentTerms)
    INCOTerms -> incoterm (lookup from Mst_Incoterms)
    HighSeasSale -> high_seas_sale
    SalesContractDate -> sales_contract_date

  t_POImportDetails -> trade_import_shipment_detail
    All 50+ fields map 1:1 with renamed columns (see model)
    UpdateLevel -> update_level + current_step on parent
```

- [ ] **Step 2: Quality specification migration**

```
Source Table -> Target Table mapping:
  Mst_Parameter -> qc_parameter
    PARAMETER_ID -> (generate UUID, store old ID in mapping)
    PARAMETER_NAME -> parameter_name
    PARAMETER_UNIT -> parameter_unit
    PARAMTER_TEXT_METHOD -> test_method
    PARAMTER_VALUE_CONTAINING -> is_text_value

  t_ProductSpecification -> qc_specification (spec_type='factory')
    PROD_SPECIFICATION_ID -> (generate UUID)
    FP_CODE -> fp_code (lookup via t_ProductRecipe)
    SHELF_LIFE_INMONTH -> shelf_life_months
    SPECIAL_INSTRUCTION_ID -> special_instructions

  t_FactorySpecifications -> qc_specification_parameter
    PROD_SPECIFICATION_ID -> specification_id (via mapping)
    PARAMETER_ID -> parameter_id (via mapping)
    RANGE_FROM -> range_from
    RANGE_TO -> range_to
    RANGE_RULE -> range_rule
    FACTORY_SPECIFICATIONS_TEXTBOX -> text_value

  t_MarketingSpecifications -> qc_specification (spec_type='marketing') + qc_specification_parameter
  t_RawMaterialSpecifications -> qc_specification (spec_type='raw_material') + qc_specification_parameter
  t_RawFactorySpecifications -> qc_specification_parameter (linked to raw_material specs)
```

- [ ] **Step 3: Quality complaint migration**

```
Source: t_CustomerComplaint2 -> qc_customer_complaint
  ComplaintNo -> complaint_number
  ComplaintFrom -> complaint_from
  ComplaintFromEmailID -> complaint_from_email
  ComplaintCategory -> complaint_category
  ComplaintToDept -> complaint_to_dept
  ComplaintType -> complaint_type
  ProductName -> product_name
  CustomerName -> customer_name
  ReceivedOn -> received_on
  BatchNo -> batch_number
  BatchQty -> batch_qty
  ComplaintQty -> complaint_qty
  MfgDate -> mfg_date
  ExpDate -> expiry_date
  InvestigationStartDate -> investigation_start_date
  InvestigationEndDate -> investigation_end_date
  ComplaintDetails -> complaint_details
  RemarksStores -> remarks_stores
  RemarksQC -> remarks_qc
  RemarksProduction -> remarks_production
  IdentificationCause -> identification_cause
  CorrectiveActions -> corrective_actions
  PreventiveActions -> preventive_actions
  Conclusion -> conclusion
  IsClosed -> is_closed
```

- [ ] **Step 4: R&D project migration**

```
Source: t_RDProject -> qc_rd_project
  RDProjectID -> (generate UUID)
  ProjectName -> project_name
  Duration -> duration_days
  PriorityLevel -> priority_level
  Product -> product
  ProjectDivisionID -> division_id (map to org_node)
  ProjectManagerID -> project_manager_ids (comma-separated, map to user UUIDs)
  ChemistID -> chemist_ids
  Consultant -> consultant
  StartDate -> start_date
  CompletionDate -> completion_date
  Status -> status (map: active, closed->completed)
```

- [ ] **Step 5: Inventory initial Tally sync**

Not a SQL migration. Runs `tally_sync.py` to pull:
- Stock items from Tally Bridge `GET /stock-items`
- Godowns from Tally Bridge `GET /godowns`
- Stock summary from Tally Bridge `GET /stock-summary`

---

## Task 8: Tests for Critical Flows

**Files:**
- Create: `backend/tests/test_trade_shipment.py`
- Create: `backend/tests/test_quality_batch_approval.py`
- Create: `backend/tests/test_quality_coa.py`
- Create: `backend/tests/test_quality_complaint.py`
- Create: `backend/tests/test_inventory_tally_sync.py`
- Create: `backend/tests/test_inventory_alerts.py`

- [ ] **Step 1: Trade shipment lifecycle test**

```python
# backend/tests/test_trade_shipment.py
"""Tests for import shipment 16-step workflow."""
import pytest
from httpx import AsyncClient
from uuid import uuid4


@pytest.mark.asyncio
async def test_create_import_shipment(client: AsyncClient, auth_headers: dict):
    """Create an import shipment and verify initial state."""
    payload = {
        "po_number": "PO-2026-001",
        "po_date": "2026-04-08",
        "vendor_name": "Sigma-Aldrich",
        "product_description": "Sodium Hydroxide (Caustic Soda)",
        "quantity": 25000,
        "quantity_unit": "Kgs",
        "value": 15000,
        "currency": "USD",
        "payment_term": "LC at Sight",
        "incoterm": "CIF",
    }
    resp = await client.post("/api/trade/imports/", json=payload, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["po_number"] == "PO-2026-001"
    assert data["status"] == "draft"
    assert data["current_step"] == 1


@pytest.mark.asyncio
async def test_advance_import_step(client: AsyncClient, auth_headers: dict):
    """Advance import shipment through steps 1-3."""
    # Create shipment
    create_resp = await client.post(
        "/api/trade/imports/",
        json={
            "po_number": "PO-2026-002",
            "po_date": "2026-04-08",
            "vendor_name": "BASF",
            "product_description": "Polyethylene Glycol",
            "quantity": 10000,
            "value": 8000,
            "currency": "USD",
        },
        headers=auth_headers,
    )
    shipment_id = create_resp.json()["id"]

    # Step 1: Upload draft LC application
    step1_resp = await client.patch(
        f"/api/trade/imports/{shipment_id}/step",
        json={
            "step": 1,
            "draft_application_doc": "/uploads/trade/draft_lc_001.pdf",
        },
        headers=auth_headers,
    )
    assert step1_resp.status_code == 200
    assert step1_resp.json()["current_step"] == 2

    # Cannot skip to step 3 without completing step 2
    step3_resp = await client.patch(
        f"/api/trade/imports/{shipment_id}/step",
        json={
            "step": 3,
            "transmitted_lc_copy_doc": "/uploads/trade/transmitted_lc.pdf",
        },
        headers=auth_headers,
    )
    assert step3_resp.status_code == 400  # Cannot skip steps


@pytest.mark.asyncio
async def test_landed_cost_calculation(client: AsyncClient, auth_headers: dict):
    """Test landed cost calculation."""
    payload = {
        "fob_value": 10000.00,
        "freight": 1500.00,
        "insurance": 200.00,
        "basic_customs_duty": 585.00,  # 5% of CIF
        "social_welfare_surcharge": 58.50,  # 10% of BCD
        "igst": 2101.83,  # 18% of assessable value
        "clearing_charges": 500.00,
        "transport_to_factory": 300.00,
        "exchange_rate_used": 83.50,
    }
    resp = await client.post(
        "/api/trade/landed-cost/calculate",
        json=payload,
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_landed_cost"] > 0
    assert data["cif_value"] == 11700.00  # FOB + freight + insurance
```

- [ ] **Step 2: Quality batch approval workflow test**

```python
# backend/tests/test_quality_batch_approval.py
"""Tests for batch approval/rejection workflow."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_batch_approval_flow(client: AsyncClient, auth_headers: dict):
    """Full batch approval flow: create test -> submit results -> QC approve -> QA approve."""
    # Create batch test
    create_resp = await client.post(
        "/api/quality/batch-tests/",
        json={
            "batch_id": "00000000-0000-0000-0000-000000000001",
            "batch_number": "BN-2026-001",
            "specification_id": None,
            "location": "L",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    batch_test_id = create_resp.json()["id"]
    assert create_resp.json()["status"] == "pending"

    # Submit test results
    results_resp = await client.post(
        f"/api/quality/batch-tests/{batch_test_id}/results",
        json={
            "results": [
                {
                    "parameter_id": "00000000-0000-0000-0000-000000000010",
                    "observed_value": "7.2",
                    "numeric_value": 7.2,
                },
                {
                    "parameter_id": "00000000-0000-0000-0000-000000000011",
                    "observed_value": "98.5",
                    "numeric_value": 98.5,
                },
            ]
        },
        headers=auth_headers,
    )
    assert results_resp.status_code == 200

    # QC approve
    approve_resp = await client.post(
        f"/api/quality/batch-tests/{batch_test_id}/approve",
        headers=auth_headers,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"

    # QA approve
    qa_resp = await client.post(
        f"/api/quality/batch-tests/{batch_test_id}/qa-approve",
        headers=auth_headers,
    )
    assert qa_resp.status_code == 200
    assert qa_resp.json()["is_qa_approved"] is True


@pytest.mark.asyncio
async def test_batch_rejection_creates_nc(client: AsyncClient, auth_headers: dict):
    """Rejecting a batch should auto-create a non-conformance report."""
    # Create and reject batch test
    create_resp = await client.post(
        "/api/quality/batch-tests/",
        json={
            "batch_id": "00000000-0000-0000-0000-000000000002",
            "batch_number": "BN-2026-002",
            "location": "P",
        },
        headers=auth_headers,
    )
    batch_test_id = create_resp.json()["id"]

    reject_resp = await client.post(
        f"/api/quality/batch-tests/{batch_test_id}/reject",
        json={"rejection_reason": "Viscosity out of specification range"},
        headers=auth_headers,
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "rejected"

    # Verify NC was auto-created
    nc_resp = await client.get(
        "/api/quality/non-conformance/",
        params={"batch_test_id": batch_test_id},
        headers=auth_headers,
    )
    assert nc_resp.status_code == 200
    ncs = nc_resp.json()["items"]
    assert len(ncs) >= 1
    assert ncs[0]["nc_type"] == "product"
```

- [ ] **Step 3: COA generation test**

```python
# backend/tests/test_quality_coa.py
"""Tests for Certificate of Analysis generation."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_generate_coa(client: AsyncClient, auth_headers: dict):
    """Generate COA for an approved batch."""
    # Assumes a batch test has been approved (from fixture or previous test)
    resp = await client.post(
        "/api/quality/coa/generate",
        json={
            "batch_test_id": "00000000-0000-0000-0000-000000000099",
            "customer_name": "ABC Pharmaceuticals",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["coa_number"].startswith("COA-")
    assert data["pdf_path"] is not None


@pytest.mark.asyncio
async def test_coa_requires_approved_batch(client: AsyncClient, auth_headers: dict):
    """Cannot generate COA for a non-approved batch."""
    resp = await client.post(
        "/api/quality/coa/generate",
        json={
            "batch_test_id": "00000000-0000-0000-0000-000000000098",  # pending batch
        },
        headers=auth_headers,
    )
    assert resp.status_code == 400
```

- [ ] **Step 4: Customer complaint test**

```python
# backend/tests/test_quality_complaint.py
"""Tests for customer complaint lifecycle."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_complaint(client: AsyncClient, auth_headers: dict):
    """Create a customer complaint with auto-generated number."""
    payload = {
        "complaint_from": "John Smith",
        "complaint_from_email": "john@example.com",
        "complaint_category": "external",
        "complaint_to_dept": "QC, Production",
        "complaint_type": "Quality Issue",
        "product_name": "Sodium Lauryl Sulphate",
        "customer_name": "XYZ Corp",
        "batch_number": "BN-2026-050",
        "complaint_details": "Product viscosity does not match COA values",
    }
    resp = await client.post(
        "/api/quality/complaints/", json=payload, headers=auth_headers
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["complaint_number"].startswith("RC")
    assert data["is_closed"] is False


@pytest.mark.asyncio
async def test_close_complaint_with_capa(client: AsyncClient, auth_headers: dict):
    """Close a complaint after investigation with CAPA."""
    # Create complaint
    create_resp = await client.post(
        "/api/quality/complaints/",
        json={
            "complaint_from": "Jane Doe",
            "complaint_category": "internal",
            "product_name": "SLES 70%",
            "complaint_details": "Batch color mismatch",
        },
        headers=auth_headers,
    )
    complaint_id = create_resp.json()["id"]

    # Update with investigation results
    await client.put(
        f"/api/quality/complaints/{complaint_id}",
        json={
            "identification_cause": "Temperature exceeded during reaction",
            "corrective_actions": "Adjusted reactor temperature control",
            "preventive_actions": "Added temperature alarm threshold",
            "conclusion": "Root cause identified and corrected",
        },
        headers=auth_headers,
    )

    # Close complaint
    close_resp = await client.post(
        f"/api/quality/complaints/{complaint_id}/close",
        headers=auth_headers,
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["is_closed"] is True
```

- [ ] **Step 5: Inventory Tally sync test**

```python
# backend/tests/test_inventory_tally_sync.py
"""Tests for Tally Bridge inventory sync."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_sync_stock_items(client: AsyncClient, auth_headers: dict):
    """Sync stock items from Tally Bridge."""
    mock_tally_response = [
        {
            "name": "Sodium Hydroxide",
            "stock_group": "Raw Materials",
            "base_unit": "Kgs",
            "opening_balance": 5000.0,
            "opening_value": 250000.0,
        },
        {
            "name": "SLES 70%",
            "stock_group": "Finished Goods",
            "base_unit": "Kgs",
            "opening_balance": 12000.0,
            "opening_value": 960000.0,
        },
    ]
    with patch(
        "app.core.tally_client.TallyClient.get_stock_items",
        new_callable=AsyncMock,
        return_value=mock_tally_response,
    ):
        resp = await client.post(
            "/api/inventory/stock-items/sync", headers=auth_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["synced_count"] == 2
        assert data["created_count"] + data["updated_count"] == 2


@pytest.mark.asyncio
async def test_sync_godowns(client: AsyncClient, auth_headers: dict):
    """Sync godowns from Tally Bridge."""
    mock_tally_response = [
        {"name": "Main Godown", "parent": None},
        {"name": "Jalgaon Factory", "parent": "Main Godown"},
        {"name": "Bonded Warehouse", "parent": "Main Godown"},
    ]
    with patch(
        "app.core.tally_client.TallyClient.get_godowns",
        new_callable=AsyncMock,
        return_value=mock_tally_response,
    ):
        resp = await client.post(
            "/api/inventory/godowns/sync", headers=auth_headers
        )
        assert resp.status_code == 200
        assert resp.json()["synced_count"] == 3
```

- [ ] **Step 6: Inventory alerts test**

```python
# backend/tests/test_inventory_alerts.py
"""Tests for min/max stock level alerts."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_below_min_alert(client: AsyncClient, auth_headers: dict):
    """Alert fires when stock drops below minimum level."""
    # Set up stock item with min level (via fixture)
    # Trigger alert check
    resp = await client.post(
        "/api/inventory/alerts/check", headers=auth_headers
    )
    assert resp.status_code == 200

    # Verify alerts were created
    alerts_resp = await client.get(
        "/api/inventory/alerts/",
        params={"alert_type": "below_min"},
        headers=auth_headers,
    )
    assert alerts_resp.status_code == 200


@pytest.mark.asyncio
async def test_acknowledge_alert(client: AsyncClient, auth_headers: dict):
    """Acknowledge a stock alert."""
    # Get an existing alert
    alerts_resp = await client.get(
        "/api/inventory/alerts/", headers=auth_headers
    )
    if alerts_resp.json()["items"]:
        alert_id = alerts_resp.json()["items"][0]["id"]
        ack_resp = await client.post(
            f"/api/inventory/alerts/{alert_id}/acknowledge",
            headers=auth_headers,
        )
        assert ack_resp.status_code == 200
        assert ack_resp.json()["is_acknowledged"] is True
```

---

## Task 9: Frontend Pages (Route Structure)

- [ ] **Step 1: Trade frontend pages**

Create all pages listed in the file map above under `frontend/app/(app)/trade/`. Each page follows the shared component pattern:
- List pages: Use `DataTable` with server-side pagination
- Detail pages: Use `EntityForm` for edit, `ApprovalTimeline` for workflow status
- Import shipment detail: Special 16-step workflow UI with step indicators showing current step, completed steps (green), and pending steps (grey). Each step shows the responsible role and upload/checkbox fields.
- HTS classify page: Input form for product name, CAS number, grade. Shows AI classification results with confidence scores and allows manual verification.

- [ ] **Step 2: Quality frontend pages**

Create all pages listed in the file map under `frontend/app/(app)/quality/`. Key UX patterns:
- Batch test list: Tabs for "Pending", "Approved", "Rejected" with color coding (pink for rejected, matching Alpha ERP's `e.Item.BackColor = Drawing.Color.Pink`)
- Batch test detail: Show specification parameters vs observed values in a comparison table. Highlight out-of-spec values in red.
- COA detail: Preview and download PDF button
- Complaint form: Multi-select checkboxes for department and complaint type (matching Alpha ERP's `cblDepartment` and `cblCompType` pattern)

- [ ] **Step 3: Inventory frontend pages**

Create all pages listed in the file map under `frontend/app/(app)/inventory/`. Key UX patterns:
- Inventory dashboard: Stock level summary cards, godown utilization, active alerts count
- Stock items: Show Tally sync status with `last_synced_from_tally` indicator
- Alerts: Badge count in sidebar, filterable by type (below_min, above_max, below_reorder)
- Equipment: Configuration fields rendered from JSONB (flexible per equipment type)

---

## Task 10: Module Registration

- [ ] **Step 1: Mount routers in main.py**

Add to `backend/app/main.py`:
```python
from app.modules.trade.router import router as trade_router
from app.modules.quality.router import router as quality_router
from app.modules.inventory.router import router as inventory_router

app.include_router(trade_router, prefix="/api/trade", tags=["trade"])
app.include_router(quality_router, prefix="/api/quality", tags=["quality"])
app.include_router(inventory_router, prefix="/api/inventory", tags=["inventory"])
```

- [ ] **Step 2: Run Alembic migration**

```bash
docker compose exec backend alembic revision --autogenerate -m "add trade, quality, inventory modules"
docker compose exec backend alembic upgrade head
```

> **Note:** Permissions for trade, quality, and inventory are already seeded by Phase 0's `seed.py`.
> Phase 0 defines `MODULES = ["operations", "production", "procurement", "trade", "quality", "inventory", ...]`
> with `ACTIONS = ["view", "create", "edit", "delete", "approve", "export"]` and seeds all combinations.
> No additional permission seeding is needed here.

- [ ] **Step 3: Run tests**

```bash
docker compose exec backend pytest tests/test_trade_shipment.py tests/test_quality_batch_approval.py tests/test_quality_coa.py tests/test_quality_complaint.py tests/test_inventory_tally_sync.py tests/test_inventory_alerts.py -v
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/modules/trade/ backend/app/modules/quality/ backend/app/modules/inventory/ backend/tests/test_trade_* backend/tests/test_quality_* backend/tests/test_inventory_* backend/migrations/
git commit -m "feat: Phase 2 - trade, quality, inventory modules with models, routes, services, tests"
```

---

## Cross-Module Interaction Summary

| From Module | To Module | Via | Purpose |
|---|---|---|---|
| Quality | Production | `production.api.get_batch()` | Read batch data for QC testing |
| Quality | Operations | Notification system | Batch approval triggers dispatch readiness |
| Inventory | Tally Bridge | `core.tally_client` | Sync stock items, godowns, stock levels |
| Trade | Inventory | `inventory.api.check_availability()` | Verify stock for export shipments |
| Trade | Procurement | `procurement.api.get_vendor()` | Link import shipments to vendor records |
| Trade | Quality | `quality.api.get_batch_test_status()` | Verify quality before export clearance |

---

## Rollback Plan

If issues arise during deployment:
1. `alembic downgrade -1` to revert the latest migration
2. Routers can be unmounted from `main.py` without data loss
3. Old Alpha ERP and New ERP systems remain running in parallel
4. PostgreSQL backup via `backup.sh` before migration runs
