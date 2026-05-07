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
    test_type: str = "production"  # production or incoming_rm
    grn_id: uuid.UUID | None = None  # Links to proc_grn for incoming RM tests
    raw_material_spec_id: uuid.UUID | None = None  # Links to raw material spec for incoming RM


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
    test_type: str
    ar_number: str | None
    grn_id: uuid.UUID | None
    raw_material_spec_id: uuid.UUID | None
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


class RdProjectCommentResponse(BaseModel):
    id: uuid.UUID
    comment_type: str
    content: str
    created_by: uuid.UUID | None
    created_at: datetime

    class Config:
        from_attributes = True


class RdProjectResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    project_name: str
    duration_days: int | None
    priority_level: str
    product: str | None
    consultant: str | None = None
    status: str
    start_date: date | None
    completion_date: date | None
    actual_completion_date: date | None
    close_reason: str | None
    comments: list[RdProjectCommentResponse] = []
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
