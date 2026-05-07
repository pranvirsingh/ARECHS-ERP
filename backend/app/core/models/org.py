import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class OrgNode(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "org_node"

    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    node_type: Mapped[str] = mapped_column(String(50))  # company, business_unit, etc.
    name: Mapped[str] = mapped_column(String(255))
    code: Mapped[str | None] = mapped_column(String(50), unique=True)
    tally_company_key: Mapped[str | None] = mapped_column(String(20), nullable=True, unique=False)
    tally_company_keys: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb"), default=list
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    parent = relationship("OrgNode", remote_side="OrgNode.id", back_populates="children")
    children = relationship("OrgNode", back_populates="parent", order_by="OrgNode.sort_order")
