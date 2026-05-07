import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class RptSavedReport(Base, UUIDMixin, TimestampMixin):
    """User-saved report definition (custom queries, filters, columns)."""
    __tablename__ = "rpt_saved_report"

    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    report_type: Mapped[str] = mapped_column(String(50))  # table, chart, summary, text_to_sql
    module: Mapped[str | None] = mapped_column(String(50))  # which module data comes from
    config: Mapped[dict] = mapped_column(JSONB)  # columns, filters, sort, group_by, chart_type
    sql_query: Mapped[str | None] = mapped_column(Text)  # for text_to_sql type
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)  # shared with all users
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class RptScheduledReport(Base, UUIDMixin, TimestampMixin):
    """Scheduled report: runs on cron, generates PDF, emails to recipients."""
    __tablename__ = "rpt_scheduled_report"

    saved_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rpt_saved_report.id"), index=True
    )
    schedule_cron: Mapped[str] = mapped_column(String(100))  # cron expression: "0 8 * * 1" (Mon 8am)
    recipients: Mapped[list] = mapped_column(JSONB)  # ["email1@rmc.in", "email2@rmc.in"]
    format: Mapped[str] = mapped_column(String(10), default="pdf")  # pdf, xlsx, csv
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_status: Mapped[str | None] = mapped_column(String(30))  # success, failed
    last_run_pdf_path: Mapped[str | None] = mapped_column(String(500))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class RptDashboardConfig(Base, UUIDMixin, TimestampMixin):
    """Per-user dashboard widget layout configuration."""
    __tablename__ = "rpt_dashboard_config"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), unique=True
    )
    widgets: Mapped[list] = mapped_column(JSONB)
    # widgets: [{"type": "kpi", "module": "sales", "metric": "revenue_mtd", "position": {"x": 0, "y": 0, "w": 3, "h": 2}}, ...]
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )


class RptTextToSqlLog(Base, UUIDMixin, TimestampMixin):
    """Audit log for Text-to-SQL queries."""
    __tablename__ = "rpt_text_to_sql_log"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    natural_language_query: Mapped[str] = mapped_column(Text)
    generated_sql: Mapped[str | None] = mapped_column(Text)
    was_executed: Mapped[bool] = mapped_column(Boolean, default=False)
    row_count: Mapped[int | None] = mapped_column(Integer)
    execution_time_ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
