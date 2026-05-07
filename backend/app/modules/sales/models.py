import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, func,
    UniqueConstraint, Index,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


# --------------------------------------------------------------------------
# Unified Contact: merges Old ERP RMCPL_CUSTOMER_MASTER, New ERP Tbl_Contact,
# MPS Commercial contacts, and ContactSwift contactswift_contacts
# --------------------------------------------------------------------------
class SalesContact(Base, UUIDMixin, TimestampMixin):
    """Unified contact record. Every person the company interacts with lives here.
    Contacts can be customers, distributors' decision-makers, leads, or field contacts."""
    __tablename__ = "sales_contact"

    # Ownership and org scope
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    # Identity
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(String(255), index=True)
    email: Mapped[str | None] = mapped_column(String(255), index=True)
    phone: Mapped[str | None] = mapped_column(String(50))
    alternate_emails: Mapped[list | None] = mapped_column(JSONB)   # ["alt1@co.com"]
    alternate_phones: Mapped[list | None] = mapped_column(JSONB)   # ["+1-555-0199"]
    title: Mapped[str | None] = mapped_column(String(255))
    company: Mapped[str | None] = mapped_column(String(255), index=True)
    website: Mapped[str | None] = mapped_column(String(500))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))

    # Classification
    contact_type: Mapped[str] = mapped_column(
        String(30), default="lead", index=True
    )  # customer, distributor_contact, lead, field_contact, prospect

    # Location
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)

    # Organization links
    distributor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_distributor.id"), index=True
    )

    # Business card / capture
    card_image_path: Mapped[str | None] = mapped_column(String(500))
    voice_note_path: Mapped[str | None] = mapped_column(String(500))
    transcript: Mapped[str | None] = mapped_column(Text)

    # Workflow
    tags: Mapped[list | None] = mapped_column(JSONB)       # ["pharma", "high-value"]
    priority: Mapped[str] = mapped_column(String(20), default="normal")  # normal, high
    next_action: Mapped[str | None] = mapped_column(String(500))
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_done: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)

    # Engagement tracking (denormalized for fast queries)
    email_status: Mapped[str | None] = mapped_column(String(50))
    # never_contacted, sent, opened, clicked, replied
    last_email_sent: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_email_replied: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_engagement_score: Mapped[int] = mapped_column(Integer, default=0)

    # Tally cross-reference (for customer contacts)
    tally_ledger_name: Mapped[str | None] = mapped_column(String(255))

    # Source provenance (for migration tracing)
    source_system: Mapped[str | None] = mapped_column(String(50))
    # old_erp, new_erp, mps_catalyst, contactswift, manual
    source_id: Mapped[str | None] = mapped_column(String(255))
    dedupe_key: Mapped[str | None] = mapped_column(String(255), unique=True)

    # Additional identity/business fields (Alpha ERP CustMoreBank, Contact detail forms)
    middle_name: Mapped[str | None] = mapped_column(String(100))
    birth_date: Mapped[date | None] = mapped_column(Date)
    business_fax: Mapped[str | None] = mapped_column(String(50))
    department: Mapped[str | None] = mapped_column(String(100))
    personal_email: Mapped[str | None] = mapped_column(String(255))
    personal_mobile: Mapped[str | None] = mapped_column(String(50))
    file_as: Mapped[str | None] = mapped_column(String(255))
    is_primary_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    credit_days: Mapped[int | None] = mapped_column(Integer)
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    customer_rating: Mapped[str | None] = mapped_column(String(50))
    customer_status: Mapped[str | None] = mapped_column(String(50))
    customer_category: Mapped[str | None] = mapped_column(String(100))

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    distributor = relationship("SalesDistributor", back_populates="contacts")
    follow_ups = relationship("SalesFollowUp", back_populates="contact", order_by="SalesFollowUp.scheduled_at")
    activities = relationship(
        "SalesActivity", back_populates="contact",
        primaryjoin="and_(SalesContact.id==foreign(SalesActivity.entity_id), SalesActivity.entity_type=='contact')",
        viewonly=True, order_by="SalesActivity.created_at.desc()",
    )

    __table_args__ = (
        Index("ix_sales_contact_company_email", "company", "email"),
        Index("ix_sales_contact_org_type", "org_node_id", "contact_type"),
    )


# --------------------------------------------------------------------------
# Distributor: ported from MPS Commercial distributors table
# --------------------------------------------------------------------------
class SalesDistributor(Base, UUIDMixin, TimestampMixin):
    """Company-level distributor record. Contacts at this distributor link here."""
    __tablename__ = "sales_distributor"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    # Identity
    company_name: Mapped[str] = mapped_column(String(255), index=True)
    website: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(255))

    # Location
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    region: Mapped[str | None] = mapped_column(String(100), index=True)
    postal_code: Mapped[str | None] = mapped_column(String(20))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)

    # Business details
    specialization: Mapped[str | None] = mapped_column(Text)
    established_year: Mapped[int | None] = mapped_column(Integer)
    employee_count: Mapped[int | None] = mapped_column(Integer)
    revenue_range: Mapped[str | None] = mapped_column(String(50))

    # Classification (from AI scraping + enrichment)
    target_industries: Mapped[list | None] = mapped_column(JSONB)
    product_type: Mapped[str | None] = mapped_column(String(20))
    # specialty, commodity, both, unknown
    key_products: Mapped[list | None] = mapped_column(JSONB)
    industry_category: Mapped[str | None] = mapped_column(String(100))
    ownership_type: Mapped[str | None] = mapped_column(String(30))
    parent_company: Mapped[str | None] = mapped_column(String(255))
    revenue_usd_millions: Mapped[float | None] = mapped_column(Float)
    geographic_scope: Mapped[str | None] = mapped_column(String(30))
    product_scale_types: Mapped[list | None] = mapped_column(JSONB)
    certifications: Mapped[list | None] = mapped_column(JSONB)
    enrichment_confidence: Mapped[str | None] = mapped_column(String(10))
    data_sources: Mapped[list | None] = mapped_column(JSONB)

    # Business unit assignment (AI-based)
    business_units: Mapped[list | None] = mapped_column(JSONB)
    business_unit_confidence: Mapped[dict | None] = mapped_column(JSONB)
    business_units_assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Scraping metadata
    has_website: Mapped[bool] = mapped_column(Boolean, default=False)
    enriched: Mapped[bool] = mapped_column(Boolean, default=False)
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scrape_status: Mapped[str] = mapped_column(String(30), default="pending")
    scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    classification_source: Mapped[str | None] = mapped_column(String(20))
    scraped_content: Mapped[str | None] = mapped_column(Text)

    # Engagement aggregates
    last_interaction: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_engagement_status: Mapped[str | None] = mapped_column(String(50))
    total_emails_sent: Mapped[int] = mapped_column(Integer, default=0)
    total_emails_replied: Mapped[int] = mapped_column(Integer, default=0)

    # Source provenance
    source_system: Mapped[str | None] = mapped_column(String(50))
    source_id: Mapped[str | None] = mapped_column(String(255))

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    contacts = relationship("SalesContact", back_populates="distributor")
    matches = relationship("SalesMatch", back_populates="distributor")
    deals = relationship("SalesDeal", back_populates="distributor")


# --------------------------------------------------------------------------
# Lead: from New ERP Tbl_Lead + MPS leads
# --------------------------------------------------------------------------
class SalesLead(Base, UUIDMixin, TimestampMixin):
    """Inbound or discovered lead, before it becomes a qualified contact/deal."""
    __tablename__ = "sales_lead"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    # Lead info
    company_name: Mapped[str | None] = mapped_column(String(255))
    contact_name: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    title: Mapped[str | None] = mapped_column(String(255))

    # Classification (from New ERP: DDType, DDSource, DDBusinessUnit, DDVerified)
    lead_type: Mapped[str | None] = mapped_column(String(50))
    # end_user, distributor, manufacturer, trader, agent
    source: Mapped[str | None] = mapped_column(String(100))
    # website_form, campaign, referral, trade_show, cold_call, manual
    business_unit: Mapped[str | None] = mapped_column(String(100))
    verified_status: Mapped[str | None] = mapped_column(String(30))
    # unverified, verified, rejected
    turnover_range: Mapped[str | None] = mapped_column(String(50))

    # Pipeline
    status: Mapped[str] = mapped_column(String(50), default="new", index=True)
    # new, contacted, qualified, converted, lost
    score: Mapped[int] = mapped_column(Integer, default=0)  # 0-100

    # Communication
    notes: Mapped[str | None] = mapped_column(Text)
    last_contact_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_followup: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Conversion
    converted_contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id")
    )
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Source provenance
    source_system: Mapped[str | None] = mapped_column(String(50))
    source_id: Mapped[str | None] = mapped_column(String(255))


# --------------------------------------------------------------------------
# Enquiry: from New ERP Tbl_Enquiry
# --------------------------------------------------------------------------
class SalesEnquiry(Base, UUIDMixin, TimestampMixin):
    """Product enquiry from a contact or lead. Has its own follow-up chain."""
    __tablename__ = "sales_enquiry"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    # Link to contact or lead
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id"), index=True
    )
    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_lead.id"), index=True
    )

    # From New ERP: enquiry number, date, taken_by, assigned_to
    enquiry_number: Mapped[str | None] = mapped_column(String(50), unique=True)
    enquiry_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    taken_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    # Classification (from New ERP DDStatus, DDPriority, DDSource, DDBusinessUnit)
    status: Mapped[str] = mapped_column(String(50), default="open", index=True)
    # open, in_progress, quoted, won, lost, closed
    priority: Mapped[str] = mapped_column(String(20), default="normal")
    # low, normal, high, urgent
    source: Mapped[str | None] = mapped_column(String(100))
    business_unit: Mapped[str | None] = mapped_column(String(100))

    # Product requirements (from New ERP grid: Category, SubCategory, Product, Qty)
    product_requirements: Mapped[list | None] = mapped_column(JSONB)
    # [{"category": "...", "sub_category": "...", "product": "...", "qty": "..."}]

    description: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str | None] = mapped_column(Text)

    # Source provenance
    source_system: Mapped[str | None] = mapped_column(String(50))
    source_id: Mapped[str | None] = mapped_column(String(255))

    # Relationships
    follow_ups = relationship("SalesFollowUp", back_populates="enquiry", order_by="SalesFollowUp.scheduled_at")


# --------------------------------------------------------------------------
# Follow-Up: from New ERP EnquiryFollowUp + MPS Relationship.next_followup
# --------------------------------------------------------------------------
class SalesFollowUp(Base, UUIDMixin, TimestampMixin):
    """Scheduled follow-up on a contact or enquiry."""
    __tablename__ = "sales_follow_up"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    # Polymorphic link
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id"), index=True
    )
    enquiry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_enquiry.id"), index=True
    )

    assigned_to: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_type: Mapped[str] = mapped_column(String(30))
    # call, email, visit, meeting, whatsapp
    notes: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(String(100))
    # no_answer, interested, not_interested, callback_requested, meeting_set

    # Relationships
    contact = relationship("SalesContact", back_populates="follow_ups")
    enquiry = relationship("SalesEnquiry", back_populates="follow_ups")


# --------------------------------------------------------------------------
# Activity Log: generic activity on any sales entity
# --------------------------------------------------------------------------
class SalesActivity(Base, UUIDMixin):
    """Activity log entry on a contact, distributor, lead, or deal."""
    __tablename__ = "sales_activity"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    # Polymorphic reference
    entity_type: Mapped[str] = mapped_column(String(30))
    # contact, distributor, lead, deal, enquiry
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)

    activity_type: Mapped[str] = mapped_column(String(30))
    # call, email, meeting, note, status_change, visit, whatsapp
    subject: Mapped[str | None] = mapped_column(String(500))
    body: Mapped[str | None] = mapped_column(Text)
    activity_metadata: Mapped[dict | None] = mapped_column(JSONB)
    # e.g., {"campaign_id": "...", "outreach_log_id": "...", "duration_minutes": 15}

    # Relationships
    contact = relationship(
        "SalesContact", foreign_keys="SalesActivity.entity_id",
        primaryjoin="and_(SalesActivity.entity_id==SalesContact.id, SalesActivity.entity_type=='contact')",
        viewonly=True, back_populates="activities",
    )


# --------------------------------------------------------------------------
# Deal Pipeline: from MPS Relationship + New ERP Enquiry status progression
# --------------------------------------------------------------------------
class SalesPipelineStage(Base, UUIDMixin, TimestampMixin):
    """Configurable pipeline stages per org node."""
    __tablename__ = "sales_pipeline_stage"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer)
    color: Mapped[str | None] = mapped_column(String(20))  # hex color for Kanban
    is_won: Mapped[bool] = mapped_column(Boolean, default=False)
    is_lost: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class SalesDeal(Base, UUIDMixin, TimestampMixin):
    """A deal in the pipeline. Tracks a potential sale through stages."""
    __tablename__ = "sales_deal"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    # Links
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id"), index=True
    )
    distributor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_distributor.id"), index=True
    )
    enquiry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_enquiry.id")
    )
    stage_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_pipeline_stage.id"), index=True
    )

    # Deal details
    title: Mapped[str] = mapped_column(String(255))
    value: Mapped[float | None] = mapped_column(Float)  # deal value in INR
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    probability: Mapped[int | None] = mapped_column(Integer)  # 0-100
    expected_close: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # From MPS Relationship
    territory_assigned: Mapped[str | None] = mapped_column(String(255))
    terms: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    # Source provenance
    source_system: Mapped[str | None] = mapped_column(String(50))
    source_id: Mapped[str | None] = mapped_column(String(255))

    # Relationships
    stage = relationship("SalesPipelineStage")
    contact = relationship("SalesContact")
    distributor = relationship("SalesDistributor", back_populates="deals")


# --------------------------------------------------------------------------
# Distributor Match: from MPS matches table
# --------------------------------------------------------------------------
class SalesMatch(Base, UUIDMixin):
    """Product-distributor match score from the matching engine."""
    __tablename__ = "sales_match"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    # Links (products live in procurement module; reference by ID only)
    product_ref: Mapped[str] = mapped_column(String(255))  # product name or cross-module ref
    distributor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_distributor.id"), index=True
    )

    # Scoring (from MPS MatchingService)
    total_score: Mapped[float] = mapped_column(Float, index=True)
    category_score: Mapped[float] = mapped_column(Float, default=0.0)
    geography_score: Mapped[float] = mapped_column(Float, default=0.0)
    website_score: Mapped[float] = mapped_column(Float, default=0.0)
    freshness_score: Mapped[float] = mapped_column(Float, default=0.0)
    distance_km: Mapped[float | None] = mapped_column(Float)
    match_reasons: Mapped[list | None] = mapped_column(JSONB)

    status: Mapped[str] = mapped_column(String(20), default="pending")
    # pending, selected, rejected
    matched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    distributor = relationship("SalesDistributor", back_populates="matches")

    __table_args__ = (
        UniqueConstraint("product_ref", "distributor_id", name="uq_sales_match_product_distributor"),
    )


# --------------------------------------------------------------------------
# Coverage Map: geographic visualization reference
# --------------------------------------------------------------------------
class SalesCoverageMap(Base, UUIDMixin, TimestampMixin):
    """Saved coverage map configuration (which BU, which region, what filters)."""
    __tablename__ = "sales_coverage_map"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    name: Mapped[str] = mapped_column(String(255))
    business_unit: Mapped[str | None] = mapped_column(String(100))
    region_filter: Mapped[str | None] = mapped_column(String(100))
    map_config: Mapped[dict | None] = mapped_column(JSONB)
    # {center: [lat,lng], zoom: 5, layers: ["distributors","customers"]}
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class SalesCustomerComplaint(Base, UUIDMixin, TimestampMixin):
    """Service/delivery complaint from customer. Handled by sales/logistics team.
    Separate from QC product complaints (qc_customer_complaint).
    Source: Old ERP custComplaintProcess.asp, Alpha ERP SFA complaints."""
    __tablename__ = "sales_customer_complaint"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    complaint_number: Mapped[str] = mapped_column(String(50), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(255))
    customer_code: Mapped[str | None] = mapped_column(String(50))
    contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    complaint_type: Mapped[str | None] = mapped_column(String(100))  # delivery_delay, pricing, service, other
    subject: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    status: Mapped[str] = mapped_column(String(30), default="open")  # open, in_progress, resolved, closed
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Quotation: from Old ERP QuotationForm.asp, Alpha ERP enquiry-to-quote flow
# --------------------------------------------------------------------------
class SalesQuotation(Base, UUIDMixin, TimestampMixin):
    """Sales quotation with charges and approval workflow.
    Source: Old ERP QuotationForm.asp (18 pages), Alpha ERP enquiry-to-quote flow."""
    __tablename__ = "sales_quotation"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    quotation_number: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    quotation_date: Mapped[date] = mapped_column(Date, server_default=func.current_date())
    enquiry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    customer_name: Mapped[str | None] = mapped_column(String(255))
    customer_code: Mapped[str | None] = mapped_column(String(50))
    contact_person: Mapped[str | None] = mapped_column(String(255))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    subject: Mapped[str | None] = mapped_column(String(500))
    validity_days: Mapped[int | None] = mapped_column(Integer)
    delivery_terms: Mapped[str | None] = mapped_column(String(255))
    payment_terms: Mapped[str | None] = mapped_column(String(255))
    currency: Mapped[str | None] = mapped_column(String(10), default="INR")
    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    tax_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    # draft, sent, negotiating, accepted, rejected, expired
    remarks: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(String(500))

    items = relationship("SalesQuotationItem", back_populates="quotation", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class SalesQuotationItem(Base, UUIDMixin, TimestampMixin):
    """Line item on a quotation."""
    __tablename__ = "sales_quotation_item"

    quotation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sales_quotation.id"), index=True)
    product_name: Mapped[str | None] = mapped_column(String(255))
    product_id: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(50))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    discount_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    tax_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    quotation = relationship("SalesQuotation", back_populates="items")


# --------------------------------------------------------------------------
# Tour Plan: from Alpha ERP TourPlan.vb
# --------------------------------------------------------------------------
class SalesTourPlan(Base, UUIDMixin, TimestampMixin):
    """Tour plan with approval workflow. Source: Alpha ERP TourPlan.vb (22 fields)"""
    __tablename__ = "sales_tour_plan"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    employee_name: Mapped[str | None] = mapped_column(String(255))
    tour_date: Mapped[date | None] = mapped_column(Date)
    start_time: Mapped[str | None] = mapped_column(String(20))
    end_time: Mapped[str | None] = mapped_column(String(20))
    customer_name: Mapped[str | None] = mapped_column(String(255))
    customer_code: Mapped[str | None] = mapped_column(String(50))
    city: Mapped[str | None] = mapped_column(String(100))
    purpose: Mapped[str | None] = mapped_column(Text)
    mode_of_activity: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="planned")
    # planned, approved, rejected, completed, cancelled
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    approved_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    actual_outcome: Mapped[str | None] = mapped_column(Text)
    deviation_reason: Mapped[str | None] = mapped_column(Text)
    next_follow_up_date: Mapped[date | None] = mapped_column(Date)

    logs = relationship("SalesTourPlanLog", back_populates="tour_plan", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class SalesTourPlanLog(Base, UUIDMixin, TimestampMixin):
    """Follow-up log on tour plan. Source: Alpha ERP TourPlanLog.vb"""
    __tablename__ = "sales_tour_plan_log"

    tour_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sales_tour_plan.id"), index=True)
    follow_up_date: Mapped[date | None] = mapped_column(Date)
    action_taken: Mapped[str | None] = mapped_column(Text)
    next_action: Mapped[str | None] = mapped_column(Text)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)

    tour_plan = relationship("SalesTourPlan", back_populates="logs")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Daily Activity (DCR): from Alpha ERP DailyActivity.vb, Old ERP dcr_activity.asp
# --------------------------------------------------------------------------
class SalesDailyActivity(Base, UUIDMixin, TimestampMixin):
    """Structured daily activity report (DCR). Different from SalesActivity log.
    Source: Alpha ERP DailyActivity.vb (17 fields), Old ERP dcr_activity.asp"""
    __tablename__ = "sales_daily_activity"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    employee_name: Mapped[str | None] = mapped_column(String(255))
    activity_date: Mapped[date | None] = mapped_column(Date, index=True)
    customer_name: Mapped[str | None] = mapped_column(String(255))
    customer_code: Mapped[str | None] = mapped_column(String(50))
    mode_of_activity: Mapped[str | None] = mapped_column(String(100))  # visit, call, email, meeting
    activity_purpose: Mapped[str | None] = mapped_column(String(255))
    discussion_details: Mapped[str | None] = mapped_column(Text)
    proposed_action: Mapped[str | None] = mapped_column(Text)
    confidential_report: Mapped[str | None] = mapped_column(Text)
    attachment_path: Mapped[str | None] = mapped_column(String(500))
    discard_follow_up: Mapped[bool] = mapped_column(Boolean, default=False)
    reason_to_remove_customer: Mapped[str | None] = mapped_column(Text)
    next_follow_up_date: Mapped[date | None] = mapped_column(Date)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Customer Bank: from Alpha ERP CustMoreBank.vb
# --------------------------------------------------------------------------
class SalesCustomerBank(Base, UUIDMixin, TimestampMixin):
    """Customer bank details. Source: Alpha ERP CustMoreBank.vb"""
    __tablename__ = "sales_customer_bank"

    contact_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    bank_name: Mapped[str | None] = mapped_column(String(255))
    branch: Mapped[str | None] = mapped_column(String(255))
    account_number: Mapped[str | None] = mapped_column(String(100))
    ifsc_code: Mapped[str | None] = mapped_column(String(50))
    micr_code: Mapped[str | None] = mapped_column(String(50))
    swift_code: Mapped[str | None] = mapped_column(String(50))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Employee-Customer Allocation: from Alpha ERP EmpCustAllocation.vb
# --------------------------------------------------------------------------
class SalesEmpCustAllocation(Base, UUIDMixin, TimestampMixin):
    """Employee to customer allocation by division/region/zone.
    Source: Alpha ERP EmpCustAllocation.vb"""
    __tablename__ = "sales_emp_cust_allocation"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"), index=True)
    customer_code: Mapped[str | None] = mapped_column(String(50))
    division_id: Mapped[str | None] = mapped_column(String(50))
    region_id: Mapped[str | None] = mapped_column(String(50))
    zone_id: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
