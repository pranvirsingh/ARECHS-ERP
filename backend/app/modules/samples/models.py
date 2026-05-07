# backend/app/modules/samples/models.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class SampleRequisition(Base, UUIDMixin, TimestampMixin):
    """
    Cross-module sample requisition. Tracks a sample from request through delivery.
    Source: Alpha ERP SampleRequisition/ (22 ASPX pages, 10-step workflow)

    Each department sees this record filtered by current_step:
    - Sales: steps 1, 8, 9 (create, confirm receipt, track PO)
    - HOD: step 2 (approve/reject)
    - QC: steps 3, 4, 5 (approve spec, prepare, attach COA)
    - Stores: step 6 (pack and label)
    - Operations: step 7 (dispatch)
    """
    __tablename__ = "sample_requisition"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    requisition_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    requisition_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())

    # Step 1: Sales creates (who wants the sample, what for)
    customer_name: Mapped[str | None] = mapped_column(String(255))
    customer_code: Mapped[str | None] = mapped_column(String(50))
    customer_contact: Mapped[str | None] = mapped_column(String(255))
    customer_email: Mapped[str | None] = mapped_column(String(255))
    customer_address: Mapped[str | None] = mapped_column(Text)
    customer_city: Mapped[str | None] = mapped_column(String(100))
    customer_country: Mapped[str | None] = mapped_column(String(100))
    purpose: Mapped[str | None] = mapped_column(Text)  # Why they need the sample
    requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    requested_by_name: Mapped[str | None] = mapped_column(String(255))

    # What product/sample
    product_id: Mapped[str | None] = mapped_column(String(50))
    product_name: Mapped[str | None] = mapped_column(String(255))
    sample_type: Mapped[str | None] = mapped_column(String(100))  # standard, custom, trial
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(50))
    special_instructions: Mapped[str | None] = mapped_column(Text)

    # Step 2: HOD approval
    hod_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    hod_approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    hod_approved_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hod_remarks: Mapped[str | None] = mapped_column(Text)

    # Step 3: QC spec approval
    qc_spec_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    qc_spec_approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    qc_spec_approved_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qc_grade: Mapped[str | None] = mapped_column(String(100))
    qc_batch_no: Mapped[str | None] = mapped_column(String(100))
    qc_spec_remarks: Mapped[str | None] = mapped_column(Text)

    # Step 4: QC preparation
    qc_prepared: Mapped[bool] = mapped_column(Boolean, default=False)
    qc_prepared_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    qc_prepared_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qc_preparation_remarks: Mapped[str | None] = mapped_column(Text)

    # Step 5: COA attached
    coa_attached: Mapped[bool] = mapped_column(Boolean, default=False)
    coa_file_path: Mapped[str | None] = mapped_column(String(500))
    coa_attached_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    coa_attached_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Step 6: Stores packing
    stores_packed: Mapped[bool] = mapped_column(Boolean, default=False)
    stores_packed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    stores_packed_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    packing_details: Mapped[str | None] = mapped_column(Text)
    label_printed: Mapped[bool] = mapped_column(Boolean, default=False)

    # Step 7: Operations dispatch
    dispatched: Mapped[bool] = mapped_column(Boolean, default=False)
    dispatched_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    dispatched_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    courier_name: Mapped[str | None] = mapped_column(String(255))
    tracking_number: Mapped[str | None] = mapped_column(String(255))
    dispatch_remarks: Mapped[str | None] = mapped_column(Text)

    # Step 8: Customer receipt confirmation
    customer_received: Mapped[bool] = mapped_column(Boolean, default=False)
    customer_received_date: Mapped[date | None] = mapped_column(Date)
    receipt_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    # Step 9: PO follow-up
    po_received: Mapped[bool] = mapped_column(Boolean, default=False)
    po_number: Mapped[str | None] = mapped_column(String(100))
    po_date: Mapped[date | None] = mapped_column(Date)
    po_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    follow_up_remarks: Mapped[str | None] = mapped_column(Text)

    # Workflow tracking
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    # draft, pending_hod, pending_qc_spec, pending_qc_prep, pending_coa,
    # pending_packing, pending_dispatch, pending_receipt, pending_po, closed, rejected

    approval_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_instance.id")
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    legacy_sample_req_id: Mapped[int | None] = mapped_column(Integer)
