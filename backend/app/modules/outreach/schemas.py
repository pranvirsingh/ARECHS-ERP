"""Pydantic schemas for the Outreach module.

Covers: campaigns, sequences, templates, email accounts, send logs, inbox, WhatsApp,
enrichment, and tracking.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr


# ---------------------------------------------------------------------------
# Email Accounts
# ---------------------------------------------------------------------------

class EmailAccountCreate(BaseModel):
    email: EmailStr
    display_name: str | None = None
    provider: str = "google"
    access_token: str
    refresh_token: str
    token_expiry: datetime | None = None
    provider_user_id: str | None = None
    profile_picture: str | None = None


class EmailAccountResponse(BaseModel):
    id: str
    email: str
    display_name: str | None
    provider: str
    is_active: bool
    needs_reauth: bool
    last_used_at: datetime | None
    daily_sent_count: int
    hourly_sent_count: int
    profile_picture: str | None
    created_at: datetime | None = None


class GmailOAuthCallback(BaseModel):
    code: str
    state: str | None = None


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

class TemplateCreate(BaseModel):
    name: str
    category: str | None = None
    subject_template: str
    body_template: str


class TemplateUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    subject_template: str | None = None
    body_template: str | None = None
    is_active: bool | None = None


class TemplateResponse(BaseModel):
    id: str
    name: str
    category: str | None
    subject_template: str
    body_template: str
    variables_used: list[str] | None
    is_active: bool
    created_at: datetime | None = None


class TemplateValidation(BaseModel):
    valid: bool
    variables_found: list[str]
    invalid_variables: list[str]
    variable_count: int


# ---------------------------------------------------------------------------
# Campaign Variants
# ---------------------------------------------------------------------------

class CampaignVariantCreate(BaseModel):
    variant_name: str
    subject_template: str
    body_template: str
    weight: float = 0.25
    hypothesis: str | None = None


class CampaignVariantResponse(BaseModel):
    id: str
    variant_name: str
    subject_template: str
    body_template: str
    weight: float
    hypothesis: str | None
    total_sent: int
    total_opened: int
    total_clicked: int
    total_replied: int
    total_bounced: int


# ---------------------------------------------------------------------------
# Follow-up Rules
# ---------------------------------------------------------------------------

class FollowupRuleCreate(BaseModel):
    step_number: int
    delay_days: int
    subject_template: str
    body_template: str
    skip_if_replied: bool = True


class FollowupRuleResponse(BaseModel):
    id: str
    step_number: int
    delay_days: int
    subject_template: str
    body_template: str
    skip_if_replied: bool


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------

class CampaignCreate(BaseModel):
    name: str
    description: str | None = None
    business_unit: str | None = None
    channel: str = "email"
    subject_template: str
    body_template: str
    sender_email_id: str | None = None
    target_contact_ids: list[str] | None = None
    recipient_list: list[dict] | None = None
    daily_send_limit: int | None = None
    skip_weekends: bool = False
    send_delay_seconds: int = 3
    attachment_filename: str | None = None
    attachment_path: str | None = None
    attachment_mime_type: str | None = None
    is_ab_test: bool = False
    ab_test_metric: str | None = None
    variants: list[CampaignVariantCreate] | None = None
    followup_rules: list[FollowupRuleCreate] | None = None
    requires_approval: bool = False


class CampaignUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    business_unit: str | None = None
    subject_template: str | None = None
    body_template: str | None = None
    sender_email_id: str | None = None
    target_contact_ids: list[str] | None = None
    recipient_list: list[dict] | None = None
    daily_send_limit: int | None = None
    skip_weekends: bool | None = None
    send_delay_seconds: int | None = None
    scheduled_at: datetime | None = None


class CampaignResponse(BaseModel):
    id: str
    name: str
    description: str | None
    business_unit: str | None
    channel: str
    subject_template: str
    body_template: str
    sender_email_id: str | None
    status: str
    requires_approval: bool
    approval_status: str | None
    approved_by: str | None
    approved_at: datetime | None
    rejection_reason: str | None
    is_ab_test: bool
    ab_test_metric: str | None
    winning_variant: str | None
    scheduled_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    send_delay_seconds: int
    daily_send_limit: int | None
    skip_weekends: bool
    followup_enabled: bool
    max_followups: int
    total_recipients: int
    total_sent: int
    total_opened: int
    total_clicked: int
    total_replied: int
    total_bounced: int
    total_failed: int
    last_error: str | None
    variants: list[CampaignVariantResponse] | None = None
    followup_rules: list[FollowupRuleResponse] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CampaignList(BaseModel):
    items: list[CampaignResponse]
    total: int


# ---------------------------------------------------------------------------
# Send Logs
# ---------------------------------------------------------------------------

class SendLogResponse(BaseModel):
    id: str
    campaign_id: str | None
    sequence_id: str | None
    contact_id: str | None
    variant_id: str | None
    variant_name: str | None
    recipient_email: str
    recipient_name: str | None
    channel: str
    subject: str | None
    status: str
    sent_at: datetime | None
    opened_at: datetime | None
    clicked_at: datetime | None
    replied_at: datetime | None
    reply_classification: str | None
    extracted_email: str | None
    extracted_name: str | None
    extracted_contacts: list[dict] | None
    followup_step: int
    error_message: str | None
    message_id: str | None
    thread_id: str | None
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# Replies
# ---------------------------------------------------------------------------

class ReplyResponse(BaseModel):
    id: str
    send_log_id: str
    message_id: str | None
    thread_id: str | None
    direction: str
    from_email: str
    to_email: str
    subject: str | None
    body: str | None
    sent_at: datetime | None
    received_at: datetime | None
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# Inbox
# ---------------------------------------------------------------------------

class InboxThread(BaseModel):
    send_log: SendLogResponse
    reply_count: int = 0
    latest_reply_at: datetime | None = None
    classification: str | None = None


class InboxList(BaseModel):
    items: list[InboxThread]
    total: int


class InboxSendRequest(BaseModel):
    send_log_id: str
    body: str
    is_html: bool = False


class InboxThreadResponse(BaseModel):
    send_log: SendLogResponse
    replies: list[ReplyResponse]


# ---------------------------------------------------------------------------
# Sequences
# ---------------------------------------------------------------------------

class SequenceStepCreate(BaseModel):
    step_order: int
    step_type: str  # email, wait, condition
    subject_template: str | None = None
    body_template: str | None = None
    template_id: str | None = None
    delay_days: int | None = None
    delay_hours: int | None = None
    condition_type: str | None = None
    condition_branch_yes: int | None = None
    condition_branch_no: int | None = None


class SequenceStepResponse(BaseModel):
    id: str
    step_order: int
    step_type: str
    subject_template: str | None
    body_template: str | None
    template_id: str | None
    delay_days: int | None
    delay_hours: int | None
    condition_type: str | None
    condition_branch_yes: int | None
    condition_branch_no: int | None


class SequenceCreate(BaseModel):
    name: str
    description: str | None = None
    sender_email_id: str | None = None
    trigger_type: str = "manual"
    steps: list[SequenceStepCreate] = []


class SequenceUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    sender_email_id: str | None = None
    trigger_type: str | None = None
    status: str | None = None


class SequenceResponse(BaseModel):
    id: str
    name: str
    description: str | None
    status: str
    sender_email_id: str | None
    trigger_type: str
    total_enrolled: int
    total_completed: int
    total_replied: int
    created_at: datetime | None = None


class SequenceDetailResponse(SequenceResponse):
    steps: list[SequenceStepResponse] = []


class SequenceEnrollRequest(BaseModel):
    contact_ids: list[str]


class SequenceEnrollResponse(BaseModel):
    enrolled: int
    skipped: int


# ---------------------------------------------------------------------------
# WhatsApp
# ---------------------------------------------------------------------------

class WhatsAppStatusResponse(BaseModel):
    status: str
    phone_number: str | None = None
    session_id: str | None = None
    connected_at: datetime | None = None


class WhatsAppSendRequest(BaseModel):
    contact_id: str
    message: str
    message_type: str = "text"


class WhatsAppMessageResponse(BaseModel):
    id: str
    session_id: str
    contact_id: str | None
    remote_jid: str
    direction: str
    message_type: str
    content: str | None
    media_url: str | None
    wa_message_id: str | None
    wa_timestamp: datetime | None
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# Enrichment
# ---------------------------------------------------------------------------

class EnrichmentSearchRequest(BaseModel):
    email: str | None = None
    company: str | None = None
    name: str | None = None


class EnrichmentSearchResponse(BaseModel):
    status: str
    message: str | None = None
    results: list[dict] = []


class EnrichmentEnrichResponse(BaseModel):
    status: str
    enriched: bool


# ---------------------------------------------------------------------------
# Campaign Stats (public API)
# ---------------------------------------------------------------------------

class CampaignStatsResponse(BaseModel):
    campaign_id: str
    status: str
    total_recipients: int
    total_sent: int
    total_opened: int
    total_clicked: int
    total_replied: int
    total_bounced: int
    total_failed: int
    open_rate: float
    reply_rate: float
    bounce_rate: float
