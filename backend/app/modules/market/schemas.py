import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Chemistry Taxonomy
# ---------------------------------------------------------------------------
class ChemistryMoleculeOut(BaseModel):
    id: uuid.UUID
    cas_number: str
    iupac_name: Optional[str] = None
    common_names: Optional[list[str]] = None
    molecular_formula: Optional[str] = None

    model_config = {"from_attributes": True}


class ChemistryFamilyOut(BaseModel):
    id: uuid.UUID
    name: str
    description: Optional[str] = None
    molecules: list[ChemistryMoleculeOut] = []

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Company
# ---------------------------------------------------------------------------
class CompanyCreate(BaseModel):
    name: str
    country: Optional[str] = None
    website: Optional[str] = None
    verticals: Optional[list[str]] = None
    company_type: Optional[str] = None
    tier: Optional[str] = None


class CompanyOut(BaseModel):
    id: uuid.UUID
    name: str
    country: Optional[str] = None
    website: Optional[str] = None
    verticals: Optional[list[str]] = None
    company_type: Optional[str] = None
    tier: Optional[str] = None
    employee_count_range: Optional[str] = None
    revenue_range: Optional[str] = None
    linkedin_url: Optional[str] = None
    description: Optional[str] = None
    logo_url: Optional[str] = None
    is_existing_customer: bool = False
    relationship_type: Optional[str] = None
    promoted_to_sales_at: Optional[datetime] = None
    facilities_count: int = 0
    chemistry_edges_count: int = 0
    best_confidence: Optional[str] = None
    primary_location: Optional[str] = None  # "City, Country" of first facility with city
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class CompanyDetail(CompanyOut):
    name_aliases: Optional[list[str]] = None
    tags: Optional[dict] = None
    sales_distributor_id: Optional[uuid.UUID] = None


# ---------------------------------------------------------------------------
# Facility
# ---------------------------------------------------------------------------
class FacilityOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    name: str
    city: Optional[str] = None
    state_province: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[Decimal] = None
    longitude: Optional[Decimal] = None
    facility_type: Optional[str] = None
    gmp_status: Optional[str] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# License
# ---------------------------------------------------------------------------
class LicenseOut(BaseModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    license_type: str
    license_number: Optional[str] = None
    regulator_url: Optional[str] = None
    issued_date: Optional[date] = None
    expiry_date: Optional[date] = None
    status: Optional[str] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Chemistry Edge + Evidence
# ---------------------------------------------------------------------------
class EvidenceOut(BaseModel):
    id: uuid.UUID
    source_type: str
    source_id: Optional[str] = None
    source_url: Optional[str] = None
    excerpt: Optional[str] = None
    extracted_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ChemistryEdgeOut(BaseModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    molecule_id: Optional[uuid.UUID] = None
    family_id: uuid.UUID
    confidence: str
    usage_context: Optional[str] = None
    family_name: Optional[str] = None
    molecule_cas: Optional[str] = None
    molecule_name: Optional[str] = None
    evidence: list[EvidenceOut] = []

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Rep Candidate
# ---------------------------------------------------------------------------
class RepCandidateOut(BaseModel):
    id: uuid.UUID
    full_name: str
    job_title: Optional[str] = None
    company_name: Optional[str] = None
    company_domain: Optional[str] = None
    email: Optional[str] = None
    personal_email: Optional[str] = None
    linkedin_url: Optional[str] = None
    mobile_number: Optional[str] = None
    city: Optional[str] = None
    state_province: Optional[str] = None
    country: Optional[str] = None
    seniority_level: Optional[str] = None
    retirement_tier: Optional[str] = None
    final_score: int = 0
    status: str = "new"
    companies_covered: int = 0

    model_config = {"from_attributes": True}


class RepCompanyLinkOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    company_name: Optional[str] = None
    company_country: Optional[str] = None
    distance_km: Optional[Decimal] = None
    match_score: Optional[Decimal] = None
    is_primary: bool = False

    model_config = {"from_attributes": True}


class RepOutreachOut(BaseModel):
    id: uuid.UUID
    channel: str
    action: str
    details: Optional[str] = None
    performed_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
class SourceRunOut(BaseModel):
    id: uuid.UUID
    source_type: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: str
    rows_fetched: int = 0
    rows_new: int = 0
    rows_updated: int = 0
    error_message: Optional[str] = None

    model_config = {"from_attributes": True}


class CoverageSnapshotOut(BaseModel):
    vertical: str
    tier: str
    country: str
    companies_count: int = 0
    facilities_count: int = 0
    chemistry_edges_count: int = 0
    confirmed_edges_count: int = 0

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Dashboard summary
# ---------------------------------------------------------------------------
class MarketDashboard(BaseModel):
    total_companies: int = 0
    total_facilities: int = 0
    total_chemistry_edges: int = 0
    total_confirmed_edges: int = 0
    coverage: list[CoverageSnapshotOut] = []
    recent_runs: list[SourceRunOut] = []


# ---------------------------------------------------------------------------
# Rep Finder -- Enhanced schemas (Phase 3)
# ---------------------------------------------------------------------------
class RepScoreBreakdown(BaseModel):
    contact_score: int = 0
    title_score: int = 0
    source_score: int = 0
    geo_score: int = 0
    retirement_bonus: int = 0
    final_score: int = 0
    qualified: bool = False
    score_breakdown: Optional[str] = None


class RepCandidateDetail(RepCandidateOut):
    """Extended rep detail with score breakdown and linked companies."""
    headline: Optional[str] = None
    company_website: Optional[str] = None
    functional_level: Optional[str] = None
    vertical_fit: Optional[list[str]] = None
    source_type: Optional[str] = None
    graduation_year: Optional[int] = None
    estimated_age: Optional[int] = None
    contact_score: int = 0
    title_score: int = 0
    source_score: int = 0
    geo_score: int = 0
    retirement_bonus: int = 0
    converted_contact_id: Optional[uuid.UUID] = None
    found_at: Optional[datetime] = None
    last_contacted_at: Optional[datetime] = None
    company_links: list[RepCompanyLinkOut] = []
    outreach_logs: list[RepOutreachOut] = []


class RepSearchFilters(BaseModel):
    """Supported filter parameters for rep search."""
    chemistry_family_id: Optional[uuid.UUID] = None
    vertical: Optional[str] = None
    country: Optional[str] = None
    radius_km: Optional[float] = None
    retirement_tier: Optional[str] = None
    min_score: Optional[int] = None
    status: Optional[str] = None
    search: Optional[str] = None


class RepIngestionResult(BaseModel):
    """Result of a rep batch ingestion."""
    total: int = 0
    excluded: int = 0
    duplicated: int = 0
    created: int = 0
    qualified: int = 0
    linked: int = 0


# ---------------------------------------------------------------------------
# Cost Tracking
# ---------------------------------------------------------------------------
class CostSummaryOut(BaseModel):
    monthly_spend_usd: float = 0
    monthly_budget_usd: float = 50.0
    budget_remaining_usd: float = 50.0
    runs_this_month: int = 0
    leads_enriched_this_month: int = 0
    month: str = ""


class SourceRunDetailOut(SourceRunOut):
    """Extended source run with cost fields."""
    apify_run_id: Optional[str] = None
    apify_dataset_id: Optional[str] = None
    cost_usd: Optional[float] = None
    estimated_cost_usd: Optional[float] = None
    leads_requested: Optional[int] = None
    apollo_pages_fetched: Optional[int] = None
    apollo_key_used: Optional[str] = None


# ---------------------------------------------------------------------------
# Pipeline Trigger Requests
# ---------------------------------------------------------------------------
class ApolloOrgSearchRequest(BaseModel):
    """Request body for triggering an Apollo org search."""
    industry_tag_ids: Optional[list[str]] = None
    keyword: Optional[str] = None
    locations: Optional[list[str]] = None
    employee_ranges: Optional[list[str]] = None
    max_results: int = 500
    key_name: str = "org"  # "org" or "companies"


class ApifyLeadsRequest(BaseModel):
    """Request body for triggering an Apify leads-finder run."""
    company_domains: Optional[list[str]] = None
    contact_job_titles: Optional[list[str]] = None
    seniority_levels: Optional[list[str]] = None
    contact_locations: Optional[list[str]] = None
    fetch_count: int = 100
    force_budget: bool = False


class ApifyLinkedInRequest(BaseModel):
    """Request body for triggering LinkedIn graduation year enrichment."""
    rep_ids: Optional[list[uuid.UUID]] = None
    max_profiles: int = 100
    force_budget: bool = False


class CostEstimateOut(BaseModel):
    """Pre-run cost estimate returned before confirming a paid run."""
    estimated_cost_usd: float
    monthly_spent_usd: float
    monthly_budget_usd: float
    would_exceed_budget: bool
    message: str


# ---------------------------------------------------------------------------
# Promotion
# ---------------------------------------------------------------------------
class PromoteRequest(BaseModel):
    company_ids: list[uuid.UUID]


class DismissRequest(BaseModel):
    company_ids: list[uuid.UUID]


class PromotionResult(BaseModel):
    success: bool
    company_id: str
    distributor_id: Optional[str] = None
    reason: str


class PromotionConfig(BaseModel):
    min_confidence: str = "probable"
    target_countries: Optional[list[str]] = None


# ---------------------------------------------------------------------------
# Rep Enrollment
# ---------------------------------------------------------------------------
class RepEnrollRequest(BaseModel):
    sequence_id: uuid.UUID


class BulkRepEnrollRequest(BaseModel):
    rep_ids: list[uuid.UUID]
    sequence_id: uuid.UUID


class RepEnrollResult(BaseModel):
    success: bool
    rep_id: str
    contact_id: Optional[str] = None
    enrollment_count: int = 0
    reason: str


# ---------------------------------------------------------------------------
# Rep Conversion
# ---------------------------------------------------------------------------
class RepConvertResult(BaseModel):
    success: bool
    rep_id: str
    contact_id: Optional[str] = None
    companies_transferred: int = 0
    reason: str


# ---------------------------------------------------------------------------
# Customer Matcher (for manual trigger endpoint)
# ---------------------------------------------------------------------------
class CustomerMatchResult(BaseModel):
    matched_by_domain: int = 0
    matched_by_name: int = 0
    total_flagged: int = 0
    contact_domains_count: int = 0
    contact_names_count: int = 0


# ---------------------------------------------------------------------------
# LinkedIn browser (Playwright)
# ---------------------------------------------------------------------------
class LinkedInNavigateRequest(BaseModel):
    linkedin_url: str
    rep_id: Optional[uuid.UUID] = None  # track which rep is being viewed


class LinkedInClickRequest(BaseModel):
    x: float
    y: float


class LinkedInTypeRequest(BaseModel):
    text: str


class LinkedInKeyRequest(BaseModel):
    key: str  # "Enter", "Tab", "Backspace", "Escape", etc.


class LinkedInScrollRequest(BaseModel):
    delta_y: float


class LinkedInSessionStatus(BaseModel):
    status: str  # not_started, starting, needs_login, logged_in, navigating, error
    current_url: str = ""
    error_message: str = ""
    current_rep_id: Optional[str] = None
