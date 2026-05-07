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
    dispatch_form: str | None = None
    invoice_type: str | None = None
    screen_dispatch_date: date | None = None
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


# --- Dispatch Record ---

class DispatchRecordRequest(BaseModel):
    mode_of_dispatch: str | None = None
    lr_number: str | None = None
    lr_date: date | None = None
    vehicle_number: str | None = None
    transporter_name: str | None = None
    invoice_number: str | None = None
    remarks: str | None = None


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
