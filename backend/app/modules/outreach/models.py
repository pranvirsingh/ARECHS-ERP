# backend/app/modules/outreach/models.py
import uuid
import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, Numeric, String, Text, func,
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

    # Warmup tracking (from TandemX lead-pipeline warmup system)
    warmup_status: Mapped[str | None] = mapped_column(String(30))  # not_started, warming, sending, paused
    warmup_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    warmup_day: Mapped[int | None] = mapped_column(Integer, default=0)
    warmup_daily_limit: Mapped[int | None] = mapped_column(Integer)
    warmup_emails_sent_today: Mapped[int | None] = mapped_column(Integer, default=0)
    warmup_last_sent_date: Mapped[date | None] = mapped_column(Date)
    warmup_total_sent: Mapped[int | None] = mapped_column(Integer, default=0)
    warmup_total_replies: Mapped[int | None] = mapped_column(Integer, default=0)
    warmup_reputation_score: Mapped[int | None] = mapped_column(Integer, default=0)
    initial_warmup_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_send_limit: Mapped[int | None] = mapped_column(Integer)
    emails_sent_today: Mapped[int | None] = mapped_column(Integer, default=0)
    last_send_date: Mapped[date | None] = mapped_column(Date)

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


# --------------------------------------------------------------------------
# Conference: from TandemX lead-pipeline conferences
# --------------------------------------------------------------------------
class OutConference(Base, UUIDMixin, TimestampMixin):
    """Trade conference/exhibition for lead sourcing. Source: TandemX lead-pipeline conferences."""
    __tablename__ = "out_conference"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    website_url: Mapped[str | None] = mapped_column(String(500))
    location: Mapped[str | None] = mapped_column(String(255))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    industry: Mapped[str | None] = mapped_column(String(100))
    scrape_status: Mapped[str] = mapped_column(String(30), default="pending")
    exhibitor_count: Mapped[int | None] = mapped_column(Integer)
    lead_count: Mapped[int | None] = mapped_column(Integer)

    exhibitors = relationship("OutExhibitor", back_populates="conference", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Exhibitor: from TandemX lead-pipeline exhibitors
# --------------------------------------------------------------------------
class OutExhibitor(Base, UUIDMixin, TimestampMixin):
    """Exhibitor company at a conference. Source: TandemX lead-pipeline exhibitors."""
    __tablename__ = "out_exhibitor"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    conference_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("out_conference.id"), index=True)
    company_name: Mapped[str] = mapped_column(String(255))
    company_domain: Mapped[str | None] = mapped_column(String(255))
    booth_number: Mapped[str | None] = mapped_column(String(50))
    industry: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(100))
    apollo_validated: Mapped[bool] = mapped_column(Boolean, default=False)
    lead_gen_status: Mapped[str] = mapped_column(String(30), default="pending")
    lead_count: Mapped[int | None] = mapped_column(Integer, default=0)

    conference = relationship("OutConference", back_populates="exhibitors")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Warmup Email: from TandemX lead-pipeline warmup_emails
# --------------------------------------------------------------------------
class OutWarmupEmail(Base, UUIDMixin, TimestampMixin):
    """Email warmup tracking. Source: TandemX lead-pipeline warmup_emails."""
    __tablename__ = "out_warmup_email"

    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("out_email_account.id"), index=True)
    to_address: Mapped[str | None] = mapped_column(String(255))
    from_address: Mapped[str | None] = mapped_column(String(255))
    subject: Mapped[str | None] = mapped_column(String(500))
    message_id: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(30), default="sent")
    # sent, opened, replied, pending_delete, deleted
    is_incoming: Mapped[bool] = mapped_column(Boolean, default=False)
    cross_inbox_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Domain Email Pattern: from TandemX lead-pipeline domain_email_patterns
# --------------------------------------------------------------------------
class OutDomainEmailPattern(Base, UUIDMixin, TimestampMixin):
    """Cached email pattern per domain. Source: TandemX lead-pipeline domain_email_patterns."""
    __tablename__ = "out_domain_email_pattern"

    domain: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    pattern: Mapped[str | None] = mapped_column(String(100))  # {first}.{last}, {f}{last}, etc.
    mx_type: Mapped[str | None] = mapped_column(String(50))  # google, microsoft, other
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    verified_count: Mapped[int] = mapped_column(Integer, default=0)
    is_multi_pattern: Mapped[bool] = mapped_column(Boolean, default=False)
    is_catch_all: Mapped[bool] = mapped_column(Boolean, default=False)
    attempted_patterns: Mapped[str | None] = mapped_column(Text)  # JSON list
    bounce_count: Mapped[int] = mapped_column(Integer, default=0)


# --------------------------------------------------------------------------
# Canary Probe: from TandemX lead-pipeline canary_probes
# --------------------------------------------------------------------------
class OutCanaryProbe(Base, UUIDMixin, TimestampMixin):
    """Canary verification probe. Source: TandemX lead-pipeline canary_probes."""
    __tablename__ = "out_canary_probe"

    account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("out_email_account.id"))
    target_email: Mapped[str] = mapped_column(String(255))
    domain: Mapped[str | None] = mapped_column(String(255))
    pattern_used: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="sent")  # sent, delivered, bounced
    bounce_reason: Mapped[str | None] = mapped_column(Text)
    message_id: Mapped[str | None] = mapped_column(String(500))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Apify Run: from TandemX lead-pipeline apify_runs
# --------------------------------------------------------------------------
class OutApifyRun(Base, UUIDMixin, TimestampMixin):
    """Apify scraping run tracking. Source: TandemX lead-pipeline apify_runs."""
    __tablename__ = "out_apify_run"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    conference_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    run_id: Mapped[str | None] = mapped_column(String(255))
    actor_id: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), default="running")
    items_scraped: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    error_message: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# MillionVerifier Audit: from TandemX lead-pipeline millionverifier_audit_logs
# --------------------------------------------------------------------------
class OutMillionVerifierAudit(Base, UUIDMixin, TimestampMixin):
    """Email verification audit. Source: TandemX lead-pipeline millionverifier_audit_logs."""
    __tablename__ = "out_millionverifier_audit"

    email: Mapped[str] = mapped_column(String(255), index=True)
    result: Mapped[str | None] = mapped_column(String(50))
    result_code: Mapped[str | None] = mapped_column(String(50))
    is_usable: Mapped[bool] = mapped_column(Boolean, default=False)
    credits_used: Mapped[int | None] = mapped_column(Integer)
    pattern_used: Mapped[str | None] = mapped_column(String(100))
    domain: Mapped[str | None] = mapped_column(String(255))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# --------------------------------------------------------------------------
# Recipient: from TandemX lead-pipeline recipients
# --------------------------------------------------------------------------
class OutRecipient(Base, UUIDMixin, TimestampMixin):
    """Per-recipient tracking for campaigns. Replaces JSONB arrays on OutCampaign.
    Source: TandemX lead-pipeline recipients table."""
    __tablename__ = "out_recipient"

    campaign_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("out_campaign.id"), index=True)
    email: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    company: Mapped[str | None] = mapped_column(String(255))
    custom_vars: Mapped[str | None] = mapped_column(Text)  # JSON
    status: Mapped[str] = mapped_column(String(30), default="pending")
    # pending, sent, opened, replied, bounced, unsubscribed
    sent_via_account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bounce_reason: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
