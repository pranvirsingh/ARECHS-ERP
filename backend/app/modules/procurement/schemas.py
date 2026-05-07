# backend/app/modules/procurement/schemas.py
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


# --- Indent Item ---

class IndentItemCreate(BaseModel):
    item_name: str | None = None
    item_specifications: str | None = None
    required_qty: Decimal | None = None
    unit: str | None = None


class IndentItemResponse(BaseModel):
    id: uuid.UUID
    item_name: str | None
    item_specifications: str | None
    required_qty: Decimal | None
    unit: str | None

    class Config:
        from_attributes = True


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
    lead_time: int | None = None
    indenter_name: str | None = None
    indent_date: date | None = None
    department_name: str | None = None
    special_remark: str | None = None
    project_name: str | None = None
    customer_name: str | None = None
    items: list[IndentItemCreate] = []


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
    lead_time: int | None = None
    indenter_name: str | None = None
    indent_date: date | None = None
    department_name: str | None = None
    special_remark: str | None = None
    project_name: str | None = None
    customer_name: str | None = None
    items: list[IndentItemResponse] = []
    created_at: datetime | None = None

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
    basic_amount: Decimal | None = None
    gst_amount: Decimal | None = None
    other_charges: Decimal | None = None
    department: str | None = None
    credit_period: int | None = None
    category: str | None = None
    vendor_email: str | None = None
    is_approved_vendor: bool = False
    is_management_approval_required: bool = False
    comparative_path: str | None = None
    six_months_trend_path: str | None = None
    technical_assessment_path: str | None = None
    coa_path: str | None = None
    po_approval_path: str | None = None
    po_file_path: str | None = None
    doer_name: str | None = None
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
    basic_amount: Decimal | None = None
    gst_amount: Decimal | None = None
    other_charges: Decimal | None = None
    department: str | None = None
    credit_period: int | None = None
    category: str | None = None
    doer_name: str | None = None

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
    vendor_name: str | None = None
    business_type: str | None = None
    billing_address: str | None = None
    shipping_address: str | None = None
    state: str | None = None
    country: str | None = None
    ifsc_swift_code: str | None = None
    vendor_category: str | None = None
    contract_validity: str | None = None
    approval_status: str | None = None
    iso_certification: str | None = None
    registration_type: str | None = None
    msme_udyam_reg: str | None = None
    legal_documents: str | None = None


class VendorUpdateRequest(VendorCreateRequest):
    is_active: bool | None = None
    is_evaluation_done: bool | None = None
    sample_collected: bool | None = None
    sample_tested: bool | None = None
    documentation_done: bool | None = None
    site_audit_done: bool | None = None


class VendorResponse(BaseModel):
    id: uuid.UUID
    company_name: str
    vendor_type: str | None
    email: str | None
    phone: str | None
    is_active: bool
    vendor_name: str | None = None
    business_type: str | None = None
    billing_address: str | None = None
    shipping_address: str | None = None
    state: str | None = None
    country: str | None = None
    ifsc_swift_code: str | None = None
    vendor_category: str | None = None
    contract_validity: str | None = None
    approval_status: str | None = None
    iso_certification: str | None = None
    msme_udyam_reg: str | None = None
    is_evaluation_done: bool = False
    sample_collected: bool = False
    sample_tested: bool = False
    documentation_done: bool = False
    site_audit_done: bool = False

    class Config:
        from_attributes = True


# --- GRN Item + Lot ---

class GRNItemLotCreate(BaseModel):
    lot_number: str | None = None
    lot_qty: Decimal | None = None
    imi_number: str | None = None


class GRNItemLotResponse(BaseModel):
    id: uuid.UUID
    lot_number: str | None
    lot_qty: Decimal | None
    imi_number: str | None

    class Config:
        from_attributes = True


class GRNItemCreate(BaseModel):
    item_id: str | None = None
    item_name: str | None = None
    po_qty: Decimal | None = None
    shipped_qty: Decimal | None = None
    billed_qty: Decimal | None = None
    received_qty: Decimal | None = None
    uom: str | None = None
    imi_number: str | None = None
    item_amount: Decimal | None = None
    lots: list[GRNItemLotCreate] = []


class GRNItemResponse(BaseModel):
    id: uuid.UUID
    item_id: str | None
    item_name: str | None
    po_qty: Decimal | None
    shipped_qty: Decimal | None
    billed_qty: Decimal | None
    received_qty: Decimal | None
    uom: str | None
    imi_number: str | None
    item_amount: Decimal | None
    lots: list[GRNItemLotResponse] = []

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
    transporter_name: str | None = None
    lr_no: str | None = None
    vehicle_no: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    freight_mode: str | None = None
    stores_person: str | None = None
    material_category: str | None = None
    imi_number: str | None = None
    items: list[GRNItemCreate] = []


class GRNResponse(BaseModel):
    id: uuid.UUID
    grn_number: str
    purchase_order_id: uuid.UUID
    raw_material_id: str | None
    quantity: Decimal
    receipt_date: date
    inspection_status: str
    transporter_name: str | None = None
    lr_no: str | None = None
    vehicle_no: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    freight_mode: str | None = None
    stores_person: str | None = None
    material_category: str | None = None
    imi_number: str | None = None
    items: list[GRNItemResponse] = []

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


# --- Quality Inspection ---

class QCInspectionItemCreate(BaseModel):
    item_name: str | None = None
    received_qty: Decimal | None = None
    approved_qty: Decimal | None = None
    pending_qty: Decimal | None = None
    uom: str | None = None


class QCInspectionItemResponse(BaseModel):
    id: uuid.UUID
    item_name: str | None
    received_qty: Decimal | None
    approved_qty: Decimal | None
    pending_qty: Decimal | None
    uom: str | None

    class Config:
        from_attributes = True


class QCInspectionCreate(BaseModel):
    grn_id: uuid.UUID | None = None
    imi_number: str | None = None
    quality_approval: str | None = None
    department: str | None = None
    approved_by: str | None = None
    remarks: str | None = None
    items: list[QCInspectionItemCreate] = []


class QCInspectionResponse(BaseModel):
    id: uuid.UUID
    grn_id: uuid.UUID | None
    imi_number: str | None
    quality_approval: str | None
    department: str | None
    approved_by: str | None
    remarks: str | None
    items: list[QCInspectionItemResponse] = []
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Goods Acceptance ---

class GoodsAcceptanceItemCreate(BaseModel):
    store_items: str | None = None
    uom: str | None = None
    accepted_qty: Decimal | None = None
    store_qty: Decimal | None = None
    pending_qty: Decimal | None = None


class GoodsAcceptanceItemResponse(BaseModel):
    id: uuid.UUID
    store_items: str | None
    uom: str | None
    accepted_qty: Decimal | None
    store_qty: Decimal | None
    pending_qty: Decimal | None

    class Config:
        from_attributes = True


class GoodsAcceptanceCreate(BaseModel):
    grn_id: uuid.UUID | None = None
    imi_number: str | None = None
    po_number: str | None = None
    stores_person: str | None = None
    remarks: str | None = None
    items: list[GoodsAcceptanceItemCreate] = []


class GoodsAcceptanceResponse(BaseModel):
    id: uuid.UUID
    grn_id: uuid.UUID | None
    imi_number: str | None
    po_number: str | None
    stores_person: str | None
    remarks: str | None
    items: list[GoodsAcceptanceItemResponse] = []
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Rejected Material Return ---

class RejectedReturnItemCreate(BaseModel):
    item_name: str | None = None
    received_qty: Decimal | None = None
    approved_qty: Decimal | None = None
    reject_qty: Decimal | None = None
    uom: str | None = None


class RejectedReturnItemResponse(BaseModel):
    id: uuid.UUID
    item_name: str | None
    received_qty: Decimal | None
    approved_qty: Decimal | None
    reject_qty: Decimal | None
    uom: str | None

    class Config:
        from_attributes = True


class RejectedReturnCreate(BaseModel):
    grn_id: uuid.UUID | None = None
    po_number: str | None = None
    imi_number: str | None = None
    vendor_name: str | None = None
    goods_returned: bool = False
    transport_name: str | None = None
    lr_no: str | None = None
    lr_date: date | None = None
    remarks: str | None = None
    items: list[RejectedReturnItemCreate] = []


class RejectedReturnResponse(BaseModel):
    id: uuid.UUID
    grn_id: uuid.UUID | None
    po_number: str | None
    imi_number: str | None
    vendor_name: str | None
    goods_returned: bool
    transport_name: str | None
    lr_no: str | None
    lr_date: date | None
    remarks: str | None
    items: list[RejectedReturnItemResponse] = []
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Bill Approval ---

class BillApprovalCreate(BaseModel):
    purchase_order_id: uuid.UUID | None = None
    po_number: str | None = None
    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    basic_amount: Decimal | None = None
    gst_amount: Decimal | None = None
    other_charges: Decimal | None = None
    amount_deductions: Decimal | None = None
    final_payable_amount: Decimal | None = None
    payment_mode: str | None = None
    doer_name: str | None = None
    remark: str | None = None
    imi_number: str | None = None
    # Checklist statuses
    invoice_copy_status: str | None = None
    po_qty_rate_status: str | None = None
    indent_copy_status: str | None = None
    tally_entry_status: str | None = None
    advance_status: str | None = None
    debit_note_status: str | None = None
    gst_hold_status: str | None = None
    retention_status: str | None = None
    grn_status: str | None = None


class BillApprovalStatusUpdate(BaseModel):
    bill_status: str
    remark: str | None = None


class BillApprovalResponse(BaseModel):
    id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    po_number: str | None
    vendor_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    bill_status: str
    final_payable_amount: Decimal | None
    basic_amount: Decimal | None
    gst_amount: Decimal | None
    other_charges: Decimal | None
    amount_deductions: Decimal | None
    payment_mode: str | None
    doer_name: str | None
    remark: str | None
    imi_number: str | None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Payment Approval ---

class PaymentApprovalCreate(BaseModel):
    bill_approval_id: uuid.UUID | None = None
    po_number: str | None = None
    bill_invoice_no: str | None = None
    payment_mode: str | None = None
    cheque_no: str | None = None
    cheque_date: date | None = None
    approve_amount: Decimal | None = None
    doer_name: str | None = None
    remarks: str | None = None


class PaymentApprovalStatusUpdate(BaseModel):
    payment_status: str
    remarks: str | None = None


class PaymentApprovalResponse(BaseModel):
    id: uuid.UUID
    bill_approval_id: uuid.UUID | None
    po_number: str | None
    bill_invoice_no: str | None
    payment_status: str
    payment_mode: str | None
    cheque_no: str | None
    cheque_date: date | None
    approve_amount: Decimal | None
    doer_name: str | None
    remarks: str | None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- MD Cheque Approval ---

class MDChequeCreate(BaseModel):
    bill_approval_id: uuid.UUID | None = None
    po_number: str | None = None
    cheque_number: str | None = None
    payment_mode: str | None = None
    doer_name: str | None = None
    remarks: str | None = None


class MDChequeResponse(BaseModel):
    id: uuid.UUID
    bill_approval_id: uuid.UUID | None
    po_number: str | None
    cheque_number: str | None
    payment_mode: str | None
    signed_by_md: bool
    cheque_signed_date: date | None
    doer_name: str | None
    remarks: str | None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Cheque Handover ---

class ChequeHandoverCreate(BaseModel):
    bill_approval_id: uuid.UUID | None = None
    po_number: str | None = None
    invoice_number: str | None = None
    cheque_number: str | None = None
    cheque_date: date | None = None
    date_of_handover: date | None = None
    doer_name: str | None = None
    remarks: str | None = None


class ChequeHandoverResponse(BaseModel):
    id: uuid.UUID
    bill_approval_id: uuid.UUID | None
    po_number: str | None
    invoice_number: str | None
    cheque_number: str | None
    cheque_date: date | None
    date_of_handover: date | None
    doer_name: str | None
    remarks: str | None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Entry Release Payment ---

class EntryReleaseCreate(BaseModel):
    bill_approval_id: uuid.UUID | None = None
    po_number: str | None = None
    invoice_number: str | None = None
    cheque_number: str | None = None
    bank_entry_date: date | None = None
    doer_name: str | None = None
    remarks: str | None = None


class EntryReleaseResponse(BaseModel):
    id: uuid.UUID
    bill_approval_id: uuid.UUID | None
    po_number: str | None
    invoice_number: str | None
    cheque_number: str | None
    bank_entry_date: date | None
    cheque_status: str | None
    doer_name: str | None
    remarks: str | None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Freight Approval ---

class FreightApprovalCreate(BaseModel):
    grn_id: uuid.UUID | None = None
    freight_amount: Decimal | None = None
    bill_copy_path: str | None = None


class FreightApprovalResponse(BaseModel):
    id: uuid.UUID
    grn_id: uuid.UUID | None
    freight_amount: Decimal | None
    bill_copy_path: str | None
    is_approved: bool
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Supplier Follow Up ---

class FollowUpCreate(BaseModel):
    purchase_order_id: uuid.UUID | None = None
    po_number: str | None = None
    delivery_info: str | None = None


class FollowUpResponse(BaseModel):
    id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    po_number: str | None
    follow_up_done: bool
    delivery_info: str | None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


# --- Help Ticket ---

class HelpTicketCreate(BaseModel):
    ticket_raised_by: str | None = None
    assign_to: str | None = None
    issue: str | None = None
    reference_no: str | None = None
    vendor_transporter_name: str | None = None


class HelpTicketResolveClose(BaseModel):
    remark: str | None = None


class HelpTicketResponse(BaseModel):
    id: uuid.UUID
    ticket_no: str | None
    ticket_raised_by: str | None
    assign_to: str | None
    issue: str | None
    reference_no: str | None
    vendor_transporter_name: str | None
    ticket_status: str
    is_ticket_resolved: bool
    ticket_resolved_remark: str | None
    ticket_closed_remark: str | None
    created_at: datetime | None = None

    class Config:
        from_attributes = True
