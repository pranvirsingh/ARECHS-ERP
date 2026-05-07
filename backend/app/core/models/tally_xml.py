import uuid
from datetime import date

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class TallyXmlExport(Base, UUIDMixin, TimestampMixin):
    """
    Raw Tally XML exports stored as structured JSONB.
    Source: Tally DataDump/<company>/<report>.xml
    """
    __tablename__ = "tally_xml_export"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    report_type: Mapped[str] = mapped_column(String(50), index=True)
    # day_book | purchase_register | receipts_register | sales_register | stock_summary | trial_balance
    export_date: Mapped[date | None] = mapped_column(Date)
    source_filename: Mapped[str | None] = mapped_column(String(255))
    payload: Mapped[dict | None] = mapped_column(JSONB)
    raw_xml: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )


class TallyLink(Base, UUIDMixin, TimestampMixin):
    """
    Links an ARECHS record (invoice, payment, receipt, stock item) to a Tally
    voucher / transaction / stock entry. Enables cross-reference between ARECHS
    and the Tally accounting book.
    """
    __tablename__ = "tally_link"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    arechs_table: Mapped[str] = mapped_column(String(100), index=True)
    arechs_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)

    tally_export_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tally_xml_export.id")
    )
    tally_voucher_type: Mapped[str | None] = mapped_column(String(50))
    tally_voucher_number: Mapped[str | None] = mapped_column(String(100))
    tally_date: Mapped[date | None] = mapped_column(Date)
    tally_amount: Mapped[str | None] = mapped_column(String(50))
    tally_party_ledger: Mapped[str | None] = mapped_column(String(255))
    tally_narration: Mapped[str | None] = mapped_column(Text)

    # Real-time sync extensions (added 2026-04-29 by tally_sync_phase1 migration)
    tally_master_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tally_alter_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    tally_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tally_is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    voucher_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Multi-FY isolation (added 2026-05-07 by e7f8a9b0c1d2 migration). RMCPL_2425
    # and RMCPL_2526 share an org_node (same legal entity) but their Tally
    # master_ids overlap; tally_company_key disambiguates.
    tally_company_key: Mapped[str] = mapped_column(String(30), nullable=False, server_default="")

    match_method: Mapped[str | None] = mapped_column(String(50))
    match_confidence: Mapped[str | None] = mapped_column(String(20))
