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
