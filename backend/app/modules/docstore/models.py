"""
Document Store models.  Ported from TandemX Store.
Key changes from original:
- PostgreSQL UUID instead of String(36)
- Local filesystem instead of Google Drive
- org_node_id for multi-company isolation
- Integrated with ARECHS auth (user_id FK instead of email string)
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Integer, String, Table, Text, func,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class DocFileType(str, enum.Enum):
    NDA = "nda"
    CONTRACT = "contract"
    INVOICE = "invoice"
    PROPOSAL = "proposal"
    REPORT = "report"
    SPECIFICATION = "specification"
    CERTIFICATE = "certificate"
    AGREEMENT = "agreement"
    FINANCE_ACCOUNTING = "finance_accounting"
    LEGAL = "legal"
    HR_DOCUMENT = "hr_document"
    QUALITY_DOCUMENT = "quality_document"
    OTHER = "other"


# Many-to-many association
doc_file_tags = Table(
    "doc_file_tag",
    Base.metadata,
    Column("file_id", UUID(as_uuid=True), ForeignKey("doc_file.id"), primary_key=True),
    Column("tag_id", UUID(as_uuid=True), ForeignKey("doc_tag.id"), primary_key=True),
)


class DocTag(Base, UUIDMixin, TimestampMixin):
    """Tags for organizing files.  Ported from TandemX Store Tag model."""
    __tablename__ = "doc_tag"

    name: Mapped[str] = mapped_column(String(100), index=True)
    color: Mapped[str] = mapped_column(String(7), default="#6366f1")
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )

    files = relationship("DocFile", secondary=doc_file_tags, back_populates="tags")


class DocFile(Base, UUIDMixin, TimestampMixin):
    """
    File metadata.  Ported from TandemX Store File model.
    Actual file stored on local filesystem at: /app/uploads/documents/{org_node_id}/{id}/{original_name}
    """
    __tablename__ = "doc_file"

    name: Mapped[str] = mapped_column(String(500), index=True)
    original_name: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[DocFileType] = mapped_column(SQLEnum(DocFileType), index=True)
    mime_type: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(1000))  # local filesystem path
    note: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)  # soft delete
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )

    tags = relationship("DocTag", secondary=doc_file_tags, back_populates="files")


class DocAuditLog(Base, UUIDMixin):
    """Audit trail for document operations.  Ported from TandemX Store AuditLog."""
    __tablename__ = "doc_audit_log"

    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("doc_file.id")
    )
    action: Mapped[str] = mapped_column(String(50))  # upload, download, delete, update, view
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    details: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(50))
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
