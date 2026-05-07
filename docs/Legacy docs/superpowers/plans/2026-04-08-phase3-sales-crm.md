# ARECHS Phase 3: Sales & CRM Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build unified Sales & CRM and Outreach modules, consolidating 3 separate contact databases and 3 separate campaign systems into one.

**Architecture:** Two modules under `backend/app/modules/`. Sales module owns the unified contact database. Outreach module handles all email/WhatsApp campaigns and sequences. Apollo enrichment uses dummy API keys initially (full enrichment deferred).

**Tech Stack:** Same as Phase 0. Can be developed in parallel with Plans 1-2 since these modules don't depend on Operations/Production/Procurement.

**Spec:** `docs/superpowers/specs/2026-04-08-arechs-unified-erp-design.md` (Modules 7-8)

---

## Source System Inventory

### What gets consolidated

| Source System | Stack | Database | Key Entities Being Absorbed |
|---|---|---|---|
| New ERP CRM (35 pages) | ASP.NET C# / SQL Server | `Tbl_Lead`, `Tbl_Enquiry`, `Tbl_Contact`, `Tbl_Employee_Company_Contacts`, `Tbl_Account_Head` | Leads, enquiries, follow-ups, contacts, customer records |
| MPS Commercial (Catalyst) | FastAPI / PostgreSQL (Cloud SQL) | `distributors`, `contacts`, `campaigns`, `campaign_variants`, `outreach_log`, `conversation_messages`, `email_accounts`, `leads`, `relationships`, `matches`, `products` | Distributor discovery, matching engine, email campaigns, inbox, pipeline |
| ContactSwift | Express / PostgreSQL (Neon) | `contactswift_contacts`, `contactswift_campaigns`, `contactswift_campaign_variants`, `contactswift_outreach_logs`, `contactswift_conversation_messages`, `contactswift_email_accounts`, `wa_sessions`, `wa_messages` | Field CRM contacts, campaigns, WhatsApp bridge, business card OCR |
| Old ERP (RMCPL) | Classic ASP / SQL Server | `RMCPL_CUSTOMER_MASTER`, `RMCPL_CUSTOMER_DIV`, `RMCPL_REGION_MASTER`, `RMCPL_DIVISION_MASTER` | Customer master with region/division, customer complaints |

### What gets dropped

- **Lead Pipeline** (separate system, not needed per spec)
- **Data Weaver** (duplicate of Catalyst)
- **Enrichment Gateway** (absorbed into Outreach module with dummy API keys)
- **ContactSwift Capacitor/mobile layer** (field mobile app is out of scope; CRM features merge into web)
- **ContactSwift Zoom recording (Recall.ai)** (niche feature, defer)
- **ContactSwift geofencing/visits** (defer; can be added later as a sub-module)

---

## File Map

### Module 7: Sales & CRM

```
backend/app/modules/sales/
    __init__.py
    api.py              # Public interface for other modules
    router.py           # HTTP endpoints mounted at /api/sales/
    models.py           # SQLAlchemy models (sales_ prefixed tables)
    schemas.py          # Pydantic request/response schemas
    services.py         # Business logic (contact CRUD, pipeline, Tally outstanding)
    matching_service.py # Distributor matching engine (ported from MPS MatchingService)
    migration.py        # Data migration: merge contacts from 4 sources with dedup
```

### Module 8: Outreach & Campaigns

```
backend/app/modules/outreach/
    __init__.py
    api.py              # Public interface for other modules
    router.py           # HTTP endpoints mounted at /api/outreach/
    models.py           # SQLAlchemy models (out_ prefixed tables)
    schemas.py          # Pydantic request/response schemas
    services.py         # Campaign orchestration, template rendering
    gmail_service.py    # Gmail OAuth flow + sending (ported from MPS email_service.py)
    reply_service.py    # Reply polling + classification (ported from MPS gmail_reply_service.py)
    whatsapp_service.py # Simplified WhatsApp Bridge (ported from ContactSwift Baileys)
    enrichment_service.py # Apollo API placeholder (dummy keys)
    sequence_service.py # Multi-step sequence execution
```

### Frontend

```
frontend/app/(app)/sales/
    page.tsx                # Sales dashboard (pipeline summary + Tally outstanding)
    contacts/
        page.tsx            # Unified contact list (DataTable)
        [id]/page.tsx       # Contact detail + activity timeline + Tally ledger
        new/page.tsx        # Create contact (manual + OCR)
    distributors/
        page.tsx            # Distributor list with coverage map
        [id]/page.tsx       # Distributor detail + matching scores + contacts
    leads/
        page.tsx            # Lead list
        [id]/page.tsx       # Lead detail + conversion flow
    enquiries/
        page.tsx            # Enquiry list
        [id]/page.tsx       # Enquiry detail + follow-up history
        new/page.tsx        # Create enquiry
    pipeline/
        page.tsx            # Kanban board (deal pipeline)

frontend/app/(app)/outreach/
    page.tsx                # Outreach dashboard (campaign stats, active sequences)
    campaigns/
        page.tsx            # Campaign list
        [id]/page.tsx       # Campaign detail + analytics + variant comparison
        new/page.tsx        # Create campaign (template builder, A/B config, recipient picker)
    sequences/
        page.tsx            # Sequence list
        [id]/page.tsx       # Sequence detail + step editor
        new/page.tsx        # Create sequence
    inbox/
        page.tsx            # Unified inbox (all replies across campaigns)
    accounts/
        page.tsx            # Connected email accounts (Gmail OAuth + WhatsApp)
    templates/
        page.tsx            # Reusable email templates
```

### Tests

```
backend/tests/
    test_sales_contacts.py      # Contact CRUD, dedup, search
    test_sales_pipeline.py      # Pipeline stages, Kanban operations
    test_sales_matching.py      # Distributor matching engine
    test_sales_migration.py     # Data migration dedup logic
    test_outreach_campaigns.py  # Campaign CRUD, sending, analytics
    test_outreach_sequences.py  # Multi-step sequence logic
    test_outreach_gmail.py      # Gmail OAuth flow, token refresh
    test_outreach_replies.py    # Reply detection + classification
    test_outreach_whatsapp.py   # WhatsApp send/receive
```

---

## Task 1: Sales Module Models (sales_ prefix)

**Files:**
- Create: `backend/app/modules/sales/__init__.py`
- Create: `backend/app/modules/sales/models.py`

- [ ] **Step 1: Create sales module init**

```python
# backend/app/modules/sales/__init__.py
```

- [ ] **Step 2: Create sales models**

```python
# backend/app/modules/sales/models.py
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func,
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

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    distributor = relationship("SalesDistributor", back_populates="contacts")
    follow_ups = relationship("SalesFollowUp", back_populates="contact", order_by="SalesFollowUp.scheduled_at")
    activities = relationship("SalesActivity", back_populates="contact", order_by="SalesActivity.created_at.desc()")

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
    metadata: Mapped[dict | None] = mapped_column(JSONB)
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

    name: Mapped[str] = mapped_column(String(255))
    business_unit: Mapped[str | None] = mapped_column(String(100))
    region_filter: Mapped[str | None] = mapped_column(String(100))
    map_config: Mapped[dict | None] = mapped_column(JSONB)
    # {center: [lat,lng], zoom: 5, layers: ["distributors","customers"]}
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
```

- [ ] **Step 3: Verify models import and Alembic migration generates**

Run:
```bash
cd backend && alembic revision --autogenerate -m "add sales module tables"
```

Expected: Migration file created with `sales_contact`, `sales_distributor`, `sales_lead`, `sales_enquiry`, `sales_follow_up`, `sales_activity`, `sales_pipeline_stage`, `sales_deal`, `sales_match`, `sales_coverage_map` tables.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat(sales): add SQLAlchemy models for unified Sales & CRM module"
```

---

## Task 2: Outreach Module Models (out_ prefix)

**Files:**
- Create: `backend/app/modules/outreach/__init__.py`
- Create: `backend/app/modules/outreach/models.py`

- [ ] **Step 1: Create outreach module init**

```python
# backend/app/modules/outreach/__init__.py
```

- [ ] **Step 2: Create outreach models**

```python
# backend/app/modules/outreach/models.py
import uuid
import enum
from datetime import datetime

from sqlalchemy import (
    Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text, func,
    UniqueConstraint, Index,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


# --------------------------------------------------------------------------
# Email Account: unified Gmail/Outlook OAuth (from MPS email_accounts + CS contactswift_email_accounts)
# --------------------------------------------------------------------------
class OutEmailAccount(Base, UUIDMixin, TimestampMixin):
    """Connected email account for sending campaigns."""
    __tablename__ = "out_email_account"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255))
    provider: Mapped[str] = mapped_column(String(20), default="google")
    # google, microsoft

    # OAuth tokens (encrypt at rest in production)
    access_token: Mapped[str] = mapped_column(Text)
    refresh_token: Mapped[str] = mapped_column(Text)
    token_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Provider profile
    provider_user_id: Mapped[str | None] = mapped_column(String(255))
    profile_picture: Mapped[str | None] = mapped_column(String(500))

    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    needs_reauth: Mapped[bool] = mapped_column(Boolean, default=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_cursor: Mapped[str | None] = mapped_column(Text)
    last_error: Mapped[str | None] = mapped_column(Text)

    # Rate limiting (matches MPS 10/hour + configurable daily limit)
    daily_sent_count: Mapped[int] = mapped_column(Integer, default=0)
    hourly_sent_count: Mapped[int] = mapped_column(Integer, default=0)
    last_hourly_reset: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_daily_reset: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Relationships
    campaigns = relationship("OutCampaign", back_populates="sender_account")

    # Source provenance
    source_system: Mapped[str | None] = mapped_column(String(50))
    source_id: Mapped[str | None] = mapped_column(String(255))


# --------------------------------------------------------------------------
# Email Template: reusable templates (new, not in any source system)
# --------------------------------------------------------------------------
class OutTemplate(Base, UUIDMixin, TimestampMixin):
    """Reusable email template with variable placeholders."""
    __tablename__ = "out_template"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    name: Mapped[str] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(100))
    # cold_outreach, follow_up, introduction, proposal, newsletter
    subject_template: Mapped[str] = mapped_column(String(500))
    body_template: Mapped[str] = mapped_column(Text)
    # Supports: {{first_name}}, {{last_name}}, {{company_name}}, {{your_name}},
    #           {{product_name}}, {{custom_field_key}}
    variables_used: Mapped[list | None] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


# --------------------------------------------------------------------------
# Campaign: merges MPS campaigns + ContactSwift contactswift_campaigns
# --------------------------------------------------------------------------
class OutCampaign(Base, UUIDMixin, TimestampMixin):
    """Email campaign with optional A/B testing."""
    __tablename__ = "out_campaign"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    # Sender
    sender_email_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_email_account.id"), index=True
    )

    # Campaign details
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    business_unit: Mapped[str | None] = mapped_column(String(100))
    channel: Mapped[str] = mapped_column(String(20), default="email")
    # email, whatsapp

    # Email template (for non-A/B campaigns)
    subject_template: Mapped[str] = mapped_column(String(500))
    body_template: Mapped[str] = mapped_column(Text)

    # Recipients
    target_contact_ids: Mapped[list | None] = mapped_column(JSONB)
    # Array of sales_contact UUIDs
    recipient_list: Mapped[list | None] = mapped_column(JSONB)
    # Array of {email, name, company} for custom recipients

    # Attachment
    attachment_filename: Mapped[str | None] = mapped_column(String(255))
    attachment_path: Mapped[str | None] = mapped_column(String(500))
    attachment_mime_type: Mapped[str | None] = mapped_column(String(100))

    # Status
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    # draft, pending_approval, approved, scheduled, sending, paused, paused_daily_limit,
    # completed, failed, rejected

    # Approval (from MPS campaign approval workflow)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_status: Mapped[str | None] = mapped_column(String(30))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)

    # A/B Testing (from MPS + ContactSwift)
    is_ab_test: Mapped[bool] = mapped_column(Boolean, default=False)
    ab_test_metric: Mapped[str | None] = mapped_column(String(20))
    # open_rate, click_rate, reply_rate
    winning_variant: Mapped[str | None] = mapped_column(String(10))
    test_status: Mapped[str | None] = mapped_column(String(20))

    # Scheduling
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    send_delay_seconds: Mapped[int] = mapped_column(Integer, default=3)
    daily_send_limit: Mapped[int | None] = mapped_column(Integer)
    skip_weekends: Mapped[bool] = mapped_column(Boolean, default=False)

    # Follow-up config
    followup_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    max_followups: Mapped[int] = mapped_column(Integer, default=0)

    # Analytics (denormalized)
    total_recipients: Mapped[int] = mapped_column(Integer, default=0)
    total_sent: Mapped[int] = mapped_column(Integer, default=0)
    total_opened: Mapped[int] = mapped_column(Integer, default=0)
    total_clicked: Mapped[int] = mapped_column(Integer, default=0)
    total_replied: Mapped[int] = mapped_column(Integer, default=0)
    total_bounced: Mapped[int] = mapped_column(Integer, default=0)
    total_failed: Mapped[int] = mapped_column(Integer, default=0)

    last_error: Mapped[str | None] = mapped_column(Text)

    # Relationships
    sender_account = relationship("OutEmailAccount", back_populates="campaigns")
    variants = relationship("OutCampaignVariant", back_populates="campaign", order_by="OutCampaignVariant.variant_name")
    followup_rules = relationship("OutFollowupRule", back_populates="campaign", order_by="OutFollowupRule.step_number")
    send_logs = relationship("OutSendLog", back_populates="campaign")


# --------------------------------------------------------------------------
# Campaign Variant: from MPS campaign_variants + ContactSwift contactswift_campaign_variants
# --------------------------------------------------------------------------
class OutCampaignVariant(Base, UUIDMixin, TimestampMixin):
    """A/B test variant within a campaign."""
    __tablename__ = "out_campaign_variant"

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_campaign.id", ondelete="CASCADE"), index=True
    )

    variant_name: Mapped[str] = mapped_column(String(10))  # A, B, C, D
    subject_template: Mapped[str] = mapped_column(String(500))
    body_template: Mapped[str] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float, default=0.25)
    hypothesis: Mapped[str | None] = mapped_column(Text)

    # Variant analytics (denormalized)
    total_sent: Mapped[int] = mapped_column(Integer, default=0)
    total_opened: Mapped[int] = mapped_column(Integer, default=0)
    total_clicked: Mapped[int] = mapped_column(Integer, default=0)
    total_replied: Mapped[int] = mapped_column(Integer, default=0)
    total_bounced: Mapped[int] = mapped_column(Integer, default=0)

    # Relationships
    campaign = relationship("OutCampaign", back_populates="variants")
    send_logs = relationship("OutSendLog", back_populates="variant")


# --------------------------------------------------------------------------
# Follow-up Rule: from MPS campaign_followup_rules + ContactSwift contactswift_campaign_followup_rules
# --------------------------------------------------------------------------
class OutFollowupRule(Base, UUIDMixin):
    """Follow-up step definition within a campaign."""
    __tablename__ = "out_followup_rule"

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_campaign.id", ondelete="CASCADE"), index=True
    )
    step_number: Mapped[int] = mapped_column(Integer)
    delay_days: Mapped[int] = mapped_column(Integer)
    subject_template: Mapped[str] = mapped_column(String(500))
    body_template: Mapped[str] = mapped_column(Text)
    skip_if_replied: Mapped[bool] = mapped_column(Boolean, default=True)

    campaign = relationship("OutCampaign", back_populates="followup_rules")


# --------------------------------------------------------------------------
# Sequence: multi-step drip sequence (from MPS follow-ups + ContactSwift campaign steps)
# --------------------------------------------------------------------------
class OutSequence(Base, UUIDMixin, TimestampMixin):
    """Multi-step automated sequence. More flexible than campaign follow-ups."""
    __tablename__ = "out_sequence"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )

    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    # draft, active, paused, archived

    sender_email_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_email_account.id")
    )

    # Trigger config
    trigger_type: Mapped[str] = mapped_column(String(30), default="manual")
    # manual, on_lead_created, on_reply, on_open

    # Analytics
    total_enrolled: Mapped[int] = mapped_column(Integer, default=0)
    total_completed: Mapped[int] = mapped_column(Integer, default=0)
    total_replied: Mapped[int] = mapped_column(Integer, default=0)

    steps = relationship("OutSequenceStep", back_populates="sequence", order_by="OutSequenceStep.step_order")
    enrollments = relationship("OutSequenceEnrollment", back_populates="sequence")


class OutSequenceStep(Base, UUIDMixin):
    """A single step in a sequence."""
    __tablename__ = "out_sequence_step"

    sequence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_sequence.id", ondelete="CASCADE"), index=True
    )
    step_order: Mapped[int] = mapped_column(Integer)
    step_type: Mapped[str] = mapped_column(String(20))
    # email, wait, condition

    # For email steps
    subject_template: Mapped[str | None] = mapped_column(String(500))
    body_template: Mapped[str | None] = mapped_column(Text)
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_template.id")
    )

    # For wait steps
    delay_days: Mapped[int | None] = mapped_column(Integer)
    delay_hours: Mapped[int | None] = mapped_column(Integer)

    # For condition steps
    condition_type: Mapped[str | None] = mapped_column(String(30))
    # opened, clicked, replied, not_opened, not_replied
    condition_branch_yes: Mapped[int | None] = mapped_column(Integer)  # step_order to jump to
    condition_branch_no: Mapped[int | None] = mapped_column(Integer)

    sequence = relationship("OutSequence", back_populates="steps")


class OutSequenceEnrollment(Base, UUIDMixin):
    """A contact enrolled in a sequence."""
    __tablename__ = "out_sequence_enrollment"

    sequence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_sequence.id", ondelete="CASCADE"), index=True
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id"), index=True
    )

    current_step: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="active")
    # active, paused, completed, replied, bounced, unsubscribed
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_step_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    sequence = relationship("OutSequence", back_populates="enrollments")

    __table_args__ = (
        UniqueConstraint("sequence_id", "contact_id", name="uq_out_enrollment_sequence_contact"),
    )


# --------------------------------------------------------------------------
# Send Log: from MPS outreach_log + ContactSwift contactswift_outreach_logs
# --------------------------------------------------------------------------
class OutSendLog(Base, UUIDMixin):
    """Individual email/WhatsApp send record with tracking."""
    __tablename__ = "out_send_log"

    # Links
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_campaign.id"), index=True
    )
    sequence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_sequence.id"), index=True
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id"), index=True
    )
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_campaign_variant.id"), index=True
    )
    variant_name: Mapped[str | None] = mapped_column(String(10))

    # Recipient (denormalized for log entries without a contact record)
    recipient_email: Mapped[str] = mapped_column(String(255), index=True)
    recipient_name: Mapped[str | None] = mapped_column(String(255))

    # Channel
    channel: Mapped[str] = mapped_column(String(20), default="email")
    # email, whatsapp

    # Email details
    subject: Mapped[str | None] = mapped_column(String(500))
    body: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    # Provider message IDs (for reply matching)
    message_id: Mapped[str | None] = mapped_column(String(500), index=True)
    thread_id: Mapped[str | None] = mapped_column(String(500), index=True)

    # Tracking
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    # pending, sent, delivered, failed, bounced
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clicked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Reply classification (from MPS reply_classifier)
    reply_content: Mapped[str | None] = mapped_column(Text)
    reply_classification: Mapped[str | None] = mapped_column(String(30), index=True)
    # bounce, auto_reply_left, human_reply, redirect, unsubscribe
    extracted_email: Mapped[str | None] = mapped_column(String(255))
    extracted_name: Mapped[str | None] = mapped_column(String(255))
    extracted_contacts: Mapped[list | None] = mapped_column(JSONB)

    # Follow-up tracking
    followup_step: Mapped[int] = mapped_column(Integer, default=0)
    parent_send_log_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_send_log.id")
    )

    # Error
    error_message: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    campaign = relationship("OutCampaign", back_populates="send_logs")
    variant = relationship("OutCampaignVariant", back_populates="send_logs")
    replies = relationship("OutReply", back_populates="send_log", order_by="OutReply.received_at")


# --------------------------------------------------------------------------
# Reply: from MPS conversation_messages + ContactSwift contactswift_conversation_messages
# --------------------------------------------------------------------------
class MessageDirection(str, enum.Enum):
    SENT = "sent"
    RECEIVED = "received"


class OutReply(Base, UUIDMixin):
    """Email thread message (sent or received) linked to a send log."""
    __tablename__ = "out_reply"

    send_log_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_send_log.id"), index=True
    )

    # Provider message IDs
    message_id: Mapped[str | None] = mapped_column(String(500), index=True, unique=True)
    thread_id: Mapped[str | None] = mapped_column(String(500), index=True)
    in_reply_to: Mapped[str | None] = mapped_column(String(500))

    direction: Mapped[MessageDirection] = mapped_column(Enum(MessageDirection), index=True)
    from_email: Mapped[str] = mapped_column(String(255), index=True)
    to_email: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str | None] = mapped_column(String(500))
    body: Mapped[str | None] = mapped_column(Text)
    html_body: Mapped[str | None] = mapped_column(Text)

    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    send_log = relationship("OutSendLog", back_populates="replies")


# --------------------------------------------------------------------------
# WhatsApp Session: from ContactSwift wa_sessions
# --------------------------------------------------------------------------
class OutWhatsAppSession(Base, UUIDMixin, TimestampMixin):
    """WhatsApp connection session (Baileys-backed)."""
    __tablename__ = "out_whatsapp_session"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )

    phone_number: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="disconnected")
    # disconnected, connecting, connected, error
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    credentials: Mapped[dict | None] = mapped_column(JSONB)
    # Baileys auth state (DB-backed persistence)
    error_message: Mapped[str | None] = mapped_column(Text)


# --------------------------------------------------------------------------
# WhatsApp Message: from ContactSwift wa_messages
# --------------------------------------------------------------------------
class OutWhatsAppMessage(Base, UUIDMixin):
    """WhatsApp message linked to a contact."""
    __tablename__ = "out_whatsapp_message"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("out_whatsapp_session.id"), index=True
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id"), index=True
    )

    remote_jid: Mapped[str] = mapped_column(String(50), index=True)
    direction: Mapped[str] = mapped_column(String(10))  # sent, received
    message_type: Mapped[str] = mapped_column(String(20), default="text")
    # text, image, document, audio, video
    content: Mapped[str | None] = mapped_column(Text)
    media_url: Mapped[str | None] = mapped_column(String(500))
    wa_message_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    wa_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# --------------------------------------------------------------------------
# Enrichment Log: placeholder for Apollo/enrichment audit trail
# --------------------------------------------------------------------------
class OutEnrichmentLog(Base, UUIDMixin):
    """Audit trail for contact enrichment API calls (Apollo, etc.)."""
    __tablename__ = "out_enrichment_log"

    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id"), index=True
    )
    provider: Mapped[str] = mapped_column(String(30))  # apollo, clearbit, dummy
    request_type: Mapped[str] = mapped_column(String(30))  # search, enrich
    request_data: Mapped[dict | None] = mapped_column(JSONB)
    response_data: Mapped[dict | None] = mapped_column(JSONB)
    credits_used: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20))  # success, error, cached
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

- [ ] **Step 3: Verify models and generate Alembic migration**

Run:
```bash
cd backend && alembic revision --autogenerate -m "add outreach module tables"
```

Expected: Migration file created with `out_email_account`, `out_template`, `out_campaign`, `out_campaign_variant`, `out_followup_rule`, `out_sequence`, `out_sequence_step`, `out_sequence_enrollment`, `out_send_log`, `out_reply`, `out_whatsapp_session`, `out_whatsapp_message`, `out_enrichment_log` tables.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat(outreach): add SQLAlchemy models for Outreach & Campaigns module"
```

---

## Task 3: Sales Module Schemas + Router + Services

**Files:**
- Create: `backend/app/modules/sales/schemas.py`
- Create: `backend/app/modules/sales/router.py`
- Create: `backend/app/modules/sales/services.py`
- Create: `backend/app/modules/sales/api.py`

- [ ] **Step 1: Create Pydantic schemas**

```python
# backend/app/modules/sales/schemas.py
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


# --- Contact ---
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


# --- Distributor ---
class DistributorCreate(BaseModel):
    company_name: str
    website: Optional[str] = None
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
    created_at: datetime

    class Config:
        from_attributes = True


# --- Lead ---
class LeadCreate(BaseModel):
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    lead_type: Optional[str] = None
    source: Optional[str] = None
    business_unit: Optional[str] = None
    notes: Optional[str] = None


class LeadResponse(BaseModel):
    id: uuid.UUID
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[str] = None
    status: str
    score: int
    assigned_to: Optional[uuid.UUID] = None
    source: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --- Enquiry ---
class EnquiryCreate(BaseModel):
    contact_id: Optional[uuid.UUID] = None
    lead_id: Optional[uuid.UUID] = None
    status: str = "open"
    priority: str = "normal"
    source: Optional[str] = None
    business_unit: Optional[str] = None
    product_requirements: Optional[list[dict]] = None
    description: Optional[str] = None


class EnquiryResponse(BaseModel):
    id: uuid.UUID
    enquiry_number: Optional[str] = None
    status: str
    priority: str
    contact_id: Optional[uuid.UUID] = None
    assigned_to: Optional[uuid.UUID] = None
    product_requirements: Optional[list[dict]] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --- Deal ---
class DealCreate(BaseModel):
    title: str
    contact_id: Optional[uuid.UUID] = None
    distributor_id: Optional[uuid.UUID] = None
    stage_id: uuid.UUID
    value: Optional[float] = None
    probability: Optional[int] = None
    expected_close: Optional[datetime] = None
    notes: Optional[str] = None


class DealUpdate(BaseModel):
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
    value: Optional[float] = None
    probability: Optional[int] = None
    expected_close: Optional[datetime] = None
    owner_id: Optional[uuid.UUID] = None
    created_at: datetime

    class Config:
        from_attributes = True


# --- Pipeline Kanban ---
class PipelineColumn(BaseModel):
    stage: dict  # {id, name, color, sort_order}
    deals: list[DealResponse]
    total_value: float


class PipelineBoard(BaseModel):
    columns: list[PipelineColumn]


# --- OCR ---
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


# --- Match ---
class MatchResponse(BaseModel):
    id: uuid.UUID
    product_ref: str
    distributor_id: uuid.UUID
    total_score: float
    category_score: float
    geography_score: float
    match_reasons: Optional[list[str]] = None
    status: str

    class Config:
        from_attributes = True
```

- [ ] **Step 2: Create sales services**

```python
# backend/app/modules/sales/services.py
import hashlib
import logging
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.user import User
from app.modules.sales.models import (
    SalesContact, SalesDistributor, SalesLead, SalesEnquiry,
    SalesFollowUp, SalesActivity, SalesPipelineStage, SalesDeal,
    SalesMatch, SalesCoverageMap,
)
from app.modules.sales.schemas import ContactCreate, ContactUpdate

logger = logging.getLogger(__name__)


def build_dedupe_key(company: str | None, email: str | None) -> str | None:
    """Generate a deterministic dedup key from company name + email.
    Used during migration to detect duplicate contacts across source systems.

    Strategy:
    1. Normalize company name: lowercase, strip whitespace, remove common suffixes
       (Ltd, LLC, Inc, Pvt, Private, Limited, Corp, Co)
    2. Normalize email: lowercase, strip whitespace
    3. SHA-256 hash of "company|email"

    If both are None/empty, returns None (no dedup possible).
    """
    parts = []

    if company and company.strip():
        norm = company.strip().lower()
        for suffix in [
            " pvt. ltd.", " pvt ltd", " pvt. ltd", " private limited",
            " limited", " ltd.", " ltd", " llc", " inc.", " inc",
            " corp.", " corp", " co.", " co", " gmbh", " s.a.",
        ]:
            if norm.endswith(suffix):
                norm = norm[: -len(suffix)]
                break
        parts.append(norm.strip())

    if email and email.strip():
        parts.append(email.strip().lower())

    if not parts:
        return None

    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


class SalesContactService:
    """Service for unified contact CRUD."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_contact(
        self,
        data: ContactCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesContact:
        full_name = f"{data.first_name} {data.last_name or ''}".strip()
        dedupe_key = build_dedupe_key(data.company, data.email)

        # Check for existing contact with same dedup key
        if dedupe_key:
            existing = await self.db.execute(
                select(SalesContact).where(SalesContact.dedupe_key == dedupe_key)
            )
            existing_contact = existing.scalar_one_or_none()
            if existing_contact:
                return existing_contact  # Return existing instead of creating duplicate

        contact = SalesContact(
            org_node_id=org_node_id,
            created_by=user_id,
            owner_id=user_id,
            first_name=data.first_name,
            last_name=data.last_name,
            full_name=full_name,
            email=data.email,
            phone=data.phone,
            title=data.title,
            company=data.company,
            website=data.website,
            linkedin_url=data.linkedin_url,
            contact_type=data.contact_type,
            address=data.address,
            city=data.city,
            state=data.state,
            country=data.country,
            postal_code=data.postal_code,
            tags=data.tags,
            priority=data.priority,
            next_action=data.next_action,
            follow_up_at=data.follow_up_at,
            notes=data.notes,
            distributor_id=data.distributor_id,
            tally_ledger_name=data.tally_ledger_name,
            dedupe_key=dedupe_key,
            source_system="manual",
        )
        self.db.add(contact)
        await self.db.commit()
        await self.db.refresh(contact)
        return contact

    async def list_contacts(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 50,
        search: str | None = None,
        contact_type: str | None = None,
        tags: list[str] | None = None,
    ) -> tuple[list[SalesContact], int]:
        query = select(SalesContact).where(
            SalesContact.org_node_id.in_(org_node_ids),
            SalesContact.is_active.is_(True),
        )

        if search:
            search_pattern = f"%{search}%"
            query = query.where(
                or_(
                    SalesContact.full_name.ilike(search_pattern),
                    SalesContact.email.ilike(search_pattern),
                    SalesContact.company.ilike(search_pattern),
                    SalesContact.phone.ilike(search_pattern),
                )
            )

        if contact_type:
            query = query.where(SalesContact.contact_type == contact_type)

        # Count
        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        # Paginate
        query = query.order_by(SalesContact.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_contact(self, contact_id: uuid.UUID) -> SalesContact | None:
        result = await self.db.execute(
            select(SalesContact).where(SalesContact.id == contact_id)
        )
        return result.scalar_one_or_none()

    async def update_contact(
        self, contact_id: uuid.UUID, data: ContactUpdate, user_id: uuid.UUID
    ) -> SalesContact | None:
        contact = await self.get_contact(contact_id)
        if not contact:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(contact, key, value)

        # Recalculate full_name if name fields changed
        if "first_name" in update_data or "last_name" in update_data:
            contact.full_name = f"{contact.first_name} {contact.last_name or ''}".strip()

        # Recalculate dedupe key if company or email changed
        if "company" in update_data or "email" in update_data:
            contact.dedupe_key = build_dedupe_key(contact.company, contact.email)

        contact.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(contact)
        return contact


class SalesTallyService:
    """Read customer outstanding from Tally Bridge for sales dashboard."""

    def __init__(self, tally_client):
        self.tally = tally_client

    async def get_customer_outstanding(
        self, tally_company_name: str, ledger_name: str
    ) -> float | None:
        """Fetch outstanding amount for a customer ledger from Tally Bridge.
        Returns None if Tally Bridge is unavailable or ledger not found."""
        try:
            resp = await self.tally.get(
                f"/api/outstanding/receivables",
                params={"company": tally_company_name},
            )
            if resp.status_code == 200:
                for entry in resp.json().get("data", []):
                    if entry.get("ledger_name", "").lower() == ledger_name.lower():
                        return entry.get("amount", 0.0)
        except Exception:
            logger.warning("Tally Bridge unavailable for outstanding lookup")
        return None


class SalesPipelineService:
    """Service for deal pipeline / Kanban operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_board(self, org_node_ids: list[uuid.UUID]) -> list[dict]:
        """Get Kanban board: stages with their deals."""
        stages = await self.db.execute(
            select(SalesPipelineStage)
            .where(
                SalesPipelineStage.org_node_id.in_(org_node_ids),
                SalesPipelineStage.is_active.is_(True),
            )
            .order_by(SalesPipelineStage.sort_order)
        )
        board = []
        for stage in stages.scalars().all():
            deals_result = await self.db.execute(
                select(SalesDeal)
                .where(SalesDeal.stage_id == stage.id)
                .order_by(SalesDeal.created_at.desc())
            )
            deals = list(deals_result.scalars().all())
            total_value = sum(d.value or 0 for d in deals)
            board.append({
                "stage": {
                    "id": stage.id,
                    "name": stage.name,
                    "color": stage.color,
                    "sort_order": stage.sort_order,
                },
                "deals": deals,
                "total_value": total_value,
            })
        return board

    async def move_deal(
        self, deal_id: uuid.UUID, new_stage_id: uuid.UUID, user_id: uuid.UUID
    ) -> SalesDeal | None:
        result = await self.db.execute(
            select(SalesDeal).where(SalesDeal.id == deal_id)
        )
        deal = result.scalar_one_or_none()
        if not deal:
            return None
        deal.stage_id = new_stage_id
        deal.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(deal)
        return deal
```

- [ ] **Step 3: Create sales router**

```python
# backend/app/modules/sales/router.py
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, get_accessible_org_nodes
from app.core.tally_client import tally_client
from app.modules.sales.schemas import (
    ContactCreate, ContactUpdate, ContactResponse, ContactList,
    DistributorCreate, DistributorResponse,
    LeadCreate, LeadResponse,
    EnquiryCreate, EnquiryResponse,
    DealCreate, DealUpdate, DealResponse, PipelineBoard,
    OCRRequest, OCRResponse,
    MatchResponse,
)
from app.modules.sales.services import (
    SalesContactService, SalesTallyService, SalesPipelineService,
)

router = APIRouter(prefix="/api/sales", tags=["Sales & CRM"])


# --- Contacts ---
@router.get("/contacts", response_model=ContactList)
async def list_contacts(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    contact_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SalesContactService(db)
    items, total = await svc.list_contacts(
        org_node_ids=org_nodes,
        page=page,
        page_size=page_size,
        search=search,
        contact_type=contact_type,
    )
    return ContactList(
        items=[ContactResponse.model_validate(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/contacts", response_model=ContactResponse, status_code=201)
async def create_contact(
    data: ContactCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesContactService(db)
    contact = await svc.create_contact(data, user.org_node_id, user.id)
    return ContactResponse.model_validate(contact)


@router.get("/contacts/{contact_id}", response_model=ContactResponse)
async def get_contact(
    contact_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesContactService(db)
    contact = await svc.get_contact(contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return ContactResponse.model_validate(contact)


@router.patch("/contacts/{contact_id}", response_model=ContactResponse)
async def update_contact(
    contact_id: uuid.UUID,
    data: ContactUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesContactService(db)
    contact = await svc.update_contact(contact_id, data, user.id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return ContactResponse.model_validate(contact)


# --- Business Card OCR ---
@router.post("/contacts/ocr", response_model=OCRResponse)
async def ocr_business_card(data: OCRRequest, user=Depends(get_current_user)):
    """Extract contact info from business card image using AI.
    Port from ContactSwift server/openai.ts OCR endpoint.
    Implementation: call OpenAI GPT-4o vision API with base64 image."""
    # Placeholder: real implementation will call OpenAI/Gemini vision API
    raise HTTPException(status_code=501, detail="OCR not yet implemented; wire up GPT-4o vision")


# --- Distributors ---
@router.get("/distributors", response_model=list[DistributorResponse])
async def list_distributors(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    region: Optional[str] = None,
    business_unit: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """List distributors with optional region/BU filtering."""
    from app.modules.sales.models import SalesDistributor
    from sqlalchemy import select

    query = select(SalesDistributor).where(
        SalesDistributor.org_node_id.in_(org_nodes),
        SalesDistributor.is_active.is_(True),
    )
    if region:
        query = query.where(SalesDistributor.region == region)
    if business_unit:
        query = query.where(SalesDistributor.business_units.contains([business_unit]))

    query = query.order_by(SalesDistributor.company_name).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return [DistributorResponse.model_validate(d) for d in result.scalars().all()]


# --- Leads ---
@router.get("/leads", response_model=list[LeadResponse])
async def list_leads(
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    from app.modules.sales.models import SalesLead
    from sqlalchemy import select

    query = select(SalesLead).where(SalesLead.org_node_id.in_(org_nodes))
    if status:
        query = query.where(SalesLead.status == status)
    query = query.order_by(SalesLead.created_at.desc())
    result = await db.execute(query)
    return [LeadResponse.model_validate(l) for l in result.scalars().all()]


@router.post("/leads", response_model=LeadResponse, status_code=201)
async def create_lead(
    data: LeadCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    from app.modules.sales.models import SalesLead
    lead = SalesLead(
        org_node_id=user.org_node_id,
        created_by=user.id,
        assigned_to=user.id,
        **data.model_dump(exclude_unset=True),
    )
    db.add(lead)
    await db.commit()
    await db.refresh(lead)
    return LeadResponse.model_validate(lead)


# --- Enquiries ---
@router.get("/enquiries", response_model=list[EnquiryResponse])
async def list_enquiries(
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    from app.modules.sales.models import SalesEnquiry
    from sqlalchemy import select

    query = select(SalesEnquiry).where(SalesEnquiry.org_node_id.in_(org_nodes))
    if status:
        query = query.where(SalesEnquiry.status == status)
    query = query.order_by(SalesEnquiry.created_at.desc())
    result = await db.execute(query)
    return [EnquiryResponse.model_validate(e) for e in result.scalars().all()]


@router.post("/enquiries", response_model=EnquiryResponse, status_code=201)
async def create_enquiry(
    data: EnquiryCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    from app.modules.sales.models import SalesEnquiry
    enquiry = SalesEnquiry(
        org_node_id=user.org_node_id,
        created_by=user.id,
        taken_by=user.id,
        assigned_to=user.id,
        **data.model_dump(exclude_unset=True),
    )
    db.add(enquiry)
    await db.commit()
    await db.refresh(enquiry)
    return EnquiryResponse.model_validate(enquiry)


# --- Pipeline ---
@router.get("/pipeline", response_model=PipelineBoard)
async def get_pipeline(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SalesPipelineService(db)
    board = await svc.get_board(org_nodes)
    return PipelineBoard(columns=board)


@router.post("/deals", response_model=DealResponse, status_code=201)
async def create_deal(
    data: DealCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    from app.modules.sales.models import SalesDeal
    deal = SalesDeal(
        org_node_id=user.org_node_id,
        created_by=user.id,
        owner_id=user.id,
        **data.model_dump(exclude_unset=True),
    )
    db.add(deal)
    await db.commit()
    await db.refresh(deal)
    return DealResponse.model_validate(deal)


@router.patch("/deals/{deal_id}", response_model=DealResponse)
async def update_deal(
    deal_id: uuid.UUID,
    data: DealUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesPipelineService(db)
    if data.stage_id:
        deal = await svc.move_deal(deal_id, data.stage_id, user.id)
    else:
        from app.modules.sales.models import SalesDeal
        from sqlalchemy import select
        result = await db.execute(select(SalesDeal).where(SalesDeal.id == deal_id))
        deal = result.scalar_one_or_none()
        if deal:
            for key, value in data.model_dump(exclude_unset=True).items():
                setattr(deal, key, value)
            deal.updated_by = user.id
            await db.commit()
            await db.refresh(deal)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    return DealResponse.model_validate(deal)


# --- Tally Outstanding ---
@router.get("/contacts/{contact_id}/outstanding")
async def get_contact_outstanding(
    contact_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Fetch Tally outstanding for a contact's linked ledger."""
    svc = SalesContactService(db)
    contact = await svc.get_contact(contact_id)
    if not contact or not contact.tally_ledger_name:
        return {"outstanding": None, "message": "No Tally ledger linked"}
    tally_svc = SalesTallyService(tally_client)
    # Need tally company name from org node mapping
    from app.core.models.tally import TallyCompanyMap
    from sqlalchemy import select
    mapping = await db.execute(
        select(TallyCompanyMap).where(TallyCompanyMap.org_node_id == contact.org_node_id)
    )
    tally_map = mapping.scalar_one_or_none()
    if not tally_map:
        return {"outstanding": None, "message": "No Tally company mapped"}
    amount = await tally_svc.get_customer_outstanding(
        tally_map.tally_company_name, contact.tally_ledger_name
    )
    return {"outstanding": amount, "ledger_name": contact.tally_ledger_name}
```

- [ ] **Step 4: Create public API for other modules**

```python
# backend/app/modules/sales/api.py
"""Public interface for the Sales module.
Other modules should import from here, never from models or services directly."""

import uuid
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.sales.models import SalesContact, SalesDistributor


async def get_contact_by_id(db: AsyncSession, contact_id: uuid.UUID) -> Optional[SalesContact]:
    """Retrieve a contact by ID. Used by Outreach module to resolve recipients."""
    result = await db.execute(
        select(SalesContact).where(SalesContact.id == contact_id)
    )
    return result.scalar_one_or_none()


async def get_contact_by_email(db: AsyncSession, email: str) -> Optional[SalesContact]:
    """Retrieve a contact by email. Used by Outreach module for reply matching."""
    result = await db.execute(
        select(SalesContact).where(SalesContact.email == email.lower().strip())
    )
    return result.scalar_one_or_none()


async def update_contact_engagement(
    db: AsyncSession,
    contact_id: uuid.UUID,
    email_status: str,
    last_email_sent: Optional[str] = None,
    last_email_replied: Optional[str] = None,
) -> None:
    """Update email engagement fields on a contact. Called by Outreach module after sends/replies."""
    result = await db.execute(
        select(SalesContact).where(SalesContact.id == contact_id)
    )
    contact = result.scalar_one_or_none()
    if contact:
        contact.email_status = email_status
        if last_email_sent:
            contact.last_email_sent = last_email_sent
        if last_email_replied:
            contact.last_email_replied = last_email_replied
        await db.commit()
```

- [ ] **Step 5: Mount sales router in main.py**

Add to `backend/app/main.py`:
```python
from app.modules.sales.router import router as sales_router
app.include_router(sales_router)
```

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "feat(sales): add schemas, router, services, and public API for Sales module"
```

---

## Task 4: Outreach Module Schemas + Router + Services

**Files:**
- Create: `backend/app/modules/outreach/schemas.py`
- Create: `backend/app/modules/outreach/router.py`
- Create: `backend/app/modules/outreach/services.py`
- Create: `backend/app/modules/outreach/gmail_service.py`
- Create: `backend/app/modules/outreach/reply_service.py`
- Create: `backend/app/modules/outreach/whatsapp_service.py`
- Create: `backend/app/modules/outreach/enrichment_service.py`
- Create: `backend/app/modules/outreach/sequence_service.py`
- Create: `backend/app/modules/outreach/api.py`

- [ ] **Step 1: Create outreach schemas**

Pydantic schemas for campaigns, sequences, inbox, templates, email accounts. Follow the same pattern as `sales/schemas.py`. Key schemas:
- `CampaignCreate`, `CampaignResponse`, `CampaignList`
- `SequenceCreate`, `SequenceStepCreate`, `SequenceResponse`
- `SendLogResponse`, `InboxThread`
- `EmailAccountCreate`, `EmailAccountResponse`
- `TemplateCreate`, `TemplateResponse`
- `GmailOAuthCallback`

- [ ] **Step 2: Create Gmail OAuth + sending service**

Port from `MPS Commercial/backend/routes/gmail_oauth.py` and `MPS Commercial/backend/services/email_service.py`. Full implementation:

```python
# backend/app/modules/outreach/gmail_service.py
"""Gmail OAuth 2.0 integration + email sending. Ported from MPS Commercial.

Handles:
- OAuth authorization URL generation
- Token exchange (auth code -> access_token + refresh_token)
- Token refresh (automatic when expired, with retry on 401)
- Email sending via Gmail API with MIME construction
- Follow-up sending in existing threads (In-Reply-To threading)
- Template variable substitution: {{first_name}}, {{company_name}}, etc.
- Rate limiting: 10 emails/hour, configurable daily limit per account
"""

import re
import base64
import logging
import uuid
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.outreach.models import OutEmailAccount, OutSendLog

logger = logging.getLogger(__name__)

# Google OAuth URLs
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1"

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]


class RateLimitExceeded(Exception):
    """Raised when account hits hourly or daily send limit."""
    pass


class GmailService:
    """Gmail API service using OAuth tokens.
    Ported from MPS Commercial email_service.py GmailService class.
    Adapted: sync httpx -> async httpx, MPS models -> ARECHS OutEmailAccount.
    """

    HOURLY_LIMIT = 10       # Gmail recommends staying under this for new accounts
    DAILY_LIMIT_DEFAULT = 100

    def __init__(
        self,
        db: AsyncSession,
        account: OutEmailAccount,
    ):
        self.db = db
        self.account = account
        self.access_token = account.access_token
        self.refresh_token = account.refresh_token
        self.base_url = GMAIL_API_BASE

    # ------------------------------------------------------------------
    # Token refresh (ported from MPS GmailService._refresh_token_if_needed)
    # ------------------------------------------------------------------
    async def _refresh_token_if_needed(self, force: bool = False) -> bool:
        """Refresh access token if expired or about to expire (within 5 min).
        If force=True, refresh even if expiry hasn't been reached (for 401 retry).
        """
        if not self.refresh_token:
            return False

        needs_refresh = force or (
            self.account.token_expiry
            and self.account.token_expiry <= datetime.utcnow() + timedelta(minutes=5)
        )
        if not needs_refresh:
            return False

        async with httpx.AsyncClient() as client:
            response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "refresh_token": self.refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=30.0,
            )

        if response.status_code == 200:
            tokens = response.json()
            self.access_token = tokens["access_token"]
            self.account.access_token = self.access_token
            self.account.token_expiry = datetime.utcnow() + timedelta(
                seconds=tokens.get("expires_in", 3600)
            )
            await self.db.commit()
            logger.info("Refreshed Gmail access token for %s", self.account.email)
            return True

        logger.error("Token refresh failed: %s %s", response.status_code, response.text)
        return False

    # ------------------------------------------------------------------
    # Rate limiting (new for ARECHS, matches MPS 10/hour + daily limit)
    # ------------------------------------------------------------------
    async def check_rate_limit(self) -> None:
        """Check hourly and daily send limits. Raises RateLimitExceeded if over.

        Hourly: max 10 emails per hour per account.
        Daily: configurable per campaign (default 100).
        Counts are tracked on OutEmailAccount: daily_sent_count, hourly_sent_count.
        """
        now = datetime.utcnow()

        # Reset hourly counter if last reset was > 1 hour ago
        if (
            not self.account.last_hourly_reset
            or self.account.last_hourly_reset <= now - timedelta(hours=1)
        ):
            self.account.hourly_sent_count = 0
            self.account.last_hourly_reset = now
            await self.db.commit()

        # Reset daily counter if last reset was > 24 hours ago
        if (
            not self.account.last_daily_reset
            or self.account.last_daily_reset <= now - timedelta(hours=24)
        ):
            self.account.daily_sent_count = 0
            self.account.last_daily_reset = now
            await self.db.commit()

        if self.account.hourly_sent_count >= self.HOURLY_LIMIT:
            raise RateLimitExceeded(
                f"Hourly limit ({self.HOURLY_LIMIT}) reached for {self.account.email}"
            )

        daily_limit = self.DAILY_LIMIT_DEFAULT
        if self.account.daily_sent_count >= daily_limit:
            raise RateLimitExceeded(
                f"Daily limit ({daily_limit}) reached for {self.account.email}"
            )

    async def increment_send_count(self) -> None:
        """Increment hourly and daily send counters after a successful send."""
        self.account.hourly_sent_count = (self.account.hourly_sent_count or 0) + 1
        self.account.daily_sent_count = (self.account.daily_sent_count or 0) + 1
        self.account.last_used_at = datetime.utcnow()
        await self.db.commit()

    # ------------------------------------------------------------------
    # Email sending (ported from MPS GmailService.send_email_sync)
    # ------------------------------------------------------------------
    async def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        from_email: str | None = None,
        is_html: bool = False,
    ) -> dict:
        """Send an email via Gmail API.

        Constructs MIME message, base64-encodes, and POSTs to Gmail send endpoint.
        Retries once on 401 with a forced token refresh (matching MPS retry logic).
        """
        await self._refresh_token_if_needed()
        await self.check_rate_limit()

        # Build MIME message
        if is_html:
            message = MIMEMultipart("mixed")
            message.attach(MIMEText(body, "html"))
        else:
            message = MIMEText(body, "plain")

        message["to"] = to_email
        message["subject"] = subject
        if from_email:
            message["from"] = from_email

        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

        # Send with retry on 401 (ported from MPS max_retries=2 pattern)
        for attempt in range(2):
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/users/me/messages/send",
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json",
                    },
                    json={"raw": raw_message},
                    timeout=30.0,
                )

            if response.status_code in (200, 201):
                result = response.json()
                await self.increment_send_count()
                return {
                    "success": True,
                    "message_id": result.get("id"),
                    "thread_id": result.get("threadId"),
                    "to": to_email,
                    "subject": subject,
                }

            if response.status_code in (401, 403) and attempt == 0:
                logger.warning("Auth error %s, force-refreshing token...", response.status_code)
                await self._refresh_token_if_needed(force=True)
                continue

            return {
                "success": False,
                "error": f"Gmail API error: {response.status_code} - {response.text[:200]}",
                "to": to_email,
            }

        return {"success": False, "error": "Failed after all retry attempts", "to": to_email}

    # ------------------------------------------------------------------
    # Thread reply (ported from MPS GmailService.send_reply_in_thread)
    # ------------------------------------------------------------------
    async def send_reply_in_thread(
        self,
        to_email: str,
        subject: str,
        body: str,
        thread_id: str,
        in_reply_to_message_id: str,
        from_email: str | None = None,
        is_html: bool = False,
    ) -> dict:
        """Send a follow-up email in an existing Gmail thread.
        Uses In-Reply-To and References headers for proper threading.
        """
        await self._refresh_token_if_needed()
        await self.check_rate_limit()

        if is_html:
            message = MIMEMultipart("mixed")
            message.attach(MIMEText(body, "html"))
        else:
            message = MIMEText(body, "plain")

        message["to"] = to_email
        message["subject"] = subject
        if from_email:
            message["from"] = from_email
        message["In-Reply-To"] = in_reply_to_message_id
        message["References"] = in_reply_to_message_id

        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

        for attempt in range(2):
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/users/me/messages/send",
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json",
                    },
                    json={"raw": raw_message, "threadId": thread_id},
                    timeout=30.0,
                )

            if response.status_code in (200, 201):
                result = response.json()
                await self.increment_send_count()
                return {
                    "success": True,
                    "message_id": result.get("id"),
                    "thread_id": result.get("threadId"),
                    "to": to_email,
                }

            if response.status_code in (401, 403) and attempt == 0:
                await self._refresh_token_if_needed(force=True)
                continue

            return {
                "success": False,
                "error": f"Gmail API error: {response.status_code} - {response.text[:200]}",
                "to": to_email,
            }

        return {"success": False, "error": "Failed after all retry attempts", "to": to_email}


class EmailTemplateEngine:
    """Template variable substitution engine.
    Ported from MPS Commercial EmailTemplateEngine.
    """

    @staticmethod
    def substitute_variables(template: str, variables: dict[str, str]) -> str:
        """Replace {{variable}} placeholders with values.

        Example:
            template = "Hi {{first_name}}, welcome to {{company_name}}!"
            variables = {"first_name": "John", "company_name": "Acme Corp"}
            result = "Hi John, welcome to Acme Corp!"
        """
        result = template
        for var_name, var_value in variables.items():
            if var_value is None:
                var_value = ""
            pattern = r"\{\{" + re.escape(var_name) + r"\}\}"
            result = re.sub(pattern, str(var_value), result)

        remaining = re.findall(r"\{\{(\w+)\}\}", result)
        if remaining:
            logger.warning("Unsubstituted template variables: %s", remaining)

        return result

    @staticmethod
    def get_available_variables() -> list[str]:
        return [
            "first_name", "last_name", "company_name", "product_name",
            "your_name", "your_title", "your_company", "custom_message",
        ]

    @staticmethod
    def validate_template(template: str) -> dict:
        """Validate template and return analysis."""
        variables = re.findall(r"\{\{(\w+)\}\}", template)
        unique = list(set(variables))
        available = EmailTemplateEngine.get_available_variables()
        invalid = [v for v in unique if v not in available]
        return {
            "valid": len(invalid) == 0,
            "variables_found": unique,
            "invalid_variables": invalid,
            "variable_count": len(variables),
        }


# ------------------------------------------------------------------
# OAuth helper functions (used by outreach router)
# ------------------------------------------------------------------
async def generate_auth_url(user_email: str | None = None, login_hint: str | None = None) -> str:
    """Generate Google OAuth consent URL for popup flow.
    Ported from MPS gmail_oauth.py get_auth_url().
    """
    import urllib.parse

    if not settings.GOOGLE_CLIENT_ID or settings.GOOGLE_CLIENT_ID == "not_configured":
        raise ValueError("Gmail integration requires Google OAuth setup")

    scope = " ".join(GMAIL_SCOPES)
    state = urllib.parse.quote(user_email or "")

    auth_url = (
        f"{GOOGLE_AUTH_URL}?"
        f"client_id={settings.GOOGLE_CLIENT_ID}&"
        f"redirect_uri={settings.GOOGLE_REDIRECT_URI}&"
        f"response_type=code&"
        f"scope={scope}&"
        f"access_type=offline&"
        f"prompt=consent&"
        f"state={state}"
    )
    if login_hint:
        auth_url += f"&login_hint={urllib.parse.quote(login_hint)}"

    return auth_url


async def exchange_code_for_tokens(code: str) -> dict:
    """Exchange authorization code for OAuth tokens.
    Ported from MPS gmail_oauth.py oauth_callback().
    """
    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise ValueError(f"Token exchange failed: {token_resp.text}")

        tokens = token_resp.json()

        # Fetch user profile
        userinfo_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        if userinfo_resp.status_code != 200:
            raise ValueError(f"User info fetch failed: {userinfo_resp.text}")

        userinfo = userinfo_resp.json()

    return {
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token", ""),
        "expires_in": tokens.get("expires_in", 3600),
        "email": userinfo["email"],
        "name": userinfo.get("name", ""),
        "google_user_id": userinfo.get("id", ""),
        "profile_picture": userinfo.get("picture", ""),
    }
```

**NOTE on rate limit fields:** The `OutEmailAccount` model already has `daily_sent_count` and `daily_sent_reset_at`. Add these additional fields to `OutEmailAccount` in `outreach/models.py`:

```python
# Add to OutEmailAccount model (after daily_sent_reset_at):
hourly_sent_count: Mapped[int] = mapped_column(Integer, default=0)
last_hourly_reset: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
last_daily_reset: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
```

- [ ] **Step 3: Create reply detection + classification service**

Port from `MPS Commercial/backend/services/gmail_reply_service.py` and `reply_classifier.py`. Full implementation with real heuristics:

```python
# backend/app/modules/outreach/reply_service.py
"""Reply polling and classification. Ported from MPS Commercial.

Polls Gmail API for new messages in tracked threads.
Classifies replies: bounce, auto_reply_left, human_reply.
Extracts alternate contacts from auto-replies.
Updates out_send_log and creates out_reply records.
"""

import re
import base64
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.models import (
    OutEmailAccount, OutSendLog, OutReply, OutCampaign, MessageDirection,
)
from app.modules.sales import api as sales_api

logger = logging.getLogger(__name__)


# ============================================================
# Reply Classifier (ported from MPS reply_classifier.py)
# ============================================================

EMAIL_REGEX = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Patterns marking the start of quoted/forwarded text (strip before classifying)
QUOTE_START_PATTERNS = [
    re.compile(r"^-{3,}\s*Original Message\s*-{3,}", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^-{3,}\s*Forwarded message\s*-{3,}", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^_{10,}", re.MULTILINE),
    re.compile(r"^On .{10,80} wrote:\s*$", re.MULTILINE),
    re.compile(r"^From:\s+\S+@\S+", re.MULTILINE),
    re.compile(r"^>{1,2}\s", re.MULTILINE),
]

SYSTEM_EMAIL_PREFIXES = {
    "mailer-daemon", "postmaster", "noreply", "no-reply",
    "donotreply", "do-not-reply", "bounce", "mail-daemon",
    "auto", "daemon", "administrator",
}

# --- Bounce detection ---
BOUNCE_FROM_PATTERNS = {"mailer-daemon", "postmaster", "mail-daemon"}

BOUNCE_SUBJECT_PATTERNS = [
    re.compile(r"delivery status notification", re.IGNORECASE),
    re.compile(r"undeliverable", re.IGNORECASE),
    re.compile(r"mail delivery failed", re.IGNORECASE),
    re.compile(r"returned mail", re.IGNORECASE),
    re.compile(r"failure notice", re.IGNORECASE),
    re.compile(r"delivery failure", re.IGNORECASE),
    re.compile(r"undelivered mail", re.IGNORECASE),
]

BOUNCE_BODY_PATTERNS = [
    re.compile(r"\b5[0-5]\d\b"),
    re.compile(r"550\s", re.IGNORECASE),
    re.compile(r"553\s", re.IGNORECASE),
    re.compile(r"mailbox not found", re.IGNORECASE),
    re.compile(r"user unknown", re.IGNORECASE),
    re.compile(r"does not exist", re.IGNORECASE),
    re.compile(r"address rejected", re.IGNORECASE),
    re.compile(r"permanent failure", re.IGNORECASE),
]

# --- Left-company / auto-reply ---
LEFT_COMPANY_PATTERNS = [
    re.compile(r"no longer with", re.IGNORECASE),
    re.compile(r"has left", re.IGNORECASE),
    re.compile(r"is no longer at", re.IGNORECASE),
    re.compile(r"is no longer employed", re.IGNORECASE),
    re.compile(r"no longer (works?|employed)", re.IGNORECASE),
    re.compile(r"has (departed|moved on|transitioned)", re.IGNORECASE),
    re.compile(r"left the (company|organization|firm)", re.IGNORECASE),
]

REDIRECT_PATTERNS = [
    re.compile(r"please contact", re.IGNORECASE),
    re.compile(r"reach out to", re.IGNORECASE),
    re.compile(r"please (email|reach|direct)", re.IGNORECASE),
    re.compile(r"you (can|may) (contact|reach|email)", re.IGNORECASE),
    re.compile(r"forward.{0,20}to", re.IGNORECASE),
]

# --- Bounce recipient extraction ---
BOUNCED_RECIPIENT_PATTERNS = [
    re.compile(r"wasn['\u2019]t delivered to\s+(\S+@\S+)", re.IGNORECASE),
    re.compile(r"could not be delivered to\s+(\S+@\S+)", re.IGNORECASE),
    re.compile(r"not delivered to\s+(\S+@\S+)", re.IGNORECASE),
    re.compile(r"Delivery has failed to these recipients.*?[\n\r]+\s*(\S+@\S+)", re.IGNORECASE | re.DOTALL),
    re.compile(r"Address not found.*?(\S+@\S+)", re.IGNORECASE | re.DOTALL),
    re.compile(r"RCPT TO:\s*<?(\S+@\S+?)>?", re.IGNORECASE),
    re.compile(r"Original-Recipient:\s*(?:rfc822;)?\s*(\S+@\S+)", re.IGNORECASE),
    re.compile(r"Final-Recipient:\s*(?:rfc822;)?\s*(\S+@\S+)", re.IGNORECASE),
]

BOUNCE_REASON_PATTERNS = [
    re.compile(r"(5[0-5]\d[\s.]+\d\.\d\.\d+\s+.{10,80})", re.IGNORECASE),
    re.compile(r"(5[0-5]\d\s+\S.{10,80})", re.IGNORECASE),
    re.compile(r"Remote server returned[:\s]+['\"]?(.*?)['\"]?\s*$", re.IGNORECASE | re.MULTILINE),
    re.compile(r"Diagnostic-Code:\s*(?:smtp;)?\s*(.{10,120})", re.IGNORECASE),
]

# --- Contact extraction patterns ---
CONTACT_WITH_CONTEXT = re.compile(
    r"(?:please\s+)?contact\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+<?(\S+@\S+?)>?\s+for\s+(?:any\s+)?(.+?)(?:\.\s|\.$)",
    re.IGNORECASE | re.DOTALL,
)
REACH_OUT_PATTERN = re.compile(
    r"reach\s+out\s+to\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+(?:at\s+|<?)([\w.+-]+@[\w-]+(?:\.[\w-]+)+)>?",
    re.IGNORECASE,
)
NAME_EMAIL_PATTERN = re.compile(
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\s+[<(]([\w.+-]+@[\w-]+(?:\.[\w-]+)+)[>)]"
)


def strip_quoted_text(body_text: str) -> str:
    """Strip quoted/forwarded email text. Returns only the fresh reply."""
    if not body_text:
        return ""
    earliest_pos = len(body_text)
    for pattern in QUOTE_START_PATTERNS:
        match = pattern.search(body_text)
        if match and match.start() < earliest_pos:
            earliest_pos = match.start()
    return body_text[:earliest_pos].strip()


def extract_bounced_recipient(body_text: str, headers: dict | None = None) -> str | None:
    """Extract the bounced recipient email from a bounce notification."""
    if headers:
        failed = headers.get("x-failed-recipients", "")
        if failed and "@" in failed:
            m = EMAIL_REGEX.search(failed)
            if m:
                return m.group(0).lower().strip()

    if not body_text:
        return None

    for pattern in BOUNCED_RECIPIENT_PATTERNS:
        match = pattern.search(body_text)
        if match:
            candidate = match.group(1).strip().strip("<>").lower()
            if EMAIL_REGEX.match(candidate):
                local = candidate.split("@")[0]
                if not any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
                    return candidate

    for addr in EMAIL_REGEX.findall(body_text):
        local = addr.lower().split("@")[0]
        if not any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
            return addr.lower()

    return None


def extract_bounce_reason(body_text: str) -> str | None:
    """Extract SMTP error reason from bounce body."""
    if not body_text:
        return None
    for pattern in BOUNCE_REASON_PATTERNS:
        match = pattern.search(body_text)
        if match:
            reason = match.group(1).strip().rstrip(".,;:")
            return reason[:200] + "..." if len(reason) > 200 else reason
    return None


def extract_all_contacts(body_text: str, from_email: str = "", recipient_email: str = "") -> list[dict]:
    """Extract all alternate contacts from a reply body with names and context."""
    if not body_text:
        return []
    from_email = from_email.lower().strip()
    recipient_email = recipient_email.lower().strip()
    seen = set()
    contacts = []

    for match in CONTACT_WITH_CONTEXT.finditer(body_text):
        name, email_addr, context = match.group(1).strip(), match.group(2).strip().lower().rstrip(">"), match.group(3).strip()
        local = email_addr.split("@")[0]
        if email_addr in seen or any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
            continue
        if email_addr in (from_email, recipient_email):
            continue
        seen.add(email_addr)
        contacts.append({"email": email_addr, "name": name, "context": context})

    for match in REACH_OUT_PATTERN.finditer(body_text):
        name, email_addr = match.group(1).strip(), match.group(2).strip().lower()
        if email_addr in seen or email_addr in (from_email, recipient_email):
            continue
        seen.add(email_addr)
        contacts.append({"email": email_addr, "name": name, "context": ""})

    for match in NAME_EMAIL_PATTERN.finditer(body_text):
        name, email_addr = match.group(1).strip(), match.group(2).strip().lower()
        if email_addr in seen or email_addr in (from_email, recipient_email):
            continue
        seen.add(email_addr)
        contacts.append({"email": email_addr, "name": name, "context": ""})

    for addr in EMAIL_REGEX.findall(body_text):
        addr_lower = addr.lower()
        local = addr_lower.split("@")[0]
        if addr_lower in seen or any(local.startswith(p) for p in SYSTEM_EMAIL_PREFIXES):
            continue
        if addr_lower in (from_email, recipient_email):
            continue
        seen.add(addr_lower)
        contacts.append({"email": addr_lower, "name": "", "context": ""})

    return contacts


@dataclass
class ClassificationResult:
    classification: str  # "bounce", "auto_reply_left", "human_reply"
    extracted_email: str | None = None
    extracted_name: str | None = None
    extracted_contacts: list | None = None
    bounce_reason: str | None = None


class ReplyClassifier:
    """Classifies email replies. Ported from MPS reply_classifier.py.

    Priority chain:
    1. Bounce: mailer-daemon/postmaster sender, delivery failure subjects, SMTP 5xx codes
    2. Bounce (secondary): recipient email in body + bounce subject/body signals
    3. Auto-reply left: "no longer with" / "has left" patterns + contact extraction
    4. Redirect: different email in body + redirect language
    5. Default: human_reply
    """

    @staticmethod
    def classify(
        from_email: str, subject: str, body_text: str, recipient_email: str = ""
    ) -> ClassificationResult:
        from_email = (from_email or "").lower().strip()
        subject = subject or ""
        body_text = body_text or ""
        recipient_email = (recipient_email or "").lower().strip()

        # --- BOUNCE ---
        from_local = from_email.split("@")[0] if "@" in from_email else from_email
        if from_local in BOUNCE_FROM_PATTERNS:
            return ClassificationResult("bounce", bounce_reason=extract_bounce_reason(body_text))

        for p in BOUNCE_SUBJECT_PATTERNS:
            if p.search(subject):
                return ClassificationResult("bounce", bounce_reason=extract_bounce_reason(body_text))

        for p in BOUNCE_BODY_PATTERNS:
            if p.search(body_text):
                return ClassificationResult("bounce", bounce_reason=extract_bounce_reason(body_text))

        # Secondary bounce: recipient email in body + bounce signals
        if recipient_email and recipient_email in body_text.lower():
            has_bounce_subj = any(p.search(subject) for p in BOUNCE_SUBJECT_PATTERNS)
            has_bounce_body = any(p.search(body_text) for p in BOUNCE_BODY_PATTERNS)
            if has_bounce_subj or has_bounce_body:
                return ClassificationResult("bounce", bounce_reason=extract_bounce_reason(body_text))

        # --- LEFT / REFERRED ---
        fresh_text = strip_quoted_text(body_text)
        combined = f"{subject} {fresh_text}"

        has_left = any(p.search(combined) for p in LEFT_COMPANY_PATTERNS)
        if has_left:
            all_contacts = extract_all_contacts(fresh_text, from_email=from_email, recipient_email=recipient_email)
            return ClassificationResult(
                "auto_reply_left",
                extracted_email=all_contacts[0]["email"] if all_contacts else None,
                extracted_name=all_contacts[0]["name"] if all_contacts else None,
                extracted_contacts=all_contacts or None,
            )

        # Check for redirect: different email + redirect language
        other_emails = [
            addr.lower() for addr in EMAIL_REGEX.findall(fresh_text)
            if addr.lower() not in (from_email, recipient_email)
            and not any(addr.lower().split("@")[0].startswith(p) for p in SYSTEM_EMAIL_PREFIXES)
        ]
        if other_emails:
            has_redirect = any(p.search(combined) for p in REDIRECT_PATTERNS)
            if has_redirect:
                all_contacts = extract_all_contacts(fresh_text, from_email=from_email, recipient_email=recipient_email)
                return ClassificationResult(
                    "auto_reply_left",
                    extracted_email=all_contacts[0]["email"] if all_contacts else other_emails[0],
                    extracted_name=all_contacts[0]["name"] if all_contacts else None,
                    extracted_contacts=all_contacts or None,
                )

        return ClassificationResult("human_reply")


# ============================================================
# Gmail Reply Polling Service (ported from MPS GmailReplyService)
# ============================================================

class ReplyPollingService:
    """Polls Gmail threads for new replies and classifies them.
    Ported from MPS GmailReplyService, adapted to async + ARECHS models.
    """

    def __init__(self, db: AsyncSession, account: OutEmailAccount):
        self.db = db
        self.account = account
        self.access_token = account.access_token
        self.base_url = "https://gmail.googleapis.com/gmail/v1"

    async def _refresh_if_needed(self) -> None:
        """Delegate to GmailService refresh logic."""
        from app.modules.outreach.gmail_service import GmailService
        svc = GmailService(self.db, self.account)
        await svc._refresh_token_if_needed()
        self.access_token = self.account.access_token

    async def check_for_replies(self, since_days: int = 7) -> int:
        """Check all tracked threads for this account for new replies."""
        await self._refresh_if_needed()
        since_date = datetime.utcnow() - timedelta(days=since_days)

        # Get sent logs for this account's campaigns
        result = await self.db.execute(
            select(OutSendLog)
            .join(OutCampaign, OutSendLog.campaign_id == OutCampaign.id)
            .where(
                OutSendLog.message_id.isnot(None),
                OutSendLog.thread_id.isnot(None),
                OutSendLog.status.in_(["sent", "bounced"]),
                OutSendLog.sent_at >= since_date,
                OutCampaign.sender_email_id == self.account.id,
            )
        )
        sent_logs = list(result.scalars().all())

        if not sent_logs:
            return 0

        thread_ids = list({log.thread_id for log in sent_logs})
        replies_found = 0

        for thread_id in thread_ids:
            try:
                count = await self._check_thread(thread_id)
                replies_found += count
            except Exception as e:
                logger.error("Error checking thread %s: %s", thread_id, e)

        return replies_found

    async def _check_thread(self, thread_id: str) -> int:
        """Check a single thread for new messages. Returns count of new replies."""
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.base_url}/users/me/threads/{thread_id}",
                headers={"Authorization": f"Bearer {self.access_token}"},
                timeout=30.0,
            )
        if resp.status_code != 200:
            return 0

        messages = resp.json().get("messages", [])
        if len(messages) <= 1:
            return 0

        send_log_result = await self.db.execute(
            select(OutSendLog).where(OutSendLog.thread_id == thread_id)
        )
        send_log = send_log_result.scalar_one_or_none()
        if not send_log:
            return 0

        replies_found = 0
        for msg_data in messages[1:]:
            msg_id = msg_data.get("id")
            existing = await self.db.execute(
                select(OutReply).where(OutReply.message_id == msg_id)
            )
            if existing.scalar_one_or_none():
                continue

            parsed = self._parse_message(msg_data)
            if parsed:
                await self._store_reply(send_log, parsed)
                replies_found += 1

        return replies_found

    def _parse_message(self, message_data: dict) -> dict | None:
        """Parse Gmail message and extract headers + body.
        Ported from MPS GmailReplyService._parse_gmail_message().
        """
        try:
            payload = message_data.get("payload", {})
            headers = {
                h["name"].lower(): h["value"]
                for h in payload.get("headers", [])
            }
            from_raw = headers.get("from", "")
            from_email = from_raw.split("<")[1].split(">")[0] if "<" in from_raw else from_raw
            to_raw = headers.get("to", "")
            to_email = to_raw.split("<")[1].split(">")[0] if "<" in to_raw else to_raw

            body_text, body_html = "", ""

            def extract(part):
                nonlocal body_text, body_html
                if "parts" in part:
                    for sub in part["parts"]:
                        extract(sub)
                else:
                    data = part.get("body", {}).get("data", "")
                    if data:
                        decoded = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
                        if part.get("mimeType") == "text/plain":
                            body_text = decoded
                        elif part.get("mimeType") == "text/html":
                            body_html = decoded

            extract(payload)

            received_at = datetime.utcnow()
            if "date" in headers:
                try:
                    from email.utils import parsedate_to_datetime
                    received_at = parsedate_to_datetime(headers["date"])
                except Exception:
                    pass

            return {
                "message_id": message_data["id"],
                "thread_id": message_data.get("threadId"),
                "from_email": from_email,
                "to_email": to_email,
                "subject": headers.get("subject"),
                "body_text": body_text,
                "body_html": body_html,
                "received_at": received_at,
            }
        except Exception as e:
            logger.error("Error parsing message: %s", e)
            return None

    async def _store_reply(self, send_log: OutSendLog, reply: dict) -> None:
        """Store reply and classify. Ported from MPS GmailReplyService._store_reply()."""
        classification = ReplyClassifier.classify(
            from_email=reply["from_email"] or "",
            subject=reply["subject"] or "",
            body_text=reply["body_text"] or "",
            recipient_email=send_log.recipient_email or "",
        )

        # Store reply content on send log (first reply only)
        if not send_log.reply_content:
            send_log.reply_content = reply["body_text"] or reply["body_html"]
        send_log.reply_classification = classification.classification

        # Create OutReply record
        out_reply = OutReply(
            send_log_id=send_log.id,
            message_id=reply["message_id"],
            thread_id=reply["thread_id"],
            in_reply_to=send_log.message_id,
            direction=MessageDirection.RECEIVED,
            from_email=reply["from_email"],
            to_email=reply["to_email"],
            subject=reply["subject"],
            body=reply["body_text"],
            html_body=reply["body_html"],
            received_at=reply["received_at"],
        )
        self.db.add(out_reply)

        # --- BOUNCE ---
        if classification.classification == "bounce":
            send_log.status = "bounced"
            if classification.bounce_reason:
                send_log.error_message = classification.bounce_reason
            campaign = await self._get_campaign(send_log.campaign_id)
            if campaign:
                campaign.total_bounced = (campaign.total_bounced or 0) + 1
            if send_log.contact_id:
                await sales_api.update_contact_engagement(
                    self.db, send_log.contact_id, "bounced"
                )
            await self.db.commit()
            return

        # --- AUTO_REPLY_LEFT ---
        if classification.classification == "auto_reply_left":
            send_log.replied_at = reply["received_at"]
            send_log.extracted_email = classification.extracted_email
            send_log.extracted_name = classification.extracted_name
            send_log.extracted_contacts = classification.extracted_contacts
            await self.db.commit()
            return

        # --- HUMAN REPLY ---
        send_log.replied_at = reply["received_at"]
        campaign = await self._get_campaign(send_log.campaign_id)
        if campaign:
            campaign.total_replied = (campaign.total_replied or 0) + 1
        if send_log.contact_id:
            await sales_api.update_contact_engagement(
                self.db, send_log.contact_id, "replied",
                last_email_replied=str(reply["received_at"]),
            )
        await self.db.commit()

    async def _get_campaign(self, campaign_id) -> OutCampaign | None:
        if not campaign_id:
            return None
        result = await self.db.execute(
            select(OutCampaign).where(OutCampaign.id == campaign_id)
        )
        return result.scalar_one_or_none()
```

- [ ] **Step 4: Create WhatsApp service (simplified)**

Port from `ContactSwift/server/services/whatsapp/`. Simplified version for ARECHS:

```python
# backend/app/modules/outreach/whatsapp_service.py
"""Simplified WhatsApp Bridge. Ported from ContactSwift Baileys integration.

ARECHS simplification vs ContactSwift:
- No Capacitor/mobile layer
- No SQLite offline sync
- Session credentials stored in out_whatsapp_session table (JSONB)
- WebSocket QR delivery via FastAPI WebSocket endpoint
- Message matching against sales_contact phone numbers

Key flows:
1. Connect: generate QR via Baileys -> user scans -> store credentials
2. Send: send text/media to a contact's phone via Baileys
3. Receive: incoming messages matched to contacts, stored in out_whatsapp_message
4. Sync: on-demand history sync for a specific contact

NOTE: Baileys is a Node.js library. This service acts as a thin Python wrapper
that communicates with a small Node.js sidecar process via HTTP or subprocess.
The sidecar runs Baileys and exposes a simple REST API. This is necessary because
Baileys cannot run in Python.
"""
```

- [ ] **Step 5: Create enrichment service (placeholder)**

```python
# backend/app/modules/outreach/enrichment_service.py
"""Apollo API enrichment placeholder.

Uses dummy API keys initially. Full enrichment deferred per spec.
When ready, port the 3-tier dedup logic from Enrichment Gateway:
- apollo_id match
- email match
- SHA256 dedupe_key match

This service also handles the credit audit trail (out_enrichment_log).
"""

import logging

logger = logging.getLogger(__name__)

DUMMY_API_KEY = "dummy-apollo-key-replace-when-ready"


class EnrichmentService:
    """Placeholder enrichment service with dummy API key."""

    async def search_person(self, email: str = None, company: str = None, name: str = None) -> dict:
        """Search for a person via Apollo. Returns empty result with dummy key."""
        logger.info(
            "Enrichment search called (dummy mode): email=%s, company=%s",
            email, company,
        )
        return {
            "status": "dummy",
            "message": "Apollo enrichment not configured. Replace DUMMY_API_KEY with real key.",
            "results": [],
        }

    async def enrich_contact(self, contact_id: str, email: str) -> dict:
        """Enrich a contact via Apollo. Returns empty result with dummy key."""
        logger.info("Enrichment called (dummy mode) for contact %s", contact_id)
        return {
            "status": "dummy",
            "enriched": False,
        }
```

- [ ] **Step 6: Create sequence execution service**

Port step progression logic from MPS campaign follow-up system, generalized for multi-step sequences:

```python
# backend/app/modules/outreach/sequence_service.py
"""Multi-step sequence execution engine.
Ported from MPS Commercial followup_scheduler.py, generalized for sequences.

Flow:
1. Enroll contacts in a sequence -> creates OutSequenceEnrollment
2. Background task checks enrollments where next_step_at <= now()
3. For each due enrollment:
   a. Look up current step from OutSequenceStep
   b. If email step: send email via GmailService, create OutSendLog, advance
   c. If wait step: set next_step_at = now + delay
   d. If condition step: evaluate condition, branch accordingly
4. If contact replies -> enrollment status = "replied" (stop)
5. If bounce -> enrollment status = "bounced" (stop)
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.models import (
    OutSequence, OutSequenceStep, OutSequenceEnrollment,
    OutSendLog, OutEmailAccount,
)
from app.modules.outreach.gmail_service import GmailService, EmailTemplateEngine, RateLimitExceeded
from app.modules.sales import api as sales_api

logger = logging.getLogger(__name__)


class SequenceService:
    """Manages sequence enrollment and step execution."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def enroll_contacts(
        self,
        sequence_id: uuid.UUID,
        contact_ids: list[uuid.UUID],
    ) -> list[OutSequenceEnrollment]:
        """Enroll contacts in a sequence. Skips already-enrolled contacts."""
        sequence_result = await self.db.execute(
            select(OutSequence)
            .where(OutSequence.id == sequence_id, OutSequence.status == "active")
        )
        sequence = sequence_result.scalar_one_or_none()
        if not sequence:
            raise ValueError(f"Sequence {sequence_id} not found or not active")

        # Get first step to compute initial next_step_at
        first_step = await self.db.execute(
            select(OutSequenceStep)
            .where(OutSequenceStep.sequence_id == sequence_id)
            .order_by(OutSequenceStep.step_order)
            .limit(1)
        )
        step = first_step.scalar_one_or_none()
        if not step:
            raise ValueError("Sequence has no steps")

        enrollments = []
        for contact_id in contact_ids:
            # Check for existing enrollment
            existing = await self.db.execute(
                select(OutSequenceEnrollment).where(
                    OutSequenceEnrollment.sequence_id == sequence_id,
                    OutSequenceEnrollment.contact_id == contact_id,
                )
            )
            if existing.scalar_one_or_none():
                continue

            enrollment = OutSequenceEnrollment(
                sequence_id=sequence_id,
                contact_id=contact_id,
                current_step=1,
                status="active",
                next_step_at=datetime.utcnow(),  # Execute first step immediately
            )
            self.db.add(enrollment)
            enrollments.append(enrollment)

        sequence.total_enrolled = (sequence.total_enrolled or 0) + len(enrollments)
        await self.db.commit()
        return enrollments

    async def execute_due_enrollments(self) -> int:
        """Process all enrollments where next_step_at <= now and status = active.
        Called by the background sequence_executor task.
        Returns count of steps executed.
        """
        now = datetime.utcnow()
        result = await self.db.execute(
            select(OutSequenceEnrollment).where(
                OutSequenceEnrollment.status == "active",
                OutSequenceEnrollment.next_step_at <= now,
            )
        )
        due_enrollments = list(result.scalars().all())

        if not due_enrollments:
            return 0

        logger.info("Processing %d due sequence enrollments", len(due_enrollments))
        executed = 0

        for enrollment in due_enrollments:
            try:
                advanced = await self._execute_current_step(enrollment)
                if advanced:
                    executed += 1
            except RateLimitExceeded as e:
                logger.warning("Rate limit hit during sequence execution: %s", e)
                break  # Stop processing further enrollments for this cycle
            except Exception as e:
                logger.error(
                    "Error executing step %d for enrollment %s: %s",
                    enrollment.current_step, enrollment.id, e,
                )

        return executed

    async def _execute_current_step(self, enrollment: OutSequenceEnrollment) -> bool:
        """Execute the current step for an enrollment. Returns True if advanced."""
        # Look up the step definition
        step_result = await self.db.execute(
            select(OutSequenceStep).where(
                OutSequenceStep.sequence_id == enrollment.sequence_id,
                OutSequenceStep.step_order == enrollment.current_step,
            )
        )
        step = step_result.scalar_one_or_none()
        if not step:
            # No more steps: mark completed
            enrollment.status = "completed"
            enrollment.completed_at = datetime.utcnow()
            seq = await self._get_sequence(enrollment.sequence_id)
            if seq:
                seq.total_completed = (seq.total_completed or 0) + 1
            await self.db.commit()
            return True

        # --- EMAIL STEP ---
        if step.step_type == "email":
            return await self._execute_email_step(enrollment, step)

        # --- WAIT STEP ---
        if step.step_type == "wait":
            delay_hours = (step.delay_days or 0) * 24 + (step.delay_hours or 0)
            enrollment.next_step_at = datetime.utcnow() + timedelta(hours=delay_hours)
            enrollment.current_step += 1
            await self.db.commit()
            return True

        # --- CONDITION STEP ---
        if step.step_type == "condition":
            return await self._execute_condition_step(enrollment, step)

        return False

    async def _execute_email_step(
        self, enrollment: OutSequenceEnrollment, step: OutSequenceStep
    ) -> bool:
        """Send email for a sequence step. Ported from MPS followup_scheduler._process_rule."""
        # Get the sequence to find sender account
        seq = await self._get_sequence(enrollment.sequence_id)
        if not seq or not seq.sender_email_id:
            logger.warning("Sequence %s has no sender account", enrollment.sequence_id)
            return False

        # Check if contact already replied or bounced (guard against race)
        existing_reply = await self.db.execute(
            select(OutSendLog).where(
                OutSendLog.sequence_id == enrollment.sequence_id,
                OutSendLog.contact_id == enrollment.contact_id,
                OutSendLog.replied_at.isnot(None),
            )
        )
        if existing_reply.scalar_one_or_none():
            enrollment.status = "replied"
            seq.total_replied = (seq.total_replied or 0) + 1
            await self.db.commit()
            return True

        # Get sender account and build GmailService
        acct_result = await self.db.execute(
            select(OutEmailAccount).where(OutEmailAccount.id == seq.sender_email_id)
        )
        account = acct_result.scalar_one_or_none()
        if not account:
            return False

        gmail = GmailService(self.db, account)
        template_engine = EmailTemplateEngine()

        # Resolve contact for template variables
        contact = await sales_api.get_contact_by_id(self.db, enrollment.contact_id)
        if not contact or not contact.email:
            enrollment.status = "bounced"
            await self.db.commit()
            return True

        variables = {
            "first_name": contact.first_name or "",
            "last_name": contact.last_name or "",
            "company_name": contact.company or "",
            "your_name": account.display_name or account.email.split("@")[0],
        }

        subject = template_engine.substitute_variables(step.subject_template or "", variables)
        body = template_engine.substitute_variables(step.body_template or "", variables)

        # Convert plain text to HTML if needed
        html_body = body
        if not body.strip().startswith("<"):
            html_body = f"<html><body><p>{body.replace(chr(10), '<br>')}</p></body></html>"

        # Send
        result = await gmail.send_email(
            to_email=contact.email,
            subject=subject,
            body=html_body,
            from_email=account.email,
            is_html=True,
        )

        if result["success"]:
            send_log = OutSendLog(
                sequence_id=enrollment.sequence_id,
                contact_id=enrollment.contact_id,
                recipient_email=contact.email,
                recipient_name=contact.full_name,
                subject=subject,
                body=body,
                status="sent",
                sent_at=datetime.utcnow(),
                message_id=result.get("message_id"),
                thread_id=result.get("thread_id"),
                followup_step=enrollment.current_step,
            )
            self.db.add(send_log)

            # Advance to next step
            enrollment.current_step += 1
            # Next step timing: check if next step is a wait, otherwise execute soon
            next_step = await self.db.execute(
                select(OutSequenceStep).where(
                    OutSequenceStep.sequence_id == enrollment.sequence_id,
                    OutSequenceStep.step_order == enrollment.current_step,
                )
            )
            ns = next_step.scalar_one_or_none()
            if ns and ns.step_type == "wait":
                delay = (ns.delay_days or 0) * 24 + (ns.delay_hours or 0)
                enrollment.next_step_at = datetime.utcnow() + timedelta(hours=delay)
                enrollment.current_step += 1  # Skip past the wait step
            else:
                enrollment.next_step_at = datetime.utcnow() + timedelta(minutes=10)

            await sales_api.update_contact_engagement(
                self.db, enrollment.contact_id, "sent",
                last_email_sent=str(datetime.utcnow()),
            )
            await self.db.commit()
            return True

        logger.error("Failed to send sequence email: %s", result.get("error"))
        return False

    async def _execute_condition_step(
        self, enrollment: OutSequenceEnrollment, step: OutSequenceStep
    ) -> bool:
        """Evaluate a condition and branch.
        condition_type: opened, clicked, replied, not_opened, not_replied
        condition_branch_yes/no: step_order to jump to
        """
        # Check last send log for this contact in this sequence
        last_log_result = await self.db.execute(
            select(OutSendLog)
            .where(
                OutSendLog.sequence_id == enrollment.sequence_id,
                OutSendLog.contact_id == enrollment.contact_id,
            )
            .order_by(OutSendLog.sent_at.desc())
            .limit(1)
        )
        last_log = last_log_result.scalar_one_or_none()

        condition_met = False
        if last_log:
            if step.condition_type == "replied":
                condition_met = last_log.replied_at is not None
            elif step.condition_type == "not_replied":
                condition_met = last_log.replied_at is None
            elif step.condition_type == "opened":
                condition_met = last_log.opened_at is not None
            elif step.condition_type == "not_opened":
                condition_met = last_log.opened_at is None

        # Branch
        if condition_met and step.condition_branch_yes:
            enrollment.current_step = step.condition_branch_yes
        elif not condition_met and step.condition_branch_no:
            enrollment.current_step = step.condition_branch_no
        else:
            enrollment.current_step += 1  # Default: advance linearly

        enrollment.next_step_at = datetime.utcnow()
        await self.db.commit()
        return True

    async def _get_sequence(self, sequence_id) -> OutSequence | None:
        result = await self.db.execute(
            select(OutSequence).where(OutSequence.id == sequence_id)
        )
        return result.scalar_one_or_none()
```

- [ ] **Step 7: Create outreach router**

```python
# backend/app/modules/outreach/router.py
# Mount at /api/outreach/
# See endpoint specification table below for full details.
# Implementation pattern: each endpoint instantiates the appropriate service,
# calls one service method, and returns the Pydantic response schema.
```

**Outreach Router Endpoint Specification:**

Each row defines: method, path, description, request body, response shape, service call, and required permission.

| Method | Path | Description | Request Body | Response | Service Call | Permission |
|---|---|---|---|---|---|---|
| **Email Accounts** |
| GET | `/accounts` | List connected email accounts for this org | - | `list[EmailAccountResponse]` | `db.execute(select(OutEmailAccount).where(org_node_id.in_(...)))` | `outreach.accounts.read` |
| GET | `/accounts/gmail/auth-url` | Generate Gmail OAuth consent URL for popup | Query: `login_hint?: str` | `{auth_url: str}` | `gmail_service.generate_auth_url(user_email, login_hint)` | `outreach.accounts.write` |
| GET | `/accounts/gmail/callback` | Handle OAuth callback from Google (redirects to frontend) | Query: `code: str, state?: str` | `RedirectResponse` to frontend | `gmail_service.exchange_code_for_tokens(code)` then upsert `OutEmailAccount` | Public (no auth, callback from Google) |
| DELETE | `/accounts/{id}` | Soft-delete email account (set `is_active=False`) | - | `{message: str}` | `account.is_active = False; db.commit()` | `outreach.accounts.admin` |
| **Campaigns** |
| GET | `/campaigns` | List campaigns with pagination and status filter | Query: `page, page_size, status?: str, search?: str` | `{items: list[CampaignResponse], total: int}` | `db.execute(select(OutCampaign).where(...))` with pagination | `outreach.campaigns.read` |
| POST | `/campaigns` | Create new campaign in "draft" status | `CampaignCreate` (name, subject_template, body_template, sender_email_id, target_contact_ids, daily_send_limit, skip_weekends) | `CampaignResponse` | `OutCampaign(**data); db.add(); db.commit()` | `outreach.campaigns.write` |
| GET | `/campaigns/{id}` | Get campaign detail with analytics counters | - | `CampaignResponse` (includes total_sent, total_opened, total_replied, total_bounced, variants) | `db.execute(select(OutCampaign).options(selectinload(variants, followup_rules)))` | `outreach.campaigns.read` |
| PATCH | `/campaigns/{id}` | Update campaign fields (only in draft/paused) | `CampaignUpdate` (partial fields) | `CampaignResponse` | `setattr(campaign, key, val); db.commit()` | `outreach.campaigns.write` |
| POST | `/campaigns/{id}/submit-for-approval` | Submit campaign for approval via Phase 0 engine | - | `{approval_instance_id: uuid, status: str}` | `approval_service.submit_for_approval(db, company_id, "campaign", campaign.id, user.id)` then set `campaign.status = "pending_approval"` | `outreach.campaigns.write` |
| POST | `/campaigns/{id}/send` | Start sending campaign (checks approval if required) | - | `{message: str}` | Validates `status in (draft, approved)`, validates sender account active, starts `asyncio.create_task(campaign_sender(campaign_id))` | `outreach.campaigns.send` |
| POST | `/campaigns/{id}/pause` | Pause an active campaign | - | `{message: str}` | `campaign.status = "paused"; db.commit()` | `outreach.campaigns.write` |
| POST | `/campaigns/{id}/resume` | Resume a paused campaign | - | `{message: str}` | `campaign.status = "sending"; db.commit()` | `outreach.campaigns.write` |
| **Templates** |
| GET | `/templates` | List reusable email templates | Query: `category?: str` | `list[TemplateResponse]` | `db.execute(select(OutTemplate).where(org_node_id.in_(...)))` | `outreach.templates.read` |
| POST | `/templates` | Create template with variable validation | `TemplateCreate` (name, subject_template, body_template, category) | `TemplateResponse` | `EmailTemplateEngine.validate_template()` then `db.add()` | `outreach.templates.write` |
| PATCH | `/templates/{id}` | Update template | `TemplateUpdate` | `TemplateResponse` | `setattr(); db.commit()` | `outreach.templates.write` |
| DELETE | `/templates/{id}` | Delete template (soft: `is_active=False`) | - | `{message: str}` | `template.is_active = False; db.commit()` | `outreach.templates.write` |
| **Sequences** |
| GET | `/sequences` | List sequences | Query: `status?: str` | `list[SequenceResponse]` | `db.execute(select(OutSequence).where(...))` | `outreach.sequences.read` |
| POST | `/sequences` | Create sequence with steps | `SequenceCreate` (name, sender_email_id, trigger_type, steps: list[StepCreate]) | `SequenceResponse` | `db.add(OutSequence); db.add_all([OutSequenceStep(...) for s in steps])` | `outreach.sequences.write` |
| GET | `/sequences/{id}` | Get sequence with steps and enrollment stats | - | `SequenceDetailResponse` (includes steps[], total_enrolled, total_completed) | `select(OutSequence).options(selectinload(steps, enrollments))` | `outreach.sequences.read` |
| PATCH | `/sequences/{id}` | Update sequence metadata or steps | `SequenceUpdate` | `SequenceResponse` | `setattr(); db.commit()` | `outreach.sequences.write` |
| POST | `/sequences/{id}/enroll` | Enroll contacts in a sequence | `{contact_ids: list[uuid]}` | `{enrolled: int, skipped: int}` | `SequenceService(db).enroll_contacts(seq_id, contact_ids)` | `outreach.sequences.write` |
| POST | `/sequences/{id}/pause` | Pause a running sequence | - | `{message: str}` | `sequence.status = "paused"; db.commit()` | `outreach.sequences.write` |
| POST | `/sequences/{id}/activate` | Activate a draft/paused sequence | - | `{message: str}` | `sequence.status = "active"; db.commit()` | `outreach.sequences.write` |
| **Inbox** |
| GET | `/inbox` | Unified inbox: all replies across campaigns | Query: `classification?: str, campaign_id?: uuid, page, page_size` | `{items: list[InboxThread], total: int}` | `select(OutSendLog).where(reply_classification.isnot(None)).order_by(replied_at.desc())` | `outreach.inbox.read` |
| GET | `/inbox/{send_log_id}/thread` | Full email thread for a send log | - | `{send_log: SendLogResponse, replies: list[ReplyResponse]}` | `select(OutReply).where(send_log_id == id).order_by(received_at)` | `outreach.inbox.read` |
| POST | `/inbox/send` | Send reply from inbox in existing thread | `{send_log_id: uuid, body: str, is_html: bool}` | `{success: bool, message_id: str}` | `GmailService(db, account).send_reply_in_thread(...)` then create `OutReply(direction=SENT)` | `outreach.inbox.write` |
| POST | `/inbox/check-now` | Trigger manual reply poll across all active accounts | - | `{replies_found: int}` | For each active `OutEmailAccount`: `ReplyPollingService(db, acct).check_for_replies()` | `outreach.inbox.write` |
| **WhatsApp** |
| GET | `/whatsapp/status` | Get WhatsApp connection status | - | `{status: str, phone_number?: str}` | `select(OutWhatsAppSession).where(owner_id == user.id)` | `outreach.whatsapp.read` |
| POST | `/whatsapp/connect` | Start WhatsApp connection (returns QR data) | - | `{qr_data: str, session_id: uuid}` | Calls Node.js Baileys sidecar `/connect` endpoint | `outreach.whatsapp.write` |
| POST | `/whatsapp/disconnect` | Disconnect WhatsApp session | - | `{message: str}` | `session.status = "disconnected"; db.commit()` | `outreach.whatsapp.write` |
| POST | `/whatsapp/send` | Send WhatsApp message to a contact | `{contact_id: uuid, message: str, message_type: str}` | `{success: bool, wa_message_id: str}` | Calls Baileys sidecar `/send`, creates `OutWhatsAppMessage` | `outreach.whatsapp.write` |
| GET | `/whatsapp/messages/{contact_id}` | Get WhatsApp messages for a contact | Query: `page, page_size` | `list[WhatsAppMessageResponse]` | `select(OutWhatsAppMessage).where(contact_id == id).order_by(wa_timestamp)` | `outreach.whatsapp.read` |
| **Enrichment** |
| POST | `/enrichment/search` | Search for a person (Apollo placeholder) | `{email?: str, company?: str, name?: str}` | `{status: str, results: list}` | `EnrichmentService().search_person(...)` | `outreach.enrichment.write` |
| POST | `/enrichment/enrich/{contact_id}` | Enrich a contact (Apollo placeholder) | - | `{status: str, enriched: bool}` | `EnrichmentService().enrich_contact(contact_id, email)` | `outreach.enrichment.write` |
| **Tracking** (public, no auth) |
| GET | `/tracking/pixel/{send_log_id}` | 1x1 transparent GIF open tracking pixel | - | `Response(content=1x1_gif, media_type="image/gif")` | `send_log.opened_at = utcnow(); campaign.total_opened += 1; db.commit()` | None (public) |
| GET | `/tracking/click/{send_log_id}` | Click redirect tracking (302 to original URL) | Query: `url: str` | `RedirectResponse(url)` | `send_log.clicked_at = utcnow(); campaign.total_clicked += 1; db.commit()` | None (public) |

- [ ] **Step 7b: Wire campaign approval to Phase 0 approval engine**

Campaigns use the Phase 0 generic approval engine (`app.core.services.approval_service`). When a campaign is created, it starts in `"draft"` status. The submit-for-approval endpoint calls the generic engine with `entity_type="campaign"`.

```python
# Add to backend/app/modules/outreach/services.py (or a new campaign_service.py)

import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.services.approval_service import submit_for_approval, take_action
from app.modules.outreach.models import OutCampaign


async def submit_campaign_for_approval(
    db: AsyncSession,
    campaign_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Submit a campaign for approval via the Phase 0 generic approval engine.

    Preconditions:
    - Campaign must be in "draft" status.
    - An approval chain for entity_type="campaign" must be configured for the org.

    Flow:
    1. Load campaign, verify status = "draft"
    2. Call approval_service.submit_for_approval(company_id, "campaign", campaign.id, user.id)
    3. If approval chain exists: set campaign.status = "pending_approval"
    4. If no approval chain configured: auto-approve, set status = "approved"
    """
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise ValueError("Campaign not found")
    if campaign.status != "draft":
        raise ValueError(f"Campaign must be in draft status to submit for approval (current: {campaign.status})")

    # Submit to generic approval engine
    instance = await submit_for_approval(
        db,
        company_id=campaign.org_node_id,
        entity_type="campaign",
        entity_id=campaign.id,
        submitted_by=user_id,
    )

    if instance:
        # Approval chain exists: campaign enters pending state
        campaign.status = "pending_approval"
        campaign.requires_approval = True
        await db.commit()
        return {
            "approval_instance_id": instance.id,
            "status": "pending_approval",
            "message": "Campaign submitted for approval",
        }
    else:
        # No approval chain configured: auto-approve
        campaign.status = "approved"
        campaign.approved_at = datetime.utcnow()
        campaign.approved_by = user_id
        await db.commit()
        return {
            "approval_instance_id": None,
            "status": "approved",
            "message": "No approval chain configured; campaign auto-approved",
        }


async def check_campaign_sendable(
    db: AsyncSession,
    campaign_id: uuid.UUID,
) -> bool:
    """Check if a campaign can be sent. Called by POST /campaigns/{id}/send.

    A campaign can be sent if:
    - status is "draft" (and requires_approval is False, i.e., no chain configured)
    - status is "approved" (approval chain completed)
    - status is "paused" (resuming)

    Cannot send if status is "pending_approval" or "rejected".
    """
    result = await db.execute(
        select(OutCampaign).where(OutCampaign.id == campaign_id)
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        return False

    if campaign.status in ("pending_approval", "rejected"):
        return False

    if campaign.requires_approval and campaign.status != "approved":
        return False

    return campaign.status in ("draft", "approved", "paused")
```

**Router endpoint** (already in the spec table above):

```
POST /campaigns/{id}/submit-for-approval
```

Calls `submit_campaign_for_approval(db, campaign_id, user.id)`. Returns `{approval_instance_id, status, message}`.

**Send guard**: The `POST /campaigns/{id}/send` handler must call `check_campaign_sendable()` before starting the send task. If it returns False, raise `HTTPException(403, "Campaign not approved for sending")`.

- [ ] **Step 8: Create outreach public API**

```python
# backend/app/modules/outreach/api.py
"""Public interface for the Outreach module."""

# Exposed functions:
# - get_campaign_stats(campaign_id) -> dict
# - get_contact_outreach_history(contact_id) -> list[dict]
# - trigger_reply_check() -> None
```

- [ ] **Step 9: Mount outreach router in main.py**

Add to `backend/app/main.py`:
```python
from app.modules.outreach.router import router as outreach_router
app.include_router(outreach_router)
```

- [ ] **Step 10: Add outreach env vars to .env.example**

```env
# Outreach module
GOOGLE_CLIENT_ID=not_configured
GOOGLE_CLIENT_SECRET=not_configured
GOOGLE_REDIRECT_URI=http://localhost:8000/api/outreach/accounts/gmail/callback
APOLLO_API_KEY=dummy-replace-when-ready
TRACKING_BASE_URL=http://localhost:8000
```

- [ ] **Step 11: Commit**

```bash
git add -A
git commit -m "feat(outreach): add schemas, router, services, Gmail OAuth, reply detection, WhatsApp bridge, enrichment placeholder"
```

---

## Task 5: Data Migration (Critical Dedup Strategy)

**Files:**
- Create: `backend/migrations/data/010_sales_contacts_migration.py`
- Create: `backend/migrations/data/011_sales_distributors_migration.py`
- Create: `backend/migrations/data/012_sales_leads_enquiries_migration.py`
- Create: `backend/migrations/data/013_outreach_campaigns_migration.py`

- [ ] **Step 1: Design the dedup strategy**

The core challenge: contacts exist in 4+ source systems with no shared identifier.

**Dedup key algorithm:**
```
normalize(company_name) + "|" + normalize(email) -> SHA-256 -> first 40 chars
```

**Normalization rules:**
- Company: lowercase, strip, remove suffixes (Pvt Ltd, LLC, Inc, Corp, etc.)
- Email: lowercase, strip

**Merge priority (highest wins):**
1. Old ERP `RMCPL_CUSTOMER_MASTER` (has customer code, Tally ledger link)
2. New ERP `Tbl_Contact` / `Tbl_Lead` / `Tbl_Account_Head` (has enquiry/BU data)
3. MPS `contacts` + `distributors` (has enrichment, email engagement data)
4. ContactSwift `contactswift_contacts` (has field capture, card images, tags)

**When two records collide on dedupe_key:**
- Keep the record from the highest-priority source
- Merge non-null fields from lower-priority sources (fill gaps, don't overwrite)
- Preserve `source_system` and `source_id` for audit trail
- Log the merge in migration output for review

- [ ] **Step 2: Create contacts migration script**

```python
# backend/migrations/data/010_sales_contacts_migration.py
"""
Migrate contacts from 4 source systems into sales_contact.

Source 1: Old ERP (RMCPL_CUSTOMER_MASTER via pyodbc)
Source 2: New ERP (Tbl_Contact, Tbl_Account_Head via pyodbc)
Source 3: MPS Commercial (contacts via PostgreSQL Cloud SQL)
Source 4: ContactSwift (contactswift_contacts via PostgreSQL Neon)

Run: python -m migrations.data.010_sales_contacts_migration
"""

import asyncio
import hashlib
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def normalize_company(name: str | None) -> str:
    if not name or not name.strip():
        return ""
    norm = name.strip().lower()
    for suffix in [
        " pvt. ltd.", " pvt ltd", " pvt. ltd", " private limited",
        " limited", " ltd.", " ltd", " llc", " inc.", " inc",
        " corp.", " corp", " co.", " co", " gmbh", " s.a.",
    ]:
        if norm.endswith(suffix):
            norm = norm[: -len(suffix)]
            break
    return norm.strip()


def normalize_email(email: str | None) -> str:
    if not email or not email.strip():
        return ""
    return email.strip().lower()


def make_dedupe_key(company: str | None, email: str | None) -> str | None:
    parts = []
    c = normalize_company(company)
    e = normalize_email(email)
    if c:
        parts.append(c)
    if e:
        parts.append(e)
    if not parts:
        return None
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


async def migrate_old_erp_customers(target_db, old_erp_conn):
    """Source 1: Old ERP RMCPL_CUSTOMER_MASTER -> sales_contact (contact_type=customer)

    SQL Server query:
    SELECT cm.RMCPL_CUST_CD, cm.RMCPL_CUSTOMER_NAME, cm.RMCPL_FACT_CITY,
           cm.RMCPL_OFF_CITY, cm.inserteddate,
           rm.RMCPL_REGION_NAME, dm.RMCPL_DIVISION_NAME
    FROM RMCPL_CUSTOMER_MASTER cm
    LEFT JOIN RMCPL_CUSTOMER_DIV cd ON cm.RMCPL_CUST_CD = cd.CUST_CD
    LEFT JOIN RMCPL_REGION_MASTER rm ON cm.RMCPL_REGION_CD = rm.RMCPL_REGION_CD
    LEFT JOIN RMCPL_DIVISION_MASTER dm ON cd.DIV_CD = dm.RMCPL_DIVISION_CD

    Maps:
    - RMCPL_CUSTOMER_NAME -> company (also full_name, first_name for company entities)
    - RMCPL_FACT_CITY -> city
    - RMCPL_REGION_NAME -> state (approximate)
    - RMCPL_DIVISION_NAME -> tags (e.g., ["Paper & Pulp"])
    - RMCPL_CUST_CD -> source_id
    - tally_ledger_name = RMCPL_CUSTOMER_NAME (Tally ledger names match customer names)
    """
    logger.info("Migrating Old ERP customers...")
    # Implementation: read via pyodbc, write to PostgreSQL with dedup


async def migrate_new_erp_contacts(target_db, new_erp_conn):
    """Source 2: New ERP Tbl_Contact, Tbl_Account_Head, Tbl_Employee_Company_Contacts

    Key tables:
    - Tbl_Contact: name, company, email, phone, designation, city, country
    - Tbl_Account_Head: company account records (broader than contacts)
    - Tbl_Employee_Company_Contacts: employee-entered company contacts

    Maps to sales_contact with contact_type=lead or customer depending on context.
    """
    logger.info("Migrating New ERP contacts...")


async def migrate_mps_contacts(target_db, mps_db_url):
    """Source 3: MPS Commercial contacts + distributors

    contacts table -> sales_contact (contact_type=distributor_contact)
    Also creates sales_distributor records from distributors table.
    Links contacts to their distributor via distributor_id.

    Preserves:
    - email_status, email_engagement_score
    - source, linkedin_url
    - All enrichment data on distributors
    """
    logger.info("Migrating MPS contacts and distributors...")


async def migrate_contactswift_contacts(target_db, cs_db_url):
    """Source 4: ContactSwift contactswift_contacts

    Maps:
    - fullName -> first_name + last_name (split on first space)
    - company, email, phone, title, website, linkedin
    - alternateEmails, alternatePhones -> alternate_emails, alternate_phones
    - cardImage -> card_image_path
    - voiceNote -> voice_note_path
    - transcript -> transcript
    - tags -> tags
    - priority -> priority
    - followUpAt -> follow_up_at
    - textNotes -> notes
    - locationLat/Lng -> latitude/longitude
    """
    logger.info("Migrating ContactSwift contacts...")


async def run_dedup_merge(target_db):
    """After all 4 sources are loaded, run dedup merge.

    For records with the same dedupe_key:
    1. Sort by source priority (old_erp > new_erp > mps_catalyst > contactswift)
    2. Keep the highest-priority record as the canonical entry
    3. Merge non-null fields from lower-priority duplicates
    4. Mark lower-priority duplicates as inactive (is_active=False)
    5. Log all merges for admin review
    """
    logger.info("Running dedup merge across all sources...")


async def main():
    """Main migration orchestrator."""
    logger.info("Starting Sales contact migration...")

    # 1. Load from each source
    # 2. Run dedup merge
    # 3. Report stats

    logger.info("Migration complete.")


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 3: Create distributors migration script**

```python
# backend/migrations/data/011_sales_distributors_migration.py
"""
Migrate distributors from MPS Commercial -> sales_distributor.

Source: MPS Commercial PostgreSQL (Cloud SQL)
Table: distributors (50+ fields)

All 50+ fields map directly to SalesDistributor model fields.
Contacts linked to distributors are handled in 010_sales_contacts_migration.py.
"""
```

- [ ] **Step 4: Create leads/enquiries migration script**

```python
# backend/migrations/data/012_sales_leads_enquiries_migration.py
"""
Migrate leads and enquiries from New ERP -> sales_lead, sales_enquiry.

Source: New ERP SQL Server
Tables: Tbl_Lead, Tbl_Enquiry, Tbl_Enquiry_FollowUp

Lead fields: company, contact_name, email, phone, type (DDType/PartyType),
             source (DDSource/QuerySource), business_unit (DDBusinessUnit/Division),
             status (DDStatus/LeadStatus), verified (DDVerified/LeadVerifiedStatus),
             turnover (DDPriority/TurnOver)

Enquiry fields: enquiry_number, date, taken_by, assigned_to,
                status (QueryStatus), priority (QueryPriority),
                source (QuerySource), business_unit (Division),
                product grid (Category, SubCategory, Product, Qty)
"""
```

- [ ] **Step 5: Create campaigns migration script**

```python
# backend/migrations/data/013_outreach_campaigns_migration.py
"""
Migrate campaigns from MPS + ContactSwift -> out_campaign, out_send_log, etc.

Source 1: MPS Commercial (campaigns, campaign_variants, outreach_log,
          conversation_messages, email_accounts)
Source 2: ContactSwift (contactswift_campaigns, contactswift_campaign_variants,
          contactswift_outreach_logs, contactswift_conversation_messages,
          contactswift_email_accounts)

Email accounts: deduplicate on email address (MPS and ContactSwift share
the same "MPS Internal" Gmail OAuth client, so accounts may overlap).

Campaigns: no dedup needed (different systems, different campaigns).
Just assign org_node_id and port all data.

Send logs / outreach: port with contact_id mapping
(map old contact IDs to new sales_contact UUIDs).
"""
```

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "feat(migration): add data migration scripts for contacts, distributors, leads, campaigns with dedup strategy"
```

---

## Task 6: Matching Engine

**Files:**
- Create: `backend/app/modules/sales/matching_service.py`

- [ ] **Step 1: Port matching engine from MPS**

Port `MPS Commercial/backend/services/matching_service.py` into the sales module. Key adaptations:

```python
# backend/app/modules/sales/matching_service.py
"""Distributor matching engine. Ported from MPS Commercial MatchingService.

Multi-factor scoring:
- Category match: 40 points (fuzzy match product category vs distributor specialization)
- Geography/Distance: 30 points (Haversine distance from target market)
- Website presence: 15 points (has_website, enrichment quality)
- Data freshness: 15 points (how recently scraped/enriched)
Total: 100 points

Changes from MPS:
- Uses SalesDistributor model instead of Distributor
- Uses cross-module product reference (string) instead of FK
- Async SQLAlchemy instead of sync
- Results stored in sales_match table
"""

import math
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.sales.models import SalesDistributor, SalesMatch


class MatchingService:
    CATEGORY_WEIGHT = 40
    GEOGRAPHY_WEIGHT = 30
    WEBSITE_WEIGHT = 15
    FRESHNESS_WEIGHT = 15

    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate distance between two points on Earth (km)."""
        lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        c = 2 * math.asin(math.sqrt(a))
        return 6371 * c

    async def run_matching(
        self,
        product_ref: str,
        product_category: str,
        target_lat: Optional[float],
        target_lng: Optional[float],
        org_node_ids: list,
        limit: int = 50,
    ) -> list[SalesMatch]:
        """Run matching for a product against all active distributors."""
        # Fetch all active distributors in org scope
        result = await self.db.execute(
            select(SalesDistributor).where(
                SalesDistributor.org_node_id.in_(org_node_ids),
                SalesDistributor.is_active.is_(True),
            )
        )
        distributors = list(result.scalars().all())

        matches = []
        for dist in distributors:
            score = self._calculate_score(
                product_category, target_lat, target_lng, dist
            )
            match = SalesMatch(
                org_node_id=dist.org_node_id,
                product_ref=product_ref,
                distributor_id=dist.id,
                total_score=score["total"],
                category_score=score["category"],
                geography_score=score["geography"],
                website_score=score["website"],
                freshness_score=score["freshness"],
                distance_km=score.get("distance_km"),
                match_reasons=score.get("reasons", []),
            )
            matches.append(match)

        # Sort by total score, take top N
        matches.sort(key=lambda m: m.total_score, reverse=True)
        top_matches = matches[:limit]

        # Save to DB
        for m in top_matches:
            self.db.add(m)
        await self.db.commit()

        return top_matches

    def _calculate_score(self, product_category, target_lat, target_lng, dist):
        """Calculate multi-factor match score."""
        # Port scoring logic from MPS MatchingService
        # category_score, geography_score, website_score, freshness_score
        return {
            "total": 0.0,
            "category": 0.0,
            "geography": 0.0,
            "website": 0.0,
            "freshness": 0.0,
            "reasons": [],
        }
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "feat(sales): port distributor matching engine from MPS Commercial"
```

---

## Task 7: Frontend Pages (Sales Module)

**Files:** See frontend file map above.

- [ ] **Step 1: Create sales dashboard page**

`frontend/app/(app)/sales/page.tsx`

Layout:
- Pipeline summary cards (total deals by stage, total value)
- Tally outstanding summary (top 10 overdue customers, fetched via `/api/sales/contacts/{id}/outstanding`)
- Recent activities feed
- Follow-ups due today

- [ ] **Step 2: Create contacts list page**

`frontend/app/(app)/sales/contacts/page.tsx`

Uses shared `DataTable` component with columns:
- Name, Company, Email, Phone, Type, Tags, Status, Last Activity, Outstanding
- Filters: contact_type, tags, search, follow-up status
- Bulk actions: export CSV, assign owner, add tags

- [ ] **Step 3: Create contact detail page**

`frontend/app/(app)/sales/contacts/[id]/page.tsx`

Layout:
- Contact info card (editable)
- Tally outstanding badge (real-time from Tally Bridge)
- Activity timeline (emails sent, calls, meetings, notes)
- Outreach history (linked from Outreach module via API)
- Enquiry list (linked enquiries)
- Follow-up scheduler
- Business card image (if captured via OCR)

- [ ] **Step 4: Create distributor list + coverage map + detail pages**

**Step 4a: Add geo endpoint to sales router**

Add to `backend/app/modules/sales/router.py`:

```python
# --- Distributor Geo Data (for coverage map) ---
@router.get("/distributors/geo")
async def get_distributors_geo(
    business_unit: Optional[str] = None,
    country: Optional[str] = None,
    classification_status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """Return GeoJSON-compatible distributor data for the coverage map.

    Response shape: list of dicts with lat/lng for Leaflet markers.
    Filters: business_unit (e.g. "Paper & Pulp"), country, classification_status.
    """
    from app.modules.sales.models import SalesDistributor
    from sqlalchemy import select, func

    query = select(SalesDistributor).where(
        SalesDistributor.org_node_id.in_(org_nodes),
        SalesDistributor.is_active.is_(True),
        SalesDistributor.latitude.isnot(None),
        SalesDistributor.longitude.isnot(None),
    )

    if business_unit:
        query = query.where(SalesDistributor.business_units.contains([business_unit]))
    if country:
        query = query.where(SalesDistributor.country == country)
    if classification_status:
        query = query.where(SalesDistributor.scrape_status == classification_status)

    result = await db.execute(query.order_by(SalesDistributor.company_name))
    distributors = result.scalars().all()

    return [
        {
            "id": str(d.id),
            "company_name": d.company_name,
            "latitude": d.latitude,
            "longitude": d.longitude,
            "city": d.city,
            "state": d.state,
            "country": d.country,
            "region": d.region,
            "business_units": d.business_units or [],
            "product_type": d.product_type,
            "enrichment_confidence": d.enrichment_confidence,
            "email_engagement_status": d.email_engagement_status,
            "total_emails_sent": d.total_emails_sent,
            "total_emails_replied": d.total_emails_replied,
            "website": d.website,
            "scrape_status": d.scrape_status,
        }
        for d in distributors
    ]


@router.get("/distributors/gap-analysis")
async def get_gap_analysis(
    business_unit: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """Geographic gap analysis: states/regions with no or limited distributor coverage.

    Returns: list of {state, coverage: "none"|"limited", distributor_count, recommendation}
    """
    from app.modules.sales.models import SalesDistributor
    from sqlalchemy import select, func

    # Get all unique states where we have distributors
    query = (
        select(
            SalesDistributor.state,
            func.count(SalesDistributor.id).label("count"),
        )
        .where(
            SalesDistributor.org_node_id.in_(org_nodes),
            SalesDistributor.is_active.is_(True),
            SalesDistributor.state.isnot(None),
        )
        .group_by(SalesDistributor.state)
    )
    if business_unit:
        query = query.where(SalesDistributor.business_units.contains([business_unit]))

    result = await db.execute(query)
    coverage = {row.state: row.count for row in result.all()}

    # Compare against all known states (from geo reference table or hardcoded)
    from app.core.models.geo import State as GeoState
    all_states_result = await db.execute(select(GeoState.name))
    all_states = [row[0] for row in all_states_result.all()]

    gaps = []
    for state_name in all_states:
        count = coverage.get(state_name, 0)
        if count == 0:
            gaps.append({
                "state": state_name,
                "coverage": "none",
                "distributor_count": 0,
                "recommendation": "Priority: find distributors in this state",
            })
        elif count < 2:
            gaps.append({
                "state": state_name,
                "coverage": "limited",
                "distributor_count": count,
                "recommendation": "Add backup distributors for resilience",
            })

    return gaps
```

**Step 4b: Create coverage map frontend components**

Ported from MPS `frontend/components/coverage-map.tsx` and `frontend/components/gap-analysis.tsx`.

`frontend/components/sales/CoverageMap.tsx`:

```tsx
"use client"

import { useEffect, useState } from "react"
import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet"
import "leaflet/dist/leaflet.css"
import { Badge } from "@/components/ui/badge"
import { Building2, MapPin, Globe } from "lucide-react"

// Fix default marker icons in Next.js (ported from MPS)
if (typeof window !== "undefined") {
  const L = require("leaflet")
  delete L.Icon.Default.prototype._getIconUrl
  L.Icon.Default.mergeOptions({
    iconRetinaUrl: "/leaflet/marker-icon-2x.png",
    iconUrl: "/leaflet/marker-icon.png",
    shadowUrl: "/leaflet/marker-shadow.png",
  })
}

interface DistributorGeo {
  id: string
  company_name: string
  latitude: number
  longitude: number
  city: string | null
  state: string | null
  country: string | null
  business_units: string[]
  product_type: string | null
  email_engagement_status: string | null
  website: string | null
  enrichment_confidence: string | null
  total_emails_sent: number
  total_emails_replied: number
}

interface CoverageMapProps {
  distributors: DistributorGeo[]
  onDistributorClick?: (d: DistributorGeo) => void
}

// Auto-fit bounds to markers (ported from MPS MapBounds)
function MapBounds({ distributors }: { distributors: DistributorGeo[] }) {
  const map = useMap()
  useEffect(() => {
    if (distributors.length > 0) {
      const bounds = distributors.map((d) => [d.latitude, d.longitude] as [number, number])
      map.fitBounds(bounds, { padding: [50, 50] })
    }
  }, [distributors, map])
  return null
}

// Color markers by BU (ported from MPS StatusMarker, adapted for BU coloring)
const BU_COLORS: Record<string, string> = {
  "Paper & Pulp": "#3b82f6",
  "Environment & Water": "#22c55e",
  "Textiles": "#a855f7",
  "Pharmaceutical": "#ef4444",
  "Home & Personal Care": "#f97316",
  "Flavors & Fragrances": "#ec4899",
}

function DistributorMarker({ d, onClick }: { d: DistributorGeo; onClick?: () => void }) {
  if (typeof window === "undefined") return null
  const L = require("leaflet")
  const primaryBU = d.business_units?.[0] || ""
  const color = BU_COLORS[primaryBU] || "#6b7280"

  const icon = L.divIcon({
    html: `<div style="background:${color};width:20px;height:20px;border-radius:50%;border:2px solid white;box-shadow:0 2px 4px rgba(0,0,0,0.3)"></div>`,
    className: "custom-marker",
    iconSize: [20, 20],
    iconAnchor: [10, 10],
    popupAnchor: [0, -10],
  })

  return (
    <Marker position={[d.latitude, d.longitude]} icon={icon} eventHandlers={{ click: () => onClick?.() }}>
      <Popup>
        <div className="p-2 min-w-[200px]">
          <h3 className="font-semibold text-base mb-2">{d.company_name}</h3>
          <div className="space-y-1 text-sm">
            <div className="flex items-center gap-2 text-gray-600">
              <MapPin className="h-3.5 w-3.5" />
              <span>{[d.city, d.state, d.country].filter(Boolean).join(", ") || "Unknown"}</span>
            </div>
            {d.product_type && (
              <div className="flex items-center gap-2 text-gray-600">
                <Building2 className="h-3.5 w-3.5" />
                <span>{d.product_type}</span>
              </div>
            )}
            {d.website && (
              <div className="flex items-center gap-2 text-gray-600">
                <Globe className="h-3.5 w-3.5" />
                <a href={d.website.startsWith("http") ? d.website : `https://${d.website}`}
                   target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline">
                  Website
                </a>
              </div>
            )}
          </div>
          <div className="mt-2 flex flex-wrap gap-1">
            {d.business_units.map((bu) => (
              <Badge key={bu} variant="outline" className="text-xs">{bu}</Badge>
            ))}
          </div>
          <div className="mt-2 text-xs text-gray-500">
            Sent: {d.total_emails_sent} | Replied: {d.total_emails_replied}
          </div>
        </div>
      </Popup>
    </Marker>
  )
}

export function CoverageMap({ distributors, onDistributorClick }: CoverageMapProps) {
  const [isClient, setIsClient] = useState(false)
  useEffect(() => setIsClient(true), [])

  if (!isClient) {
    return <div className="w-full h-[500px] bg-gray-100 rounded-lg animate-pulse" />
  }

  if (distributors.length === 0) {
    return (
      <div className="w-full h-[500px] flex items-center justify-center bg-gray-100 rounded-lg">
        <div className="text-center">
          <MapPin className="h-12 w-12 text-gray-400 mx-auto mb-2" />
          <p className="text-gray-600">No distributors with coordinates</p>
        </div>
      </div>
    )
  }

  return (
    <div className="w-full h-[500px] rounded-lg overflow-hidden border border-gray-200">
      <MapContainer center={[20, 0]} zoom={2} className="w-full h-full" style={{ minHeight: "500px" }}>
        <TileLayer
          attribution='&copy; OpenStreetMap contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {distributors.map((d) => (
          <DistributorMarker key={d.id} d={d} onClick={() => onDistributorClick?.(d)} />
        ))}
        <MapBounds distributors={distributors} />
      </MapContainer>
    </div>
  )
}

// BU legend (ported from MPS MapLegend)
export function MapLegend() {
  return (
    <div className="bg-white p-4 rounded-lg border border-gray-200">
      <h3 className="font-semibold mb-3">Business Units</h3>
      <div className="space-y-2">
        {Object.entries(BU_COLORS).map(([bu, color]) => (
          <div key={bu} className="flex items-center gap-2">
            <div className="w-4 h-4 rounded-full" style={{ backgroundColor: color }} />
            <span className="text-sm">{bu}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
```

`frontend/components/sales/GapAnalysis.tsx`:

Ported from MPS `frontend/components/gap-analysis.tsx`. Displays states with no/limited coverage as badges and recommendation cards. Uses the `/api/sales/distributors/gap-analysis?business_unit=X` endpoint.

**Step 4c: Distributor list page with map/list toggle**

`frontend/app/(app)/sales/distributors/page.tsx`:

Layout:
- Filter bar: Business Unit dropdown, Country dropdown, Classification status dropdown
- Toggle: Map View / List View
- Map View: `CoverageMap` component + `MapLegend` + `GapAnalysis` panel
- List View: DataTable with columns: Company, City, State, Country, BUs, Engagement Status
- Data fetched from `GET /api/sales/distributors/geo?business_unit=X&country=Y`
- Dynamic import of CoverageMap with `ssr: false` (Leaflet cannot SSR)

`frontend/app/(app)/sales/distributors/[id]/page.tsx`:
- Distributor info + enrichment data
- Contacts at this distributor
- Match scores
- Engagement history

- [ ] **Step 5: Create leads and enquiries pages**

`frontend/app/(app)/sales/leads/page.tsx` + `[id]/page.tsx`
`frontend/app/(app)/sales/enquiries/page.tsx` + `[id]/page.tsx` + `new/page.tsx`

Enquiry create form (ported from New ERP Enquiry.aspx):
- Company, Date, Taken By, Assigned To
- Status, Priority, Source, Business Unit dropdowns
- Product requirements grid (Category, SubCategory, Product, Qty)
- Follow-up scheduling

- [ ] **Step 6: Create pipeline / Kanban board page**

`frontend/app/(app)/sales/pipeline/page.tsx`

Drag-and-drop Kanban board (ported from MPS pipeline page):
- Columns represent pipeline stages (configurable)
- Cards show deal title, value, contact name, expected close
- Drag to move between stages
- Click to open deal detail

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat(sales): add frontend pages for contacts, distributors, leads, enquiries, pipeline"
```

---

## Task 8: Frontend Pages (Outreach Module)

**Files:** See frontend file map above.

- [ ] **Step 1: Create outreach dashboard page**

`frontend/app/(app)/outreach/page.tsx`

Layout:
- Active campaigns summary (sending, paused, completed)
- Active sequences summary
- Reply stats (total replies, bounce rate, reply rate)
- Recent inbox activity

- [ ] **Step 2: Create campaign list + create + detail pages**

`frontend/app/(app)/outreach/campaigns/page.tsx`
- DataTable: name, status, sent/opened/replied counts, created date
- Status filter tabs: All, Draft, Sending, Completed

`frontend/app/(app)/outreach/campaigns/new/page.tsx`
- Step 1: Campaign details (name, sender account, business unit)
- Step 2: Template (subject, body with variable picker: {{first_name}}, {{company_name}}, etc.)
- Step 3: A/B testing toggle (add variants with traffic split)
- Step 4: Recipients (pick contacts from sales_contact, or upload CSV)
- Step 5: Scheduling (send now, schedule, daily limit, skip weekends)
- Step 6: Review + submit

`frontend/app/(app)/outreach/campaigns/[id]/page.tsx`
- Campaign header (name, status, sender)
- Analytics cards (sent, opened, clicked, replied, bounced)
- A/B variant comparison chart (if is_ab_test)
- Recipient list with individual status
- Activity timeline

- [ ] **Step 3: Create sequence pages**

`frontend/app/(app)/outreach/sequences/page.tsx`
`frontend/app/(app)/outreach/sequences/new/page.tsx`
- Visual step builder (add email steps, wait steps, condition branches)

`frontend/app/(app)/outreach/sequences/[id]/page.tsx`
- Sequence flow visualization
- Enrollment list with status per contact
- Analytics per step

- [ ] **Step 4: Create inbox page**

`frontend/app/(app)/outreach/inbox/page.tsx`

Unified inbox (ported from MPS inbox + ContactSwift inbox):
- Tabs: All, Replies, Bounces, Auto-replies
- Thread view (click a row to see full conversation)
- Reply from inbox (compose reply using connected Gmail account)
- Filter by campaign, date range, classification

- [ ] **Step 5: Create accounts page**

`frontend/app/(app)/outreach/accounts/page.tsx`

- Connected email accounts (Gmail OAuth connect/disconnect)
- WhatsApp session status (connect via QR, disconnect)
- Account health indicators (needs reauth, last error)

- [ ] **Step 6: Create templates page**

`frontend/app/(app)/outreach/templates/page.tsx`

- Template list with category filter
- Create/edit template with live preview
- Variable picker sidebar

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat(outreach): add frontend pages for campaigns, sequences, inbox, accounts, templates"
```

---

## Task 9: Tests

**Files:** See test file map above.

- [ ] **Step 1: Create test fixtures for sales and outreach**

Add to `backend/tests/conftest.py`:
```python
# Add fixtures for:
# - test_org_node (company)
# - test_user (with org access)
# - test_contact (SalesContact)
# - test_distributor (SalesDistributor)
# - test_campaign (OutCampaign)
# - test_email_account (OutEmailAccount)
# - test_pipeline_stages (default 5 stages)
```

- [ ] **Step 2: Write contact CRUD tests**

`backend/tests/test_sales_contacts.py`:
- test_create_contact
- test_create_duplicate_contact_returns_existing (dedup)
- test_list_contacts_with_search
- test_list_contacts_filtered_by_type
- test_update_contact
- test_contact_org_isolation (user can only see contacts in their org scope)
- test_dedupe_key_normalization (company suffix stripping)

- [ ] **Step 3: Write pipeline tests**

`backend/tests/test_sales_pipeline.py`:
- test_create_deal
- test_move_deal_between_stages
- test_pipeline_board_returns_all_stages
- test_pipeline_org_isolation

- [ ] **Step 4: Write matching engine tests**

`backend/tests/test_sales_matching.py`:
- test_haversine_distance
- test_matching_returns_scored_results
- test_matching_deduplicates_product_distributor

- [ ] **Step 5: Write migration dedup tests**

`backend/tests/test_sales_migration.py`:
- test_dedupe_key_generation
- test_company_normalization_strips_suffixes
- test_email_normalization
- test_none_inputs_return_none

- [ ] **Step 6: Write campaign CRUD tests**

`backend/tests/test_outreach_campaigns.py`:
- test_create_campaign
- test_campaign_with_ab_variants
- test_campaign_status_transitions
- test_campaign_analytics_aggregation

- [ ] **Step 7: Write sequence tests**

`backend/tests/test_outreach_sequences.py`:
- test_create_sequence_with_steps
- test_enroll_contact
- test_sequence_step_progression

- [ ] **Step 8: Write Gmail OAuth tests**

`backend/tests/test_outreach_gmail.py`:
- test_auth_url_generation
- test_token_exchange (mock Google API)
- test_token_refresh (mock Google API)
- test_send_email (mock Gmail API)

- [ ] **Step 9: Write reply detection tests**

`backend/tests/test_outreach_replies.py`:
- test_classify_bounce
- test_classify_auto_reply_left
- test_classify_human_reply
- test_extract_alternate_contact

- [ ] **Step 10: Write WhatsApp tests**

`backend/tests/test_outreach_whatsapp.py`:
- test_session_status
- test_message_storage
- test_contact_matching_by_phone

- [ ] **Step 11: Run all tests**

Run:
```bash
cd backend && pytest -v tests/test_sales_*.py tests/test_outreach_*.py
```

Expected: All tests pass.

- [ ] **Step 12: Commit**

```bash
git add -A
git commit -m "test(sales,outreach): add comprehensive tests for Sales & CRM and Outreach modules"
```

---

## Task 10: Seed Data + Pipeline Stages + Integration Status

**Files:**
- Update: `backend/seed.py`

- [ ] **Step 1: Add default pipeline stages**

Add to seed.py:
```python
# Default pipeline stages (matches MPS Relationship statuses)
PIPELINE_STAGES = [
    {"name": "Contacted", "sort_order": 1, "color": "#6366f1"},
    {"name": "Interested", "sort_order": 2, "color": "#f59e0b"},
    {"name": "Negotiating", "sort_order": 3, "color": "#3b82f6"},
    {"name": "Proposal Sent", "sort_order": 4, "color": "#8b5cf6"},
    {"name": "Won", "sort_order": 5, "color": "#22c55e", "is_won": True},
    {"name": "Lost", "sort_order": 6, "color": "#ef4444", "is_lost": True},
]
```

- [ ] **Step 2: Set module integration statuses**

```python
# Sales module integration statuses
SALES_INTEGRATIONS = [
    {"integration": "tally_customer_outstanding", "status": "pending"},
    {"integration": "old_erp_customer_migration", "status": "pending"},
    {"integration": "new_erp_crm_migration", "status": "pending"},
    {"integration": "mps_catalyst_migration", "status": "pending"},
    {"integration": "contactswift_migration", "status": "pending"},
    {"integration": "business_card_ocr", "status": "pending"},
]

# Outreach module integration statuses
OUTREACH_INTEGRATIONS = [
    {"integration": "gmail_oauth", "status": "pending"},
    {"integration": "reply_detection", "status": "pending"},
    {"integration": "whatsapp_bridge", "status": "pending"},
    {"integration": "apollo_enrichment", "status": "pending"},
    {"integration": "campaign_migration_mps", "status": "pending"},
    {"integration": "campaign_migration_contactswift", "status": "pending"},
]
```

- [ ] **Step 3: Add sample contacts for development**

Create 10 sample contacts across different types (customer, distributor_contact, lead, field_contact) with realistic data for development testing.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat(seed): add pipeline stages, integration statuses, and sample data for sales/outreach"
```

---

## Task 11: Background Tasks (Reply Polling + Sequence Execution)

**Files:**
- Create: `backend/app/modules/outreach/background.py`

- [ ] **Step 1: Create background task manager**

```python
# backend/app/modules/outreach/background.py
"""Background tasks for the Outreach module.

Ported from MPS Commercial's daemon thread pattern
(MPS uses scheduler_stop_event + threading; ARECHS uses FastAPI lifespan + asyncio).

Tasks:
1. Reply Poller: every 5 minutes, check Gmail for new replies
2. Sequence Executor: every 10 minutes, process due sequence steps
3. Follow-up Sender: every 30 minutes, send due campaign follow-ups
4. Daily Limit Resume: every 30 minutes, resume campaigns paused by daily limit
"""

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.modules.outreach.models import (
    OutEmailAccount, OutCampaign, OutSendLog, OutFollowupRule,
)
from app.modules.outreach.reply_service import ReplyPollingService
from app.modules.outreach.sequence_service import SequenceService
from app.modules.outreach.gmail_service import (
    GmailService, EmailTemplateEngine, RateLimitExceeded,
)
from app.modules.sales import api as sales_api

logger = logging.getLogger(__name__)

_stop_event = asyncio.Event()


async def reply_poller():
    """Poll all connected Gmail accounts for new replies.
    Ported from MPS scheduler.py reply_poller thread.
    """
    while not _stop_event.is_set():
        try:
            async with async_session_factory() as db:
                # Get all active email accounts
                result = await db.execute(
                    select(OutEmailAccount).where(
                        OutEmailAccount.is_active.is_(True),
                        OutEmailAccount.refresh_token.isnot(None),
                    )
                )
                accounts = list(result.scalars().all())

                total_replies = 0
                for account in accounts:
                    try:
                        svc = ReplyPollingService(db, account)
                        count = await svc.check_for_replies(since_days=7)
                        total_replies += count
                        logger.info(
                            "Reply poll for %s: %d new replies", account.email, count
                        )
                    except Exception as e:
                        logger.error("Reply poll error for %s: %s", account.email, e)
                        continue

                if total_replies > 0:
                    logger.info("Reply poller cycle: %d total new replies", total_replies)

        except Exception:
            logger.exception("Reply poller error")

        await asyncio.sleep(300)  # 5 minutes


async def sequence_executor():
    """Process due sequence enrollment steps.
    Calls SequenceService.execute_due_enrollments() which queries
    enrollments where next_step_at <= now() and status = 'active'.
    """
    while not _stop_event.is_set():
        try:
            async with async_session_factory() as db:
                svc = SequenceService(db)
                executed = await svc.execute_due_enrollments()
                if executed > 0:
                    logger.info("Sequence executor: processed %d steps", executed)

        except Exception:
            logger.exception("Sequence executor error")

        await asyncio.sleep(600)  # 10 minutes


async def followup_sender():
    """Send due campaign follow-ups.
    Ported from MPS FollowupScheduler.check_and_send_followups().
    Iterates campaigns with followup_enabled, checks each followup rule,
    finds eligible send_logs, and sends follow-up emails in-thread.
    """
    while not _stop_event.is_set():
        try:
            async with async_session_factory() as db:
                # Find campaigns with follow-ups enabled
                campaigns_result = await db.execute(
                    select(OutCampaign).where(
                        OutCampaign.followup_enabled.is_(True),
                        OutCampaign.status.in_(["completed", "sending"]),
                    )
                )
                campaigns = list(campaigns_result.scalars().all())

                total_sent = 0
                for campaign in campaigns:
                    try:
                        sent = await _process_campaign_followups(db, campaign)
                        total_sent += sent
                    except RateLimitExceeded:
                        logger.warning("Rate limit hit during followup for campaign %s", campaign.id)
                        break
                    except Exception as e:
                        logger.error("Followup error for campaign %s: %s", campaign.id, e)

                if total_sent > 0:
                    logger.info("Follow-up sender: sent %d follow-up emails", total_sent)

        except Exception:
            logger.exception("Follow-up sender error")

        await asyncio.sleep(1800)  # 30 minutes


async def _process_campaign_followups(db: AsyncSession, campaign: OutCampaign) -> int:
    """Process follow-ups for a single campaign.
    Ported from MPS FollowupScheduler._process_campaign_followups().
    """
    # Get follow-up rules
    rules_result = await db.execute(
        select(OutFollowupRule)
        .where(OutFollowupRule.campaign_id == campaign.id)
        .order_by(OutFollowupRule.step_number)
    )
    rules = list(rules_result.scalars().all())
    if not rules:
        return 0

    # Get sender account
    if not campaign.sender_email_id:
        return 0
    acct_result = await db.execute(
        select(OutEmailAccount).where(OutEmailAccount.id == campaign.sender_email_id)
    )
    account = acct_result.scalar_one_or_none()
    if not account:
        return 0

    gmail = GmailService(db, account)
    template_engine = EmailTemplateEngine()
    total_sent = 0

    for rule in rules:
        previous_step = rule.step_number - 1
        cutoff = datetime.utcnow() - timedelta(days=rule.delay_days)

        # Find eligible logs: sent, not replied, not bounced, before cutoff
        eligible_result = await db.execute(
            select(OutSendLog).where(
                OutSendLog.campaign_id == campaign.id,
                OutSendLog.followup_step == previous_step,
                OutSendLog.status == "sent",
                OutSendLog.sent_at <= cutoff,
                OutSendLog.thread_id.isnot(None),
                OutSendLog.message_id.isnot(None),
                OutSendLog.replied_at.is_(None),
                OutSendLog.reply_classification.notin_(["human_reply", "bounce"]),
            )
        )
        eligible_logs = list(eligible_result.scalars().all())

        for log in eligible_logs:
            # Skip if follow-up at this step already exists
            dup_check = await db.execute(
                select(OutSendLog).where(
                    OutSendLog.campaign_id == campaign.id,
                    OutSendLog.recipient_email == log.recipient_email,
                    OutSendLog.followup_step == rule.step_number,
                )
            )
            if dup_check.scalar_one_or_none():
                continue

            variables = {
                "first_name": (log.recipient_name or "").split()[0] if log.recipient_name else "",
                "last_name": " ".join((log.recipient_name or "").split()[1:]) if log.recipient_name else "",
                "company_name": "",
                "your_name": account.display_name or account.email.split("@")[0],
            }

            subject = template_engine.substitute_variables(rule.subject_template, variables)
            body = template_engine.substitute_variables(rule.body_template, variables)
            html_body = body
            if not body.strip().startswith("<"):
                html_body = f"<html><body><p>{body.replace(chr(10), '<br>')}</p></body></html>"

            result = await gmail.send_reply_in_thread(
                to_email=log.recipient_email,
                subject=subject,
                body=html_body,
                thread_id=log.thread_id,
                in_reply_to_message_id=log.message_id,
                from_email=account.email,
                is_html=True,
            )

            if result["success"]:
                followup_log = OutSendLog(
                    campaign_id=campaign.id,
                    contact_id=log.contact_id,
                    variant_id=log.variant_id,
                    variant_name=log.variant_name,
                    recipient_email=log.recipient_email,
                    recipient_name=log.recipient_name,
                    subject=subject,
                    body=body,
                    status="sent",
                    sent_at=datetime.utcnow(),
                    message_id=result.get("message_id"),
                    thread_id=result.get("thread_id"),
                    followup_step=rule.step_number,
                    parent_send_log_id=log.id,
                )
                db.add(followup_log)
                campaign.total_sent = (campaign.total_sent or 0) + 1
                await db.commit()
                total_sent += 1

    return total_sent


async def daily_limit_resumer():
    """Resume campaigns paused by daily send limits.
    Ported from MPS scheduler.py daily_limit_resume thread.
    Resets daily_sent_count on accounts and resumes paused campaigns.
    """
    while not _stop_event.is_set():
        try:
            async with async_session_factory() as db:
                now = datetime.utcnow()

                # Reset daily send counts on accounts where reset is due (>24h since last reset)
                accts_result = await db.execute(
                    select(OutEmailAccount).where(
                        OutEmailAccount.is_active.is_(True),
                        OutEmailAccount.daily_sent_count > 0,
                    )
                )
                for acct in accts_result.scalars().all():
                    if (
                        not acct.last_daily_reset
                        or acct.last_daily_reset <= now - timedelta(hours=24)
                    ):
                        acct.daily_sent_count = 0
                        acct.last_daily_reset = now
                        logger.info("Reset daily send count for %s", acct.email)

                # Resume campaigns paused by daily limit
                paused_result = await db.execute(
                    select(OutCampaign).where(
                        OutCampaign.status == "paused_daily_limit",
                    )
                )
                for campaign in paused_result.scalars().all():
                    # Check if the sender account's daily count has been reset
                    if campaign.sender_email_id:
                        sender_result = await db.execute(
                            select(OutEmailAccount).where(
                                OutEmailAccount.id == campaign.sender_email_id,
                            )
                        )
                        sender = sender_result.scalar_one_or_none()
                        if sender and sender.daily_sent_count == 0:
                            campaign.status = "sending"
                            logger.info(
                                "Resumed campaign %s (was paused_daily_limit)", campaign.id
                            )

                await db.commit()

        except Exception:
            logger.exception("Daily limit resumer error")

        await asyncio.sleep(1800)  # 30 minutes


async def start_background_tasks():
    """Start all background tasks. Called from FastAPI lifespan."""
    asyncio.create_task(reply_poller())
    asyncio.create_task(sequence_executor())
    asyncio.create_task(followup_sender())
    asyncio.create_task(daily_limit_resumer())
    logger.info("Outreach background tasks started")


async def stop_background_tasks():
    """Stop all background tasks. Called from FastAPI lifespan."""
    _stop_event.set()
    logger.info("Outreach background tasks stopped")
```

- [ ] **Step 2: Wire into FastAPI lifespan**

Update `backend/app/main.py`:
```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    from app.modules.outreach.background import start_background_tasks, stop_background_tasks
    await start_background_tasks()
    yield
    await stop_background_tasks()

app = FastAPI(title="ARECHS", version="0.1.0", lifespan=lifespan)
```

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat(outreach): add background tasks for reply polling, sequence execution, follow-up sending"
```

---

## Exit Criteria

**Phase 3 is complete when:**

- [ ] Sales module: contacts CRUD with dedup, distributors with coverage map, leads, enquiries, follow-ups, pipeline Kanban, matching engine all functional
- [ ] Outreach module: campaigns with A/B testing, templates, Gmail OAuth connect/send, reply detection, sequences, inbox, WhatsApp session/send all functional
- [ ] Tally integration: customer outstanding displayed on contact detail page
- [ ] Data migration: scripts for all 4 source systems written, dedup strategy tested
- [ ] Frontend: all pages listed in file map are built and navigable
- [ ] Tests: all tests in Task 9 pass
- [ ] Background tasks: reply poller and sequence executor running in lifespan
- [ ] Integration status: all integration entries created in seed, admin can update as integrations come online

**What remains for post-Phase 3:**
- Apollo enrichment with real API keys (replace dummy)
- Business card OCR wiring (GPT-4o vision endpoint)
- WhatsApp Node.js sidecar deployment
- Production data migration run (currently scripts exist but need real DB credentials)
- Coverage map Leaflet.js visualization tuning (basic implementation is in this phase)
