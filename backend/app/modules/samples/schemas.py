# backend/app/modules/samples/schemas.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


# --- Step 1: Sales creates requisition ---

class SampleRequisitionCreate(BaseModel):
    customer_name: str
    customer_code: str | None = None
    customer_contact: str | None = None
    customer_email: str | None = None
    customer_address: str | None = None
    customer_city: str | None = None
    customer_country: str | None = None
    purpose: str | None = None
    product_id: str | None = None
    product_name: str | None = None
    sample_type: str | None = None  # standard, custom, trial
    quantity: Decimal | None = None
    unit: str | None = None
    special_instructions: str | None = None


# --- Step 2: HOD approval ---

class SampleHODApproval(BaseModel):
    approved: bool = True
    remarks: str | None = None


# --- Step 3: QC spec approval ---

class SampleQCSpecApproval(BaseModel):
    qc_grade: str | None = None
    qc_batch_no: str | None = None
    remarks: str | None = None


# --- Step 4: QC preparation ---

class SampleQCPreparation(BaseModel):
    preparation_remarks: str | None = None


# --- Step 5: COA attach ---

class SampleCOAAttach(BaseModel):
    coa_file_path: str


# --- Step 6: Stores packing ---

class SampleStoresPacking(BaseModel):
    packing_details: str | None = None
    label_printed: bool = True


# --- Step 7: Dispatch ---

class SampleDispatch(BaseModel):
    courier_name: str | None = None
    tracking_number: str | None = None
    remarks: str | None = None


# --- Step 8: Receipt confirmation ---

class SampleReceiptConfirm(BaseModel):
    received_date: date


# --- Step 9: PO follow-up ---

class SamplePOFollowUp(BaseModel):
    po_number: str | None = None
    po_date: date | None = None
    po_value: Decimal | None = None
    remarks: str | None = None


# --- Response schemas ---

class SampleRequisitionResponse(BaseModel):
    id: uuid.UUID
    org_node_id: uuid.UUID
    requisition_number: str
    requisition_date: date

    # Step 1
    customer_name: str | None
    customer_code: str | None
    customer_contact: str | None
    customer_email: str | None
    customer_address: str | None
    customer_city: str | None
    customer_country: str | None
    purpose: str | None
    requested_by: uuid.UUID | None
    requested_by_name: str | None
    product_id: str | None
    product_name: str | None
    sample_type: str | None
    quantity: Decimal | None
    unit: str | None
    special_instructions: str | None

    # Step 2
    hod_approved: bool
    hod_approved_by: uuid.UUID | None
    hod_approved_date: datetime | None
    hod_remarks: str | None

    # Step 3
    qc_spec_approved: bool
    qc_spec_approved_by: uuid.UUID | None
    qc_spec_approved_date: datetime | None
    qc_grade: str | None
    qc_batch_no: str | None
    qc_spec_remarks: str | None

    # Step 4
    qc_prepared: bool
    qc_prepared_by: uuid.UUID | None
    qc_prepared_date: datetime | None
    qc_preparation_remarks: str | None

    # Step 5
    coa_attached: bool
    coa_file_path: str | None
    coa_attached_by: uuid.UUID | None
    coa_attached_date: datetime | None

    # Step 6
    stores_packed: bool
    stores_packed_by: uuid.UUID | None
    stores_packed_date: datetime | None
    packing_details: str | None
    label_printed: bool

    # Step 7
    dispatched: bool
    dispatched_by: uuid.UUID | None
    dispatched_date: datetime | None
    courier_name: str | None
    tracking_number: str | None
    dispatch_remarks: str | None

    # Step 8
    customer_received: bool
    customer_received_date: date | None
    receipt_confirmed_by: uuid.UUID | None

    # Step 9
    po_received: bool
    po_number: str | None
    po_date: date | None
    po_value: Decimal | None
    follow_up_remarks: str | None

    # Workflow
    current_step: int
    status: str
    approval_instance_id: uuid.UUID | None

    created_by: uuid.UUID | None
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True


class SampleRequisitionListResponse(BaseModel):
    items: list[SampleRequisitionResponse]
    total: int
    page: int
    page_size: int
