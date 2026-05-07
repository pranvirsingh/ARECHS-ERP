import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class User(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "user"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    title: Mapped[str | None] = mapped_column(String(255))  # job title / role
    org_node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    reports_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, default=False)
    # When True, the user must change their password before they can use the
    # app. Set on auto-creation by the seed script (dummy password) and on
    # password reset by an admin. Cleared when the user successfully posts to
    # /api/auth/change-password.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )

    org_node = relationship("OrgNode")
    manager = relationship("User", remote_side="User.id")
    org_access = relationship("UserOrgAccess", back_populates="user")
    roles = relationship("UserRole", back_populates="user")


class UserOrgAccess(Base, UUIDMixin):
    __tablename__ = "user_org_access"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)

    user = relationship("User", back_populates="org_access")
    org_node = relationship("OrgNode")
