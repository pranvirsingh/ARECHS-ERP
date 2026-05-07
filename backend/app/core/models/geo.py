import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, UUIDMixin


class Country(Base, UUIDMixin):
    __tablename__ = "country"
    name: Mapped[str] = mapped_column(String(100), unique=True)
    code: Mapped[str | None] = mapped_column(String(3))


class State(Base, UUIDMixin):
    __tablename__ = "state"
    name: Mapped[str] = mapped_column(String(100))
    country_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("country.id")
    )


class District(Base, UUIDMixin):
    __tablename__ = "district"
    name: Mapped[str] = mapped_column(String(100))
    state_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("state.id")
    )


class City(Base, UUIDMixin):
    __tablename__ = "city"
    name: Mapped[str] = mapped_column(String(100))
    district_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("district.id")
    )
