"""
Configurable automation rules for the factory flow.
Each rule represents one automation that can be turned on/off per company.
Rules are seeded with all 34 automations from the factory automation analysis,
all disabled by default. Enable per-company when ready to enforce.
"""
import uuid
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.core.models.base import Base, TimestampMixin, UUIDMixin


class AutomationRule(Base, UUIDMixin, TimestampMixin):
    """
    A configurable automation rule. Each row represents one automation
    that can fire when an event occurs in the system.

    All rules are DISABLED by default. Enable per-company when ready.
    """
    __tablename__ = "automation_rule"

    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )  # NULL = global default, company-specific overrides

    rule_key: Mapped[str] = mapped_column(String(100), index=True)
    # e.g. "auto_submit_indent", "auto_create_po_from_indent", "auto_email_po_pdf"

    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)

    # What triggers this rule
    trigger_module: Mapped[str] = mapped_column(String(50))  # e.g. "procurement", "production"
    trigger_event: Mapped[str] = mapped_column(String(100))  # e.g. "indent.approved", "batch.output_recorded"

    # What this rule does
    action_module: Mapped[str] = mapped_column(String(50))  # e.g. "procurement", "quality"
    action_type: Mapped[str] = mapped_column(String(100))  # e.g. "create_po_draft", "create_batch_test"

    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)  # OFF by default

    # Ordering for rules that fire on the same event
    priority: Mapped[int] = mapped_column(Integer, default=100)

    # Category for UI grouping
    category: Mapped[str] = mapped_column(String(50), default="general")
    # quick_win, medium, large, foundation

    effort_estimate: Mapped[str | None] = mapped_column(String(50))
    # "1-2 days", "3-5 days", "1-2 weeks"
