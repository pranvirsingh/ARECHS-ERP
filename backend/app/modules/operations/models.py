import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text,
    func, text,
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
    dispatch_form: Mapped[str | None] = mapped_column(String(50))  # Legacy: DispatchForm
    invoice_type: Mapped[str | None] = mapped_column(String(50))

    # Actual dispatch date (user-entered on screen, may differ from da_date)
    # Legacy: ScreenDpDate
    screen_dispatch_date: Mapped[date | None] = mapped_column(Date)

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
    in_tally: Mapped[bool | None] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=True)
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
    Old table: t_DispatchInvoice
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
    in_tally: Mapped[bool | None] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=True)
    created_from_tally: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)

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
