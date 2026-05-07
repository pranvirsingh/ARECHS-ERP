import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr


# --------------------------------------------------------------------------
# Contact
# --------------------------------------------------------------------------
class ContactBase(BaseModel):
    first_name: str
    last_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    title: Optional[str] = None
    company: Optional[str] = None
    website: Optional[str] = None
    linkedin_url: Optional[str] = None
    contact_type: str = "lead"
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    tags: Optional[list[str]] = None
    priority: str = "normal"
    next_action: Optional[str] = None
    follow_up_at: Optional[datetime] = None
    notes: Optional[str] = None
    distributor_id: Optional[uuid.UUID] = None
    tally_ledger_name: Optional[str] = None


class ContactCreate(ContactBase):
    pass


class ContactUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    title: Optional[str] = None
    company: Optional[str] = None
    contact_type: Optional[str] = None
    tags: Optional[list[str]] = None
    priority: Optional[str] = None
    notes: Optional[str] = None
    follow_up_at: Optional[datetime] = None
    next_action: Optional[str] = None
    tally_ledger_name: Optional[str] = None


class ContactResponse(ContactBase):
    id: uuid.UUID
    full_name: str
    org_node_id: uuid.UUID
    owner_id: Optional[uuid.UUID] = None
    email_status: Optional[str] = None
    email_engagement_score: int = 0
    source_system: Optional[str] = None
    is_active: bool = True
    created_at: datetime
    updated_at: Optional[datetime] = None
    tally_outstanding: Optional[float] = None  # populated via Tally Bridge

    class Config:
        from_attributes = True


class ContactList(BaseModel):
    items: list[ContactResponse]
    total: int
    page: int
    page_size: int


# --------------------------------------------------------------------------
# Distributor
# --------------------------------------------------------------------------
class DistributorCreate(BaseModel):
    company_name: str
    website: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    region: Optional[str] = None
    postal_code: Optional[str] = None
    specialization: Optional[str] = None
    business_units: Optional[list[str]] = None
    target_industries: Optional[list[str]] = None


class DistributorUpdate(BaseModel):
    company_name: Optional[str] = None
    website: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[EmailStr] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    region: Optional[str] = None
    specialization: Optional[str] = None
    business_units: Optional[list[str]] = None


class DistributorResponse(BaseModel):
    id: uuid.UUID
    company_name: str
    website: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    region: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    specialization: Optional[str] = None
    business_units: Optional[list[str]] = None
    enrichment_confidence: Optional[str] = None
    email_engagement_status: Optional[str] = None
    total_emails_sent: int = 0
    total_emails_replied: int = 0
    contact_count: Optional[int] = None
    is_active: bool = True
    created_at: datetime

    class Config:
        from_attributes = True


class DistributorGeoPoint(BaseModel):
    """Lightweight schema for the coverage map geo endpoint."""
    id: uuid.UUID
    company_name: str
    latitude: float
    longitude: float
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    region: Optional[str] = None
    business_units: list[str] = []
    product_type: Optional[str] = None
    enrichment_confidence: Optional[str] = None
    email_engagement_status: Optional[str] = None
    total_emails_sent: int = 0
    total_emails_replied: int = 0
    website: Optional[str] = None
    scrape_status: Optional[str] = None


class GapAnalysisItem(BaseModel):
    state: str
    coverage: str  # "none" | "limited"
    distributor_count: int
    recommendation: str


# --------------------------------------------------------------------------
# Lead
# --------------------------------------------------------------------------
class LeadCreate(BaseModel):
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    title: Optional[str] = None
    lead_type: Optional[str] = None
    source: Optional[str] = None
    business_unit: Optional[str] = None
    notes: Optional[str] = None


class LeadUpdate(BaseModel):
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    lead_type: Optional[str] = None
    status: Optional[str] = None
    score: Optional[int] = None
    assigned_to: Optional[uuid.UUID] = None
    notes: Optional[str] = None


class LeadResponse(BaseModel):
    id: uuid.UUID
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    title: Optional[str] = None
    lead_type: Optional[str] = None
    status: str
    score: int
    assigned_to: Optional[uuid.UUID] = None
    source: Optional[str] = None
    business_unit: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Enquiry
# --------------------------------------------------------------------------
class EnquiryCreate(BaseModel):
    contact_id: Optional[uuid.UUID] = None
    lead_id: Optional[uuid.UUID] = None
    status: str = "open"
    priority: str = "normal"
    source: Optional[str] = None
    business_unit: Optional[str] = None
    product_requirements: Optional[list[dict]] = None
    description: Optional[str] = None
    remarks: Optional[str] = None


class EnquiryUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    product_requirements: Optional[list[dict]] = None
    description: Optional[str] = None
    remarks: Optional[str] = None


class EnquiryResponse(BaseModel):
    id: uuid.UUID
    enquiry_number: Optional[str] = None
    status: str
    priority: str
    contact_id: Optional[uuid.UUID] = None
    lead_id: Optional[uuid.UUID] = None
    assigned_to: Optional[uuid.UUID] = None
    source: Optional[str] = None
    business_unit: Optional[str] = None
    product_requirements: Optional[list[dict]] = None
    description: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Follow-Up
# --------------------------------------------------------------------------
class FollowUpCreate(BaseModel):
    contact_id: Optional[uuid.UUID] = None
    enquiry_id: Optional[uuid.UUID] = None
    assigned_to: uuid.UUID
    scheduled_at: datetime
    follow_up_type: str  # call, email, visit, meeting, whatsapp
    notes: Optional[str] = None


class FollowUpUpdate(BaseModel):
    scheduled_at: Optional[datetime] = None
    follow_up_type: Optional[str] = None
    notes: Optional[str] = None
    outcome: Optional[str] = None
    completed_at: Optional[datetime] = None


class FollowUpResponse(BaseModel):
    id: uuid.UUID
    contact_id: Optional[uuid.UUID] = None
    enquiry_id: Optional[uuid.UUID] = None
    assigned_to: uuid.UUID
    scheduled_at: datetime
    completed_at: Optional[datetime] = None
    follow_up_type: str
    notes: Optional[str] = None
    outcome: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Activity
# --------------------------------------------------------------------------
class ActivityCreate(BaseModel):
    entity_type: str  # contact, distributor, lead, deal, enquiry
    entity_id: uuid.UUID
    activity_type: str  # call, email, meeting, note, status_change, visit, whatsapp
    subject: Optional[str] = None
    body: Optional[str] = None
    metadata: Optional[dict] = None


class ActivityResponse(BaseModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    activity_type: str
    subject: Optional[str] = None
    body: Optional[str] = None
    metadata: Optional[dict] = None
    created_by: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Deal / Pipeline
# --------------------------------------------------------------------------
class DealCreate(BaseModel):
    title: str
    contact_id: Optional[uuid.UUID] = None
    distributor_id: Optional[uuid.UUID] = None
    enquiry_id: Optional[uuid.UUID] = None
    stage_id: uuid.UUID
    value: Optional[float] = None
    currency: str = "INR"
    probability: Optional[int] = None
    expected_close: Optional[datetime] = None
    notes: Optional[str] = None


class DealUpdate(BaseModel):
    title: Optional[str] = None
    stage_id: Optional[uuid.UUID] = None
    value: Optional[float] = None
    probability: Optional[int] = None
    expected_close: Optional[datetime] = None
    notes: Optional[str] = None
    closed_at: Optional[datetime] = None


class DealResponse(BaseModel):
    id: uuid.UUID
    title: str
    stage_id: uuid.UUID
    contact_id: Optional[uuid.UUID] = None
    distributor_id: Optional[uuid.UUID] = None
    enquiry_id: Optional[uuid.UUID] = None
    value: Optional[float] = None
    currency: str = "INR"
    probability: Optional[int] = None
    expected_close: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    owner_id: Optional[uuid.UUID] = None
    created_at: datetime

    class Config:
        from_attributes = True


class PipelineStageResponse(BaseModel):
    id: uuid.UUID
    name: str
    color: Optional[str] = None
    sort_order: int
    is_won: bool = False
    is_lost: bool = False

    class Config:
        from_attributes = True


class PipelineColumn(BaseModel):
    stage: PipelineStageResponse
    deals: list[DealResponse]
    total_value: float


class PipelineBoard(BaseModel):
    columns: list[PipelineColumn]


# --------------------------------------------------------------------------
# Business Card OCR
# --------------------------------------------------------------------------
class OCRRequest(BaseModel):
    image_base64: str


class OCRResponse(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    company: Optional[str] = None
    title: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None


# --------------------------------------------------------------------------
# Match
# --------------------------------------------------------------------------
class MatchResponse(BaseModel):
    id: uuid.UUID
    product_ref: str
    distributor_id: uuid.UUID
    total_score: float
    category_score: float
    geography_score: float
    website_score: float = 0.0
    freshness_score: float = 0.0
    distance_km: Optional[float] = None
    match_reasons: Optional[list[str]] = None
    status: str

    class Config:
        from_attributes = True


# --------------------------------------------------------------------------
# Tally Outstanding (inline response)
# --------------------------------------------------------------------------
class TallyOutstandingResponse(BaseModel):
    outstanding: Optional[float] = None
    ledger_name: Optional[str] = None
    message: Optional[str] = None
