import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, UUIDMixin


class TallyCompanyMap(Base, UUIDMixin):
    __tablename__ = "tally_company_map"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), unique=True
    )
    tally_company_name: Mapped[str] = mapped_column(String(255))
    tally_bridge_url: Mapped[str] = mapped_column(
        String(500), default="http://localhost:9090"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    mapped_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    mapped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    org_node = relationship("OrgNode")
