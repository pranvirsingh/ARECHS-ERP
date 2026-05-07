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
    test_type: Mapped[str] = mapped_column(
        String(30), default="production"
    )  # production or incoming_rm
    ar_number: Mapped[Optional[str]] = mapped_column(
        String(50), index=True
    )  # Analytical Report number, auto-generated on QA approval for incoming RM
    grn_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True)
    )  # Links to proc_grn for incoming RM tests (no hard FK to avoid circular import)
    raw_material_spec_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qc_raw_material_spec.id")
    )  # Links to raw material spec for incoming RM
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
    complaint = relationship("QcCustomerComplaint", back_populates="capas", foreign_keys=[complaint_id])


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

    # Missing fields from Alpha ERP CustomerComplaint.vb
    invoice_no: Mapped[str | None] = mapped_column(String(100))
    sample_supplied: Mapped[str | None] = mapped_column(String(255))
    nature_of_complaints: Mapped[str | None] = mapped_column(String(255))
    attachment_name: Mapped[str | None] = mapped_column(String(255))
    attachment_size: Mapped[str | None] = mapped_column(String(50))
    complaint_importance: Mapped[str | None] = mapped_column(String(50))
    cust_representative: Mapped[str | None] = mapped_column(String(255))
    region_id: Mapped[str | None] = mapped_column(String(50))
    division_id: Mapped[str | None] = mapped_column(String(50))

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
    comments = relationship("QcComplaintComment", back_populates="complaint", cascade="all, delete-orphan")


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


class QcComplaintComment(Base, UUIDMixin, TimestampMixin):
    """Threaded follow-up comments on customer complaints. Source: Alpha ERP t_CustComments"""
    __tablename__ = "qc_complaint_comment"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    complaint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("qc_customer_complaint.id"), index=True)
    comment_text: Mapped[str | None] = mapped_column(Text)
    comment_by: Mapped[str | None] = mapped_column(String(255))
    attachment_path: Mapped[str | None] = mapped_column(String(500))

    complaint = relationship("QcCustomerComplaint", back_populates="comments")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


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


class QcSpecialInstruction(Base, UUIDMixin, TimestampMixin):
    """Master lookup for special instructions on specs. Source: Alpha ERP Mst_SpecialInstruction"""
    __tablename__ = "qc_special_instruction"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    instruction_text: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class QcNatureOfComplaint(Base, UUIDMixin, TimestampMixin):
    """Master lookup for complaint nature categories. Source: Alpha ERP t_NatureOfComplaints"""
    __tablename__ = "qc_nature_of_complaint"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class QcRawMaterialSpec(Base, UUIDMixin, TimestampMixin):
    """Raw material specification header. Source: Alpha ERP t_RawMaterialSpecifications"""
    __tablename__ = "qc_raw_material_spec"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    raw_material_id: Mapped[str | None] = mapped_column(String(50), index=True)
    raw_material_name: Mapped[str | None] = mapped_column(String(255))
    factory_spec_param_id: Mapped[str | None] = mapped_column(String(50))
    shelf_life_months: Mapped[int | None] = mapped_column(Integer)
    special_instruction_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    detail_lines = relationship("QcRawMaterialSpecDetail", back_populates="spec", cascade="all, delete-orphan")
    legacy_rm_spec_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class QcRawMaterialSpecDetail(Base, UUIDMixin, TimestampMixin):
    """Raw material specification parameter detail. Source: Alpha ERP t_RawFactorySpecifications"""
    __tablename__ = "qc_raw_material_spec_detail"

    spec_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("qc_raw_material_spec.id"), index=True)
    parameter_id: Mapped[str | None] = mapped_column(String(50))
    spec_text: Mapped[str | None] = mapped_column(String(255))
    range_from: Mapped[str | None] = mapped_column(String(50))
    range_to: Mapped[str | None] = mapped_column(String(50))
    range_rule: Mapped[str | None] = mapped_column(String(50))

    spec = relationship("QcRawMaterialSpec", back_populates="detail_lines")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
