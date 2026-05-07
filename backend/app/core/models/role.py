import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class Permission(Base, UUIDMixin):
    __tablename__ = "permission"

    module: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50))  # view, create, edit, delete, approve, export
    scope: Mapped[str | None] = mapped_column(String(20), nullable=True)


class Role(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "role"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500))
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )
    permissions = relationship("RolePermission", back_populates="role")


class RolePermission(Base, UUIDMixin):
    __tablename__ = "role_permission"

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("role.id"), index=True
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("permission.id")
    )
    role = relationship("Role", back_populates="permissions")
    permission = relationship("Permission")


class UserRole(Base, UUIDMixin):
    __tablename__ = "user_role"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("role.id")
    )
    user = relationship("User", back_populates="roles")
    role = relationship("Role")
