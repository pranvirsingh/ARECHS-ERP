import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


# ---------------------------------------------------------------------------
# Master entities (from Old ERP admin/)
# These complement core models (OrgNode, User, Role).
# Phase 0 provides org_node for company/BU. These are the operational masters.
# ---------------------------------------------------------------------------

class AdmRegion(Base, UUIDMixin, TimestampMixin):
    """Region master.  From Old ERP RMCPL_REGION_MASTER."""
    __tablename__ = "adm_region"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmTerritory(Base, UUIDMixin, TimestampMixin):
    """Territory under a region."""
    __tablename__ = "adm_territory"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    region_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_region.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmArea(Base, UUIDMixin, TimestampMixin):
    """Area under a territory.  From Old ERP area_addnew."""
    __tablename__ = "adm_area"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    territory_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_territory.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmDesignation(Base, UUIDMixin, TimestampMixin):
    """Designation master.  From Old ERP desg_addnew + New ERP Tbl_Masters(Designation)."""
    __tablename__ = "adm_designation"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    grade_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmDepartment(Base, UUIDMixin, TimestampMixin):
    """Department master."""
    __tablename__ = "adm_department"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmDivision(Base, UUIDMixin, TimestampMixin):
    """Division master.  From Old ERP division_list."""
    __tablename__ = "adm_division"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmIndustry(Base, UUIDMixin, TimestampMixin):
    """Industry master.  From Old ERP Industry_addnew."""
    __tablename__ = "adm_industry"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmLocation(Base, UUIDMixin, TimestampMixin):
    """Work location master (factory, office, warehouse)."""
    __tablename__ = "adm_location"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(Text)
    city_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("city.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmGrade(Base, UUIDMixin, TimestampMixin):
    """Employee grade master.  From Alpha ERP HR/MstInterface/Grades."""
    __tablename__ = "adm_grade"

    name: Mapped[str] = mapped_column(String(100))
    level: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


# ---------------------------------------------------------------------------
# Bulk Upload Log
# ---------------------------------------------------------------------------
class AdmBulkUploadLog(Base, UUIDMixin, TimestampMixin):
    """
    Tracks every bulk upload attempt.  Flow:
    1. User uploads CSV -> status='uploaded', file_path set
    2. System validates -> status='validated', validation_result JSONB filled
    3. User confirms -> status='committed', committed rows written
    4. Or user rejects -> status='rejected'
    """
    __tablename__ = "adm_bulk_upload_log"

    entity_type: Mapped[str] = mapped_column(String(50), index=True)  # employee, customer, agent, dealer, region, etc.
    file_name: Mapped[str] = mapped_column(String(500))
    file_path: Mapped[str] = mapped_column(String(500))
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, default=0)
    validation_result: Mapped[dict | None] = mapped_column(JSONB)
    # validation_result: {"errors": [{"row": 3, "field": "REGION", "message": "REGION not found"}], "warnings": [...]}
    status: Mapped[str] = mapped_column(String(30), default="uploaded")  # uploaded, validating, validated, committed, rejected, failed
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    committed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


# ---------------------------------------------------------------------------
# Task Management (from New ERP Tasks)
# ---------------------------------------------------------------------------
class AdmTask(Base, UUIDMixin, TimestampMixin):
    """
    Task management with assignment, status tracking, and time logging.
    Replaces New ERP Panel/Tasks with TaskAddDto/TaskUpdateDto/MyTaskRow data models.
    """
    __tablename__ = "adm_task"

    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="open")  # open, in_progress, review, completed, cancelled
    priority: Mapped[str] = mapped_column(String(20), default="medium")  # low, medium, high, urgent
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"), index=True)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    estimated_hours: Mapped[int | None] = mapped_column(Integer)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_remark: Mapped[str | None] = mapped_column(Text)
    remark_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    remark_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    checklist_items = relationship("AdmTaskChecklist", back_populates="task")
    time_logs = relationship("AdmTaskTimeLog", back_populates="task")


class AdmTaskChecklist(Base, UUIDMixin):
    """Sub-task checklist item."""
    __tablename__ = "adm_task_checklist"

    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_task.id"), index=True)
    text: Mapped[str] = mapped_column(String(500))
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    task = relationship("AdmTask", back_populates="checklist_items")


class AdmTaskTimeLog(Base, UUIDMixin, TimestampMixin):
    """Time log entry for a task.  Replaces New ERP TimeLogDto."""
    __tablename__ = "adm_task_time_log"

    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_task.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    hours: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    description: Mapped[str | None] = mapped_column(Text)
    log_date: Mapped[date] = mapped_column(Date)

    task = relationship("AdmTask", back_populates="time_logs")


# ---------------------------------------------------------------------------
# Notice Board (from Old ERP bulletin + New ERP Notice)
# ---------------------------------------------------------------------------
class AdmNotice(Base, UUIDMixin, TimestampMixin):
    """
    Notice / bulletin board.
    Replaces Old ERP bulletin_addnew + New ERP Panel/Notice.
    """
    __tablename__ = "adm_notice"

    title: Mapped[str] = mapped_column(String(500))
    body: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(50))  # general, urgent, hr, finance
    attachment_path: Mapped[str | None] = mapped_column(String(500))
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    publish_date: Mapped[date] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
