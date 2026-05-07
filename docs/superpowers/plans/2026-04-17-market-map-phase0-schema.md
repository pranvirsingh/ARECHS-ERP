# Market Map Phase 0: Schema + Module Scaffold

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the `market/` backend module with all 14 database tables, Alembic migration, chemistry seed data, basic CRUD services/endpoints, and frontend sidebar entry.

**Architecture:** New `backend/app/modules/market/` module following existing ARECHS patterns (Base + UUIDMixin + TimestampMixin, String columns for status values, APIRouter with `/api/market` prefix). No org_node_id on market tables (market map is company-wide). Chemistry taxonomy seeded from the 3 BU product lists in the spec.

**Tech Stack:** SQLAlchemy 2.0 async, Alembic, FastAPI, Pydantic v2, PostgreSQL 16

**Spec:** `docs/superpowers/specs/2026-04-17-market-map-design.md`

**Subsequent plans (written separately):**
- Phase 1: Source adapters (FDA, EMA, chemrep-finder ports)
- Phase 2: Apollo + Apify integration
- Phase 3: Rep finder + scoring + linkage
- Phase 4: Frontend screens
- Phase 5: Playwright LinkedIn sub-page
- Phase 6: Promotion + outreach wiring

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Create | `backend/app/modules/market/__init__.py` | Empty module init |
| Create | `backend/app/modules/market/models.py` | All 14 SQLAlchemy models |
| Create | `backend/app/modules/market/schemas.py` | Pydantic request/response schemas |
| Create | `backend/app/modules/market/services.py` | CRUD service classes |
| Create | `backend/app/modules/market/router.py` | HTTP endpoints |
| Create | `backend/app/modules/market/api.py` | Public inter-module interface |
| Create | `backend/seed_market_chemistry.py` | Seed chemistry families + molecules |
| Create | `backend/tests/test_market_models.py` | Model + service tests |
| Modify | `backend/app/core/models/__init__.py` | Register market models for Alembic |
| Modify | `backend/app/main.py` | Mount market router |
| Modify | `frontend/components/layout/Sidebar.tsx` | Add Market Map nav group |

---

### Task 1: Create module directory and models.py (chemistry taxonomy)

**Files:**
- Create: `backend/app/modules/market/__init__.py`
- Create: `backend/app/modules/market/models.py`

- [ ] **Step 1: Create module directory**

```bash
mkdir -p backend/app/modules/market
touch backend/app/modules/market/__init__.py
```

- [ ] **Step 2: Write chemistry taxonomy models**

Create `backend/app/modules/market/models.py`:

```python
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
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/__init__.py backend/app/modules/market/models.py
git commit -m "market: add module scaffold with chemistry taxonomy models"
```

---

### Task 2: Add core hierarchy models (company, facility, business_unit, license)

**Files:**
- Modify: `backend/app/modules/market/models.py`

- [ ] **Step 1: Add company, facility, business_unit, license models**

Append to `backend/app/modules/market/models.py`:

```python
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
    employee_count_range: Mapped[str | None] = mapped_column(String(20))
    revenue_range: Mapped[str | None] = mapped_column(String(30))
    linkedin_url: Mapped[str | None] = mapped_column(String(500))
    apollo_org_id: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[dict | None] = mapped_column(JSONB)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    is_existing_customer: Mapped[bool] = mapped_column(Boolean, default=False)
    promoted_to_sales_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/models.py
git commit -m "market: add company, facility, business_unit, license models"
```

---

### Task 3: Add chemistry edge + evidence models

**Files:**
- Modify: `backend/app/modules/market/models.py`

- [ ] **Step 1: Add chemistry edge and evidence models**

Append to `backend/app/modules/market/models.py`:

```python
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
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/models.py
git commit -m "market: add chemistry edge and evidence models"
```

---

### Task 4: Add rep finder models

**Files:**
- Modify: `backend/app/modules/market/models.py`

- [ ] **Step 1: Add rep candidate, rep-company link, rep outreach models**

Append to `backend/app/modules/market/models.py`:

```python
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
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/models.py
git commit -m "market: add rep candidate, company link, outreach models"
```

---

### Task 5: Add pipeline tables (source_run, candidate, coverage_snapshot)

**Files:**
- Modify: `backend/app/modules/market/models.py`

- [ ] **Step 1: Add pipeline tracking models**

Append to `backend/app/modules/market/models.py`:

```python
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
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/models.py
git commit -m "market: add pipeline tracking models (source_run, candidate, coverage_snapshot)"
```

---

### Task 6: Register models in core/__init__.py and mount router

**Files:**
- Modify: `backend/app/core/models/__init__.py`
- Modify: `backend/app/main.py`
- Create: `backend/app/modules/market/router.py`
- Create: `backend/app/modules/market/api.py`

- [ ] **Step 1: Register market models for Alembic**

Add to `backend/app/core/models/__init__.py` at the end of the existing imports:

```python
# Market Map models (imported for Alembic discovery)
from app.modules.market.models import (  # noqa: F401
    MarketChemistryFamily, MarketChemistryMolecule,
    MarketCompany, MarketFacility, MarketBusinessUnit, MarketLicense,
    MarketChemistryEdge, MarketEvidence,
    MarketRepCandidate, MarketRepCompanyLink, MarketRepOutreach,
    MarketSourceRun, MarketCandidate, MarketCoverageSnapshot,
)
```

- [ ] **Step 2: Create minimal router**

Create `backend/app/modules/market/router.py`:

```python
"""Market Map module HTTP endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user

router = APIRouter(prefix="/api/market", tags=["Market Map"])


@router.get("/health")
async def market_health():
    """Health check for market module."""
    return {"status": "ok", "module": "market"}
```

- [ ] **Step 3: Create minimal api.py**

Create `backend/app/modules/market/api.py`:

```python
"""Public interface for the Market Map module.

Other modules should import from here, never from models or services directly.
"""
```

- [ ] **Step 4: Mount router in main.py**

Add import near the other router imports in `backend/app/main.py`:

```python
from app.modules.market.router import router as market_router
```

Add `app.include_router(market_router)` near the other `include_router` calls.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/models/__init__.py backend/app/main.py
git add backend/app/modules/market/router.py backend/app/modules/market/api.py
git commit -m "market: register models for Alembic, mount router in main.py"
```

---

### Task 7: Generate Alembic migration

**Files:**
- Create: `backend/alembic/versions/<auto>_add_market_tables.py`

- [ ] **Step 1: Generate migration**

```bash
cd backend && PYTHONPATH=. alembic revision --autogenerate -m "add market map tables"
```

Expected: creates a migration file with `op.create_table()` for all 14 `market_*` tables.

- [ ] **Step 2: Review the generated migration**

Open the generated file, verify it contains:
- `market_chemistry_family`
- `market_chemistry_molecule`
- `market_company`
- `market_facility`
- `market_business_unit`
- `market_license`
- `market_chemistry_edge`
- `market_evidence`
- `market_rep_candidate`
- `market_rep_company_link`
- `market_rep_outreach`
- `market_source_run`
- `market_candidate`
- `market_coverage_snapshot`

All 14 tables. Check FK ordering is correct (families before molecules, companies before facilities, etc.).

- [ ] **Step 3: Run migration**

```bash
cd backend && PYTHONPATH=. alembic upgrade head
```

Expected: `INFO [alembic.runtime.migration] Running upgrade ... -> ..., add market map tables`

- [ ] **Step 4: Verify tables exist**

```bash
docker compose exec -T postgres psql -U arechs -d arechs -c "\dt market_*"
```

Expected: 14 tables listed.

- [ ] **Step 5: Commit**

```bash
git add backend/alembic/versions/
git commit -m "market: add Alembic migration for 14 market tables"
```

---

### Task 8: Seed chemistry families and molecules

**Files:**
- Create: `backend/seed_market_chemistry.py`

- [ ] **Step 1: Write the seed script**

Create `backend/seed_market_chemistry.py`:

```python
"""
Seed chemistry families and molecules for the market map.
Idempotent: skips if market_chemistry_family is non-empty.

Run: cd backend && python seed_market_chemistry.py
"""
import asyncio

from sqlalchemy import select
from app.core.database import async_session
from app.modules.market.models import MarketChemistryFamily, MarketChemistryMolecule


FAMILIES = [
    {
        "name": "Salicylates",
        "description": "Salicylic acid and its esters/salts",
        "molecules": [
            {"cas": "69-72-7", "iupac": "2-hydroxybenzoic acid", "names": ["salicylic acid"]},
            {"cas": "119-36-8", "iupac": "methyl 2-hydroxybenzoate", "names": ["methyl salicylate", "oil of wintergreen"]},
            {"cas": "118-58-1", "iupac": "benzyl 2-hydroxybenzoate", "names": ["benzyl salicylate"]},
            {"cas": "6064-83-1", "iupac": "hexyl 2-hydroxybenzoate", "names": ["hexyl salicylate"]},
            {"cas": "118-56-9", "iupac": "3,3,5-trimethylcyclohexyl 2-hydroxybenzoate", "names": ["homosalate", "HMS"]},
            {"cas": "118-60-5", "iupac": "2-ethylhexyl 2-hydroxybenzoate", "names": ["octisalate", "ethylhexyl salicylate"]},
            {"cas": "54-21-7", "iupac": "sodium 2-hydroxybenzoate", "names": ["sodium salicylate"]},
            {"cas": "50-78-2", "iupac": "2-acetoxybenzoic acid", "names": ["aspirin", "acetylsalicylic acid"]},
        ],
    },
    {
        "name": "UV Filters",
        "description": "Organic UV absorbers for sun care and personal care",
        "molecules": [
            {"cas": "5466-77-3", "iupac": "2-ethylhexyl (2E)-3-(4-methoxyphenyl)prop-2-enoate", "names": ["octyl methoxycinnamate", "OMC", "octinoxate"]},
            {"cas": "6197-30-4", "iupac": "2-ethylhexyl 2-cyano-3,3-diphenylacrylate", "names": ["octocrylene", "OCR"]},
            {"cas": "131-57-7", "iupac": "2-hydroxy-4-methoxybenzophenone", "names": ["oxybenzone", "benzophenone-3", "BP3"]},
            {"cas": "4065-45-6", "iupac": "5-benzoyl-4-hydroxy-2-methoxybenzenesulfonic acid", "names": ["sulisobenzone", "benzophenone-4", "BP4"]},
        ],
    },
    {
        "name": "Vitamin E Esters",
        "description": "Tocopherol esters used in pharma and cosmetics",
        "molecules": [
            {"cas": "7695-91-2", "iupac": "dl-alpha-tocopheryl acetate", "names": ["tocopheryl acetate", "vitamin E acetate"]},
            {"cas": "58-95-7", "iupac": "d-alpha-tocopheryl acetate", "names": ["d-alpha tocopheryl acetate"]},
        ],
    },
    {
        "name": "Vitamin A Esters",
        "description": "Retinol esters for pharma and cosmetics",
        "molecules": [
            {"cas": "127-47-9", "iupac": "retinyl acetate", "names": ["retinyl acetate", "vitamin A acetate"]},
            {"cas": "79-81-2", "iupac": "retinyl palmitate", "names": ["retinyl palmitate", "vitamin A palmitate"]},
        ],
    },
    {
        "name": "Acetates",
        "description": "Acetic acid esters and salts",
        "molecules": [
            {"cas": "64-19-7", "iupac": "acetic acid", "names": ["acetic acid", "glacial acetic acid"]},
            {"cas": "141-78-6", "iupac": "ethyl acetate", "names": ["ethyl acetate"]},
            {"cas": "127-09-3", "iupac": "sodium acetate", "names": ["sodium acetate"]},
            {"cas": "71-50-1", "iupac": "potassium acetate", "names": ["potassium acetate"]},
        ],
    },
    {
        "name": "Anti-Dandruff Actives",
        "description": "Actives for anti-dandruff and anti-fungal personal care",
        "molecules": [
            {"cas": "13463-41-7", "iupac": "bis(1-hydroxy-2(1H)-pyridinethionato)zinc", "names": ["zinc pyrithione", "ZPTO", "ZPT"]},
            {"cas": "68890-66-4", "iupac": "1-hydroxy-4-methyl-6-(2,4,4-trimethylpentyl)-2(1H)-pyridinone", "names": ["piroctone olamine"]},
        ],
    },
    {
        "name": "Fragrance Compounds",
        "description": "Aroma chemicals for flavor and fragrance",
        "molecules": [
            {"cas": "119-36-8", "iupac": "methyl 2-hydroxybenzoate", "names": ["methyl salicylate (fragrance grade)"]},
            {"cas": "100-52-7", "iupac": "benzaldehyde", "names": ["benzaldehyde"]},
        ],
    },
    {
        "name": "Pharma Intermediates",
        "description": "Active pharmaceutical intermediates",
        "molecules": [
            {"cas": "137-58-6", "iupac": "2-(diethylamino)-N-(2,6-dimethylphenyl)acetamide", "names": ["lidocaine"]},
            {"cas": "93-14-1", "iupac": "3-(2-methoxyphenoxy)-1,2-propanediol", "names": ["guaifenesin", "guaiphenesin"]},
            {"cas": "100-51-6", "iupac": "phenylmethanol", "names": ["benzyl alcohol"]},
        ],
    },
    {
        "name": "Polyquaternium",
        "description": "Conditioning polymers for personal care",
        "molecules": [
            {"cas": "26006-22-4", "iupac": "polyquaternium-7", "names": ["polyquaternium-7"]},
            {"cas": "26062-79-3", "iupac": "poly(diallyldimethylammonium chloride)", "names": ["polyDADMAC", "polyquaternium-6"]},
        ],
    },
]


async def seed():
    async with async_session() as db:
        # Idempotent check
        result = await db.execute(select(MarketChemistryFamily).limit(1))
        if result.scalar_one_or_none():
            print("Chemistry families already seeded. Skipping.")
            return

        print("Seeding chemistry families and molecules...")
        seen_cas = set()  # handle molecules appearing in multiple families

        for fam_data in FAMILIES:
            family = MarketChemistryFamily(
                name=fam_data["name"],
                description=fam_data["description"],
            )
            db.add(family)
            await db.flush()

            for mol_data in fam_data["molecules"]:
                cas = mol_data["cas"]
                if cas in seen_cas:
                    # Molecule already created under another family, skip duplicate
                    print(f"  Skipping duplicate CAS {cas} ({mol_data['names'][0]})")
                    continue
                seen_cas.add(cas)

                molecule = MarketChemistryMolecule(
                    family_id=family.id,
                    cas_number=cas,
                    iupac_name=mol_data["iupac"],
                    common_names=mol_data["names"],
                )
                db.add(molecule)

            print(f"  {fam_data['name']}: {len(fam_data['molecules'])} molecules")

        await db.commit()
        print(f"Done. Seeded {len(FAMILIES)} families.")


if __name__ == "__main__":
    asyncio.run(seed())
```

- [ ] **Step 2: Run the seed script**

```bash
cd backend && DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs python seed_market_chemistry.py
```

Expected: `Seeded 9 families.`

- [ ] **Step 3: Verify seed data**

```bash
docker compose exec -T postgres psql -U arechs -d arechs -c "SELECT name, (SELECT COUNT(*) FROM market_chemistry_molecule WHERE family_id = f.id) as molecules FROM market_chemistry_family f ORDER BY name;"
```

Expected: 9 rows with molecule counts.

- [ ] **Step 4: Commit**

```bash
git add backend/seed_market_chemistry.py
git commit -m "market: add chemistry family + molecule seed script"
```

---

### Task 9: Create Pydantic schemas

**Files:**
- Create: `backend/app/modules/market/schemas.py`

- [ ] **Step 1: Write schemas for all key entities**

Create `backend/app/modules/market/schemas.py`:

```python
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
    promoted_to_sales_at: Optional[datetime] = None
    facilities_count: int = 0
    chemistry_edges_count: int = 0
    best_confidence: Optional[str] = None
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
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/schemas.py
git commit -m "market: add Pydantic schemas for all market entities"
```

---

### Task 10: Create basic services

**Files:**
- Create: `backend/app/modules/market/services.py`

- [ ] **Step 1: Write CRUD services for core entities**

Create `backend/app/modules/market/services.py`:

```python
"""Market Map module services. Basic CRUD for market entities."""

import logging
import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.market.models import (
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketFacility,
    MarketLicense,
    MarketChemistryEdge,
    MarketEvidence,
    MarketRepCandidate,
    MarketRepCompanyLink,
    MarketRepOutreach,
    MarketSourceRun,
    MarketCoverageSnapshot,
)

logger = logging.getLogger(__name__)


class ChemistryService:
    """Read-only access to chemistry taxonomy."""

    @staticmethod
    async def list_families(db: AsyncSession) -> list[MarketChemistryFamily]:
        result = await db.execute(
            select(MarketChemistryFamily)
            .options(selectinload(MarketChemistryFamily.molecules))
            .order_by(MarketChemistryFamily.name)
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_family(db: AsyncSession, family_id: uuid.UUID) -> MarketChemistryFamily | None:
        result = await db.execute(
            select(MarketChemistryFamily)
            .where(MarketChemistryFamily.id == family_id)
            .options(selectinload(MarketChemistryFamily.molecules))
        )
        return result.scalar_one_or_none()


class CompanyService:
    """CRUD for market companies."""

    @staticmethod
    async def list_companies(
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
        vertical: Optional[str] = None,
        tier: Optional[str] = None,
        country: Optional[str] = None,
        search: Optional[str] = None,
        promoted: Optional[bool] = None,
    ) -> tuple[list[MarketCompany], int]:
        query = select(MarketCompany)

        if vertical:
            query = query.where(MarketCompany.verticals.contains([vertical]))
        if tier:
            query = query.where(MarketCompany.tier == tier)
        if country:
            query = query.where(MarketCompany.country == country)
        if search:
            query = query.where(MarketCompany.name.ilike(f"%{search}%"))
        if promoted is True:
            query = query.where(MarketCompany.promoted_to_sales_at.is_not(None))
        elif promoted is False:
            query = query.where(MarketCompany.promoted_to_sales_at.is_(None))

        count_q = select(func.count()).select_from(query.subquery())
        total = (await db.execute(count_q)).scalar() or 0

        query = query.order_by(MarketCompany.name)
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await db.execute(query)
        return list(result.scalars().all()), total

    @staticmethod
    async def get_company(db: AsyncSession, company_id: uuid.UUID) -> MarketCompany | None:
        result = await db.execute(
            select(MarketCompany)
            .where(MarketCompany.id == company_id)
            .options(
                selectinload(MarketCompany.facilities).selectinload(MarketFacility.licenses),
                selectinload(MarketCompany.facilities).selectinload(MarketFacility.chemistry_edges),
                selectinload(MarketCompany.business_units),
            )
        )
        return result.scalar_one_or_none()


class RepService:
    """CRUD for rep candidates."""

    @staticmethod
    async def list_reps(
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
        status: Optional[str] = None,
        min_score: Optional[int] = None,
        country: Optional[str] = None,
    ) -> tuple[list[MarketRepCandidate], int]:
        query = select(MarketRepCandidate)

        if status:
            query = query.where(MarketRepCandidate.status == status)
        if min_score is not None:
            query = query.where(MarketRepCandidate.final_score >= min_score)
        if country:
            query = query.where(MarketRepCandidate.country == country)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await db.execute(count_q)).scalar() or 0

        query = query.order_by(MarketRepCandidate.final_score.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await db.execute(query)
        return list(result.scalars().all()), total

    @staticmethod
    async def get_rep(db: AsyncSession, rep_id: uuid.UUID) -> MarketRepCandidate | None:
        result = await db.execute(
            select(MarketRepCandidate)
            .where(MarketRepCandidate.id == rep_id)
            .options(
                selectinload(MarketRepCandidate.company_links),
                selectinload(MarketRepCandidate.outreach_logs),
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def log_outreach(
        db: AsyncSession,
        rep_id: uuid.UUID,
        channel: str,
        action: str,
        details: str | None = None,
        performed_by: uuid.UUID | None = None,
    ) -> MarketRepOutreach:
        log = MarketRepOutreach(
            rep_id=rep_id,
            channel=channel,
            action=action,
            details=details,
            performed_by=performed_by,
        )
        db.add(log)
        await db.flush()
        return log


class PipelineService:
    """Source run tracking and coverage snapshots."""

    @staticmethod
    async def list_runs(
        db: AsyncSession, limit: int = 20
    ) -> list[MarketSourceRun]:
        result = await db.execute(
            select(MarketSourceRun)
            .order_by(MarketSourceRun.started_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_latest_coverage(db: AsyncSession) -> list[MarketCoverageSnapshot]:
        # Get most recent snapshot date
        latest_date = await db.execute(
            select(func.max(MarketCoverageSnapshot.snapshot_date))
        )
        max_date = latest_date.scalar()
        if not max_date:
            return []

        result = await db.execute(
            select(MarketCoverageSnapshot)
            .where(MarketCoverageSnapshot.snapshot_date == max_date)
            .order_by(
                MarketCoverageSnapshot.vertical,
                MarketCoverageSnapshot.tier,
                MarketCoverageSnapshot.country,
            )
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_dashboard_stats(db: AsyncSession) -> dict:
        companies = (await db.execute(select(func.count(MarketCompany.id)))).scalar() or 0
        facilities = (await db.execute(select(func.count(MarketFacility.id)))).scalar() or 0
        edges = (await db.execute(select(func.count(MarketChemistryEdge.id)))).scalar() or 0
        confirmed = (await db.execute(
            select(func.count(MarketChemistryEdge.id))
            .where(MarketChemistryEdge.confidence == "confirmed")
        )).scalar() or 0
        return {
            "total_companies": companies,
            "total_facilities": facilities,
            "total_chemistry_edges": edges,
            "total_confirmed_edges": confirmed,
        }
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services.py
git commit -m "market: add basic CRUD services for companies, reps, chemistry, pipeline"
```

---

### Task 11: Add router endpoints

**Files:**
- Modify: `backend/app/modules/market/router.py`

- [ ] **Step 1: Add all Phase 0 endpoints**

Replace `backend/app/modules/market/router.py` with:

```python
"""Market Map module HTTP endpoints."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.market.services import (
    ChemistryService, CompanyService, RepService, PipelineService,
)
from app.modules.market.schemas import (
    ChemistryFamilyOut, CompanyOut, CompanyDetail,
    RepCandidateOut, SourceRunOut, CoverageSnapshotOut, MarketDashboard,
)

router = APIRouter(prefix="/api/market", tags=["Market Map"])


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@router.get("/dashboard", response_model=MarketDashboard)
async def get_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    stats = await PipelineService.get_dashboard_stats(db)
    coverage = await PipelineService.get_latest_coverage(db)
    runs = await PipelineService.list_runs(db, limit=10)
    return MarketDashboard(
        **stats,
        coverage=[CoverageSnapshotOut.model_validate(c) for c in coverage],
        recent_runs=[SourceRunOut.model_validate(r) for r in runs],
    )


# ---------------------------------------------------------------------------
# Chemistry taxonomy
# ---------------------------------------------------------------------------
@router.get("/chemistry/families", response_model=list[ChemistryFamilyOut])
async def list_chemistry_families(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    families = await ChemistryService.list_families(db)
    return [ChemistryFamilyOut.model_validate(f) for f in families]


@router.get("/chemistry/families/{family_id}", response_model=ChemistryFamilyOut)
async def get_chemistry_family(
    family_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    family = await ChemistryService.get_family(db, family_id)
    if not family:
        raise HTTPException(status_code=404, detail="Chemistry family not found")
    return ChemistryFamilyOut.model_validate(family)


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
@router.get("/companies")
async def list_companies(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    vertical: Optional[str] = None,
    tier: Optional[str] = None,
    country: Optional[str] = None,
    search: Optional[str] = None,
    promoted: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    companies, total = await CompanyService.list_companies(
        db, page, page_size, vertical, tier, country, search, promoted
    )
    return {
        "items": [CompanyOut.model_validate(c) for c in companies],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/companies/{company_id}", response_model=CompanyDetail)
async def get_company(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    company = await CompanyService.get_company(db, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return CompanyDetail.model_validate(company)


# ---------------------------------------------------------------------------
# Reps
# ---------------------------------------------------------------------------
@router.get("/reps")
async def list_reps(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    status: Optional[str] = None,
    min_score: Optional[int] = None,
    country: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    reps, total = await RepService.list_reps(db, page, page_size, status, min_score, country)
    return {
        "items": [RepCandidateOut.model_validate(r) for r in reps],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/reps/{rep_id}", response_model=RepCandidateOut)
async def get_rep(
    rep_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    rep = await RepService.get_rep(db, rep_id)
    if not rep:
        raise HTTPException(status_code=404, detail="Rep not found")
    return RepCandidateOut.model_validate(rep)


@router.post("/reps/{rep_id}/outreach")
async def log_rep_outreach(
    rep_id: uuid.UUID,
    channel: str = Query(...),
    action: str = Query(...),
    details: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    log = await RepService.log_outreach(db, rep_id, channel, action, details, user.id)
    await db.commit()
    return {"id": str(log.id), "status": "logged"}


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
@router.get("/pipeline/runs", response_model=list[SourceRunOut])
async def list_pipeline_runs(
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    runs = await PipelineService.list_runs(db, limit)
    return [SourceRunOut.model_validate(r) for r in runs]


@router.get("/pipeline/coverage", response_model=list[CoverageSnapshotOut])
async def get_coverage(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    snapshots = await PipelineService.get_latest_coverage(db)
    return [CoverageSnapshotOut.model_validate(s) for s in snapshots]
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/router.py
git commit -m "market: add router endpoints for dashboard, companies, reps, chemistry, pipeline"
```

---

### Task 12: Add Market Map to frontend sidebar

**Files:**
- Modify: `frontend/components/layout/Sidebar.tsx`

- [ ] **Step 1: Add Market Map nav group**

In `frontend/components/layout/Sidebar.tsx`, add the `Map` icon to the import list (from `lucide-react`), then add this nav group to the `NAV_GROUPS` array. Place it after the "Sales & CRM" group and before "Admin":

```typescript
{
  label: "Market Intelligence",
  items: [
    {
      label: "Market Map",
      href: "/market",
      icon: Map,
      subItems: [
        { label: "Dashboard", href: "/market" },
        { label: "Companies", href: "/market/companies" },
        { label: "Chemistry", href: "/market/chemistry" },
        { label: "Promote", href: "/market/promote" },
        { label: "Rep Finder", href: "/market/reps" },
        { label: "Pipeline", href: "/market/pipeline" },
      ],
    },
  ],
},
```

- [ ] **Step 2: Commit**

```bash
git add "frontend/components/layout/Sidebar.tsx"
git commit -m "market: add Market Map nav group to frontend sidebar"
```

---

### Task 13: Write model tests

**Files:**
- Create: `backend/tests/test_market_models.py`

- [ ] **Step 1: Write tests for chemistry seed, company CRUD, rep scoring**

Create `backend/tests/test_market_models.py`:

```python
"""Tests for Market Map models and basic services."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketFacility,
    MarketChemistryEdge,
    MarketRepCandidate,
    MarketRepCompanyLink,
    MarketSourceRun,
)
from app.modules.market.services import ChemistryService, CompanyService, RepService


class TestChemistryModels:
    @pytest_asyncio.fixture
    async def salicylates(self, db: AsyncSession) -> MarketChemistryFamily:
        family = MarketChemistryFamily(name="Salicylates", description="Test family")
        db.add(family)
        await db.flush()
        mol = MarketChemistryMolecule(
            family_id=family.id,
            cas_number="119-36-8",
            iupac_name="methyl 2-hydroxybenzoate",
            common_names=["methyl salicylate"],
        )
        db.add(mol)
        await db.commit()
        return family

    async def test_family_has_molecules(self, db: AsyncSession, salicylates):
        families = await ChemistryService.list_families(db)
        assert len(families) >= 1
        fam = next(f for f in families if f.name == "Salicylates")
        assert len(fam.molecules) == 1
        assert fam.molecules[0].cas_number == "119-36-8"

    async def test_cas_number_unique(self, db: AsyncSession, salicylates):
        dup = MarketChemistryMolecule(
            family_id=salicylates.id,
            cas_number="119-36-8",
            common_names=["duplicate"],
        )
        db.add(dup)
        with pytest.raises(Exception):
            await db.flush()
        await db.rollback()


class TestCompanyModels:
    @pytest_asyncio.fixture
    async def test_company(self, db: AsyncSession) -> MarketCompany:
        company = MarketCompany(
            name="Test Pharma Ltd",
            country="IND",
            verticals=["pharma"],
            company_type="manufacturer",
            tier="tier_1",
        )
        db.add(company)
        await db.flush()

        facility = MarketFacility(
            company_id=company.id,
            name="Test Plant",
            city="Mumbai",
            country="IND",
            facility_type="manufacturing",
        )
        db.add(facility)
        await db.commit()
        return company

    async def test_list_companies(self, db: AsyncSession, test_company):
        companies, total = await CompanyService.list_companies(db)
        assert total >= 1
        assert any(c.name == "Test Pharma Ltd" for c in companies)

    async def test_filter_by_vertical(self, db: AsyncSession, test_company):
        companies, total = await CompanyService.list_companies(db, vertical="pharma")
        assert total >= 1
        companies_hpc, total_hpc = await CompanyService.list_companies(db, vertical="hpc")
        assert not any(c.name == "Test Pharma Ltd" for c in companies_hpc)

    async def test_get_company_detail(self, db: AsyncSession, test_company):
        company = await CompanyService.get_company(db, test_company.id)
        assert company is not None
        assert len(company.facilities) == 1
        assert company.facilities[0].name == "Test Plant"


class TestRepModels:
    @pytest_asyncio.fixture
    async def test_rep(self, db: AsyncSession) -> MarketRepCandidate:
        rep = MarketRepCandidate(
            full_name="John Martinez",
            first_name="John",
            last_name="Martinez",
            job_title="Territory Manager",
            company_name="ChemDistro Inc",
            email="john@chemdistro.com",
            linkedin_url="https://linkedin.com/in/johnm",
            country="USA",
            source_type="distributor",
            contact_score=15,
            title_score=10,
            source_score=10,
            geo_score=5,
            retirement_bonus=0,
            final_score=40,
            status="new",
        )
        db.add(rep)
        await db.commit()
        return rep

    async def test_list_reps(self, db: AsyncSession, test_rep):
        reps, total = await RepService.list_reps(db)
        assert total >= 1
        assert any(r.full_name == "John Martinez" for r in reps)

    async def test_filter_by_min_score(self, db: AsyncSession, test_rep):
        reps, total = await RepService.list_reps(db, min_score=40)
        assert total >= 1
        reps_high, total_high = await RepService.list_reps(db, min_score=75)
        assert not any(r.full_name == "John Martinez" for r in reps_high)

    async def test_log_outreach(self, db: AsyncSession, test_rep):
        log = await RepService.log_outreach(
            db, test_rep.id, "linkedin", "linkedin_profile_opened", "Viewed profile"
        )
        await db.commit()
        assert log.channel == "linkedin"
        assert log.action == "linkedin_profile_opened"

        rep = await RepService.get_rep(db, test_rep.id)
        assert len(rep.outreach_logs) == 1
```

- [ ] **Step 2: Run tests**

```bash
cd backend && pytest tests/test_market_models.py -v
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_market_models.py
git commit -m "market: add model and service tests"
```

---

### Task 14: Verify end-to-end

- [ ] **Step 1: Start the backend**

```bash
cd backend && DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs JWT_SECRET=dev uvicorn app.main:app --reload --port 8000
```

- [ ] **Step 2: Test health endpoint**

```bash
curl -s http://localhost:8000/api/market/health | python3 -m json.tool
```

Expected: `{"status": "ok", "module": "market"}`

- [ ] **Step 3: Login and test authenticated endpoints**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@rmc.in","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

curl -s http://localhost:8000/api/market/chemistry/families \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: JSON array of 9 chemistry families with their molecules.

```bash
curl -s http://localhost:8000/api/market/dashboard \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: `{"total_companies": 0, "total_facilities": 0, ...}` (empty but valid).

- [ ] **Step 4: Final commit (if any fixes needed)**

```bash
git add -A && git commit -m "market: Phase 0 complete - schema, services, endpoints, tests"
```
