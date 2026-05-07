import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text,
    func, UniqueConstraint, Index,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


# ---------------------------------------------------------------------------
# Chemistry Taxonomy
# ---------------------------------------------------------------------------
class MarketChemistryFamily(Base, UUIDMixin, TimestampMixin):
    """Chemistry family grouping (e.g. Salicylates, UV Filters). ~20 rows."""
    __tablename__ = "market_chemistry_family"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    hs_codes: Mapped[dict | None] = mapped_column(JSONB)  # array of HS tariff codes

    molecules: Mapped[list["MarketChemistryMolecule"]] = relationship(back_populates="family")


class MarketChemistryMolecule(Base, UUIDMixin, TimestampMixin):
    """Individual molecule identified by CAS number. ~150-300 rows."""
    __tablename__ = "market_chemistry_molecule"

    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_chemistry_family.id"), index=True
    )
    cas_number: Mapped[str] = mapped_column(String(20), unique=True)
    iupac_name: Mapped[str | None] = mapped_column(Text)
    common_names: Mapped[dict | None] = mapped_column(JSONB)  # ["methyl salicylate", "oil of wintergreen"]
    molecular_formula: Mapped[str | None] = mapped_column(String(50))

    family: Mapped["MarketChemistryFamily"] = relationship(back_populates="molecules")


# ---------------------------------------------------------------------------
# Core Hierarchy
# ---------------------------------------------------------------------------
class MarketCompany(Base, UUIDMixin, TimestampMixin):
    """Legal entity in the market map. ~5K-30K rows at scale."""
    __tablename__ = "market_company"

    name: Mapped[str] = mapped_column(String(255), index=True)
    name_aliases: Mapped[dict | None] = mapped_column(JSONB)  # all names seen across sources
    country: Mapped[str | None] = mapped_column(String(3), index=True)  # ISO alpha-3
    website: Mapped[str | None] = mapped_column(String(500))
    verticals: Mapped[dict | None] = mapped_column(JSONB)  # ["pharma", "hpc", "ff"]
    # company_type: manufacturer, distributor, cmo, brand_owner, trader
    company_type: Mapped[str | None] = mapped_column(String(30))
    # tier: tier_1, tier_2, tier_3
    tier: Mapped[str | None] = mapped_column(String(10), index=True)
    # relationship_type: prospect (buys our molecules), competitor (makes similar), distributor (resells)
    relationship_type: Mapped[str | None] = mapped_column(String(30), default="prospect")
    employee_count_range: Mapped[str | None] = mapped_column(String(20))
    revenue_range: Mapped[str | None] = mapped_column(String(30))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    apollo_org_id: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[dict | None] = mapped_column(JSONB)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    is_existing_customer: Mapped[bool] = mapped_column(Boolean, default=False)
    promoted_to_sales_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sales_distributor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_distributor.id")
    )

    facilities: Mapped[list["MarketFacility"]] = relationship(back_populates="company")
    business_units: Mapped[list["MarketBusinessUnit"]] = relationship(back_populates="company")


class MarketFacility(Base, UUIDMixin, TimestampMixin):
    """Manufacturing site, plant, R&D center. ~15K-80K rows."""
    __tablename__ = "market_facility"

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_company.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    state_province: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(3), index=True)  # ISO alpha-3
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    # facility_type: manufacturing, r_and_d, warehouse, office, cmo_site
    facility_type: Mapped[str | None] = mapped_column(String(30))
    gmp_status: Mapped[str | None] = mapped_column(String(50))  # WHO-GMP, EU-GMP, FDA-inspected

    company: Mapped["MarketCompany"] = relationship(back_populates="facilities")
    licenses: Mapped[list["MarketLicense"]] = relationship(back_populates="facility")
    chemistry_edges: Mapped[list["MarketChemistryEdge"]] = relationship(back_populates="facility")


class MarketBusinessUnit(Base, UUIDMixin, TimestampMixin):
    """Inferred business division within a company. ~10K-50K rows."""
    __tablename__ = "market_business_unit"

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_company.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    # vertical: pharma, hpc, ff
    vertical: Mapped[str | None] = mapped_column(String(10))
    # inferred_from: apollo, linkedin_job, news, manual
    inferred_from: Mapped[str | None] = mapped_column(String(50))

    company: Mapped["MarketCompany"] = relationship(back_populates="business_units")


class MarketLicense(Base, UUIDMixin, TimestampMixin):
    """Regulatory registration for a facility. ~50K-200K rows."""
    __tablename__ = "market_license"

    facility_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_facility.id"), index=True
    )
    # license_type: fda_decrs, fda_dmf, ema_article57, edqm_cep, cdsco, who_gmp,
    #   ansm_bdpm, anvisa, mhra, nmpa, pmda, fssai, bis, cofepris, anmat, invima, fda_vcrp
    license_type: Mapped[str] = mapped_column(String(30), index=True)
    license_number: Mapped[str | None] = mapped_column(String(100))
    regulator_url: Mapped[str | None] = mapped_column(Text)
    issued_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    # status: active, expired, suspended
    status: Mapped[str | None] = mapped_column(String(30), default="active")
    raw_payload: Mapped[dict | None] = mapped_column(JSONB)

    facility: Mapped["MarketFacility"] = relationship(back_populates="licenses")


# ---------------------------------------------------------------------------
# Chemistry Usage + Evidence
# ---------------------------------------------------------------------------
class MarketChemistryEdge(Base, UUIDMixin, TimestampMixin):
    """Who uses what chemistry. The money table. ~50K-500K rows."""
    __tablename__ = "market_chemistry_edge"

    facility_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_facility.id"), index=True
    )
    molecule_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_chemistry_molecule.id"), index=True
    )
    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_chemistry_family.id"), index=True
    )
    # Optional brand link — for H&PC data where chemistry use is brand-attributable
    business_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_business_unit.id"), index=True
    )
    # confidence: confirmed, probable, possible
    confidence: Mapped[str] = mapped_column(String(20), index=True, default="possible")
    # usage_context: active_ingredient, excipient, flavoring_agent, fragrance, uv_filter
    usage_context: Mapped[str | None] = mapped_column(String(100))
    estimated_volume_kg: Mapped[Decimal | None] = mapped_column(Numeric)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    facility: Mapped["MarketFacility"] = relationship(back_populates="chemistry_edges")
    molecule: Mapped["MarketChemistryMolecule | None"] = relationship()
    family: Mapped["MarketChemistryFamily"] = relationship()
    evidence: Mapped[list["MarketEvidence"]] = relationship(back_populates="chemistry_edge")
    business_unit: Mapped["MarketBusinessUnit | None"] = relationship()


class MarketEvidence(Base, UUIDMixin, TimestampMixin):
    """Provenance trail: why we believe a facility uses a chemistry. ~200K-1M rows."""
    __tablename__ = "market_evidence"

    chemistry_edge_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_chemistry_edge.id"), index=True
    )
    # source_type: regulator_label, patent, job_posting, news_article,
    #   dmf_filing, cep_certificate, inci_disclosure
    source_type: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[str | None] = mapped_column(String(255))  # DailyMed SPL ID, patent #, etc.
    source_url: Mapped[str | None] = mapped_column(Text)
    excerpt: Mapped[str | None] = mapped_column(Text)  # relevant snippet proving chemistry usage
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extractor_version: Mapped[str | None] = mapped_column(String(20))

    chemistry_edge: Mapped["MarketChemistryEdge"] = relationship(back_populates="evidence")


# ---------------------------------------------------------------------------
# Rep Finder
# ---------------------------------------------------------------------------
class MarketRepCandidate(Base, UUIDMixin, TimestampMixin):
    """Potential RA/distributor rep found via Apollo + Apify."""
    __tablename__ = "market_rep_candidate"

    apollo_person_id: Mapped[str | None] = mapped_column(String(50))
    apify_lead_id: Mapped[str | None] = mapped_column(String(50))
    full_name: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    job_title: Mapped[str | None] = mapped_column(String(255))
    headline: Mapped[str | None] = mapped_column(String(500))
    company_name: Mapped[str | None] = mapped_column(String(255))
    company_domain: Mapped[str | None] = mapped_column(String(255))
    company_website: Mapped[str | None] = mapped_column(String(500))
    # seniority_level: director, vp, manager, owner, c_suite
    seniority_level: Mapped[str | None] = mapped_column(String(30))
    # functional_level: sales, operations, procurement
    functional_level: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    personal_email: Mapped[str | None] = mapped_column(String(255))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    mobile_number: Mapped[str | None] = mapped_column(String(50))
    city: Mapped[str | None] = mapped_column(String(100))
    state_province: Mapped[str | None] = mapped_column(String(100))
    country: Mapped[str | None] = mapped_column(String(3))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    vertical_fit: Mapped[dict | None] = mapped_column(JSONB)  # ["pharma", "hpc", "ff"]
    # source_type: distributor, manufacturer
    source_type: Mapped[str | None] = mapped_column(String(20))
    graduation_year: Mapped[int | None] = mapped_column(Integer)
    estimated_age: Mapped[int | None] = mapped_column(Integer)
    # retirement_tier: tier_1, tier_2, tier_3, active
    retirement_tier: Mapped[str | None] = mapped_column(String(10))
    contact_score: Mapped[int] = mapped_column(Integer, default=0)  # 0-15
    title_score: Mapped[int] = mapped_column(Integer, default=0)  # 0-15
    source_score: Mapped[int] = mapped_column(Integer, default=0)  # 0-10
    geo_score: Mapped[int] = mapped_column(Integer, default=0)  # 0-5
    retirement_bonus: Mapped[int] = mapped_column(Integer, default=0)  # 0-30
    final_score: Mapped[int] = mapped_column(Integer, default=0, index=True)  # max 75
    # status: new, contacted, interested, converted, rejected
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    converted_contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_contact.id")
    )
    found_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company_links: Mapped[list["MarketRepCompanyLink"]] = relationship(back_populates="rep")
    outreach_logs: Mapped[list["MarketRepOutreach"]] = relationship(back_populates="rep")


class MarketRepCompanyLink(Base, UUIDMixin, TimestampMixin):
    """Many-to-many: which reps cover which target companies (within 200mi)."""
    __tablename__ = "market_rep_company_link"

    rep_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_rep_candidate.id"), index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_company.id"), index=True
    )
    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_facility.id")
    )
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    match_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)

    rep: Mapped["MarketRepCandidate"] = relationship(back_populates="company_links")
    company: Mapped["MarketCompany"] = relationship()
    facility: Mapped["MarketFacility | None"] = relationship()


class MarketRepOutreach(Base, UUIDMixin, TimestampMixin):
    """Tracks recruitment touchpoints with a rep candidate."""
    __tablename__ = "market_rep_outreach"

    rep_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_rep_candidate.id"), index=True
    )
    # channel: email, linkedin, phone, whatsapp
    channel: Mapped[str] = mapped_column(String(20))
    # action: sequence_enrolled, linkedin_profile_opened, linkedin_connect_sent,
    #   linkedin_message_sent, replied, call_scheduled, note_added
    action: Mapped[str] = mapped_column(String(50))
    details: Mapped[str | None] = mapped_column(Text)
    performed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    performed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    rep: Mapped["MarketRepCandidate"] = relationship(back_populates="outreach_logs")


# ---------------------------------------------------------------------------
# Pipeline ETL Tracking
# ---------------------------------------------------------------------------
class MarketSourceRun(Base, UUIDMixin, TimestampMixin):
    """Tracks each source adapter run."""
    __tablename__ = "market_source_run"

    # source_type: fda_decrs, ema_article57, apollo_org, apollo_people, apify_leads, etc.
    source_type: Mapped[str] = mapped_column(String(50), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # status: running, completed, failed
    status: Mapped[str] = mapped_column(String(20), default="running")
    rows_fetched: Mapped[int] = mapped_column(Integer, default=0)
    rows_new: Mapped[int] = mapped_column(Integer, default=0)
    rows_updated: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)

    # Apify-specific tracking
    apify_run_id: Mapped[str | None] = mapped_column(String(50))
    apify_dataset_id: Mapped[str | None] = mapped_column(String(50))
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))  # actual cost from Apify
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))  # pre-run estimate
    leads_requested: Mapped[int | None] = mapped_column(Integer)  # fetch_count sent to Apify
    # Apollo-specific tracking
    apollo_pages_fetched: Mapped[int | None] = mapped_column(Integer)
    apollo_key_used: Mapped[str | None] = mapped_column(String(30))  # "people", "org", "companies"


class MarketCandidate(Base, UUIDMixin, TimestampMixin):
    """Pre-dedup staging row. Preserved indefinitely for re-resolution."""
    __tablename__ = "market_candidate"

    source_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_source_run.id"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(50), index=True)
    raw_name: Mapped[str | None] = mapped_column(String(500))
    raw_address: Mapped[str | None] = mapped_column(Text)
    raw_country: Mapped[str | None] = mapped_column(String(100))
    raw_payload: Mapped[dict | None] = mapped_column(JSONB)
    resolved_company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_company.id")
    )
    resolved_facility_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_facility.id")
    )
    # resolution_method: exact_name, fuzzy_90, domain_match, license_match, manual, unresolved
    resolution_method: Mapped[str | None] = mapped_column(String(30))
    resolution_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class MarketCoverageSnapshot(Base, UUIDMixin, TimestampMixin):
    """Nightly coverage progress per vertical x tier x country."""
    __tablename__ = "market_coverage_snapshot"

    snapshot_date: Mapped[date] = mapped_column(Date, index=True)
    # vertical: pharma, hpc, ff
    vertical: Mapped[str] = mapped_column(String(10))
    # tier: tier_1, tier_2, tier_3
    tier: Mapped[str] = mapped_column(String(10))
    country: Mapped[str] = mapped_column(String(3))
    companies_count: Mapped[int] = mapped_column(Integer, default=0)
    facilities_count: Mapped[int] = mapped_column(Integer, default=0)
    chemistry_edges_count: Mapped[int] = mapped_column(Integer, default=0)
    confirmed_edges_count: Mapped[int] = mapped_column(Integer, default=0)
    source_types_active: Mapped[dict | None] = mapped_column(JSONB)


# ---------------------------------------------------------------------------
# Cosmetic Product Staging
# ---------------------------------------------------------------------------
class MarketCosmeticProduct(Base, UUIDMixin, TimestampMixin):
    """Staging table for cosmetic product data from external sources."""
    __tablename__ = "market_cosmetic_product"

    # source_type: open_beauty_facts, inci_decoder, etc.
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(100))
    source_url: Mapped[str | None] = mapped_column(Text)
    product_name: Mapped[str | None] = mapped_column(String(500))
    brand: Mapped[str | None] = mapped_column(String(255))
    quantity: Mapped[str | None] = mapped_column(String(100))
    categories: Mapped[dict | None] = mapped_column(JSONB)
    categories_text: Mapped[str | None] = mapped_column(Text)
    labels: Mapped[dict | None] = mapped_column(JSONB)
    packaging: Mapped[str | None] = mapped_column(String(255))
    countries: Mapped[dict | None] = mapped_column(JSONB)
    manufacturing_places: Mapped[str | None] = mapped_column(Text)
    ingredients_text: Mapped[str | None] = mapped_column(Text)
    ingredients_parsed: Mapped[dict | None] = mapped_column(JSONB)
    ingredients_count: Mapped[int | None] = mapped_column(Integer)
    ingredients_tags: Mapped[dict | None] = mapped_column(JSONB)
    image_url: Mapped[str | None] = mapped_column(Text)
    image_ingredients_url: Mapped[str | None] = mapped_column(Text)
    completeness: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    data_quality_tags: Mapped[dict | None] = mapped_column(JSONB)
    ingredients_analysis_tags: Mapped[dict | None] = mapped_column(JSONB)
    matched_molecules: Mapped[dict | None] = mapped_column(JSONB)
    match_count: Mapped[int] = mapped_column(Integer, default=0)
    is_promoted: Mapped[bool] = mapped_column(Boolean, default=False)
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_company.id"), nullable=True
    )
    resolution_method: Mapped[str | None] = mapped_column(String(30))

    __table_args__ = (
        Index("ix_cosmetic_product_source", "source_type", "source_id", unique=True),
        Index("ix_cosmetic_product_brand", "brand"),
        Index("ix_cosmetic_product_match_count", "match_count"),
    )
