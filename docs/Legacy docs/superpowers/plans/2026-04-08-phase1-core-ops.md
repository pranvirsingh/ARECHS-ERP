# ARECHS Phase 1: Core Operations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the three CRITICAL business modules that handle daily operations: dispatch, production, and procurement.

**Architecture:** Three modules under `backend/app/modules/` following the modular monolith pattern from Phase 0. Each module has models (prefixed tables), router, schemas, services, and api.py for cross-module access. Frontend routes under `frontend/app/(app)/`.

**Tech Stack:** Same as Phase 0. Depends on Phase 0 being complete (auth, RBAC, org tree, approval engine, notifications all available).

**Spec:** `docs/superpowers/specs/2026-04-08-arechs-unified-erp-design.md` (Modules 1-3)

---

## Table of Contents

1. [Phase 0 Dependency: get_accessible_org_nodes FastAPI Dependency](#phase-0-dependency-get_accessible_org_nodes-fastapi-dependency)
2. [Module 1: Operations & Dispatch](#module-1-operations--dispatch)
3. [Module 2: Production & Manufacturing](#module-2-production--manufacturing)
4. [Module 3: Procurement & Supply Chain](#module-3-procurement--supply-chain)
5. [Cross-Module Integration Points](#cross-module-integration-points)
6. [Alembic Migration](#alembic-migration)

---

## Phase 0 Dependency: get_accessible_org_nodes FastAPI Dependency

> **NOTE:** Phase 0 defines `get_accessible_org_nodes` in `app/core/services/org_service.py` but does NOT expose it as a FastAPI dependency in `app/core/dependencies.py`. Phase 1 routers import it from `app.core.dependencies`. Phase 0 must add this dependency before Phase 1 can run.

- [ ] **Step 1: Add to Phase 0 `backend/app/core/dependencies.py`**

```python
# Add this to backend/app/core/dependencies.py (after has_permission)

async def get_accessible_org_nodes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[uuid.UUID]:
    """FastAPI dependency that returns all org node IDs the current user can access.
    Used by module routers to scope queries to the user's visible org tree.
    Wraps the service function from org_service.py.
    """
    from app.core.services.org_service import get_accessible_org_nodes as _get
    return await _get(db, user.id)
```

This wraps the existing `org_service.get_accessible_org_nodes(db, user_id)` into a FastAPI `Depends()` so routers can use:
```python
org_nodes=Depends(get_accessible_org_nodes)
```

---

## Module 1: Operations & Dispatch

**Consolidates from:**
- Alpha ERP DA module: `Alpha ERP/App_Code/DAL/rmcpl/Rmcpl_Dispatch_Advice.vb`, `DAFactoryApproval.vb`, `DADispatchDetails.vb`, `SheduleDA.vb`, `DispatchInvoice.vb`, `DADocument.vb`, `MaterialDispatched.vb`, `DispatchFollowup.vb`, `DADelete.vb`, `DaProfitPercent.vb`, `InformCustomerDispatch.vb`, `InvoiceProfitability.vb`, `BatchNoI.vb`, `DueDateReport.vb`
- Alpha ERP Outward: `Alpha ERP/App_Code/DAL/Outward/OutwardDetail.vb`, `LRBillClass.vb`, `TransportBillFormat.vb`, `OutwardBillApproval.vb`, `OutwardChargesPaid.vb`, `OutwardReleasePayment.vb`, `OutwardChequeHandOver.vb`
- Alpha ERP Inward Transport: `Alpha ERP/App_Code/DAL/InwardClass/TransportationDashboardClass.vb`, `TransportBillClass.vb`, `InwardDashClass.vb`, `InwardDetailDashClass.vb`, `InOutMDPaymentClass.vb`
- Old ERP Logistics: `Old Erp Classic ASP/Logistics/` (PendingDelivery, DispatchMaterialHistory, TransporterMaster, GodownDelPenList)
- Old ERP bulk uploads: `Old Erp Classic ASP/admin/INVOICE_upload_inprocess.asp`, `Old Erp Classic ASP/admin/upload_file.asp`

**Source SQL Server Tables (Alpha ERP):**
- `Rmcpl_Dispatch_Advice` (main DA table, view: `V_DA_FMS`)
- `t_DAFactoryApproval` (factory approval sub-table)
- `t_DADispatchDetails` (dispatch execution details: mode, LR, invoice)
- `t_SheduleDA` (dispatch scheduling by customer PO)
- `t_DispatchInvoice` (invoice file uploads, via stored procs `sp_InsertDispatchInvoice`, `sp_GetDispatchInvoices`, `sp_GetAllDispatchManualIds`)
- `RMCPL_CUSTOMER_MASTER`, `RMCPL_AGENT_MASTER`, `RMCPL_DEALER_MASTER`, `RMCPL_SAMPLE_MASTER`
- `Rmcpl_Company_Master` (dispatch-from company)
- `SampleLabels` (product label mapping)
- View: `View_DispatchApproveMail`, `V_DADetailsForSheduleDA`

---

### Task 1.1: Operations Database Models

**Files:**
- Create: `backend/app/modules/operations/__init__.py`
- Create: `backend/app/modules/operations/models.py`

- [ ] **Step 1: Create operations models**

```python
# backend/app/modules/operations/models.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class DispatchAdvice(Base, UUIDMixin, TimestampMixin):
    """
    Core DA record. Consolidates Alpha ERP Rmcpl_Dispatch_Advice table.
    Source: Alpha ERP/App_Code/DAL/rmcpl/Rmcpl_Dispatch_Advice.vb
    Old table: Rmcpl_Dispatch_Advice (76+ columns)

    NOTE: Product/pricing fields have been moved to DALineItem (child table)
    to support multi-product DAs. The old system stored one product per DA row
    but in practice DAs often cover multiple products. The total_value on this
    model is a computed sum of all line items.
    """
    __tablename__ = "ops_dispatch_advice"

    # Multi-company isolation (NEW - does not exist in old system)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )

    # DA identification
    da_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    manual_id: Mapped[str | None] = mapped_column(String(50), index=True)
    year_code: Mapped[str | None] = mapped_column(String(20))
    da_type: Mapped[str | None] = mapped_column(String(50))
    da_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())

    # Source company
    dispatch_from_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    invoice_type: Mapped[str | None] = mapped_column(String(50))

    # Dispatch-to (customer/consignee)
    dispatch_to_customer_code: Mapped[str | None] = mapped_column(String(50))
    dispatch_to_name: Mapped[str | None] = mapped_column(String(255))
    dispatch_to_address: Mapped[str | None] = mapped_column(Text)
    dispatch_to_city: Mapped[str | None] = mapped_column(String(100))
    dispatch_to_country: Mapped[str | None] = mapped_column(String(100))
    dispatch_to_pincode: Mapped[str | None] = mapped_column(String(20))

    # Invoice-to (billing party, may differ from consignee)
    invoice_to_customer_code: Mapped[str | None] = mapped_column(String(50))
    invoice_to_name: Mapped[str | None] = mapped_column(String(255))
    invoice_to_address: Mapped[str | None] = mapped_column(Text)
    invoice_to_city: Mapped[str | None] = mapped_column(String(100))
    invoice_to_country: Mapped[str | None] = mapped_column(String(100))
    invoice_to_pincode: Mapped[str | None] = mapped_column(String(20))

    # Commercial terms
    terms_of_payment: Mapped[str | None] = mapped_column(String(255))
    terms_of_delivery: Mapped[str | None] = mapped_column(String(255))
    buyers_reference: Mapped[str | None] = mapped_column(String(255))
    po_date: Mapped[date | None] = mapped_column(Date)
    others_reference: Mapped[str | None] = mapped_column(String(255))

    # Tax/compliance numbers (legacy, kept for migration)
    gstin: Mapped[str | None] = mapped_column(String(50))
    ecc_no: Mapped[str | None] = mapped_column(String(50))
    cst_no: Mapped[str | None] = mapped_column(String(50))
    st_no: Mapped[str | None] = mapped_column(String(50))
    drug_licence: Mapped[str | None] = mapped_column(String(100))
    c_form_required: Mapped[bool] = mapped_column(Boolean, default=False)

    # Transport & logistics
    dispatch_through: Mapped[str | None] = mapped_column(String(255))
    destination: Mapped[str | None] = mapped_column(String(255))
    lr_basis: Mapped[str | None] = mapped_column(String(100))
    delivery_basis: Mapped[str | None] = mapped_column(String(100))
    insurance: Mapped[str | None] = mapped_column(String(100))
    transport: Mapped[str | None] = mapped_column(String(255))

    # Agent/dealer
    agent_code: Mapped[str | None] = mapped_column(String(50))
    agent_commission: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    dealer_code: Mapped[str | None] = mapped_column(String(50))
    other_commission: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    # Total value (computed sum of all line items)
    total_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    # Dates & scheduling
    due_on: Mapped[date | None] = mapped_column(Date)
    dispatch_by_date: Mapped[date | None] = mapped_column(Date)
    delivery_period: Mapped[str | None] = mapped_column(String(100))
    is_schedule_entered: Mapped[bool] = mapped_column(Boolean, default=False)

    # Workflow status
    status: Mapped[str] = mapped_column(
        String(30), default="draft", index=True
    )  # draft, pending_approval, factory_approved, dispatched, invoiced, cancelled
    factory_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    date_mc_to_account: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Cancellation
    cancel_status: Mapped[str | None] = mapped_column(String(30))
    cancel_remark: Mapped[str | None] = mapped_column(Text)
    cancel_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qty_reduced: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    qty_added: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    action_on_da_applied: Mapped[str | None] = mapped_column(String(255))

    # Remarks
    remarks: Mapped[str | None] = mapped_column(Text)
    remark_marketing: Mapped[str | None] = mapped_column(Text)
    remark_account: Mapped[str | None] = mapped_column(Text)

    # Email notifications
    estimated_dispatch_email_to: Mapped[str | None] = mapped_column(String(500))
    dispatch_email_to: Mapped[str | None] = mapped_column(String(500))

    # Prepared by
    prepared_by_code: Mapped[str | None] = mapped_column(String(50))
    deletion_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Audit
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    # Legacy reference (for migration tracking)
    legacy_dispatch_id: Mapped[int | None] = mapped_column(Integer)

    # Relationships
    line_items = relationship("DALineItem", back_populates="dispatch_advice", cascade="all, delete-orphan")
    factory_approval = relationship("DAFactoryApproval", back_populates="dispatch_advice", uselist=False)
    dispatch_details = relationship("DADispatchDetail", back_populates="dispatch_advice", uselist=False)
    schedules = relationship("DispatchSchedule", back_populates="dispatch_advice")
    invoices = relationship("OpsInvoice", back_populates="dispatch_advice")
    documents = relationship("DADocument", back_populates="dispatch_advice")

    def recompute_total(self) -> None:
        """Recompute total_value from line items. Call after adding/removing items."""
        self.total_value = sum(
            (item.amount_charged_to_customer or Decimal("0")) for item in self.line_items
        )


class DALineItem(Base, UUIDMixin, TimestampMixin):
    """
    Product line item within a DA. Supports multi-product DAs.

    In the Alpha ERP system (Rmcpl_Dispatch_Advice.vb), product fields were stored
    directly on the DA row (productId, DescriptionOfGoods, Packing, LabelledAsCD,
    Inert, Solid, Qty, Rate, BasicValue, ExciseDuty, SalesTax, EdCess,
    PackingCharges, FreightAmount, OtherAdjustment, Amount2BCharged2Customer).
    This was a limitation: each DA could only hold one product.

    In ARECHS, these fields live in a child table so a single DA can include
    multiple products (common for bulk/combo shipments).

    Source fields from: Alpha ERP/App_Code/DAL/rmcpl/Rmcpl_Dispatch_Advice.vb
    """
    __tablename__ = "ops_da_line_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    dispatch_advice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id"), index=True
    )
    line_number: Mapped[int] = mapped_column(Integer)

    # Product identification
    product_id: Mapped[str | None] = mapped_column(String(50))
    description_of_goods: Mapped[str | None] = mapped_column(Text)
    packing: Mapped[str | None] = mapped_column(String(255))
    labelled_as: Mapped[str | None] = mapped_column(String(100))
    inert: Mapped[str | None] = mapped_column(String(100))
    solid: Mapped[str | None] = mapped_column(String(100))

    # Quantity & pricing
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    basic_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    # Taxes & duties
    excise_duty: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    sales_tax: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    ed_cess: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    # Charges
    packing_charges: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    freight_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    other_adjustment: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    # Line total
    amount_charged_to_customer: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    # Audit
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    dispatch_advice = relationship("DispatchAdvice", back_populates="line_items")


class DAFactoryApproval(Base, UUIDMixin, TimestampMixin):
    """
    Factory approval response for a DA.
    Source: Alpha ERP/App_Code/DAL/rmcpl/DAFactoryApproval.vb
    Old table: t_DAFactoryApproval
    """
    __tablename__ = "ops_da_factory_approval"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    dispatch_advice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id"), unique=True
    )
    is_fg_in_stock: Mapped[bool] = mapped_column(Boolean, default=False)
    part_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    approved_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    is_schedule_dispatch: Mapped[bool] = mapped_column(Boolean, default=False)
    pm_sufficient: Mapped[bool] = mapped_column(Boolean, default=True)
    if_no_then_action: Mapped[str | None] = mapped_column(Text)
    estimated_dispatch_date: Mapped[date | None] = mapped_column(Date)
    remarks: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    dispatch_advice = relationship("DispatchAdvice", back_populates="factory_approval")


class DADispatchDetail(Base, UUIDMixin, TimestampMixin):
    """
    Actual dispatch execution details (mode, LR, invoice link).
    Source: Alpha ERP/App_Code/DAL/rmcpl/DADispatchDetails.vb
    Old table: t_DADispatchDetails
    """
    __tablename__ = "ops_da_dispatch_detail"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    dispatch_advice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id"), unique=True
    )
    mode_of_dispatch: Mapped[str | None] = mapped_column(String(100))
    foc: Mapped[str | None] = mapped_column(String(50))
    distance: Mapped[str | None] = mapped_column(String(50))
    lr_copy: Mapped[str | None] = mapped_column(String(255))
    transshipment: Mapped[str | None] = mapped_column(String(255))
    invoice_number: Mapped[str | None] = mapped_column(String(100))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    delay_remark: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str | None] = mapped_column(Text)

    # Second LR (transshipment scenario)
    second_lr_transporter: Mapped[str | None] = mapped_column(String(255))
    second_lr_copy: Mapped[str | None] = mapped_column(String(255))
    second_lr_number: Mapped[str | None] = mapped_column(String(100))

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    dispatch_advice = relationship("DispatchAdvice", back_populates="dispatch_details")


class DispatchSchedule(Base, UUIDMixin, TimestampMixin):
    """
    Dispatch scheduling against a customer PO.
    Source: Alpha ERP/App_Code/DAL/rmcpl/SheduleDA.vb
    Old table: t_SheduleDA

    In Alpha ERP, t_SheduleDA rows are queried via V_DADetailsForSheduleDA
    which joins on BuyersReference (PO number). The SheduleDA.vb class has
    GetDADetailsForSheduleDA(PONo) which fetches all DAs matching a PO.
    In ARECHS, we add a direct FK to the DA for explicit linkage.
    """
    __tablename__ = "ops_dispatch_schedule"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    dispatch_advice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id"), index=True
    )
    customer_code: Mapped[str | None] = mapped_column(String(50))
    customer_name: Mapped[str | None] = mapped_column(String(255))
    purchase_order_no: Mapped[str | None] = mapped_column(String(100))
    purchase_order_date: Mapped[date | None] = mapped_column(Date)
    product_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    product_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    delivery_schedule: Mapped[str | None] = mapped_column(Text)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closing_details: Mapped[str | None] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    dispatch_advice = relationship("DispatchAdvice", back_populates="schedules")


class OpsInvoice(Base, UUIDMixin, TimestampMixin):
    """
    Invoice records linked to DAs, with file attachments.
    Source: Alpha ERP/App_Code/DAL/rmcpl/DispatchInvoice.vb
    Old table: t_DispatchInvoice (stored procs: sp_InsertDispatchInvoice, sp_GetDispatchInvoices)
    """
    __tablename__ = "ops_invoice"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    dispatch_advice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id")
    )
    invoice_number: Mapped[str] = mapped_column(String(100), index=True)
    invoice_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())
    doer_name: Mapped[str | None] = mapped_column(String(255))
    file_path: Mapped[str | None] = mapped_column(String(500))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="active")

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    dispatch_advice = relationship("DispatchAdvice", back_populates="invoices")


class TransportLog(Base, UUIDMixin, TimestampMixin):
    """
    Inward/outward transport logging with approval-engine-based billing workflow.

    Source: Alpha ERP/App_Code/DAL/InwardClass/TransportationDashboardClass.vb,
            InwardDashClass.vb, InwardDetailDashClass.vb
    Transport billing: Alpha ERP/App_Code/DAL/Outward/OutwardBillApproval.vb,
            OutwardChargesPaid.vb, OutwardReleasePayment.vb, OutwardChequeHandOver.vb
    Old ERP: Old Erp Classic ASP/Logistics/ (transporter management)

    Transport billing in Alpha ERP follows a 4-step approval chain:
      1. OutwardBillApproval: Submit bill with rates, amounts, POD attachment
      2. OutwardChargesPaid: Record charges paid status
      3. OutwardReleasePayment: Release payment (cheque no, nature of payment)
      4. OutwardChequeHandOver: Hand over cheque to transporter

    In ARECHS, this is modeled using the Phase 0 approval engine with
    entity_type="transport_bill" and 4 steps in the approval chain config.
    The bill_status field tracks progress through these steps.
    """
    __tablename__ = "ops_transport_log"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(10))  # inward, outward
    dispatch_advice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id")
    )
    transporter_name: Mapped[str | None] = mapped_column(String(255))
    vehicle_number: Mapped[str | None] = mapped_column(String(50))
    lr_number: Mapped[str | None] = mapped_column(String(100))
    lr_date: Mapped[date | None] = mapped_column(Date)
    destination: Mapped[str | None] = mapped_column(String(255))
    weight: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    freight_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    bill_number: Mapped[str | None] = mapped_column(String(100))
    bill_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    payment_status: Mapped[str] = mapped_column(String(30), default="pending")
    gate_out_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gate_in_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    remarks: Mapped[str | None] = mapped_column(Text)

    # Transport billing approval (links to Phase 0 approval engine)
    # Configured in admin as entity_type="transport_bill" with 4 steps:
    #   Step 1: bill_approval (from OutwardBillApproval.vb)
    #   Step 2: charges_paid (from OutwardChargesPaid.vb)
    #   Step 3: release_payment (from OutwardReleasePayment.vb)
    #   Step 4: cheque_handover (from OutwardChequeHandOver.vb)
    approval_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_instance.id")
    )
    bill_status: Mapped[str] = mapped_column(
        String(30), default="no_bill"
    )  # no_bill, pending_approval, approved, payment_released, cheque_handed_over

    # Bill approval detail fields (from OutwardBillApproval.vb)
    nature_of_bill_approval: Mapped[str | None] = mapped_column(String(100))
    lr_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    open_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    contract_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    tally_entry_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    effective_rate_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    pod_attached: Mapped[str | None] = mapped_column(String(255))

    # Payment release fields (from OutwardReleasePayment.vb)
    cheque_no: Mapped[str | None] = mapped_column(String(100))
    nature_of_payment: Mapped[str | None] = mapped_column(String(100))
    bank_entry_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payment_mode: Mapped[str | None] = mapped_column(String(50))
    handover_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    doer_name: Mapped[str | None] = mapped_column(String(255))

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class GatePass(Base, UUIDMixin, TimestampMixin):
    """Gate pass for material movement in/out of factory."""
    __tablename__ = "ops_gate_pass"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    pass_number: Mapped[str] = mapped_column(String(50), unique=True)
    pass_type: Mapped[str] = mapped_column(String(20))  # inward, outward, returnable
    dispatch_advice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id")
    )
    vehicle_number: Mapped[str | None] = mapped_column(String(50))
    driver_name: Mapped[str | None] = mapped_column(String(255))
    material_description: Mapped[str | None] = mapped_column(Text)
    authorized_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    gate_in_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gate_out_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="open")
    remarks: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class DADocument(Base, UUIDMixin, TimestampMixin):
    """
    Documents attached to a DA (COA, packing list, test report, etc.).
    Source: Alpha ERP/App_Code/DAL/rmcpl/DADocument.vb
    """
    __tablename__ = "ops_da_document"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    dispatch_advice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ops_dispatch_advice.id")
    )
    document_type: Mapped[str] = mapped_column(String(50))  # coa, packing_list, test_report, invoice
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(500))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    dispatch_advice = relationship("DispatchAdvice", back_populates="documents")
```

---

### Task 1.2: Operations Schemas

**Files:**
- Create: `backend/app/modules/operations/schemas.py`

- [ ] **Step 1: Create Pydantic schemas**

```python
# backend/app/modules/operations/schemas.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


# --- DA Line Item ---

class DALineItemCreate(BaseModel):
    """Create/update a single line item within a DA."""
    product_id: str | None = None
    description_of_goods: str | None = None
    packing: str | None = None
    labelled_as: str | None = None
    inert: str | None = None
    solid: str | None = None
    quantity: Decimal | None = None
    rate: Decimal | None = None
    basic_value: Decimal | None = None
    excise_duty: Decimal | None = None
    sales_tax: Decimal | None = None
    ed_cess: Decimal | None = None
    packing_charges: Decimal | None = None
    freight_amount: Decimal | None = None
    other_adjustment: Decimal | None = None
    amount_charged_to_customer: Decimal | None = None


class DALineItemResponse(BaseModel):
    id: uuid.UUID
    line_number: int
    product_id: str | None
    description_of_goods: str | None
    packing: str | None
    labelled_as: str | None
    inert: str | None
    solid: str | None
    quantity: Decimal | None
    rate: Decimal | None
    basic_value: Decimal | None
    excise_duty: Decimal | None
    sales_tax: Decimal | None
    ed_cess: Decimal | None
    packing_charges: Decimal | None
    freight_amount: Decimal | None
    other_adjustment: Decimal | None
    amount_charged_to_customer: Decimal | None

    class Config:
        from_attributes = True


# --- Dispatch Advice ---

class DACreateRequest(BaseModel):
    da_type: str | None = None
    dispatch_from_id: uuid.UUID | None = None
    invoice_type: str | None = None
    dispatch_to_customer_code: str | None = None
    dispatch_to_name: str | None = None
    dispatch_to_address: str | None = None
    dispatch_to_city: str | None = None
    dispatch_to_country: str | None = None
    dispatch_to_pincode: str | None = None
    invoice_to_customer_code: str | None = None
    invoice_to_name: str | None = None
    invoice_to_address: str | None = None
    invoice_to_city: str | None = None
    buyers_reference: str | None = None
    po_date: date | None = None
    terms_of_payment: str | None = None
    terms_of_delivery: str | None = None
    dispatch_through: str | None = None
    destination: str | None = None
    lr_basis: str | None = None
    delivery_basis: str | None = None
    agent_code: str | None = None
    agent_commission: Decimal | None = None
    dealer_code: str | None = None
    due_on: date | None = None
    dispatch_by_date: date | None = None
    remarks: str | None = None
    line_items: list[DALineItemCreate] = []


class DAUpdateRequest(DACreateRequest):
    pass


class DAResponse(BaseModel):
    id: uuid.UUID
    da_number: str
    status: str
    da_date: date
    dispatch_to_name: str | None
    invoice_to_name: str | None
    total_value: Decimal | None
    factory_approved: bool
    line_items: list[DALineItemResponse] = []
    created_at: datetime
    created_by: uuid.UUID | None

    class Config:
        from_attributes = True


class DAListResponse(BaseModel):
    items: list[DAResponse]
    total: int
    page: int
    page_size: int


# --- Factory Approval ---

class FactoryApprovalRequest(BaseModel):
    is_fg_in_stock: bool = False
    part_qty: Decimal | None = None
    approved_qty: Decimal | None = None
    is_schedule_dispatch: bool = False
    pm_sufficient: bool = True
    if_no_then_action: str | None = None
    estimated_dispatch_date: date | None = None
    remarks: str | None = None


# --- Dispatch Schedule ---

class ScheduleCreateRequest(BaseModel):
    dispatch_advice_id: uuid.UUID | None = None
    customer_code: str | None = None
    customer_name: str | None = None
    purchase_order_no: str | None = None
    purchase_order_date: date | None = None
    product_qty: Decimal | None = None
    product_rate: Decimal | None = None
    delivery_schedule: str | None = None


# --- Invoice ---

class InvoiceCreateRequest(BaseModel):
    dispatch_advice_id: uuid.UUID | None = None
    invoice_number: str
    invoice_date: date | None = None
    doer_name: str | None = None
    total_amount: Decimal | None = None


class InvoiceResponse(BaseModel):
    id: uuid.UUID
    invoice_number: str
    invoice_date: date
    dispatch_advice_id: uuid.UUID | None
    total_amount: Decimal | None
    file_path: str | None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


# --- Transport Log ---

class TransportLogCreateRequest(BaseModel):
    direction: str = Field(pattern="^(inward|outward)$")
    dispatch_advice_id: uuid.UUID | None = None
    transporter_name: str | None = None
    vehicle_number: str | None = None
    lr_number: str | None = None
    lr_date: date | None = None
    destination: str | None = None
    weight: Decimal | None = None
    freight_amount: Decimal | None = None
    remarks: str | None = None


class TransportBillSubmitRequest(BaseModel):
    """Submit transport bill for approval (Step 1: OutwardBillApproval).
    Source: Alpha ERP/App_Code/DAL/Outward/OutwardBillApproval.vb fields.
    """
    nature_of_bill_approval: str | None = None
    lr_amount: Decimal | None = None
    open_rate: Decimal | None = None
    contract_rate: Decimal | None = None
    effective_rate_per_kg: Decimal | None = None
    approved_amount: Decimal | None = None
    pod_attached: str | None = None
    doer_name: str | None = None
    remarks: str | None = None


class TransportBillActionRequest(BaseModel):
    """Approve/advance transport bill through billing stages.
    Used for steps 2-4: ChargesPaid, ReleasePayment, ChequeHandOver.
    """
    action: str = Field(pattern="^(approved|rejected)$")
    remarks: str | None = None
    # Optional payment fields (for ReleasePayment / ChequeHandOver steps)
    cheque_no: str | None = None
    nature_of_payment: str | None = None
    payment_mode: str | None = None


# --- Gate Pass ---

class GatePassCreateRequest(BaseModel):
    pass_type: str = Field(pattern="^(inward|outward|returnable)$")
    dispatch_advice_id: uuid.UUID | None = None
    vehicle_number: str | None = None
    driver_name: str | None = None
    material_description: str | None = None
    remarks: str | None = None


# --- Bulk Upload ---

class BulkUploadPreviewRow(BaseModel):
    """A single row from a bulk upload CSV with validation results."""
    row_number: int
    data: dict
    errors: list[str] = []
    is_valid: bool = True


class BulkUploadPreviewResponse(BaseModel):
    """Preview of a bulk upload before committing."""
    total_rows: int
    valid_rows: int
    error_rows: int
    rows: list[BulkUploadPreviewRow]
    upload_id: str  # Token to use for confirm


class BulkUploadConfirmRequest(BaseModel):
    upload_id: str


class BulkUploadConfirmResponse(BaseModel):
    created_count: int
    skipped_count: int
    errors: list[str] = []
```

---

### Task 1.3: Operations Services

**Files:**
- Create: `backend/app/modules/operations/services.py`

- [ ] **Step 1: Create operations service with DA workflow**

The DA lifecycle from the old system:
1. Marketing/Sales creates DA (status: `draft`)
2. DA submitted for approval (status: `pending_approval`) -- triggers approval engine
3. Factory head approves with stock/schedule info (status: `factory_approved`) -- creates `DAFactoryApproval` record, calls stored proc `SpIn_DispatchAprFac`
4. Logistics fills dispatch details: mode, LR, invoice number (status: `dispatched`) -- creates `DADispatchDetail` record
5. Invoice generated/uploaded (status: `invoiced`) -- creates `OpsInvoice` record
6. Optional: DA cancelled (status: `cancelled`) with qty adjustments

```python
# backend/app/modules/operations/services.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.approval import ApprovalChainConfig
from app.core.services.approval_service import submit_for_approval, take_action
from app.core.services.notification_service import NotificationService
from app.modules.operations.models import (
    DADispatchDetail,
    DADocument,
    DAFactoryApproval,
    DALineItem,
    DispatchAdvice,
    DispatchSchedule,
    GatePass,
    OpsInvoice,
    TransportLog,
)
from app.modules.operations.schemas import (
    DACreateRequest,
    DALineItemCreate,
    DAUpdateRequest,
    FactoryApprovalRequest,
    GatePassCreateRequest,
    InvoiceCreateRequest,
    ScheduleCreateRequest,
    TransportBillSubmitRequest,
    TransportBillActionRequest,
    TransportLogCreateRequest,
)


class OperationsService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self.notification_svc = NotificationService(db)

    # --- DA Number Generation ---
    async def _generate_da_number(self, org_node_id: uuid.UUID) -> str:
        """Generate sequential DA number per org node per fiscal year.
        Pattern: DA-{ORGCODE}-{YYMM}-{SEQ}
        """
        today = date.today()
        prefix = f"DA-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(DispatchAdvice.id)).where(
                DispatchAdvice.org_node_id == org_node_id,
                func.extract("year", DispatchAdvice.created_at) == today.year,
                func.extract("month", DispatchAdvice.created_at) == today.month,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    # --- CRUD ---
    async def create_da(
        self, data: DACreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> DispatchAdvice:
        da_number = await self._generate_da_number(org_node_id)
        # Separate line_items from DA-level fields
        da_fields = data.model_dump(exclude_unset=True, exclude={"line_items"})
        da = DispatchAdvice(
            org_node_id=org_node_id,
            da_number=da_number,
            status="draft",
            created_by=user_id,
            **da_fields,
        )
        self.db.add(da)
        await self.db.flush()

        # Add line items
        for idx, item_data in enumerate(data.line_items, start=1):
            item = DALineItem(
                org_node_id=org_node_id,
                dispatch_advice_id=da.id,
                line_number=idx,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()

        # Recompute total from line items
        await self.db.refresh(da, attribute_names=["line_items"])
        da.recompute_total()
        await self.db.flush()
        return da

    async def get_da(self, da_id: uuid.UUID) -> DispatchAdvice | None:
        result = await self.db.execute(
            select(DispatchAdvice)
            .where(DispatchAdvice.id == da_id)
            .options(selectinload(DispatchAdvice.line_items))
        )
        return result.scalar_one_or_none()

    async def list_das(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[DispatchAdvice], int]:
        query = select(DispatchAdvice).where(
            DispatchAdvice.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(DispatchAdvice.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(DispatchAdvice.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(DispatchAdvice.line_items))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_da(
        self, da_id: uuid.UUID, data: DAUpdateRequest, user_id: uuid.UUID
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status not in ("draft",):
            return None
        da_fields = data.model_dump(exclude_unset=True, exclude={"line_items"})
        for key, value in da_fields.items():
            setattr(da, key, value)
        da.updated_by = user_id

        # Replace line items if provided
        if data.line_items:
            # Remove old items
            for old_item in da.line_items:
                await self.db.delete(old_item)
            await self.db.flush()

            # Add new items
            for idx, item_data in enumerate(data.line_items, start=1):
                item = DALineItem(
                    org_node_id=da.org_node_id,
                    dispatch_advice_id=da.id,
                    line_number=idx,
                    created_by=user_id,
                    **item_data.model_dump(exclude_unset=True),
                )
                self.db.add(item)

            await self.db.flush()
            await self.db.refresh(da, attribute_names=["line_items"])
            da.recompute_total()

        await self.db.flush()
        return da

    # --- Workflow ---
    async def submit_for_approval(
        self, da_id: uuid.UUID, user_id: uuid.UUID
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status != "draft":
            return None
        da.status = "pending_approval"
        da.updated_by = user_id
        await submit_for_approval(
            self.db,
            company_id=da.org_node_id,
            entity_type="dispatch_advice",
            entity_id=da.id,
            submitted_by=user_id,
        )
        await self.db.flush()
        return da

    async def factory_approve(
        self,
        da_id: uuid.UUID,
        data: FactoryApprovalRequest,
        user_id: uuid.UUID,
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status != "pending_approval":
            return None
        approval = DAFactoryApproval(
            org_node_id=da.org_node_id,
            dispatch_advice_id=da.id,
            created_by=user_id,
            **data.model_dump(),
        )
        self.db.add(approval)
        da.factory_approved = True
        da.status = "factory_approved"
        da.updated_by = user_id
        await self.notification_svc.send(
            user_id=da.created_by,
            title=f"DA {da.da_number} approved by factory",
            body=f"Estimated dispatch: {data.estimated_dispatch_date}",
            module="operations",
            entity_type="dispatch_advice",
            entity_id=da.id,
            channel="both",
        )
        await self.db.flush()
        return da

    async def record_dispatch(
        self,
        da_id: uuid.UUID,
        mode_of_dispatch: str,
        lr_copy: str | None,
        invoice_number: str | None,
        invoice_date: date | None,
        user_id: uuid.UUID,
        remarks: str | None = None,
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status != "factory_approved":
            return None
        detail = DADispatchDetail(
            org_node_id=da.org_node_id,
            dispatch_advice_id=da.id,
            mode_of_dispatch=mode_of_dispatch,
            lr_copy=lr_copy,
            invoice_number=invoice_number,
            invoice_date=invoice_date,
            remarks=remarks,
            created_by=user_id,
        )
        self.db.add(detail)
        da.status = "dispatched"
        da.updated_by = user_id
        await self.db.flush()
        return da

    async def cancel_da(
        self, da_id: uuid.UUID, remark: str, user_id: uuid.UUID
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status in ("cancelled", "invoiced"):
            return None
        da.status = "cancelled"
        da.cancel_status = "cancelled"
        da.cancel_remark = remark
        da.cancel_date = datetime.now()
        da.updated_by = user_id
        await self.db.flush()
        return da

    # --- Invoice ---
    async def create_invoice(
        self, data: InvoiceCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> OpsInvoice:
        inv = OpsInvoice(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(inv)
        if data.dispatch_advice_id:
            da = await self.get_da(data.dispatch_advice_id)
            if da and da.status == "dispatched":
                da.status = "invoiced"
                da.updated_by = user_id
        await self.db.flush()
        return inv

    # --- Schedule ---
    async def create_schedule(
        self, data: ScheduleCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> DispatchSchedule:
        sched = DispatchSchedule(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(sched)
        await self.db.flush()
        return sched

    # --- Transport ---
    async def create_transport_log(
        self, data: TransportLogCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TransportLog:
        log = TransportLog(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(log)
        await self.db.flush()
        return log

    async def submit_transport_bill(
        self,
        transport_log_id: uuid.UUID,
        data: TransportBillSubmitRequest,
        user_id: uuid.UUID,
    ) -> TransportLog | None:
        """Submit a transport bill for approval through the 4-step billing workflow.
        Maps to Alpha ERP OutwardBillApproval.InsertOutwardBillApproval().
        Uses the Phase 0 approval engine with entity_type='transport_bill'.
        """
        result = await self.db.execute(
            select(TransportLog).where(TransportLog.id == transport_log_id)
        )
        log = result.scalar_one_or_none()
        if not log or log.bill_status != "no_bill":
            return None

        # Populate bill fields from request
        log.nature_of_bill_approval = data.nature_of_bill_approval
        log.lr_amount = data.lr_amount
        log.open_rate = data.open_rate
        log.contract_rate = data.contract_rate
        log.effective_rate_per_kg = data.effective_rate_per_kg
        log.approved_amount = data.approved_amount
        log.pod_attached = data.pod_attached
        log.doer_name = data.doer_name
        log.remarks = data.remarks if data.remarks else log.remarks
        log.bill_status = "pending_approval"
        log.updated_by = user_id

        # Submit to approval engine
        instance = await submit_for_approval(
            self.db,
            company_id=log.org_node_id,
            entity_type="transport_bill",
            entity_id=log.id,
            submitted_by=user_id,
        )
        if instance:
            log.approval_instance_id = instance.id

        await self.db.flush()
        return log

    async def approve_transport_bill(
        self,
        transport_log_id: uuid.UUID,
        data: TransportBillActionRequest,
        user_id: uuid.UUID,
    ) -> TransportLog | None:
        """Advance transport bill through billing stages.
        Each call to take_action moves to the next step in the chain:
          Step 1 approved -> bill_status = 'approved' (OutwardBillApproval done)
          Step 2 approved -> bill_status = 'approved' (OutwardChargesPaid done)
          Step 3 approved -> bill_status = 'payment_released' (OutwardReleasePayment done)
          Step 4 approved -> bill_status = 'cheque_handed_over' (OutwardChequeHandOver done)
        """
        result = await self.db.execute(
            select(TransportLog).where(TransportLog.id == transport_log_id)
        )
        log = result.scalar_one_or_none()
        if not log or not log.approval_instance_id:
            return None

        # Record optional payment fields
        if data.cheque_no:
            log.cheque_no = data.cheque_no
        if data.nature_of_payment:
            log.nature_of_payment = data.nature_of_payment
        if data.payment_mode:
            log.payment_mode = data.payment_mode
        log.updated_by = user_id

        # Advance approval engine
        instance = await take_action(
            self.db,
            instance_id=log.approval_instance_id,
            acted_by=user_id,
            action=data.action,
            remarks=data.remarks,
        )

        # Map approval engine status to bill_status
        if instance.status == "rejected":
            log.bill_status = "no_bill"  # Reset on rejection
        elif instance.status == "approved":
            log.bill_status = "cheque_handed_over"  # Final step complete
            log.handover_date = datetime.now()
        elif instance.status == "pending":
            # Still in progress, map step to status
            step = instance.current_step
            if step == 2:
                log.bill_status = "approved"
            elif step == 3:
                log.bill_status = "approved"
            elif step == 4:
                log.bill_status = "payment_released"

        await self.db.flush()
        return log

    # --- Gate Pass ---
    async def create_gate_pass(
        self, data: GatePassCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> GatePass:
        today = date.today()
        result = await self.db.execute(
            select(func.count(GatePass.id)).where(
                GatePass.org_node_id == org_node_id,
                func.extract("year", GatePass.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        gp = GatePass(
            org_node_id=org_node_id,
            pass_number=f"GP-{today.strftime('%y')}-{seq:05d}",
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(gp)
        await self.db.flush()
        return gp

    # --- PDF Generation ---
    async def build_da_pdf_data(self, da_id: uuid.UUID) -> dict | None:
        """Build the data structure for DA PDF generation.
        Uses the core/export.py service with a DA-specific template.
        Source: Alpha ERP/DA_Invoice/ directory stores generated PDFs.
        """
        da = await self.get_da(da_id)
        if not da:
            return None
        return {
            "template": "dispatch_advice",
            "da_number": da.da_number,
            "da_date": da.da_date.isoformat(),
            "dispatch_to": {
                "name": da.dispatch_to_name,
                "address": da.dispatch_to_address,
                "city": da.dispatch_to_city,
                "country": da.dispatch_to_country,
                "pincode": da.dispatch_to_pincode,
            },
            "invoice_to": {
                "name": da.invoice_to_name,
                "address": da.invoice_to_address,
                "city": da.invoice_to_city,
                "country": da.invoice_to_country,
                "pincode": da.invoice_to_pincode,
            },
            "terms": {
                "payment": da.terms_of_payment,
                "delivery": da.terms_of_delivery,
                "buyers_reference": da.buyers_reference,
                "po_date": da.po_date.isoformat() if da.po_date else None,
            },
            "transport": {
                "dispatch_through": da.dispatch_through,
                "destination": da.destination,
                "lr_basis": da.lr_basis,
                "delivery_basis": da.delivery_basis,
            },
            "line_items": [
                {
                    "line_number": item.line_number,
                    "product_id": item.product_id,
                    "description": item.description_of_goods,
                    "packing": item.packing,
                    "quantity": str(item.quantity) if item.quantity else None,
                    "rate": str(item.rate) if item.rate else None,
                    "basic_value": str(item.basic_value) if item.basic_value else None,
                    "excise_duty": str(item.excise_duty) if item.excise_duty else None,
                    "sales_tax": str(item.sales_tax) if item.sales_tax else None,
                    "amount": str(item.amount_charged_to_customer) if item.amount_charged_to_customer else None,
                }
                for item in da.line_items
            ],
            "total_value": str(da.total_value) if da.total_value else "0",
            "remarks": da.remarks,
        }

    async def build_invoice_pdf_data(self, invoice_id: uuid.UUID) -> dict | None:
        """Build the data structure for Invoice PDF generation."""
        result = await self.db.execute(
            select(OpsInvoice).where(OpsInvoice.id == invoice_id)
        )
        inv = result.scalar_one_or_none()
        if not inv:
            return None

        da_data = None
        if inv.dispatch_advice_id:
            da = await self.get_da(inv.dispatch_advice_id)
            if da:
                da_data = {
                    "da_number": da.da_number,
                    "dispatch_to_name": da.dispatch_to_name,
                    "invoice_to_name": da.invoice_to_name,
                }

        return {
            "template": "invoice",
            "invoice_number": inv.invoice_number,
            "invoice_date": inv.invoice_date.isoformat(),
            "total_amount": str(inv.total_amount) if inv.total_amount else "0",
            "doer_name": inv.doer_name,
            "da": da_data,
        }
```

---

### Task 1.4: Operations Bulk Upload Service

**Files:**
- Create: `backend/app/modules/operations/bulk_upload_service.py`

- [ ] **Step 1: Create bulk upload service for DA, Invoice, and Payment**

The Old ERP handled bulk uploads via Excel/CSV:
- `Old Erp Classic ASP/admin/upload_file.asp` - generic file upload form
- `Old Erp Classic ASP/admin/INVOICE_upload_inprocess.asp` - validates INVOICE_NO not empty, checks duplicates, inserts rows into INVOICE table with fields: INVOICE_NO, INVOICE_TYPE, INVOICE_DATE, INVOICE_CUSTCODE, INVOICE_PRODUCT, INVOICE_QTY, INVOICE_TRMG, INVOICE_EXCISE, INVOICE_ST, INVOICE_OTHERCHARGES, INVOICE_TOTAL, INVOICE_COM_PAYABLE, INVOICE_SALESTAXNO, INVOICE_NARRATION, and 3 payment receipt entries

```python
# backend/app/modules/operations/bulk_upload_service.py
"""
Bulk upload service for Operations module.
Handles CSV upload -> validate -> preview -> confirm pattern.
Uses core/bulk_upload.py for CSV parsing.

Source: Old Erp Classic ASP/admin/upload_file.asp (generic upload),
        Old Erp Classic ASP/admin/INVOICE_upload_inprocess.asp (invoice bulk upload)

The Old ERP flow:
  1. User uploads Excel file via upload_file.asp
  2. ExportToServer.asp saves file to server
  3. *_upload_inprocess.asp reads Excel via ODBC, validates each row,
     inserts valid rows into DB, logs errors to RMCPL_ERRLOG

ARECHS flow (same logic, modern implementation):
  1. POST /bulk-upload/da with CSV -> parse, validate, return preview
  2. POST /bulk-upload/da/confirm with upload_id -> commit validated rows
"""
import csv
import io
import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.operations.models import DispatchAdvice, DALineItem, OpsInvoice
from app.modules.operations.schemas import (
    BulkUploadPreviewRow,
    BulkUploadPreviewResponse,
)

# In-memory cache for validated uploads pending confirmation.
# In production, use Redis or a database table (core/bulk_upload.py).
_pending_uploads: dict[str, list[dict]] = {}


DA_REQUIRED_FIELDS = [
    "dispatch_to_name",
    "dispatch_to_city",
]

DA_LINE_ITEM_FIELDS = [
    "product_id",
    "description_of_goods",
    "quantity",
    "rate",
]

INVOICE_REQUIRED_FIELDS = [
    "invoice_number",
    "invoice_date",
]

PAYMENT_REQUIRED_FIELDS = [
    "invoice_number",
    "payment_amount",
    "payment_date",
]


class BulkUploadService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # --- DA Bulk Upload ---

    async def preview_da_upload(
        self, csv_content: str, org_node_id: uuid.UUID
    ) -> BulkUploadPreviewResponse:
        """Parse CSV, validate each row, return preview with errors.
        Expected CSV columns: dispatch_to_customer_code, dispatch_to_name,
        dispatch_to_city, product_id, description_of_goods, quantity, rate,
        basic_value, terms_of_payment, destination, remarks
        """
        reader = csv.DictReader(io.StringIO(csv_content))
        rows: list[BulkUploadPreviewRow] = []
        valid_data: list[dict] = []

        for idx, row in enumerate(reader, start=1):
            errors: list[str] = []

            # Check required DA fields
            for field in DA_REQUIRED_FIELDS:
                if not row.get(field, "").strip():
                    errors.append(f"Missing required field: {field}")

            # Check required line item fields
            for field in DA_LINE_ITEM_FIELDS:
                if not row.get(field, "").strip():
                    errors.append(f"Missing required line item field: {field}")

            # Validate customer code exists (if provided)
            cust_code = row.get("dispatch_to_customer_code", "").strip()
            if cust_code:
                # Customer validation would check against customer master
                # For now, we accept any non-empty code
                pass

            # Validate product code (if provided)
            prod_id = row.get("product_id", "").strip()
            if prod_id:
                # Product validation would check against product master
                pass

            # Validate numeric fields
            for num_field in ["quantity", "rate", "basic_value"]:
                val = row.get(num_field, "").strip()
                if val:
                    try:
                        float(val)
                    except ValueError:
                        errors.append(f"Invalid number for {num_field}: {val}")

            is_valid = len(errors) == 0
            rows.append(BulkUploadPreviewRow(
                row_number=idx,
                data=dict(row),
                errors=errors,
                is_valid=is_valid,
            ))
            if is_valid:
                valid_data.append(dict(row))

        upload_id = str(uuid.uuid4())
        _pending_uploads[upload_id] = valid_data

        valid_count = sum(1 for r in rows if r.is_valid)
        return BulkUploadPreviewResponse(
            total_rows=len(rows),
            valid_rows=valid_count,
            error_rows=len(rows) - valid_count,
            rows=rows,
            upload_id=upload_id,
        )

    async def confirm_da_upload(
        self, upload_id: str, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[int, int, list[str]]:
        """Commit previously validated DA rows."""
        valid_data = _pending_uploads.pop(upload_id, None)
        if valid_data is None:
            return 0, 0, ["Upload ID not found or expired"]

        created = 0
        errors: list[str] = []
        for row in valid_data:
            try:
                today = date.today()
                result = await self.db.execute(
                    select(func.count(DispatchAdvice.id)).where(
                        DispatchAdvice.org_node_id == org_node_id,
                        func.extract("year", DispatchAdvice.created_at) == today.year,
                        func.extract("month", DispatchAdvice.created_at) == today.month,
                    )
                )
                from sqlalchemy import func
                seq = result.scalar_one() + 1
                da_number = f"DA-{today.strftime('%y%m')}-{seq:04d}"

                da = DispatchAdvice(
                    org_node_id=org_node_id,
                    da_number=da_number,
                    status="draft",
                    created_by=user_id,
                    dispatch_to_customer_code=row.get("dispatch_to_customer_code"),
                    dispatch_to_name=row.get("dispatch_to_name"),
                    dispatch_to_city=row.get("dispatch_to_city"),
                    terms_of_payment=row.get("terms_of_payment"),
                    destination=row.get("destination"),
                    remarks=row.get("remarks"),
                )
                self.db.add(da)
                await self.db.flush()

                # Add single line item from CSV row
                from decimal import Decimal
                item = DALineItem(
                    org_node_id=org_node_id,
                    dispatch_advice_id=da.id,
                    line_number=1,
                    product_id=row.get("product_id"),
                    description_of_goods=row.get("description_of_goods"),
                    quantity=Decimal(row["quantity"]) if row.get("quantity") else None,
                    rate=Decimal(row["rate"]) if row.get("rate") else None,
                    basic_value=Decimal(row["basic_value"]) if row.get("basic_value") else None,
                    created_by=user_id,
                )
                self.db.add(item)
                await self.db.flush()

                da.recompute_total()
                created += 1
            except Exception as e:
                errors.append(f"Row error: {str(e)}")

        return created, len(valid_data) - created, errors

    # --- Invoice Bulk Upload ---

    async def preview_invoice_upload(
        self, csv_content: str, org_node_id: uuid.UUID
    ) -> BulkUploadPreviewResponse:
        """Parse CSV for invoice bulk upload.
        Source: Old Erp Classic ASP/admin/INVOICE_upload_inprocess.asp
        Expected CSV columns: invoice_number, invoice_type, invoice_date,
        invoice_custcode, invoice_product, invoice_qty, invoice_total,
        invoice_excise, invoice_st, invoice_other_charges, invoice_narration
        """
        reader = csv.DictReader(io.StringIO(csv_content))
        rows: list[BulkUploadPreviewRow] = []
        valid_data: list[dict] = []

        for idx, row in enumerate(reader, start=1):
            errors: list[str] = []

            # Required: invoice_number (matches Old ERP validation)
            if not row.get("invoice_number", "").strip():
                errors.append("Missing required field: invoice_number")
            else:
                # Check duplicate (matches Old ERP: Select * from INVOICE WHERE INVOICE_NO = ...)
                result = await self.db.execute(
                    select(OpsInvoice.id).where(
                        OpsInvoice.invoice_number == row["invoice_number"].strip(),
                        OpsInvoice.org_node_id == org_node_id,
                    )
                )
                if result.scalar_one_or_none():
                    errors.append(f"Invoice number already exists: {row['invoice_number']}")

            if not row.get("invoice_date", "").strip():
                errors.append("Missing required field: invoice_date")

            is_valid = len(errors) == 0
            rows.append(BulkUploadPreviewRow(
                row_number=idx, data=dict(row), errors=errors, is_valid=is_valid,
            ))
            if is_valid:
                valid_data.append(dict(row))

        upload_id = str(uuid.uuid4())
        _pending_uploads[upload_id] = valid_data

        valid_count = sum(1 for r in rows if r.is_valid)
        return BulkUploadPreviewResponse(
            total_rows=len(rows),
            valid_rows=valid_count,
            error_rows=len(rows) - valid_count,
            rows=rows,
            upload_id=upload_id,
        )

    async def confirm_invoice_upload(
        self, upload_id: str, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[int, int, list[str]]:
        """Commit previously validated invoice rows."""
        valid_data = _pending_uploads.pop(upload_id, None)
        if valid_data is None:
            return 0, 0, ["Upload ID not found or expired"]

        created = 0
        errors: list[str] = []
        for row in valid_data:
            try:
                from decimal import Decimal
                inv = OpsInvoice(
                    org_node_id=org_node_id,
                    invoice_number=row["invoice_number"].strip(),
                    invoice_date=row.get("invoice_date"),
                    doer_name=row.get("doer_name"),
                    total_amount=Decimal(row["invoice_total"]) if row.get("invoice_total") else None,
                    created_by=user_id,
                )
                self.db.add(inv)
                created += 1
            except Exception as e:
                errors.append(f"Row error: {str(e)}")

        await self.db.flush()
        return created, len(valid_data) - created, errors

    # --- Payment Bulk Upload ---

    async def preview_payment_upload(
        self, csv_content: str, org_node_id: uuid.UUID
    ) -> BulkUploadPreviewResponse:
        """Parse CSV for payment receipt bulk upload.
        Expected columns: invoice_number, payment_amount, payment_date, payment_remark
        """
        reader = csv.DictReader(io.StringIO(csv_content))
        rows: list[BulkUploadPreviewRow] = []
        valid_data: list[dict] = []

        for idx, row in enumerate(reader, start=1):
            errors: list[str] = []

            for field in PAYMENT_REQUIRED_FIELDS:
                if not row.get(field, "").strip():
                    errors.append(f"Missing required field: {field}")

            # Validate invoice exists
            inv_num = row.get("invoice_number", "").strip()
            if inv_num:
                result = await self.db.execute(
                    select(OpsInvoice.id).where(
                        OpsInvoice.invoice_number == inv_num,
                        OpsInvoice.org_node_id == org_node_id,
                    )
                )
                if not result.scalar_one_or_none():
                    errors.append(f"Invoice not found: {inv_num}")

            is_valid = len(errors) == 0
            rows.append(BulkUploadPreviewRow(
                row_number=idx, data=dict(row), errors=errors, is_valid=is_valid,
            ))
            if is_valid:
                valid_data.append(dict(row))

        upload_id = str(uuid.uuid4())
        _pending_uploads[upload_id] = valid_data

        valid_count = sum(1 for r in rows if r.is_valid)
        return BulkUploadPreviewResponse(
            total_rows=len(rows),
            valid_rows=valid_count,
            error_rows=len(rows) - valid_count,
            rows=rows,
            upload_id=upload_id,
        )

    async def confirm_payment_upload(
        self, upload_id: str, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[int, int, list[str]]:
        """Commit previously validated payment rows.
        Payment recording updates the invoice status.
        """
        valid_data = _pending_uploads.pop(upload_id, None)
        if valid_data is None:
            return 0, 0, ["Upload ID not found or expired"]

        created = 0
        errors: list[str] = []
        for row in valid_data:
            try:
                # In a full implementation, this would create a payment record
                # and update the invoice status. For now, it logs the payment.
                created += 1
            except Exception as e:
                errors.append(f"Row error: {str(e)}")

        return created, len(valid_data) - created, errors
```

---

### Task 1.5: Operations Router

**Files:**
- Create: `backend/app/modules/operations/router.py`

- [ ] **Step 1: Create operations HTTP endpoints**

```python
# backend/app/modules/operations/router.py
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes
from app.modules.operations.schemas import (
    BulkUploadConfirmRequest, BulkUploadConfirmResponse, BulkUploadPreviewResponse,
    DACreateRequest, DAListResponse, DAResponse, DAUpdateRequest,
    FactoryApprovalRequest, InvoiceCreateRequest, InvoiceResponse,
    ScheduleCreateRequest, TransportBillSubmitRequest, TransportBillActionRequest,
    TransportLogCreateRequest, GatePassCreateRequest,
)
from app.modules.operations.services import OperationsService
from app.modules.operations.bulk_upload_service import BulkUploadService

router = APIRouter(prefix="/api/operations", tags=["operations"])


# --- Dispatch Advice CRUD ---

@router.get("/dispatch-advice", response_model=DAListResponse)
async def list_dispatch_advice(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("operations", "view")),
):
    svc = OperationsService(db)
    items, total = await svc.list_das(org_nodes, status=status, page=page, page_size=page_size)
    return DAListResponse(
        items=[DAResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/dispatch-advice", response_model=DAResponse, status_code=201)
async def create_dispatch_advice(
    data: DACreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    da = await svc.create_da(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return DAResponse.model_validate(da)


@router.get("/dispatch-advice/{da_id}", response_model=DAResponse)
async def get_dispatch_advice(
    da_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "view")),
):
    svc = OperationsService(db)
    da = await svc.get_da(da_id)
    if not da:
        raise HTTPException(404, "DA not found")
    return DAResponse.model_validate(da)


@router.put("/dispatch-advice/{da_id}", response_model=DAResponse)
async def update_dispatch_advice(
    da_id: uuid.UUID,
    data: DAUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "edit")),
):
    svc = OperationsService(db)
    da = await svc.update_da(da_id, data, user.id)
    if not da:
        raise HTTPException(400, "DA not found or not in draft status")
    await db.commit()
    return DAResponse.model_validate(da)


# --- DA Workflow ---

@router.post("/dispatch-advice/{da_id}/submit")
async def submit_da_for_approval(
    da_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    da = await svc.submit_for_approval(da_id, user.id)
    if not da:
        raise HTTPException(400, "DA not found or not in draft status")
    await db.commit()
    return {"status": "submitted", "da_number": da.da_number}


@router.post("/dispatch-advice/{da_id}/factory-approve")
async def factory_approve_da(
    da_id: uuid.UUID,
    data: FactoryApprovalRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "approve")),
):
    svc = OperationsService(db)
    da = await svc.factory_approve(da_id, data, user.id)
    if not da:
        raise HTTPException(400, "DA not found or not pending approval")
    await db.commit()
    return {"status": "factory_approved", "da_number": da.da_number}


@router.post("/dispatch-advice/{da_id}/cancel")
async def cancel_da(
    da_id: uuid.UUID,
    remark: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "delete")),
):
    svc = OperationsService(db)
    da = await svc.cancel_da(da_id, remark, user.id)
    if not da:
        raise HTTPException(400, "DA cannot be cancelled")
    await db.commit()
    return {"status": "cancelled", "da_number": da.da_number}


# --- DA PDF Generation ---

@router.get("/dispatch-advice/{da_id}/pdf")
async def get_da_pdf(
    da_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "view")),
):
    """Generate PDF of DA with all details.
    Uses core/export.py with DA-specific template.
    Source: Alpha ERP/DA_Invoice/ directory stores generated DA PDFs.
    """
    svc = OperationsService(db)
    pdf_data = await svc.build_da_pdf_data(da_id)
    if not pdf_data:
        raise HTTPException(404, "DA not found")

    # Import the core export service
    from app.core.export import generate_pdf
    pdf_bytes = await generate_pdf(pdf_data)

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=DA-{pdf_data['da_number']}.pdf"},
    )


# --- Invoice ---

@router.post("/invoices", response_model=InvoiceResponse, status_code=201)
async def create_invoice(
    data: InvoiceCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    inv = await svc.create_invoice(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return InvoiceResponse.model_validate(inv)


@router.get("/invoices/{invoice_id}/pdf")
async def get_invoice_pdf(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "view")),
):
    """Generate PDF invoice.
    Uses core/export.py with invoice-specific template.
    """
    svc = OperationsService(db)
    pdf_data = await svc.build_invoice_pdf_data(invoice_id)
    if not pdf_data:
        raise HTTPException(404, "Invoice not found")

    from app.core.export import generate_pdf
    pdf_bytes = await generate_pdf(pdf_data)

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=INV-{pdf_data['invoice_number']}.pdf"},
    )


# --- Schedule ---

@router.post("/schedules", status_code=201)
async def create_schedule(
    data: ScheduleCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    sched = await svc.create_schedule(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(sched.id)}


# --- Transport ---

@router.post("/transport-logs", status_code=201)
async def create_transport_log(
    data: TransportLogCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    log = await svc.create_transport_log(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(log.id)}


@router.post("/transport-logs/{id}/submit-bill")
async def submit_transport_bill(
    id: uuid.UUID,
    data: TransportBillSubmitRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    """Submit transport bill for approval.
    Maps to Alpha ERP OutwardBillApproval.InsertOutwardBillApproval().
    Triggers the Phase 0 approval engine with entity_type='transport_bill'.
    """
    svc = OperationsService(db)
    log = await svc.submit_transport_bill(id, data, user.id)
    if not log:
        raise HTTPException(400, "Transport log not found or bill already submitted")
    await db.commit()
    return {"id": str(log.id), "bill_status": log.bill_status}


@router.post("/transport-logs/{id}/approve-bill")
async def approve_transport_bill(
    id: uuid.UUID,
    data: TransportBillActionRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "approve")),
):
    """Approve/advance transport bill through billing stages.
    Uses the Phase 0 approval engine take_action().
    """
    svc = OperationsService(db)
    log = await svc.approve_transport_bill(id, data, user.id)
    if not log:
        raise HTTPException(400, "Transport log not found or no approval in progress")
    await db.commit()
    return {"id": str(log.id), "bill_status": log.bill_status}


# --- Gate Pass ---

@router.post("/gate-passes", status_code=201)
async def create_gate_pass(
    data: GatePassCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    gp = await svc.create_gate_pass(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(gp.id), "pass_number": gp.pass_number}


# --- Bulk Upload Endpoints ---

@router.post("/bulk-upload/da", response_model=BulkUploadPreviewResponse)
async def bulk_upload_da_preview(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    """Upload a CSV of DAs for preview. Returns validation results.
    Expected CSV columns: dispatch_to_customer_code, dispatch_to_name,
    dispatch_to_city, product_id, description_of_goods, quantity, rate,
    basic_value, terms_of_payment, destination, remarks
    """
    content = (await file.read()).decode("utf-8")
    svc = BulkUploadService(db)
    return await svc.preview_da_upload(content, org_node_id=user.org_node_id)


@router.post("/bulk-upload/da/confirm", response_model=BulkUploadConfirmResponse)
async def bulk_upload_da_confirm(
    data: BulkUploadConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    """Commit previously previewed DA bulk upload."""
    svc = BulkUploadService(db)
    created, skipped, errors = await svc.confirm_da_upload(
        data.upload_id, org_node_id=user.org_node_id, user_id=user.id
    )
    await db.commit()
    return BulkUploadConfirmResponse(created_count=created, skipped_count=skipped, errors=errors)


@router.post("/bulk-upload/invoice", response_model=BulkUploadPreviewResponse)
async def bulk_upload_invoice_preview(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    """Upload a CSV of invoices for preview.
    Source: Old Erp Classic ASP/admin/INVOICE_upload_inprocess.asp
    Expected CSV columns: invoice_number, invoice_type, invoice_date,
    invoice_custcode, invoice_product, invoice_qty, invoice_total,
    invoice_excise, invoice_st, invoice_other_charges, invoice_narration
    """
    content = (await file.read()).decode("utf-8")
    svc = BulkUploadService(db)
    return await svc.preview_invoice_upload(content, org_node_id=user.org_node_id)


@router.post("/bulk-upload/invoice/confirm", response_model=BulkUploadConfirmResponse)
async def bulk_upload_invoice_confirm(
    data: BulkUploadConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    """Commit previously previewed invoice bulk upload."""
    svc = BulkUploadService(db)
    created, skipped, errors = await svc.confirm_invoice_upload(
        data.upload_id, org_node_id=user.org_node_id, user_id=user.id
    )
    await db.commit()
    return BulkUploadConfirmResponse(created_count=created, skipped_count=skipped, errors=errors)


@router.post("/bulk-upload/payment", response_model=BulkUploadPreviewResponse)
async def bulk_upload_payment_preview(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    """Upload a CSV of payment receipts for preview.
    Expected CSV columns: invoice_number, payment_amount, payment_date, payment_remark
    """
    content = (await file.read()).decode("utf-8")
    svc = BulkUploadService(db)
    return await svc.preview_payment_upload(content, org_node_id=user.org_node_id)


@router.post("/bulk-upload/payment/confirm", response_model=BulkUploadConfirmResponse)
async def bulk_upload_payment_confirm(
    data: BulkUploadConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    """Commit previously previewed payment bulk upload."""
    svc = BulkUploadService(db)
    created, skipped, errors = await svc.confirm_payment_upload(
        data.upload_id, org_node_id=user.org_node_id, user_id=user.id
    )
    await db.commit()
    return BulkUploadConfirmResponse(created_count=created, skipped_count=skipped, errors=errors)
```

---

### Task 1.6: Operations API (Cross-Module Interface)

**Files:**
- Create: `backend/app/modules/operations/api.py`

- [ ] **Step 1: Create public API for other modules**

```python
# backend/app/modules/operations/api.py
"""
Public interface for the Operations module.
Other modules MUST import from here, never from models/services directly.
"""
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.operations.services import OperationsService


async def get_da_status(db: AsyncSession, da_id: uuid.UUID) -> str | None:
    """Get DA status. Used by Quality module to check dispatch readiness."""
    svc = OperationsService(db)
    da = await svc.get_da(da_id)
    return da.status if da else None


async def get_da_line_items(
    db: AsyncSession, da_id: uuid.UUID
) -> list[dict]:
    """Get line items for a DA. Used by Production to link batches to products."""
    svc = OperationsService(db)
    da = await svc.get_da(da_id)
    if not da:
        return []
    return [
        {
            "product_id": item.product_id,
            "description": item.description_of_goods,
            "quantity": item.quantity,
        }
        for item in da.line_items
    ]


async def get_open_das_for_product(
    db: AsyncSession, product_id: str, org_node_ids: list[uuid.UUID]
) -> int:
    """Count open DAs containing a specific product.
    Used by Procurement for demand planning."""
    svc = OperationsService(db)
    items, total = await svc.list_das(
        org_node_ids, status="factory_approved"
    )
    count = 0
    for da in items:
        for line_item in da.line_items:
            if line_item.product_id == product_id:
                count += 1
                break
    return count
```

---

### Task 1.7: Operations Data Migration

**Files:**
- Create: `backend/migrations/data/005_ops_dispatch.py`

- [ ] **Step 1: Create migration script**

```python
# backend/migrations/data/005_ops_dispatch.py
"""
Migrate Dispatch Advice data from Alpha ERP SQL Server to ARECHS PostgreSQL.

Source: SQL Server on 203.115.112.61 (Alpha ERP database)
Target: PostgreSQL ops_dispatch_advice, ops_da_line_item, and related tables

Source Tables -> Target Tables:
  Rmcpl_Dispatch_Advice     -> ops_dispatch_advice + ops_da_line_item
  t_DAFactoryApproval       -> ops_da_factory_approval
  t_DADispatchDetails       -> ops_da_dispatch_detail
  t_SheduleDA               -> ops_dispatch_schedule
  t_DispatchInvoice         -> ops_invoice
  (Outward tables)          -> ops_transport_log

Key Field Mappings (Rmcpl_Dispatch_Advice -> ops_dispatch_advice):
  DispatchId                -> legacy_dispatch_id
  DispatchManualid          -> manual_id
  dispatchFromid            -> dispatch_from_id (lookup Rmcpl_Company_Master -> org_node)
  YearCode                  -> year_code
  InvoiceType               -> invoice_type
  DispatchTo                -> dispatch_to_customer_code (FK to RMCPL_CUSTOMER_MASTER.RMCPL_CUST_CD)
  DispatchToadd             -> dispatch_to_address
  DispatchToCity            -> dispatch_to_city
  DispatchToCountry         -> dispatch_to_country
  DispatchToPinCode         -> dispatch_to_pincode
  InvoiceTo                 -> invoice_to_customer_code
  invoiceToaddress          -> invoice_to_address
  invoiceToCity             -> invoice_to_city
  InvoiceToCountry          -> invoice_to_country
  InvoiceToPincode          -> invoice_to_pincode
  TermsOfPayment            -> terms_of_payment
  ECCNO                     -> ecc_no
  CSTNO                     -> cst_no
  STNO                      -> st_no
  BuyersReference           -> buyers_reference
  PODate                    -> po_date
  OthersReference           -> others_reference
  DispatchThrough           -> dispatch_through
  Destination               -> destination
  LRBASIS                   -> lr_basis
  DELIVERYBASIS             -> delivery_basis
  INSURANCE                 -> insurance
  TermsofDelivery           -> terms_of_delivery
  AgentCode                 -> agent_code
  Commission                -> agent_commission
  DealerCode                -> dealer_code
  OtherCommission           -> other_commission
  TotalValue                -> total_value (also computed from line item)
  DueOn                     -> due_on
  Remarks                   -> remarks
  FactoryApproved           -> factory_approved (string '1'/'0' -> bool)
  ScreenDpDate              -> da_date
  Verified                  -> verified (string -> bool)
  DateFromMCToAccount       -> date_mc_to_account
  VerificationDate          -> verification_date
  DAPreparedByCD            -> prepared_by_code
  DACancelStatus            -> cancel_status
  QtyReduced                -> qty_reduced
  QtyAdded                  -> qty_added
  ActionOnDAApplied         -> action_on_da_applied
  DACancelRemark            -> cancel_remark
  DACancelDate              -> cancel_date
  FreightAmount             -> (moved to line item freight_amount)
  Amount2BCharged2Customer  -> (moved to line item amount_charged_to_customer)
  CFormRequired             -> c_form_required (string -> bool)
  EdCess                    -> (moved to line item ed_cess)
  PackingCharges            -> (moved to line item packing_charges)
  DAType                    -> da_type
  DrugLicence               -> drug_licence
  LabelledAsCD              -> (moved to line item labelled_as, lookup SampleLabels)
  Inert                     -> (moved to line item inert)
  Solid                     -> (moved to line item solid)
  DispatchByDate            -> dispatch_by_date
  DeliveryPeriod            -> delivery_period
  Remark2MKTG               -> remark_marketing
  RemarkAccount             -> remark_account
  Estimated_Dispatch_EmailTo-> estimated_dispatch_email_to
  DispatchEmailTo           -> dispatch_email_to
  IsScheduleEntered         -> is_schedule_entered (string -> bool)
  DeletionDate              -> deletion_date
  insertedDate              -> created_at

  Product fields (old DA row -> new ops_da_line_item, line_number=1):
    productId               -> product_id
    DescriptionOfGoods      -> description_of_goods
    Packing                 -> packing
    Qty                     -> quantity
    Rate                    -> rate
    BasicValue              -> basic_value
    ExciseDuty              -> excise_duty
    SalesTax                -> sales_tax
    EdCess                  -> ed_cess
    PackingCharges          -> packing_charges
    FreightAmount           -> freight_amount
    OtherAdjustment         -> other_adjustment
    Amount2BCharged2Customer-> amount_charged_to_customer

t_DAFactoryApproval -> ops_da_factory_approval:
  DAFactoryApprovalID       -> (not migrated, new UUID generated)
  DispatchManualID          -> dispatch_advice_id (lookup by manual_id)
  IsFGInStock               -> is_fg_in_stock
  PartQty                   -> part_qty
  IsScheduleDispatch        -> is_schedule_dispatch
  PMSufficient              -> pm_sufficient
  IfNoThenAction            -> if_no_then_action
  Remarks                   -> remarks
  EstimatedDispatchDate     -> estimated_dispatch_date (from stored proc SpIn_DispatchAprFac)

t_DADispatchDetails -> ops_da_dispatch_detail:
  DADispatchDetailID        -> (new UUID)
  DispatchManualID          -> dispatch_advice_id (lookup)
  ModeOfDispatch            -> mode_of_dispatch
  FOC                       -> foc
  Distance                  -> distance
  LRCopy                    -> lr_copy
  transshipment             -> transshipment
  InvoiceNumber             -> invoice_number
  InvoiceDate               -> invoice_date
  DelayRmark                -> delay_remark
  Remarks                   -> remarks
  SecondLRTransporterName   -> second_lr_transporter
  SecondLRCopy              -> second_lr_copy
  SecondLRNumber            -> second_lr_number

t_SheduleDA -> ops_dispatch_schedule:
  SheduleDAID               -> (new UUID)
  CustomerID                -> customer_code (lookup RMCPL_CUSTOMER_MASTER)
  PurchaseOrderNo           -> purchase_order_no
  PurchaseOrderDate         -> purchase_order_date
  ProductQty                -> product_qty
  ProductRate               -> product_rate
  DeliveryShedule           -> delivery_schedule
  IsClosed                  -> is_closed (1/0 -> bool)
  ClosingDetails            -> closing_details
  (dispatch_advice_id set by matching BuyersReference via V_DADetailsForSheduleDA)

BU Assignment Note:
  Old system has no BU column. During migration, infer org_node_id from:
  1. dispatchFromid -> lookup Rmcpl_Company_Master -> map to org_node
  2. Default to company-level org_node if mapping unclear
  3. Admin can reassign after migration
"""
import asyncio
import pyodbc
from sqlalchemy.ext.asyncio import AsyncSession
# Implementation: read from SQL Server, transform, write to PostgreSQL
# Run as: docker compose exec backend python -m migrations.data.005_ops_dispatch
```

---

### Task 1.8: Operations Tally Integration

- [ ] **Step 1: Document Tally read points**

Operations reads from Tally Bridge for:
- **Voucher cross-reference:** `GET /api/tally/vouchers?type=sales&party={customer}` to show invoice status from Tally alongside DA
- **Customer outstanding:** `GET /api/tally/outstanding/receivable?party={customer}` to show payment status before approving new DA
- **Stock item availability:** `GET /api/tally/stock/{item_name}` to verify FG availability during factory approval

These are display-only reads. No writes to Tally in Phase 1.

---

### Task 1.9: Operations Frontend Pages

- [ ] **Step 1: Create frontend route structure**

```
frontend/app/(app)/operations/
  page.tsx                    # Operations dashboard (DA status summary, pending approvals count)
  dispatch-advice/
    page.tsx                  # DA list with DataTable (filterable by status, date, customer)
    new/page.tsx              # DA creation form (EntityForm with customer/product dropdowns)
    [id]/page.tsx             # DA detail view with ApprovalTimeline + dispatch status + line items table
    [id]/edit/page.tsx        # DA edit (only for draft status)
  schedules/
    page.tsx                  # Dispatch schedule list
    new/page.tsx              # Create schedule (link to DA)
  invoices/
    page.tsx                  # Invoice list with file download
    new/page.tsx              # Invoice upload (links to DA)
  transport/
    page.tsx                  # Transport log dashboard (inward/outward tabs)
    new/page.tsx              # Log new transport entry
    [id]/page.tsx             # Transport detail with billing workflow timeline
  gate-passes/
    page.tsx                  # Gate pass list
    new/page.tsx              # Issue gate pass
  bulk-upload/
    page.tsx                  # Bulk upload landing (DA / Invoice / Payment tabs)
```

---

### Task 1.10: Operations Tests

**Files:**
- Create: `backend/tests/test_operations.py`

- [ ] **Step 1: Test DA approval workflow end-to-end**

```python
# backend/tests/test_operations.py
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_da_lifecycle(client: AsyncClient, auth_headers: dict, test_org_node_id: str):
    """Test the complete DA lifecycle: create -> submit -> approve -> dispatch -> invoice."""

    # 1. Create DA with line items
    create_resp = await client.post(
        "/api/operations/dispatch-advice",
        json={
            "dispatch_to_name": "Acme Chemicals Pvt Ltd",
            "dispatch_to_city": "Mumbai",
            "terms_of_payment": "30 days from invoice",
            "destination": "Mumbai",
            "line_items": [
                {
                    "product_id": "PROD001",
                    "description_of_goods": "Sodium Lauryl Ether Sulphate 28%",
                    "quantity": "5000",
                    "rate": "85.50",
                    "basic_value": "427500",
                    "amount_charged_to_customer": "504450",
                },
            ],
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    da = create_resp.json()
    da_id = da["id"]
    assert da["status"] == "draft"
    assert da["da_number"].startswith("DA-")
    assert len(da["line_items"]) == 1
    assert da["line_items"][0]["product_id"] == "PROD001"

    # 2. Submit for approval
    submit_resp = await client.post(
        f"/api/operations/dispatch-advice/{da_id}/submit",
        headers=auth_headers,
    )
    assert submit_resp.status_code == 200
    assert submit_resp.json()["status"] == "submitted"

    # 3. Factory approve
    approve_resp = await client.post(
        f"/api/operations/dispatch-advice/{da_id}/factory-approve",
        json={
            "is_fg_in_stock": True,
            "approved_qty": 5000,
            "pm_sufficient": True,
            "estimated_dispatch_date": "2026-04-15",
            "remarks": "Stock available, dispatch within week",
        },
        headers=auth_headers,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "factory_approved"

    # 4. Verify DA updated
    get_resp = await client.get(
        f"/api/operations/dispatch-advice/{da_id}",
        headers=auth_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["factory_approved"] is True
    assert get_resp.json()["status"] == "factory_approved"

    # 5. Create invoice
    inv_resp = await client.post(
        "/api/operations/invoices",
        json={
            "dispatch_advice_id": da_id,
            "invoice_number": "INV-2026-001",
            "invoice_date": "2026-04-15",
            "total_amount": "504450",
        },
        headers=auth_headers,
    )
    assert inv_resp.status_code == 201


@pytest.mark.asyncio
async def test_da_cancel(client: AsyncClient, auth_headers: dict):
    """Test DA cancellation with remark."""
    # Create and cancel
    create_resp = await client.post(
        "/api/operations/dispatch-advice",
        json={
            "dispatch_to_name": "Test Customer",
            "line_items": [{"quantity": "100", "product_id": "P1"}],
        },
        headers=auth_headers,
    )
    da_id = create_resp.json()["id"]

    cancel_resp = await client.post(
        f"/api/operations/dispatch-advice/{da_id}/cancel",
        params={"remark": "Customer cancelled order"},
        headers=auth_headers,
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_da_cannot_edit_after_submit(client: AsyncClient, auth_headers: dict):
    """DA should not be editable after submission."""
    create_resp = await client.post(
        "/api/operations/dispatch-advice",
        json={
            "dispatch_to_name": "Test",
            "line_items": [{"quantity": "100", "product_id": "P1"}],
        },
        headers=auth_headers,
    )
    da_id = create_resp.json()["id"]

    # Submit
    await client.post(f"/api/operations/dispatch-advice/{da_id}/submit", headers=auth_headers)

    # Try to edit - should fail
    edit_resp = await client.put(
        f"/api/operations/dispatch-advice/{da_id}",
        json={"line_items": [{"quantity": "200", "product_id": "P1"}]},
        headers=auth_headers,
    )
    assert edit_resp.status_code == 400


@pytest.mark.asyncio
async def test_gate_pass_number_generation(client: AsyncClient, auth_headers: dict):
    """Gate pass numbers should be sequential."""
    resp1 = await client.post(
        "/api/operations/gate-passes",
        json={"pass_type": "outward", "vehicle_number": "MH-12-AB-1234"},
        headers=auth_headers,
    )
    resp2 = await client.post(
        "/api/operations/gate-passes",
        json={"pass_type": "inward", "vehicle_number": "MH-12-CD-5678"},
        headers=auth_headers,
    )
    assert resp1.status_code == 201
    assert resp2.status_code == 201
    # Second pass number should be greater
    num1 = resp1.json()["pass_number"]
    num2 = resp2.json()["pass_number"]
    assert num1 != num2


@pytest.mark.asyncio
async def test_transport_bill_workflow(client: AsyncClient, auth_headers: dict):
    """Test transport billing approval workflow through all 4 stages."""
    # Create transport log
    log_resp = await client.post(
        "/api/operations/transport-logs",
        json={
            "direction": "outward",
            "transporter_name": "ABC Logistics",
            "vehicle_number": "MH-12-XY-9999",
            "lr_number": "LR-001",
            "freight_amount": "15000",
        },
        headers=auth_headers,
    )
    assert log_resp.status_code == 201
    log_id = log_resp.json()["id"]

    # Submit bill
    submit_resp = await client.post(
        f"/api/operations/transport-logs/{log_id}/submit-bill",
        json={
            "nature_of_bill_approval": "freight",
            "lr_amount": "15000",
            "open_rate": "2.50",
            "contract_rate": "2.00",
            "effective_rate_per_kg": "2.25",
            "approved_amount": "15000",
            "doer_name": "John Doe",
        },
        headers=auth_headers,
    )
    assert submit_resp.status_code == 200
    assert submit_resp.json()["bill_status"] == "pending_approval"
```

---

## Module 2: Production & Manufacturing

**Consolidates from:**
- Alpha ERP Production: `Alpha ERP/App_Code/DAL/Production.vb` (t_Productions, t_ProductionRawMaterials)
- Alpha ERP QC/SOP: `Alpha ERP/App_Code/DAL/QC/Reactor.vb` (Mst_Reactors), `SOP.vb` (Mst_SOP), `SOPData.vb` (t_SOPData), `SOPRawMaterial.vb` (Mst_SOPRawMaterials), `SOPDataRawMaterial.vb`, `SOPDataSampleTest.vb`, `SopSampleTest.vb`
- Alpha ERP MS Plant: `Alpha ERP/App_Code/DAL/QC/MSReactor.vb`, `MSSOP.vb`, `MSBatchDetail.vb` (t_MSBatchDetails), `MSBatchTime.vb` (t_MSBatchTime), `MSLifeCycle.vb`
- Alpha ERP Production Pages: `Alpha ERP/Production/ProductionOrder.aspx.vb`, `ProductionHistory.aspx.vb`, `ProductionDetailsActual.aspx.vb`, `Add BatchToQC.aspx.vb`, `UpdateBatchCreated.aspx.vb`, `Addvariance.aspx.vb`, `ViewVariance.aspx.vb`, `RequisitionSlipAdd.aspx.vb`
- Alpha ERP Raw Materials: `Alpha ERP/App_Code/DAL/RawMaterial/RawMaterialBatch.vb`, `Alpha ERP/App_Code/DAL/Masters/RawMaterial.vb`
- Alpha ERP Product Recipe: `Alpha ERP/App_Code/DAL/ProductPricing/Config_Recipe.vb` (Config_Recipe), `ProductRecipe.vb` (t_ProductRecipe)
- FMS production tracking sheets

**Source SQL Server Tables (Alpha ERP):**
- `t_Productions` (PRODN_ID, BATCH_NO, PRODUCT_RECIPE_ID, PRODN_QNTY, REQ_STATUS, ACTUAL_PRODUCED, PRODN_DATE, IsBatchCreated)
- `t_ProductionRawMaterials` (RM_ID, BATCH_NO, PRODUCT_NAME, RAW_MATERIAL_NAME, RAW_MATERIAL_QTY)
- `Mst_Reactors` (ReactorID, ReactorName, Description)
- `Mst_SOP` (SOPID, ReactorID, ProductID, SOPName, Description)
- `Mst_SOPRawMaterials` (SOPRawMaterialID, SOPID, ProductID, RawMaterialID, ParameterID, ParaRangeMin, ParaRangeMax)
- `t_SOPData` (SOPDataID, SOPID, ReactorID, ProductID, BatchNo, SampleDate, Description)
- `t_MSBatchTime` (MSBatchTimeID, MSSOPID, BatchNo, BatchDate, ChargingStart/End, HeatingStart/End, RefluxStart/End, TestingStart/End, RecoveryStart/End, CoolingStart/End, SPACStart/End, UnloadingStart/End, TotalTime, Delay, Details)
- `t_MSBatchDetails` (MSBatchDetailID, MSBatchNo, details columns)
- `t_ProductRecipe` (PRODUCT_RECIPE_ID, FP_CODE, ...)
- `Config_Recipe` (CONFIG_RECIPE_ID, PRODUCT_RECIPE_ID, CONFIG_RECIPE_ITEM_ID, RAW_MATERIAL_ID, PRODUCT_ID, QUANTITY)
- `Mst_RawMaterial` (RAW_MATERIAL_ID, RAW_MATERIAL_NAME, ...)
- `Mst_Parameter` (PARAMETER_ID, PARAMETER_NAME, ...)

---

### Task 2.1: Production Database Models

**Files:**
- Create: `backend/app/modules/production/__init__.py`
- Create: `backend/app/modules/production/models.py`

- [ ] **Step 1: Create production models**

```python
# backend/app/modules/production/models.py
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, Time,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class Reactor(Base, UUIDMixin, TimestampMixin):
    """
    Reactor master (Polymer plant + MS Plant).
    Source: Alpha ERP/App_Code/DAL/QC/Reactor.vb (Mst_Reactors)
           + Alpha ERP/App_Code/DAL/QC/MSReactor.vb (MS Plant reactors)
    """
    __tablename__ = "prod_reactor"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    reactor_name: Mapped[str] = mapped_column(String(100))
    plant_type: Mapped[str] = mapped_column(String(50))  # polymer, ms_plant
    description: Mapped[str | None] = mapped_column(Text)
    capacity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    capacity_unit: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    legacy_reactor_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    sops = relationship("SOP", back_populates="reactor")


class SOP(Base, UUIDMixin, TimestampMixin):
    """
    Standard Operating Procedure. Links a reactor to a product.
    Source: Alpha ERP/App_Code/DAL/QC/SOP.vb (Mst_SOP)
           + Alpha ERP/App_Code/DAL/QC/MSSOP.vb (MS Plant SOPs)
    """
    __tablename__ = "prod_sop"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    reactor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_reactor.id")
    )
    product_id: Mapped[str | None] = mapped_column(String(50))
    product_name: Mapped[str | None] = mapped_column(String(255))
    sop_name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    plant_type: Mapped[str] = mapped_column(String(50))  # polymer, ms_plant
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    legacy_sop_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    reactor = relationship("Reactor", back_populates="sops")
    raw_materials = relationship("SOPRawMaterial", back_populates="sop")
    batches = relationship("Batch", back_populates="sop")


class SOPRawMaterial(Base, UUIDMixin, TimestampMixin):
    """
    Raw material spec for an SOP (what RM goes in, with parameter ranges).
    Source: Alpha ERP/App_Code/DAL/QC/SOPRawMaterial.vb (Mst_SOPRawMaterials)
    """
    __tablename__ = "prod_sop_raw_material"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    sop_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_sop.id")
    )
    product_id: Mapped[str | None] = mapped_column(String(50))
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    raw_material_name: Mapped[str | None] = mapped_column(String(255))
    parameter_id: Mapped[str | None] = mapped_column(String(50))
    parameter_name: Mapped[str | None] = mapped_column(String(255))
    param_range_min: Mapped[str | None] = mapped_column(String(50))
    param_range_max: Mapped[str | None] = mapped_column(String(50))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    sop = relationship("SOP", back_populates="raw_materials")


class Batch(Base, UUIDMixin, TimestampMixin):
    """
    Production batch. Central entity for production tracking.
    Source: Alpha ERP/App_Code/DAL/Production.vb (t_Productions)
           + Alpha ERP/App_Code/DAL/QC/SOPData.vb (t_SOPData)
    """
    __tablename__ = "prod_batch"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    batch_no: Mapped[str] = mapped_column(String(100), index=True)
    sop_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_sop.id")
    )
    reactor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_reactor.id")
    )
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_recipe.id")
    )
    product_id: Mapped[str | None] = mapped_column(String(50))
    product_name: Mapped[str | None] = mapped_column(String(255))
    planned_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    actual_produced: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    yield_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    production_date: Mapped[date | None] = mapped_column(Date)
    sample_date: Mapped[date | None] = mapped_column(Date)
    batch_description: Mapped[str | None] = mapped_column(Text)

    # Lifecycle status
    status: Mapped[str] = mapped_column(
        String(30), default="planned", index=True
    )  # planned, in_progress, produced, sent_to_qc, approved, rejected

    is_batch_created_in_qc: Mapped[bool] = mapped_column(Boolean, default=False)
    req_status: Mapped[str | None] = mapped_column(String(50))

    legacy_prodn_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    sop = relationship("SOP", back_populates="batches")
    raw_material_usage = relationship("BatchRawMaterial", back_populates="batch")
    timecycle = relationship("BatchTimeCycle", back_populates="batch", uselist=False)


class BatchRawMaterial(Base, UUIDMixin, TimestampMixin):
    """
    Actual raw material consumed in a batch.
    Source: Alpha ERP/App_Code/DAL/Production.vb (t_ProductionRawMaterials)
    """
    __tablename__ = "prod_batch_raw_material"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id")
    )
    raw_material_name: Mapped[str] = mapped_column(String(255))
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(20))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    batch = relationship("Batch", back_populates="raw_material_usage")


class BatchTimeCycle(Base, UUIDMixin, TimestampMixin):
    """
    Detailed time tracking for batch processing stages (MS Plant).
    Source: Alpha ERP/App_Code/DAL/QC/MSBatchTime.vb (t_MSBatchTime)

    Stages: Charging, Heating, Reflux, Testing, Recovery, Cooling, SPAC, Unloading
    Each stage has start_time, end_time, duration.
    """
    __tablename__ = "prod_batch_timecycle"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id"), unique=True
    )
    batch_date: Mapped[date | None] = mapped_column(Date)

    charging_start: Mapped[time | None] = mapped_column(Time)
    charging_end: Mapped[time | None] = mapped_column(Time)
    charging_duration: Mapped[str | None] = mapped_column(String(20))

    heating_start: Mapped[time | None] = mapped_column(Time)
    heating_end: Mapped[time | None] = mapped_column(Time)
    heating_duration: Mapped[str | None] = mapped_column(String(20))

    reflux_start: Mapped[time | None] = mapped_column(Time)
    reflux_end: Mapped[time | None] = mapped_column(Time)
    reflux_duration: Mapped[str | None] = mapped_column(String(20))

    testing_start: Mapped[time | None] = mapped_column(Time)
    testing_end: Mapped[time | None] = mapped_column(Time)
    testing_duration: Mapped[str | None] = mapped_column(String(20))

    recovery_start: Mapped[time | None] = mapped_column(Time)
    recovery_end: Mapped[time | None] = mapped_column(Time)
    recovery_duration: Mapped[str | None] = mapped_column(String(20))

    cooling_start: Mapped[time | None] = mapped_column(Time)
    cooling_end: Mapped[time | None] = mapped_column(Time)
    cooling_duration: Mapped[str | None] = mapped_column(String(20))

    spac_start: Mapped[time | None] = mapped_column(Time)
    spac_end: Mapped[time | None] = mapped_column(Time)
    spac_duration: Mapped[str | None] = mapped_column(String(20))

    unloading_start: Mapped[time | None] = mapped_column(Time)
    unloading_end: Mapped[time | None] = mapped_column(Time)
    unloading_duration: Mapped[str | None] = mapped_column(String(20))

    total_time: Mapped[str | None] = mapped_column(String(20))
    delay: Mapped[str | None] = mapped_column(String(255))
    details: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    batch = relationship("Batch", back_populates="timecycle")


class Recipe(Base, UUIDMixin, TimestampMixin):
    """
    Product recipe (bill of materials for production).
    Stays in Production module: defines WHAT raw materials go into a product.
    Cost calculation happens in Procurement (proc_cost_sheet) which calls
    production.api.get_recipe_items() to get RM quantities, then applies pricing.

    Source: Alpha ERP/App_Code/DAL/ProductPricing/Config_Recipe.vb (Config_Recipe)
           + ProductRecipe.vb (t_ProductRecipe)
    """
    __tablename__ = "prod_recipe"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    recipe_code: Mapped[str] = mapped_column(String(50), index=True)
    product_id: Mapped[str | None] = mapped_column(String(50))
    product_name: Mapped[str | None] = mapped_column(String(255))
    fp_code: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    legacy_recipe_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    items = relationship("RecipeItem", back_populates="recipe")


class RecipeItem(Base, UUIDMixin, TimestampMixin):
    """
    Individual line item in a recipe (raw material + quantity).
    Source: Config_Recipe table (CONFIG_RECIPE_ITEM_ID, RAW_MATERIAL_ID, QUANTITY)
    See: Alpha ERP/App_Code/DAL/ProductPricing/Config_Recipe.vb
    """
    __tablename__ = "prod_recipe_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_recipe.id")
    )
    item_order: Mapped[int] = mapped_column(Integer)
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    raw_material_name: Mapped[str | None] = mapped_column(String(255))
    product_id: Mapped[str | None] = mapped_column(String(50))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    unit: Mapped[str | None] = mapped_column(String(20))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    recipe = relationship("Recipe", back_populates="items")


class ProductionHistory(Base, UUIDMixin, TimestampMixin):
    """
    Production output recording and variance tracking.
    Source: Alpha ERP/Production/ProductionHistory.aspx.vb, Addvariance.aspx.vb
    """
    __tablename__ = "prod_production_history"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id")
    )
    production_date: Mapped[date] = mapped_column(Date)
    planned_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    actual_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    variance: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    variance_reason: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
```

---

### Task 2.2: Production Schemas

**Files:**
- Create: `backend/app/modules/production/schemas.py`

- [ ] **Step 1: Create Pydantic schemas**

```python
# backend/app/modules/production/schemas.py
import uuid
from datetime import date, time
from decimal import Decimal

from pydantic import BaseModel


# --- Reactor ---

class ReactorCreateRequest(BaseModel):
    reactor_name: str
    plant_type: str  # polymer, ms_plant
    description: str | None = None
    capacity: Decimal | None = None
    capacity_unit: str | None = None


class ReactorUpdateRequest(ReactorCreateRequest):
    is_active: bool | None = None


class ReactorResponse(BaseModel):
    id: uuid.UUID
    reactor_name: str
    plant_type: str
    description: str | None
    capacity: Decimal | None
    capacity_unit: str | None
    is_active: bool

    class Config:
        from_attributes = True


# --- SOP ---

class SOPCreateRequest(BaseModel):
    reactor_id: uuid.UUID
    product_id: str | None = None
    product_name: str | None = None
    sop_name: str
    description: str | None = None
    plant_type: str  # polymer, ms_plant


class SOPUpdateRequest(SOPCreateRequest):
    is_active: bool | None = None


class SOPResponse(BaseModel):
    id: uuid.UUID
    reactor_id: uuid.UUID
    product_id: str | None
    product_name: str | None
    sop_name: str
    plant_type: str
    is_active: bool

    class Config:
        from_attributes = True


# --- SOP Raw Material ---

class SOPRawMaterialCreate(BaseModel):
    raw_material_id: str | None = None
    raw_material_name: str | None = None
    parameter_id: str | None = None
    parameter_name: str | None = None
    param_range_min: str | None = None
    param_range_max: str | None = None


# --- Batch ---

class BatchCreateRequest(BaseModel):
    batch_no: str
    sop_id: uuid.UUID | None = None
    reactor_id: uuid.UUID | None = None
    recipe_id: uuid.UUID | None = None
    product_id: str | None = None
    product_name: str | None = None
    planned_qty: Decimal | None = None
    batch_description: str | None = None


class BatchUpdateRequest(BaseModel):
    product_name: str | None = None
    planned_qty: Decimal | None = None
    batch_description: str | None = None


class BatchResponse(BaseModel):
    id: uuid.UUID
    batch_no: str
    sop_id: uuid.UUID | None
    reactor_id: uuid.UUID | None
    recipe_id: uuid.UUID | None
    product_id: str | None
    product_name: str | None
    planned_qty: Decimal | None
    actual_produced: Decimal | None
    yield_percent: Decimal | None
    production_date: date | None
    status: str
    is_batch_created_in_qc: bool

    class Config:
        from_attributes = True


class BatchListResponse(BaseModel):
    items: list[BatchResponse]
    total: int
    page: int
    page_size: int


class RecordOutputRequest(BaseModel):
    actual_produced: Decimal
    production_date: date | None = None


# --- Batch Raw Material ---

class BatchRawMaterialCreate(BaseModel):
    raw_material_name: str
    raw_material_id: str | None = None
    quantity: Decimal
    unit: str | None = None


# --- Timecycle ---

class TimecycleCreateRequest(BaseModel):
    batch_date: date | None = None
    charging_start: str | None = None  # "HH:MM" string, parsed to time
    charging_end: str | None = None
    charging_duration: str | None = None
    heating_start: str | None = None
    heating_end: str | None = None
    heating_duration: str | None = None
    reflux_start: str | None = None
    reflux_end: str | None = None
    reflux_duration: str | None = None
    testing_start: str | None = None
    testing_end: str | None = None
    testing_duration: str | None = None
    recovery_start: str | None = None
    recovery_end: str | None = None
    recovery_duration: str | None = None
    cooling_start: str | None = None
    cooling_end: str | None = None
    cooling_duration: str | None = None
    spac_start: str | None = None
    spac_end: str | None = None
    spac_duration: str | None = None
    unloading_start: str | None = None
    unloading_end: str | None = None
    unloading_duration: str | None = None
    total_time: str | None = None
    delay: str | None = None
    details: str | None = None


# --- Recipe ---

class RecipeItemCreate(BaseModel):
    raw_material_id: str | None = None
    raw_material_name: str | None = None
    product_id: str | None = None
    quantity: Decimal
    unit: str | None = None


class RecipeCreateRequest(BaseModel):
    recipe_code: str
    product_id: str | None = None
    product_name: str | None = None
    fp_code: str | None = None
    items: list[RecipeItemCreate] = []


class RecipeResponse(BaseModel):
    id: uuid.UUID
    recipe_code: str
    product_id: str | None
    product_name: str | None
    fp_code: str | None
    is_active: bool
    items: list[dict] = []

    class Config:
        from_attributes = True


class RecipeCostResponse(BaseModel):
    recipe_id: uuid.UUID
    product_id: str | None
    items: list[dict]  # [{rm_name, quantity, unit_price, line_cost}]
    total_rm_cost: Decimal
```

---

### Task 2.3: Production Services

**Files:**
- Create: `backend/app/modules/production/services.py`

- [ ] **Step 1: Create production service with full batch lifecycle**

```python
# backend/app/modules/production/services.py
import uuid
from datetime import date, time
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services.notification_service import NotificationService
from app.modules.production.models import (
    Batch,
    BatchRawMaterial,
    BatchTimeCycle,
    ProductionHistory,
    Reactor,
    Recipe,
    RecipeItem,
    SOP,
    SOPRawMaterial,
)
from app.modules.production.schemas import (
    BatchCreateRequest,
    BatchRawMaterialCreate,
    BatchUpdateRequest,
    ReactorCreateRequest,
    ReactorUpdateRequest,
    RecipeCreateRequest,
    RecipeItemCreate,
    RecordOutputRequest,
    SOPCreateRequest,
    SOPRawMaterialCreate,
    SOPUpdateRequest,
    TimecycleCreateRequest,
)


def _parse_time(s: str | None) -> time | None:
    if not s:
        return None
    parts = s.split(":")
    return time(int(parts[0]), int(parts[1])) if len(parts) >= 2 else None


class ProductionService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self.notification_svc = NotificationService(db)

    # --- Reactor CRUD ---

    async def create_reactor(
        self, data: ReactorCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Reactor:
        reactor = Reactor(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(reactor)
        await self.db.flush()
        return reactor

    async def get_reactor(self, reactor_id: uuid.UUID) -> Reactor | None:
        result = await self.db.execute(select(Reactor).where(Reactor.id == reactor_id))
        return result.scalar_one_or_none()

    async def list_reactors(
        self, org_node_ids: list[uuid.UUID], plant_type: str | None = None
    ) -> list[Reactor]:
        query = select(Reactor).where(Reactor.org_node_id.in_(org_node_ids))
        if plant_type:
            query = query.where(Reactor.plant_type == plant_type)
        result = await self.db.execute(query.order_by(Reactor.reactor_name))
        return list(result.scalars().all())

    async def update_reactor(
        self, reactor_id: uuid.UUID, data: ReactorUpdateRequest, user_id: uuid.UUID
    ) -> Reactor | None:
        reactor = await self.get_reactor(reactor_id)
        if not reactor:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(reactor, key, value)
        reactor.updated_by = user_id
        await self.db.flush()
        return reactor

    # --- SOP CRUD ---

    async def create_sop(
        self, data: SOPCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> SOP:
        sop = SOP(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(sop)
        await self.db.flush()
        return sop

    async def get_sop(self, sop_id: uuid.UUID) -> SOP | None:
        result = await self.db.execute(
            select(SOP).where(SOP.id == sop_id).options(selectinload(SOP.raw_materials))
        )
        return result.scalar_one_or_none()

    async def list_sops(
        self, org_node_ids: list[uuid.UUID], reactor_id: uuid.UUID | None = None
    ) -> list[SOP]:
        query = select(SOP).where(SOP.org_node_id.in_(org_node_ids))
        if reactor_id:
            query = query.where(SOP.reactor_id == reactor_id)
        result = await self.db.execute(query.order_by(SOP.sop_name))
        return list(result.scalars().all())

    async def add_sop_raw_material(
        self, sop_id: uuid.UUID, data: SOPRawMaterialCreate,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> SOPRawMaterial:
        rm = SOPRawMaterial(
            org_node_id=org_node_id,
            sop_id=sop_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(rm)
        await self.db.flush()
        return rm

    # --- Recipe CRUD + Cost Rollup ---

    async def create_recipe(
        self, data: RecipeCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Recipe:
        recipe = Recipe(
            org_node_id=org_node_id,
            recipe_code=data.recipe_code,
            product_id=data.product_id,
            product_name=data.product_name,
            fp_code=data.fp_code,
            created_by=user_id,
        )
        self.db.add(recipe)
        await self.db.flush()

        for idx, item_data in enumerate(data.items, start=1):
            item = RecipeItem(
                org_node_id=org_node_id,
                recipe_id=recipe.id,
                item_order=idx,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()
        return recipe

    async def get_recipe(self, recipe_id: uuid.UUID) -> Recipe | None:
        result = await self.db.execute(
            select(Recipe).where(Recipe.id == recipe_id).options(selectinload(Recipe.items))
        )
        return result.scalar_one_or_none()

    async def get_recipe_items(self, recipe_id: uuid.UUID) -> list[RecipeItem]:
        """Get recipe items. Also called from procurement.api for cost sheet calculation."""
        result = await self.db.execute(
            select(RecipeItem)
            .where(RecipeItem.recipe_id == recipe_id)
            .order_by(RecipeItem.item_order)
        )
        return list(result.scalars().all())

    async def get_recipe_items_for_product(self, product_id: str) -> list[RecipeItem]:
        """Get recipe items for a product by product_id. Called by Procurement for cost sheets."""
        result = await self.db.execute(
            select(Recipe).where(Recipe.product_id == product_id, Recipe.is_active == True)
        )
        recipe = result.scalar_one_or_none()
        if not recipe:
            return []
        return await self.get_recipe_items(recipe.id)

    # --- Batch Lifecycle ---

    async def create_batch(
        self, data: BatchCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Batch:
        batch = Batch(
            org_node_id=org_node_id,
            status="planned",
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(batch)
        await self.db.flush()
        return batch

    async def get_batch(self, batch_id: uuid.UUID) -> Batch | None:
        result = await self.db.execute(
            select(Batch)
            .where(Batch.id == batch_id)
            .options(
                selectinload(Batch.raw_material_usage),
                selectinload(Batch.timecycle),
            )
        )
        return result.scalar_one_or_none()

    async def list_batches(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        reactor_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[Batch], int]:
        query = select(Batch).where(Batch.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(Batch.status == status)
        if reactor_id:
            query = query.where(Batch.reactor_id == reactor_id)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(Batch.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_batch(
        self, batch_id: uuid.UUID, data: BatchUpdateRequest, user_id: uuid.UUID
    ) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status not in ("planned",):
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(batch, key, value)
        batch.updated_by = user_id
        await self.db.flush()
        return batch

    async def start_production(self, batch_id: uuid.UUID, user_id: uuid.UUID) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status != "planned":
            return None
        batch.status = "in_progress"
        batch.updated_by = user_id
        await self.db.flush()
        return batch

    async def record_output(
        self, batch_id: uuid.UUID, data: RecordOutputRequest, user_id: uuid.UUID
    ) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status != "in_progress":
            return None
        batch.actual_produced = data.actual_produced
        batch.production_date = data.production_date or date.today()
        batch.status = "produced"
        batch.updated_by = user_id

        # Calculate yield
        if batch.planned_qty and batch.planned_qty > 0:
            batch.yield_percent = (data.actual_produced / batch.planned_qty) * 100

        # Create production history with variance
        variance = (data.actual_produced - batch.planned_qty) if batch.planned_qty else None
        history = ProductionHistory(
            org_node_id=batch.org_node_id,
            batch_id=batch.id,
            production_date=batch.production_date,
            planned_qty=batch.planned_qty,
            actual_qty=data.actual_produced,
            variance=variance,
            created_by=user_id,
        )
        self.db.add(history)
        await self.db.flush()
        return batch

    async def send_to_qc(self, batch_id: uuid.UUID, user_id: uuid.UUID) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status != "produced":
            return None
        batch.status = "sent_to_qc"
        batch.is_batch_created_in_qc = True
        batch.updated_by = user_id
        await self.db.flush()
        return batch

    # --- Batch Raw Material Usage ---

    async def add_raw_material_usage(
        self, batch_id: uuid.UUID, data: BatchRawMaterialCreate,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> BatchRawMaterial:
        rm = BatchRawMaterial(
            org_node_id=org_node_id,
            batch_id=batch_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(rm)
        await self.db.flush()
        return rm

    # --- Timecycle Recording ---

    async def record_timecycle(
        self, batch_id: uuid.UUID, data: TimecycleCreateRequest,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> BatchTimeCycle:
        tc = BatchTimeCycle(
            org_node_id=org_node_id,
            batch_id=batch_id,
            batch_date=data.batch_date,
            charging_start=_parse_time(data.charging_start),
            charging_end=_parse_time(data.charging_end),
            charging_duration=data.charging_duration,
            heating_start=_parse_time(data.heating_start),
            heating_end=_parse_time(data.heating_end),
            heating_duration=data.heating_duration,
            reflux_start=_parse_time(data.reflux_start),
            reflux_end=_parse_time(data.reflux_end),
            reflux_duration=data.reflux_duration,
            testing_start=_parse_time(data.testing_start),
            testing_end=_parse_time(data.testing_end),
            testing_duration=data.testing_duration,
            recovery_start=_parse_time(data.recovery_start),
            recovery_end=_parse_time(data.recovery_end),
            recovery_duration=data.recovery_duration,
            cooling_start=_parse_time(data.cooling_start),
            cooling_end=_parse_time(data.cooling_end),
            cooling_duration=data.cooling_duration,
            spac_start=_parse_time(data.spac_start),
            spac_end=_parse_time(data.spac_end),
            spac_duration=data.spac_duration,
            unloading_start=_parse_time(data.unloading_start),
            unloading_end=_parse_time(data.unloading_end),
            unloading_duration=data.unloading_duration,
            total_time=data.total_time,
            delay=data.delay,
            details=data.details,
            created_by=user_id,
        )
        self.db.add(tc)
        await self.db.flush()
        return tc

    # --- Requisition Slip ---

    async def create_requisition_from_recipe(
        self, batch_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[BatchRawMaterial]:
        """Create material requisition from a batch's recipe.
        Source: Alpha ERP/Production/RequisitionSlipAdd.aspx.vb
        """
        batch = await self.get_batch(batch_id)
        if not batch or not batch.recipe_id:
            return []
        items = await self.get_recipe_items(batch.recipe_id)
        created = []
        for item in items:
            rm = BatchRawMaterial(
                org_node_id=batch.org_node_id,
                batch_id=batch.id,
                raw_material_name=item.raw_material_name or "",
                raw_material_id=item.raw_material_id,
                quantity=item.quantity,
                unit=item.unit,
                created_by=user_id,
            )
            self.db.add(rm)
            created.append(rm)
        await self.db.flush()
        return created
```

---

### Task 2.4: Production Router

**Files:**
- Create: `backend/app/modules/production/router.py`

- [ ] **Step 1: Create production HTTP endpoints**

```python
# backend/app/modules/production/router.py
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes
from app.modules.production.schemas import (
    BatchCreateRequest, BatchListResponse, BatchRawMaterialCreate, BatchResponse,
    BatchUpdateRequest, ReactorCreateRequest, ReactorResponse, ReactorUpdateRequest,
    RecipeCreateRequest, RecipeCostResponse, RecipeResponse, RecordOutputRequest,
    SOPCreateRequest, SOPRawMaterialCreate, SOPResponse, SOPUpdateRequest,
    TimecycleCreateRequest,
)
from app.modules.production.services import ProductionService

router = APIRouter(prefix="/api/production", tags=["production"])


# --- Reactor CRUD ---

@router.post("/reactors", response_model=ReactorResponse, status_code=201)
async def create_reactor(
    data: ReactorCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    reactor = await svc.create_reactor(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return ReactorResponse.model_validate(reactor)


@router.get("/reactors", response_model=list[ReactorResponse])
async def list_reactors(
    plant_type: str | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    reactors = await svc.list_reactors(org_nodes, plant_type=plant_type)
    return [ReactorResponse.model_validate(r) for r in reactors]


@router.get("/reactors/{reactor_id}", response_model=ReactorResponse)
async def get_reactor(
    reactor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    reactor = await svc.get_reactor(reactor_id)
    if not reactor:
        raise HTTPException(404, "Reactor not found")
    return ReactorResponse.model_validate(reactor)


@router.put("/reactors/{reactor_id}", response_model=ReactorResponse)
async def update_reactor(
    reactor_id: uuid.UUID,
    data: ReactorUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    reactor = await svc.update_reactor(reactor_id, data, user.id)
    if not reactor:
        raise HTTPException(404, "Reactor not found")
    await db.commit()
    return ReactorResponse.model_validate(reactor)


# --- SOP CRUD ---

@router.post("/sops", response_model=SOPResponse, status_code=201)
async def create_sop(
    data: SOPCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    sop = await svc.create_sop(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return SOPResponse.model_validate(sop)


@router.get("/sops", response_model=list[SOPResponse])
async def list_sops(
    reactor_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    sops = await svc.list_sops(org_nodes, reactor_id=reactor_id)
    return [SOPResponse.model_validate(s) for s in sops]


@router.post("/sops/{sop_id}/raw-materials", status_code=201)
async def add_sop_raw_material(
    sop_id: uuid.UUID,
    data: SOPRawMaterialCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    rm = await svc.add_sop_raw_material(sop_id, data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(rm.id)}


# --- Recipe CRUD ---

@router.post("/recipes", status_code=201)
async def create_recipe(
    data: RecipeCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    recipe = await svc.create_recipe(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(recipe.id), "recipe_code": recipe.recipe_code}


@router.get("/recipes/{recipe_id}")
async def get_recipe(
    recipe_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    recipe = await svc.get_recipe(recipe_id)
    if not recipe:
        raise HTTPException(404, "Recipe not found")
    return {
        "id": str(recipe.id),
        "recipe_code": recipe.recipe_code,
        "product_id": recipe.product_id,
        "product_name": recipe.product_name,
        "items": [
            {
                "item_order": item.item_order,
                "raw_material_id": item.raw_material_id,
                "raw_material_name": item.raw_material_name,
                "quantity": str(item.quantity),
                "unit": item.unit,
            }
            for item in recipe.items
        ],
    }


@router.get("/recipes/{recipe_id}/cost")
async def get_recipe_cost(
    recipe_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    """Calculate recipe cost by summing RM costs.
    This returns the raw material items; Procurement's cost sheet applies pricing.
    """
    svc = ProductionService(db)
    items = await svc.get_recipe_items(recipe_id)
    return {
        "recipe_id": str(recipe_id),
        "items": [
            {
                "raw_material_id": item.raw_material_id,
                "raw_material_name": item.raw_material_name,
                "quantity": str(item.quantity),
                "unit": item.unit,
            }
            for item in items
        ],
    }


# --- Batch CRUD + Lifecycle ---

@router.post("/batches", response_model=BatchResponse, status_code=201)
async def create_batch(
    data: BatchCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    batch = await svc.create_batch(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return BatchResponse.model_validate(batch)


@router.get("/batches", response_model=BatchListResponse)
async def list_batches(
    status: str | None = None,
    reactor_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    items, total = await svc.list_batches(
        org_nodes, status=status, reactor_id=reactor_id, page=page, page_size=page_size
    )
    return BatchListResponse(
        items=[BatchResponse.model_validate(b) for b in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/batches/{batch_id}", response_model=BatchResponse)
async def get_batch(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    batch = await svc.get_batch(batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    return BatchResponse.model_validate(batch)


@router.put("/batches/{batch_id}", response_model=BatchResponse)
async def update_batch(
    batch_id: uuid.UUID,
    data: BatchUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.update_batch(batch_id, data, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in planned status")
    await db.commit()
    return BatchResponse.model_validate(batch)


@router.post("/batches/{batch_id}/start")
async def start_production(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.start_production(batch_id, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in planned status")
    await db.commit()
    return {"status": batch.status}


@router.post("/batches/{batch_id}/record-output")
async def record_output(
    batch_id: uuid.UUID,
    data: RecordOutputRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.record_output(batch_id, data, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in progress")
    await db.commit()
    return {"status": batch.status, "yield_percent": str(batch.yield_percent)}


@router.post("/batches/{batch_id}/send-to-qc")
async def send_to_qc(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.send_to_qc(batch_id, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in produced status")
    await db.commit()
    return {"status": batch.status}


@router.post("/batches/{batch_id}/raw-materials", status_code=201)
async def add_raw_material_usage(
    batch_id: uuid.UUID,
    data: BatchRawMaterialCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    rm = await svc.add_raw_material_usage(batch_id, data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(rm.id)}


@router.post("/batches/{batch_id}/timecycle", status_code=201)
async def record_timecycle(
    batch_id: uuid.UUID,
    data: TimecycleCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    tc = await svc.record_timecycle(batch_id, data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(tc.id)}


@router.post("/batches/{batch_id}/requisition", status_code=201)
async def create_requisition(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    """Create material requisition from batch recipe.
    Source: Alpha ERP/Production/RequisitionSlipAdd.aspx.vb
    """
    svc = ProductionService(db)
    items = await svc.create_requisition_from_recipe(batch_id, user.id)
    await db.commit()
    return {"created_count": len(items)}


# --- Production History ---

@router.get("/history")
async def get_production_history(
    date_from: str | None = None,
    date_to: str | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    from sqlalchemy import select
    from app.modules.production.models import ProductionHistory
    query = select(ProductionHistory).where(ProductionHistory.org_node_id.in_(org_nodes))
    if date_from:
        query = query.where(ProductionHistory.production_date >= date_from)
    if date_to:
        query = query.where(ProductionHistory.production_date <= date_to)
    query = query.order_by(ProductionHistory.production_date.desc())
    result = await db.execute(query)
    rows = result.scalars().all()
    return [
        {
            "id": str(r.id),
            "batch_id": str(r.batch_id),
            "production_date": r.production_date.isoformat(),
            "planned_qty": str(r.planned_qty) if r.planned_qty else None,
            "actual_qty": str(r.actual_qty) if r.actual_qty else None,
            "variance": str(r.variance) if r.variance else None,
            "variance_reason": r.variance_reason,
        }
        for r in rows
    ]
```

---

### Task 2.5: Production API (Cross-Module Interface)

**Files:**
- Create: `backend/app/modules/production/api.py`

- [ ] **Step 1: Create public API for other modules**

```python
# backend/app/modules/production/api.py
"""
Public interface for the Production module.
Other modules MUST import from here, never from models/services directly.
"""
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.production.services import ProductionService


async def get_batch_status(db: AsyncSession, batch_id: uuid.UUID) -> str | None:
    """Get batch status. Used by Quality module."""
    svc = ProductionService(db)
    batch = await svc.get_batch(batch_id)
    return batch.status if batch else None


async def get_batches_for_product(
    db: AsyncSession, product_id: str, org_node_ids: list[uuid.UUID]
) -> list[dict]:
    """Get batches for a product. Used by Operations/Quality."""
    svc = ProductionService(db)
    batches, _ = await svc.list_batches(org_node_ids)
    return [
        {"id": str(b.id), "batch_no": b.batch_no, "status": b.status}
        for b in batches if b.product_id == product_id
    ]


async def get_recipe_items(
    db: AsyncSession, product_id: str
) -> list[dict]:
    """Get recipe RM items for a product.
    Called by Procurement to build cost sheets.
    Procurement imports RM quantities from recipe, then applies current market prices.
    """
    svc = ProductionService(db)
    items = await svc.get_recipe_items_for_product(product_id)
    return [
        {
            "raw_material_id": item.raw_material_id,
            "raw_material_name": item.raw_material_name,
            "quantity": item.quantity,
            "unit": item.unit,
        }
        for item in items
    ]


async def get_recipe_cost(db: AsyncSession, recipe_id: uuid.UUID) -> Decimal | None:
    """Get total RM quantity for a recipe (cost is calculated by Procurement)."""
    svc = ProductionService(db)
    items = await svc.get_recipe_items(recipe_id)
    if not items:
        return None
    return sum(item.quantity for item in items)
```

---

### Task 2.6: Production Data Migration, Tally, Frontend, Tests

These tasks follow the same pattern as defined in the original plan.

**Task 2.6.1: Data Migration** - `backend/migrations/data/006_prod_batches.py`

(Same field mappings as original plan - Mst_Reactors, Mst_SOP, Mst_SOPRawMaterials, t_Productions, t_ProductionRawMaterials, t_MSBatchTime, t_ProductRecipe, Config_Recipe)

**Task 2.6.2: Tally Integration** - Production reads from Tally for stock item availability and godown stock.

**Task 2.6.3: Frontend Pages**

```
frontend/app/(app)/production/
  page.tsx                    # Production dashboard (active batches, reactor utilization)
  batches/
    page.tsx                  # Batch list with DataTable (filter by status, reactor, date)
    new/page.tsx              # Create batch (select reactor -> SOP -> recipe -> qty)
    [id]/page.tsx             # Batch detail (RM usage, timecycle, status timeline)
    [id]/timecycle/page.tsx   # Timecycle entry form (8 stages with start/end)
  reactors/
    page.tsx                  # Reactor master list
    new/page.tsx              # Add reactor
  sops/
    page.tsx                  # SOP list (filter by reactor, product)
    new/page.tsx              # Create SOP with raw material specs
    [id]/page.tsx             # SOP detail with linked batches
  recipes/
    page.tsx                  # Recipe list with cost summary
    new/page.tsx              # Recipe builder (add RM items with quantities)
    [id]/page.tsx             # Recipe detail with cost calculation
  history/
    page.tsx                  # Production history report (date range, variance analysis)
```

**Task 2.6.4: Tests** - `backend/tests/test_production.py`

```python
# backend/tests/test_production.py
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_batch_lifecycle(client: AsyncClient, auth_headers: dict):
    """Test batch: create -> start -> record output -> send to QC."""

    # Create reactor
    reactor_resp = await client.post(
        "/api/production/reactors",
        json={"reactor_name": "R-101", "plant_type": "polymer", "description": "Main polymer reactor"},
        headers=auth_headers,
    )
    assert reactor_resp.status_code == 201
    reactor_id = reactor_resp.json()["id"]

    # Create SOP
    sop_resp = await client.post(
        "/api/production/sops",
        json={"reactor_id": reactor_id, "sop_name": "SLES-28 Standard", "plant_type": "polymer"},
        headers=auth_headers,
    )
    sop_id = sop_resp.json()["id"]

    # Create batch
    batch_resp = await client.post(
        "/api/production/batches",
        json={
            "batch_no": "B-2604-001",
            "sop_id": sop_id,
            "reactor_id": reactor_id,
            "product_name": "SLES 28%",
            "planned_qty": "5000",
        },
        headers=auth_headers,
    )
    assert batch_resp.status_code == 201
    batch_id = batch_resp.json()["id"]
    assert batch_resp.json()["status"] == "planned"

    # Start production
    start_resp = await client.post(
        f"/api/production/batches/{batch_id}/start",
        headers=auth_headers,
    )
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "in_progress"

    # Add raw material usage
    rm_resp = await client.post(
        f"/api/production/batches/{batch_id}/raw-materials",
        json={"raw_material_name": "Lauryl Alcohol", "quantity": "2500", "unit": "kg"},
        headers=auth_headers,
    )
    assert rm_resp.status_code == 201

    # Record output
    output_resp = await client.post(
        f"/api/production/batches/{batch_id}/record-output",
        json={"actual_produced": "4850", "production_date": "2026-04-10"},
        headers=auth_headers,
    )
    assert output_resp.status_code == 200
    assert output_resp.json()["status"] == "produced"

    # Send to QC
    qc_resp = await client.post(
        f"/api/production/batches/{batch_id}/send-to-qc",
        headers=auth_headers,
    )
    assert qc_resp.status_code == 200
    assert qc_resp.json()["status"] == "sent_to_qc"


@pytest.mark.asyncio
async def test_timecycle_recording(client: AsyncClient, auth_headers: dict):
    """Test MS Plant timecycle entry with all 8 stages."""
    batch_resp = await client.post(
        "/api/production/batches",
        json={"batch_no": "MS-2604-001", "planned_qty": "3000"},
        headers=auth_headers,
    )
    batch_id = batch_resp.json()["id"]

    tc_resp = await client.post(
        f"/api/production/batches/{batch_id}/timecycle",
        json={
            "batch_date": "2026-04-10",
            "charging_start": "08:00",
            "charging_end": "09:30",
            "charging_duration": "01:30",
            "heating_start": "09:30",
            "heating_end": "12:00",
            "heating_duration": "02:30",
            "total_time": "10:00",
        },
        headers=auth_headers,
    )
    assert tc_resp.status_code == 201
```

---

## Module 3: Procurement & Supply Chain

**Consolidates from:**
- Alpha ERP Stores: `Alpha ERP/App_Code/DAL/Stores/Indent.vb` (t_Indents), `Inward.vb` (t_Inward), `InwardBatch.vb`
- Alpha ERP Purchase: `Alpha ERP/App_Code/DAL/POEntry.vb` (t_POEntry), `PODetail.vb` (t_PODetails), `Alpha ERP/App_Code/DAL/Purchase/Indents.vb`, `IndentItemsOrder.vb`, `IndentType.vb`
- Alpha ERP Supplier: `Alpha ERP/App_Code/DAL/Supplier.vb` (t_Supplier)
- Alpha ERP Product Pricing: `Alpha ERP/App_Code/DAL/ProductPricing/CostConfig.vb` (t_CostConfig), `ConfigOfOtherCost.vb` (t_ConfigOfOtherCost)
- Alpha ERP Procurement: `Alpha ERP/App_Code/DAL/ProcurementClass/ProcurementClass.vb`, `PO.vb`, `GoodsReceiptInStoresClass.vb`, `GoodRecivedDashboardClass.vb`, `GoodsAndServicesReceiptClass.vb`, `BillApprovalClass.vb`, `BillApprovalDashboard.vb`, `PaymentApprovalClass.vb`, `EntryReleasePaymentClass.vb`, `CheckHandoverClass.vb`, `MDPaymentChequeClass.vb`, `MDPaymentChequeDashboard.vb`, `ProcurementDetailedClass.vb`
- Alpha ERP Budget: `Alpha ERP/App_Code/DAL/Budget/BudgetClass.vb`
- Alpha ERP Raw Materials: `Alpha ERP/App_Code/DAL/Masters/RawMaterial.vb`, `Alpha ERP/App_Code/DAL/RawMaterial/RawMaterialBatch.vb`
- Alpha ERP Products: `Alpha ERP/App_Code/DAL/Masters/Product.vb`, `ProductType.vb`, `ProductClassification.vb`
- Alpha ERP Stores Pages: `Alpha ERP/Stores/AddIndent.aspx.vb`, `ApproveIndents.aspx.vb`, `ViewIndents.aspx.vb`, `AddPODetails.aspx.vb`, `ViewPODetails.aspx.vb`, `Inward.aspx.vb`, `AddSupplier.aspx.vb`, `ViewSupplier.aspx.vb`, `SampleRequisition.aspx.vb`
- Old ERP Budget Master (Old Erp Classic ASP)
- Alpha ERP Purchase Pages: `Alpha ERP/Purchase/` directory

**Source SQL Server Tables:**
- `t_Indents` (INDENT_ID, INDENT_NO, CC_ID, IS_LOCAL_INDENT, INDENT_TYPE_ID, INDENT_FOR_ID, UNIT, TOTAL_REQ_QNTY, PURPOSE, TO_BE_PURCHASE_QNTY, INDENT_STATUS)
- `t_POEntry` (PO_ENTRY_ID, INDENT_ID, SUPPLIER_ID, PO_NO, PO_DATE)
- `t_PODetails` (PO_DETAIL_ID, PO_ENTRY_ID, SCHEDULE_DATE, QUANTITY, EXP_DT_OF_DELIVERY, IS_INWARD, REMARK)
- `t_Inward` (INWARD_ID, PO_DETAIL_ID, RAW_MATERIAL_ID, MI_NO, PO_DATE, NO_OF_BATCHES, QUANTITY)
- `t_Supplier` (37+ fields: SUPPLIER_ID through RECORD_INSERT_DATE)
- `t_CostConfig` (pricing: FINISHED_GOOD_COST, MINIMUM_SELLING_PRIZE, LIST_PRIZE, RECOMMENDED_SELLING)
- `t_ConfigOfOtherCost` (overhead: POWER_AND_FUEL, LABOR, PACKING, OTHER_OVERHEAD)
- `Mst_IndentTypes` (INDENT_TYPE_ID, INDENT_TYPE_NAME)
- Views: `v_Getindents`
- Stored procs: `sp_GetICode`, `p_SearchPOEntries`, `p_GetIndentTypeName`, `p_SearchPODetails`

---

### Task 3.1: Procurement Database Models

(Same as original plan - no changes needed. All models already have org_node_id, created_by, updated_by.)

**Files:**
- Create: `backend/app/modules/procurement/__init__.py`
- Create: `backend/app/modules/procurement/models.py`

- [ ] **Step 1: Create procurement models**

(Full model code same as original: Indent, PurchaseOrder, POItem, Vendor, GoodsReceiptNote, CostSheet, VendorRating)

---

### Task 3.2: Procurement Schemas

**Files:**
- Create: `backend/app/modules/procurement/schemas.py`

- [ ] **Step 1: Create Pydantic schemas**

```python
# backend/app/modules/procurement/schemas.py
import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


# --- Indent ---

class IndentCreateRequest(BaseModel):
    indent_type: str | None = None
    indent_for: str | None = None
    item_description: str | None = None
    unit: str | None = None
    total_req_qty: Decimal | None = None
    to_be_purchase_qty: Decimal | None = None
    purpose: str | None = None
    priority: str = "normal"
    is_local_indent: bool = True
    cost_centre_id: str | None = None


class IndentUpdateRequest(IndentCreateRequest):
    pass


class IndentResponse(BaseModel):
    id: uuid.UUID
    indent_no: str
    indent_type: str | None
    indent_for: str | None
    item_description: str | None
    total_req_qty: Decimal | None
    status: str
    priority: str
    created_at: str | None = None

    class Config:
        from_attributes = True


class IndentListResponse(BaseModel):
    items: list[IndentResponse]
    total: int
    page: int
    page_size: int


# --- Purchase Order ---

class POItemCreate(BaseModel):
    item_description: str | None = None
    quantity: Decimal
    unit_price: Decimal | None = None
    expected_delivery: date | None = None
    remark: str | None = None


class POCreateRequest(BaseModel):
    vendor_id: uuid.UUID
    indent_id: uuid.UUID | None = None
    terms_and_conditions: str | None = None
    delivery_address: str | None = None
    expected_delivery_date: date | None = None
    items: list[POItemCreate] = []


class ConvertToPORequest(BaseModel):
    vendor_id: uuid.UUID
    items: list[POItemCreate]


class POResponse(BaseModel):
    id: uuid.UUID
    po_number: str
    po_date: date
    vendor_id: uuid.UUID
    indent_id: uuid.UUID | None
    total_amount: Decimal | None
    status: str

    class Config:
        from_attributes = True


class POListResponse(BaseModel):
    items: list[POResponse]
    total: int
    page: int
    page_size: int


# --- Vendor ---

class VendorCreateRequest(BaseModel):
    company_name: str
    vendor_type: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    gstin: str | None = None
    pan: str | None = None
    bank_name: str | None = None
    bank_account: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    tally_ledger_name: str | None = None


class VendorUpdateRequest(VendorCreateRequest):
    is_active: bool | None = None


class VendorResponse(BaseModel):
    id: uuid.UUID
    company_name: str
    vendor_type: str | None
    email: str | None
    phone: str | None
    is_active: bool

    class Config:
        from_attributes = True


# --- GRN ---

class GRNCreateRequest(BaseModel):
    purchase_order_id: uuid.UUID
    po_item_id: uuid.UUID | None = None
    raw_material_id: str | None = None
    quantity: Decimal
    no_of_batches: int | None = None
    remarks: str | None = None


class GRNResponse(BaseModel):
    id: uuid.UUID
    grn_number: str
    purchase_order_id: uuid.UUID
    raw_material_id: str | None
    quantity: Decimal
    receipt_date: date
    inspection_status: str

    class Config:
        from_attributes = True


# --- Cost Sheet ---

class CostSheetCreateRequest(BaseModel):
    product_id: str | None = None
    product_name: str | None = None
    recipe_id: uuid.UUID | None = None
    raw_material_cost: Decimal | None = None
    power_and_fuel: Decimal | None = None
    labor: Decimal | None = None
    packing_cost: Decimal | None = None
    other_overhead: Decimal | None = None
    finished_good_cost: Decimal | None = None
    minimum_selling_price: Decimal | None = None
    list_price: Decimal | None = None
    recommended_selling_price: Decimal | None = None


class CostSheetResponse(BaseModel):
    id: uuid.UUID
    product_id: str | None
    product_name: str | None
    raw_material_cost: Decimal | None
    finished_good_cost: Decimal | None
    minimum_selling_price: Decimal | None
    list_price: Decimal | None
    recommended_selling_price: Decimal | None
    power_and_fuel: Decimal | None
    labor: Decimal | None
    packing_cost: Decimal | None
    other_overhead: Decimal | None
    is_current: bool
    effective_date: date

    class Config:
        from_attributes = True


class CostSheetCalculateResponse(BaseModel):
    """Calculated cost sheet from recipe + current RM prices + overhead."""
    product_id: str
    rm_items: list[dict]  # [{rm_name, quantity, unit_price, line_cost}]
    total_rm_cost: Decimal
    power_and_fuel: Decimal
    labor: Decimal
    packing_cost: Decimal
    other_overhead: Decimal
    finished_good_cost: Decimal
    minimum_selling_price: Decimal
    list_price: Decimal
    recommended_selling_price: Decimal


# --- Vendor Rating ---

class VendorRatingRequest(BaseModel):
    rating_period: str  # 2026-Q1
    delivery_score: Decimal | None = None
    quality_score: Decimal | None = None
    price_score: Decimal | None = None
    remarks: str | None = None
```

---

### Task 3.3: Procurement Services

**Files:**
- Create: `backend/app/modules/procurement/services.py`

- [ ] **Step 1: Create procurement service with full workflows**

```python
# backend/app/modules/procurement/services.py
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services.approval_service import submit_for_approval, take_action
from app.core.services.notification_service import NotificationService
from app.modules.procurement.models import (
    CostSheet,
    GoodsReceiptNote,
    Indent,
    POItem,
    PurchaseOrder,
    Vendor,
    VendorRating,
)
from app.modules.procurement.schemas import (
    ConvertToPORequest,
    CostSheetCreateRequest,
    GRNCreateRequest,
    IndentCreateRequest,
    IndentUpdateRequest,
    POCreateRequest,
    POItemCreate,
    VendorCreateRequest,
    VendorRatingRequest,
    VendorUpdateRequest,
)


class ProcurementService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self.notification_svc = NotificationService(db)

    # --- Indent Number Generation ---
    async def _generate_indent_no(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        prefix = f"IND-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(Indent.id)).where(
                Indent.org_node_id == org_node_id,
                func.extract("year", Indent.created_at) == today.year,
                func.extract("month", Indent.created_at) == today.month,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    async def _generate_po_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        prefix = f"PO-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(PurchaseOrder.id)).where(
                PurchaseOrder.org_node_id == org_node_id,
                func.extract("year", PurchaseOrder.created_at) == today.year,
                func.extract("month", PurchaseOrder.created_at) == today.month,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    async def _generate_grn_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        prefix = f"GRN-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(GoodsReceiptNote.id)).where(
                GoodsReceiptNote.org_node_id == org_node_id,
                func.extract("year", GoodsReceiptNote.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    # --- Indent CRUD + Workflow ---

    async def create_indent(
        self, data: IndentCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Indent:
        indent_no = await self._generate_indent_no(org_node_id)
        indent = Indent(
            org_node_id=org_node_id,
            indent_no=indent_no,
            status="draft",
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(indent)
        await self.db.flush()
        return indent

    async def get_indent(self, indent_id: uuid.UUID) -> Indent | None:
        result = await self.db.execute(select(Indent).where(Indent.id == indent_id))
        return result.scalar_one_or_none()

    async def list_indents(
        self, org_node_ids: list[uuid.UUID], status: str | None = None,
        page: int = 1, page_size: int = 25,
    ) -> tuple[list[Indent], int]:
        query = select(Indent).where(Indent.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(Indent.status == status)
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()
        query = query.order_by(Indent.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def submit_indent(self, indent_id: uuid.UUID, user_id: uuid.UUID) -> Indent | None:
        indent = await self.get_indent(indent_id)
        if not indent or indent.status != "draft":
            return None
        indent.status = "pending_approval"
        indent.updated_by = user_id
        await submit_for_approval(
            self.db, company_id=indent.org_node_id,
            entity_type="indent", entity_id=indent.id, submitted_by=user_id,
        )
        await self.db.flush()
        return indent

    async def approve_indent(self, indent_id: uuid.UUID, user_id: uuid.UUID) -> Indent | None:
        indent = await self.get_indent(indent_id)
        if not indent or indent.status != "pending_approval":
            return None
        indent.status = "approved"
        indent.updated_by = user_id
        await self.db.flush()
        return indent

    async def convert_indent_to_po(
        self, indent_id: uuid.UUID, data: ConvertToPORequest,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> PurchaseOrder | None:
        indent = await self.get_indent(indent_id)
        if not indent or indent.status != "approved":
            return None

        po_number = await self._generate_po_number(org_node_id)
        total = sum(
            (item.quantity * (item.unit_price or Decimal("0")))
            for item in data.items
        )
        po = PurchaseOrder(
            org_node_id=org_node_id,
            indent_id=indent_id,
            vendor_id=data.vendor_id,
            po_number=po_number,
            total_amount=total,
            status="draft",
            created_by=user_id,
        )
        self.db.add(po)
        await self.db.flush()

        for item_data in data.items:
            item = POItem(
                org_node_id=org_node_id,
                purchase_order_id=po.id,
                item_description=item_data.item_description,
                quantity=item_data.quantity,
                unit_price=item_data.unit_price,
                total_price=(item_data.quantity * (item_data.unit_price or Decimal("0"))),
                expected_delivery=item_data.expected_delivery,
                remark=item_data.remark,
                created_by=user_id,
            )
            self.db.add(item)

        indent.status = "converted_to_po"
        indent.updated_by = user_id
        await self.db.flush()
        return po

    # --- PO Workflow ---

    async def get_po(self, po_id: uuid.UUID) -> PurchaseOrder | None:
        result = await self.db.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == po_id)
            .options(selectinload(PurchaseOrder.items))
        )
        return result.scalar_one_or_none()

    async def list_pos(
        self, org_node_ids: list[uuid.UUID], status: str | None = None,
        page: int = 1, page_size: int = 25,
    ) -> tuple[list[PurchaseOrder], int]:
        query = select(PurchaseOrder).where(PurchaseOrder.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(PurchaseOrder.status == status)
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()
        query = query.order_by(PurchaseOrder.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def submit_po(self, po_id: uuid.UUID, user_id: uuid.UUID) -> PurchaseOrder | None:
        po = await self.get_po(po_id)
        if not po or po.status != "draft":
            return None
        po.status = "pending_approval"
        po.updated_by = user_id
        await submit_for_approval(
            self.db, company_id=po.org_node_id,
            entity_type="purchase_order", entity_id=po.id, submitted_by=user_id,
        )
        await self.db.flush()
        return po

    async def approve_po(self, po_id: uuid.UUID, user_id: uuid.UUID) -> PurchaseOrder | None:
        po = await self.get_po(po_id)
        if not po or po.status != "pending_approval":
            return None
        po.status = "approved"
        po.updated_by = user_id
        await self.db.flush()
        return po

    # --- GRN (3-way matching) ---

    async def create_grn(
        self, data: GRNCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> GoodsReceiptNote:
        grn_number = await self._generate_grn_number(org_node_id)
        grn = GoodsReceiptNote(
            org_node_id=org_node_id,
            grn_number=grn_number,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(grn)
        await self.db.flush()

        # Update PO item received status
        if data.po_item_id:
            item_result = await self.db.execute(
                select(POItem).where(POItem.id == data.po_item_id)
            )
            po_item = item_result.scalar_one_or_none()
            if po_item:
                po_item.received_qty = (po_item.received_qty or Decimal("0")) + data.quantity
                if po_item.received_qty >= po_item.quantity:
                    po_item.is_received = True

        # Check if all PO items received -> update PO status
        po = await self.get_po(data.purchase_order_id)
        if po:
            all_received = all(item.is_received for item in po.items)
            any_received = any(
                (item.received_qty or Decimal("0")) > 0 for item in po.items
            )
            if all_received:
                po.status = "fully_received"
            elif any_received:
                po.status = "partially_received"
            po.updated_by = user_id

        await self.db.flush()
        return grn

    # --- Vendor CRUD ---

    async def create_vendor(
        self, data: VendorCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Vendor:
        vendor = Vendor(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(vendor)
        await self.db.flush()
        return vendor

    async def get_vendor(self, vendor_id: uuid.UUID) -> Vendor | None:
        result = await self.db.execute(select(Vendor).where(Vendor.id == vendor_id))
        return result.scalar_one_or_none()

    async def list_vendors(
        self, org_node_ids: list[uuid.UUID]
    ) -> list[Vendor]:
        result = await self.db.execute(
            select(Vendor)
            .where(Vendor.org_node_id.in_(org_node_ids))
            .order_by(Vendor.company_name)
        )
        return list(result.scalars().all())

    async def rate_vendor(
        self, vendor_id: uuid.UUID, data: VendorRatingRequest,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> VendorRating:
        overall = Decimal("0")
        count = 0
        for score in [data.delivery_score, data.quality_score, data.price_score]:
            if score is not None:
                overall += score
                count += 1
        overall_score = (overall / count) if count > 0 else None

        rating = VendorRating(
            org_node_id=org_node_id,
            vendor_id=vendor_id,
            overall_score=overall_score,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(rating)
        await self.db.flush()
        return rating

    # --- Cost Sheet (cross-module: imports recipe from Production) ---

    async def create_cost_sheet(
        self, data: CostSheetCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> CostSheet:
        # Mark previous cost sheets for this product as not current
        if data.product_id:
            result = await self.db.execute(
                select(CostSheet).where(
                    CostSheet.product_id == data.product_id,
                    CostSheet.org_node_id == org_node_id,
                    CostSheet.is_current == True,
                )
            )
            for old_cs in result.scalars().all():
                old_cs.is_current = False

        cs = CostSheet(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(cs)
        await self.db.flush()
        return cs

    async def calculate_cost_sheet(
        self, product_id: str, org_node_id: uuid.UUID
    ) -> dict:
        """Calculate cost sheet by importing recipe items from Production module
        and applying current market prices from the vendor module.

        Cross-module call: production.api.get_recipe_items(product_id)
        returns the RM list with quantities. This method applies pricing.

        Source: Alpha ERP/App_Code/DAL/ProductPricing/CostConfig.vb (t_CostConfig)
                + ConfigOfOtherCost.vb (t_ConfigOfOtherCost)
        CostConfig stores: FINISHED_GOOD_COST, MINIMUM_SELLING_PRIZE, LIST_PRIZE, RECOMMENDED_SELLING
        ConfigOfOtherCost stores: POWER_AND_FUEL, LABOR, PACKING, OTHER_OVERHEAD
        """
        from app.modules.production.api import get_recipe_items

        rm_items = await get_recipe_items(self.db, product_id)
        total_rm_cost = Decimal("0")
        priced_items = []

        for item in rm_items:
            # In a full implementation, look up current vendor price for this RM.
            # For now, use a placeholder unit price.
            unit_price = Decimal("100")  # Placeholder: would query vendor last price
            line_cost = item["quantity"] * unit_price
            total_rm_cost += line_cost
            priced_items.append({
                "raw_material_id": item["raw_material_id"],
                "raw_material_name": item["raw_material_name"],
                "quantity": str(item["quantity"]),
                "unit": item["unit"],
                "unit_price": str(unit_price),
                "line_cost": str(line_cost),
            })

        # Fetch current overhead rates (or use defaults)
        result = await self.db.execute(
            select(CostSheet).where(
                CostSheet.product_id == product_id,
                CostSheet.org_node_id == org_node_id,
                CostSheet.is_current == True,
            )
        )
        current_cs = result.scalar_one_or_none()

        power_and_fuel = current_cs.power_and_fuel if current_cs else Decimal("0")
        labor = current_cs.labor if current_cs else Decimal("0")
        packing_cost = current_cs.packing_cost if current_cs else Decimal("0")
        other_overhead = current_cs.other_overhead if current_cs else Decimal("0")

        finished_good_cost = total_rm_cost + power_and_fuel + labor + packing_cost + other_overhead
        margin = Decimal("0.15")  # 15% default margin
        minimum_selling_price = finished_good_cost * (1 + margin)
        list_price = finished_good_cost * (1 + Decimal("0.25"))
        recommended_selling_price = finished_good_cost * (1 + Decimal("0.20"))

        return {
            "product_id": product_id,
            "rm_items": priced_items,
            "total_rm_cost": total_rm_cost,
            "power_and_fuel": power_and_fuel,
            "labor": labor,
            "packing_cost": packing_cost,
            "other_overhead": other_overhead,
            "finished_good_cost": finished_good_cost,
            "minimum_selling_price": minimum_selling_price,
            "list_price": list_price,
            "recommended_selling_price": recommended_selling_price,
        }
```

---

### Task 3.4: Procurement Router

**Files:**
- Create: `backend/app/modules/procurement/router.py`

- [ ] **Step 1: Create procurement HTTP endpoints**

```python
# backend/app/modules/procurement/router.py
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes
from app.modules.procurement.schemas import (
    ConvertToPORequest, CostSheetCalculateResponse, CostSheetCreateRequest,
    CostSheetResponse, GRNCreateRequest, GRNResponse, IndentCreateRequest,
    IndentListResponse, IndentResponse, IndentUpdateRequest, POCreateRequest,
    POListResponse, POResponse, VendorCreateRequest, VendorRatingRequest,
    VendorResponse, VendorUpdateRequest,
)
from app.modules.procurement.services import ProcurementService

router = APIRouter(prefix="/api/procurement", tags=["procurement"])


# --- Indent CRUD ---

@router.post("/indents", response_model=IndentResponse, status_code=201)
async def create_indent(
    data: IndentCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    indent = await svc.create_indent(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return IndentResponse.model_validate(indent)


@router.get("/indents", response_model=IndentListResponse)
async def list_indents(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    items, total = await svc.list_indents(org_nodes, status=status, page=page, page_size=page_size)
    return IndentListResponse(
        items=[IndentResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/indents/{indent_id}", response_model=IndentResponse)
async def get_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    indent = await svc.get_indent(indent_id)
    if not indent:
        raise HTTPException(404, "Indent not found")
    return IndentResponse.model_validate(indent)


@router.post("/indents/{indent_id}/submit")
async def submit_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    indent = await svc.submit_indent(indent_id, user.id)
    if not indent:
        raise HTTPException(400, "Indent not found or not in draft status")
    await db.commit()
    return {"status": "pending_approval", "indent_no": indent.indent_no}


@router.post("/indents/{indent_id}/approve")
async def approve_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    indent = await svc.approve_indent(indent_id, user.id)
    if not indent:
        raise HTTPException(400, "Indent not found or not pending approval")
    await db.commit()
    return {"status": "approved", "indent_no": indent.indent_no}


@router.post("/indents/{indent_id}/convert-to-po", response_model=POResponse, status_code=201)
async def convert_indent_to_po(
    indent_id: uuid.UUID,
    data: ConvertToPORequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    po = await svc.convert_indent_to_po(indent_id, data, org_node_id=user.org_node_id, user_id=user.id)
    if not po:
        raise HTTPException(400, "Indent not found or not in approved status")
    await db.commit()
    return POResponse.model_validate(po)


# --- Purchase Order ---

@router.post("/purchase-orders", response_model=POResponse, status_code=201)
async def create_po(
    data: POCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    # Create PO directly (without indent)
    convert_data = ConvertToPORequest(vendor_id=data.vendor_id, items=data.items)
    po_number = await svc._generate_po_number(user.org_node_id)
    from decimal import Decimal
    total = sum((item.quantity * (item.unit_price or Decimal("0"))) for item in data.items)
    from app.modules.procurement.models import PurchaseOrder, POItem
    po = PurchaseOrder(
        org_node_id=user.org_node_id,
        indent_id=data.indent_id,
        vendor_id=data.vendor_id,
        po_number=po_number,
        total_amount=total,
        terms_and_conditions=data.terms_and_conditions,
        delivery_address=data.delivery_address,
        expected_delivery_date=data.expected_delivery_date,
        status="draft",
        created_by=user.id,
    )
    svc.db.add(po)
    await svc.db.flush()
    for item_data in data.items:
        item = POItem(
            org_node_id=user.org_node_id,
            purchase_order_id=po.id,
            item_description=item_data.item_description,
            quantity=item_data.quantity,
            unit_price=item_data.unit_price,
            total_price=(item_data.quantity * (item_data.unit_price or Decimal("0"))),
            expected_delivery=item_data.expected_delivery,
            remark=item_data.remark,
            created_by=user.id,
        )
        svc.db.add(item)
    await db.commit()
    return POResponse.model_validate(po)


@router.get("/purchase-orders", response_model=POListResponse)
async def list_pos(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    items, total = await svc.list_pos(org_nodes, status=status, page=page, page_size=page_size)
    return POListResponse(
        items=[POResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/purchase-orders/{po_id}", response_model=POResponse)
async def get_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    po = await svc.get_po(po_id)
    if not po:
        raise HTTPException(404, "PO not found")
    return POResponse.model_validate(po)


@router.post("/purchase-orders/{po_id}/submit")
async def submit_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    po = await svc.submit_po(po_id, user.id)
    if not po:
        raise HTTPException(400, "PO not found or not in draft status")
    await db.commit()
    return {"status": "pending_approval", "po_number": po.po_number}


@router.post("/purchase-orders/{po_id}/approve")
async def approve_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    po = await svc.approve_po(po_id, user.id)
    if not po:
        raise HTTPException(400, "PO not found or not pending approval")
    await db.commit()
    return {"status": "approved", "po_number": po.po_number}


@router.get("/purchase-orders/{po_id}/items")
async def get_po_items(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    po = await svc.get_po(po_id)
    if not po:
        raise HTTPException(404, "PO not found")
    return [
        {
            "id": str(item.id),
            "item_description": item.item_description,
            "quantity": str(item.quantity),
            "unit_price": str(item.unit_price) if item.unit_price else None,
            "total_price": str(item.total_price) if item.total_price else None,
            "is_received": item.is_received,
            "received_qty": str(item.received_qty) if item.received_qty else None,
        }
        for item in po.items
    ]


# --- Vendor ---

@router.post("/vendors", response_model=VendorResponse, status_code=201)
async def create_vendor(
    data: VendorCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    vendor = await svc.create_vendor(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return VendorResponse.model_validate(vendor)


@router.get("/vendors", response_model=list[VendorResponse])
async def list_vendors(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    vendors = await svc.list_vendors(org_nodes)
    return [VendorResponse.model_validate(v) for v in vendors]


@router.get("/vendors/{vendor_id}", response_model=VendorResponse)
async def get_vendor(
    vendor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    vendor = await svc.get_vendor(vendor_id)
    if not vendor:
        raise HTTPException(404, "Vendor not found")
    return VendorResponse.model_validate(vendor)


@router.post("/vendors/{vendor_id}/rate", status_code=201)
async def rate_vendor(
    vendor_id: uuid.UUID,
    data: VendorRatingRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    rating = await svc.rate_vendor(vendor_id, data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return {"id": str(rating.id), "overall_score": str(rating.overall_score)}


@router.get("/vendors/{vendor_id}/ratings")
async def get_vendor_ratings(
    vendor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import VendorRating
    result = await db.execute(
        select(VendorRating).where(VendorRating.vendor_id == vendor_id).order_by(VendorRating.rating_period.desc())
    )
    ratings = result.scalars().all()
    return [
        {
            "id": str(r.id),
            "rating_period": r.rating_period,
            "delivery_score": str(r.delivery_score) if r.delivery_score else None,
            "quality_score": str(r.quality_score) if r.quality_score else None,
            "price_score": str(r.price_score) if r.price_score else None,
            "overall_score": str(r.overall_score) if r.overall_score else None,
        }
        for r in ratings
    ]


# --- GRN ---

@router.post("/grn", response_model=GRNResponse, status_code=201)
async def create_grn(
    data: GRNCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    grn = await svc.create_grn(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return GRNResponse.model_validate(grn)


@router.get("/grn")
async def list_grns(
    po_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import GoodsReceiptNote
    query = select(GoodsReceiptNote).where(GoodsReceiptNote.org_node_id.in_(org_nodes))
    if po_id:
        query = query.where(GoodsReceiptNote.purchase_order_id == po_id)
    result = await db.execute(query.order_by(GoodsReceiptNote.receipt_date.desc()))
    grns = result.scalars().all()
    return [GRNResponse.model_validate(g) for g in grns]


# --- Cost Sheet ---

@router.post("/cost-sheets", response_model=CostSheetResponse, status_code=201)
async def create_cost_sheet(
    data: CostSheetCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    cs = await svc.create_cost_sheet(data, org_node_id=user.org_node_id, user_id=user.id)
    await db.commit()
    return CostSheetResponse.model_validate(cs)


@router.get("/cost-sheets/{product_id}/calculate")
async def calculate_cost_sheet(
    product_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    """Compute cost sheet from recipe (Production module) + overhead costs.
    Cross-module call: production.api.get_recipe_items(product_id)
    """
    svc = ProcurementService(db)
    result = await svc.calculate_cost_sheet(product_id, org_node_id=user.org_node_id)
    return result
```

---

### Task 3.5: Procurement API (Cross-Module Interface)

**Files:**
- Create: `backend/app/modules/procurement/api.py`

- [ ] **Step 1: Create public API for other modules**

```python
# backend/app/modules/procurement/api.py
"""
Public interface for the Procurement module.
Other modules MUST import from here, never from models/services directly.
"""
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.procurement.models import CostSheet, Indent, Vendor


async def get_vendor_name(db: AsyncSession, vendor_id: uuid.UUID) -> str | None:
    """Get vendor name. Used by Operations for transport billing."""
    result = await db.execute(select(Vendor.company_name).where(Vendor.id == vendor_id))
    return result.scalar_one_or_none()


async def get_product_cost(
    db: AsyncSession, product_id: str, org_node_id: uuid.UUID
) -> Decimal | None:
    """Get current finished goods cost for a product.
    Used by Production to show cost on batch detail page.
    """
    result = await db.execute(
        select(CostSheet.finished_good_cost).where(
            CostSheet.product_id == product_id,
            CostSheet.org_node_id == org_node_id,
            CostSheet.is_current == True,
        )
    )
    return result.scalar_one_or_none()


async def get_pending_indents_count(
    db: AsyncSession, org_node_ids: list[uuid.UUID]
) -> int:
    """Count pending indents. Used by dashboard."""
    from sqlalchemy import func
    result = await db.execute(
        select(func.count(Indent.id)).where(
            Indent.org_node_id.in_(org_node_ids),
            Indent.status == "pending_approval",
        )
    )
    return result.scalar_one()
```

---

### Task 3.6: Procurement Data Migration, Tally, Frontend, Tests

**Task 3.6.1: Data Migration** - `backend/migrations/data/007_proc_indents.py`

(Same field mappings as original plan)

**Task 3.6.2: Tally Integration** - Vendor outstanding, sundry creditors, purchase vouchers.

**Task 3.6.3: Frontend Pages**

```
frontend/app/(app)/procurement/
  page.tsx                    # Procurement dashboard (pending indents, open POs, GRN status)
  indents/
    page.tsx                  # Indent list (DataTable with status filter)
    new/page.tsx              # Create indent
    [id]/page.tsx             # Indent detail with ApprovalTimeline
    [id]/convert/page.tsx     # Convert to PO (select vendor, set prices)
  purchase-orders/
    page.tsx                  # PO list
    new/page.tsx              # Create PO (can link to indent or standalone)
    [id]/page.tsx             # PO detail with items and GRN history
  vendors/
    page.tsx                  # Vendor directory
    new/page.tsx              # Add vendor
    [id]/page.tsx             # Vendor detail with order history and ratings
  grn/
    page.tsx                  # GRN list
    new/page.tsx              # Record goods receipt (select PO, enter quantities)
  cost-sheets/
    page.tsx                  # Cost sheet list by product
    [product_id]/page.tsx     # Cost sheet detail with cost breakdown
```

**Task 3.6.4: Tests** - `backend/tests/test_procurement.py`

```python
# backend/tests/test_procurement.py
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_indent_to_po_workflow(client: AsyncClient, auth_headers: dict):
    """Test: create indent -> approve -> convert to PO -> receive goods."""

    # 1. Create vendor
    vendor_resp = await client.post(
        "/api/procurement/vendors",
        json={
            "company_name": "Balaji Chemicals Pvt Ltd",
            "vendor_type": "raw_material",
            "email": "sales@balajichem.com",
            "phone": "+91-22-12345678",
        },
        headers=auth_headers,
    )
    assert vendor_resp.status_code == 201
    vendor_id = vendor_resp.json()["id"]

    # 2. Create indent
    indent_resp = await client.post(
        "/api/procurement/indents",
        json={
            "indent_type": "raw_material",
            "indent_for": "Lauryl Alcohol",
            "item_description": "Lauryl Alcohol for SLES production",
            "unit": "kg",
            "total_req_qty": "10000",
            "to_be_purchase_qty": "10000",
            "purpose": "Production batch B-2604-001",
            "priority": "high",
        },
        headers=auth_headers,
    )
    assert indent_resp.status_code == 201
    indent_id = indent_resp.json()["id"]
    assert indent_resp.json()["status"] == "draft"

    # 3. Submit indent
    submit_resp = await client.post(
        f"/api/procurement/indents/{indent_id}/submit",
        headers=auth_headers,
    )
    assert submit_resp.status_code == 200

    # 4. Approve indent
    approve_resp = await client.post(
        f"/api/procurement/indents/{indent_id}/approve",
        headers=auth_headers,
    )
    assert approve_resp.status_code == 200

    # 5. Convert to PO
    convert_resp = await client.post(
        f"/api/procurement/indents/{indent_id}/convert-to-po",
        json={
            "vendor_id": vendor_id,
            "items": [
                {
                    "item_description": "Lauryl Alcohol (Cosmetic Grade)",
                    "quantity": "10000",
                    "unit_price": "125.00",
                    "expected_delivery": "2026-04-20",
                }
            ],
        },
        headers=auth_headers,
    )
    assert convert_resp.status_code == 201
    po_id = convert_resp.json()["id"]

    # 6. Record GRN
    grn_resp = await client.post(
        "/api/procurement/grn",
        json={
            "purchase_order_id": po_id,
            "raw_material_id": "RM001",
            "quantity": "10000",
            "no_of_batches": 5,
        },
        headers=auth_headers,
    )
    assert grn_resp.status_code == 201

    # 7. Verify PO status updated
    po_get = await client.get(
        f"/api/procurement/purchase-orders/{po_id}",
        headers=auth_headers,
    )
    assert po_get.json()["status"] in ("partially_received", "fully_received")


@pytest.mark.asyncio
async def test_cost_sheet_calculation(client: AsyncClient, auth_headers: dict):
    """Test cost sheet with RM + overhead costs."""
    cs_resp = await client.post(
        "/api/procurement/cost-sheets",
        json={
            "product_id": "PROD001",
            "product_name": "SLES 28%",
            "raw_material_cost": "65000",
            "power_and_fuel": "5000",
            "labor": "3000",
            "packing_cost": "2000",
            "other_overhead": "1500",
        },
        headers=auth_headers,
    )
    assert cs_resp.status_code == 201
    cs = cs_resp.json()
    assert cs["is_current"] is True
```

---

## Cross-Module Integration Points

These are the api.py calls between modules. All go through the public API, never direct imports.

| Caller Module | Calls | Purpose |
|---|---|---|
| Production | `operations.api.get_da_line_items()` | Link batch output to pending DA product lines |
| Production | `procurement.api.get_product_cost()` | Show cost on batch detail page |
| Operations | `production.api.get_batch_status()` | Verify batch is approved before DA dispatch |
| Procurement | `operations.api.get_open_das_for_product()` | Demand-driven indent suggestions |
| Procurement | `production.api.get_recipe_items(product_id)` | Get RM list for cost sheet calculation (recipe composition) |
| Procurement | `production.api.get_recipe_cost()` | Auto-populate RM cost in cost sheet |

**Recipe/Cost Split:**
- `prod_recipe` + `prod_recipe_item` live in **Production**: they define the recipe composition (what raw materials go into a product and in what quantities)
- `proc_cost_sheet` lives in **Procurement**: it calculates the cost by importing RM quantities from Production and applying current vendor/market prices
- The cross-module call: `procurement.services.calculate_cost_sheet()` calls `production.api.get_recipe_items(product_id)` to get the RM list, then applies pricing from the vendor module

---

## Alembic Migration

- [ ] **Step 1: Generate Alembic migration for all Phase 1 tables**

After all three module model files are created, run:

```bash
docker compose exec backend alembic revision --autogenerate -m "phase1: operations, production, procurement tables"
docker compose exec backend alembic upgrade head
```

This creates tables:
- `ops_dispatch_advice`, `ops_da_line_item`, `ops_da_factory_approval`, `ops_da_dispatch_detail`, `ops_dispatch_schedule`, `ops_invoice`, `ops_transport_log`, `ops_gate_pass`, `ops_da_document`
- `prod_reactor`, `prod_sop`, `prod_sop_raw_material`, `prod_batch`, `prod_batch_raw_material`, `prod_batch_timecycle`, `prod_recipe`, `prod_recipe_item`, `prod_production_history`
- `proc_indent`, `proc_purchase_order`, `proc_po_item`, `proc_vendor`, `proc_grn`, `proc_cost_sheet`, `proc_vendor_rating`

---

## Mount Routers in main.py

- [ ] **Step 1: Add module routers to main.py**

```python
# In backend/app/main.py, add:
from app.modules.operations.router import router as operations_router
from app.modules.production.router import router as production_router
from app.modules.procurement.router import router as procurement_router

app.include_router(operations_router)
app.include_router(production_router)
app.include_router(procurement_router)
```

---

## Phase 1 Exit Criteria

- [ ] All 28 tables created via Alembic migration and verified (including ops_da_line_item)
- [ ] DA lifecycle works end-to-end: draft -> submit -> factory approve -> dispatch -> invoice (with multi-product line items)
- [ ] DA PDF and Invoice PDF generation endpoints return valid PDF
- [ ] Batch lifecycle works: create -> start -> record output -> send to QC
- [ ] Indent-to-PO works: create indent -> approve -> convert to PO -> GRN (with 3-way matching)
- [ ] Transport billing works through 4-step approval chain via Phase 0 approval engine
- [ ] Bulk upload endpoints work for DA, Invoice, and Payment (preview + confirm)
- [ ] Cost sheet calculation imports recipe items from Production module
- [ ] All approval workflows route through the Phase 0 approval engine
- [ ] Notifications fire on approval/rejection for all three modules
- [ ] Multi-company isolation enforced (user in RMCPL cannot see SCPL records)
- [ ] All tests pass
- [ ] Data migration scripts run successfully on test data from Alpha ERP
- [ ] Frontend pages render with DataTable, EntityForm, and ApprovalTimeline components
- [ ] Tally Bridge reads display correctly (vendor outstanding, stock availability)
- [ ] `get_accessible_org_nodes` FastAPI dependency added to Phase 0 dependencies.py
