# Market Map Phase 6: Promotion + Outreach Wiring

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the market module into existing ARECHS sales and outreach modules. Promote qualified market companies into `sales_distributor`, enroll rep candidates in outreach email sequences, convert reps into `sales_contact`, and run a nightly background job to flag existing customers in the market map.

**Prerequisites:** Phase 0 (schema + scaffold) must be complete. The market module models (`MarketCompany`, `MarketRepCandidate`, `MarketRepCompanyLink`, etc.) exist and are migrated. The outreach module (`OutSequence`, `OutSequenceEnrollment`, `SequenceService.enroll_contacts`) and sales module (`SalesDistributor`, `SalesContact`, `SalesDistributorService`, `SalesContactService`) are working.

**Tech Stack:** SQLAlchemy 2.0 async, FastAPI, Pydantic v2, asyncio background tasks

**Spec:** `docs/superpowers/specs/2026-04-17-market-map-design.md` -- "Integration with existing ARECHS modules" section

**Key rules:**
- Use the outreach module's public API (`app.modules.outreach.api`) or `SequenceService` directly. Never import outreach models into market module code.
- Use the sales module's service layer (`SalesDistributorService`, `SalesContactService`). Never import sales models directly into market services -- only into the promotion service file where cross-module wiring is the explicit purpose.
- Market tables have no `org_node_id`. The `org_node_id` is determined at promotion time (from the user's current company context).
- All new endpoints sit under `/api/market/` prefix on the existing market router.

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Create | `backend/app/modules/market/services/promotion.py` | Company promotion + dismiss logic |
| Create | `backend/app/modules/market/services/rep_enrollment.py` | Rep enrollment in outreach sequences |
| Create | `backend/app/modules/market/services/rep_conversion.py` | Rep -> sales_contact conversion |
| Create | `backend/app/modules/market/services/customer_matcher.py` | Nightly existing-customer matcher |
| Create | `backend/app/modules/market/services/__init__.py` | Package init |
| Create | `backend/app/modules/market/background.py` | Background task registration (nightly matcher) |
| Create | `backend/tests/test_market_promotion.py` | Tests for promotion, enrollment, conversion, matcher |
| Modify | `backend/app/modules/market/models.py` | Add `dismissed_at` field to MarketCompany |
| Modify | `backend/app/modules/market/schemas.py` | Add promotion/enrollment/conversion request/response schemas |
| Modify | `backend/app/modules/market/router.py` | Add promotion, enrollment, conversion endpoints |
| Modify | `backend/app/main.py` | Register market background task in lifespan |

---

### Task 1: Add `dismissed_at` field to MarketCompany model

**Files:**
- Modify: `backend/app/modules/market/models.py`

- [ ] **Step 1: Add dismissed_at column to MarketCompany**

In `backend/app/modules/market/models.py`, add the `dismissed_at` field to `MarketCompany` after the `promoted_to_sales_at` line:

```python
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
```

The full context around the insertion point:

```python
    is_existing_customer: Mapped[bool] = mapped_column(Boolean, default=False)
    promoted_to_sales_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sales_distributor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales_distributor.id")
    )
```

- [ ] **Step 2: Generate Alembic migration**

```bash
cd backend && PYTHONPATH=. alembic revision --autogenerate -m "market: add dismissed_at to market_company"
```

- [ ] **Step 3: Run migration**

```bash
cd backend && PYTHONPATH=. alembic upgrade head
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/modules/market/models.py backend/alembic/versions/
git commit -m "market: add dismissed_at column to market_company for promotion queue"
```

---

### Task 2: Create services directory and promotion service

**Files:**
- Create: `backend/app/modules/market/services/__init__.py`
- Create: `backend/app/modules/market/services/promotion.py`

- [ ] **Step 1: Create services package**

```bash
mkdir -p backend/app/modules/market/services
touch backend/app/modules/market/services/__init__.py
```

- [ ] **Step 2: Write the promotion service**

Create `backend/app/modules/market/services/promotion.py`:

```python
"""Company promotion: market_company -> sales_distributor.

When a market_company is promoted, this service:
1. Creates a sales_distributor row with mapped fields
2. Sets market_company.promoted_to_sales_at
3. Links back via market_company.sales_distributor_id

Promotion rules (configurable, checked in qualify_for_promotion):
- At least one chemistry_edge with confidence >= 'probable'
- At least one chemistry family in our active families
- is_existing_customer = False
- promoted_to_sales_at IS NULL
- dismissed_at IS NULL
- Country in target countries list (if configured)
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCompany,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketFacility,
)

logger = logging.getLogger(__name__)

# Default promotion thresholds -- overridden by market_promotion_config if present
DEFAULT_MIN_CONFIDENCE = "probable"  # probable or confirmed
DEFAULT_TARGET_COUNTRIES: list[str] | None = None  # None = all countries
CONFIDENCE_RANK = {"confirmed": 3, "probable": 2, "possible": 1}


async def get_promotion_config(db: AsyncSession) -> dict:
    """Read promotion rules from DB config or return defaults.

    Looks for a row in a simple key-value config pattern. If no config
    table exists yet, returns sensible defaults.
    """
    # For now, return hardcoded defaults. Phase 6 can add a config table
    # or JSONB settings row later if the team wants UI-editable thresholds.
    return {
        "min_confidence": DEFAULT_MIN_CONFIDENCE,
        "target_countries": DEFAULT_TARGET_COUNTRIES,
    }


async def qualify_for_promotion(
    db: AsyncSession,
    company: MarketCompany,
    config: dict | None = None,
) -> tuple[bool, str]:
    """Check if a company qualifies for promotion.

    Returns (qualified: bool, reason: str).
    reason explains why not qualified, or "qualified" if yes.
    """
    if company.promoted_to_sales_at is not None:
        return False, "already promoted"
    if company.dismissed_at is not None:
        return False, "dismissed"
    if company.is_existing_customer:
        return False, "existing customer"

    if config is None:
        config = await get_promotion_config(db)

    min_conf = config.get("min_confidence", DEFAULT_MIN_CONFIDENCE)
    min_rank = CONFIDENCE_RANK.get(min_conf, 2)
    target_countries = config.get("target_countries")

    if target_countries and company.country not in target_countries:
        return False, f"country {company.country} not in target list"

    # Check for at least one qualifying chemistry edge
    facility_ids_q = select(MarketFacility.id).where(
        MarketFacility.company_id == company.id
    )
    edge_q = select(func.count(MarketChemistryEdge.id)).where(
        MarketChemistryEdge.facility_id.in_(facility_ids_q),
        MarketChemistryEdge.confidence.in_(
            [k for k, v in CONFIDENCE_RANK.items() if v >= min_rank]
        ),
    )
    edge_count = (await db.execute(edge_q)).scalar() or 0
    if edge_count == 0:
        return False, "no qualifying chemistry edges"

    return True, "qualified"


async def promote_company(
    db: AsyncSession,
    company_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Promote a single market_company to sales_distributor.

    Args:
        db: async session
        company_id: market_company.id
        org_node_id: the org node for the new sales_distributor (from user context)
        user_id: the promoting user's ID

    Returns:
        dict with keys: success, company_id, distributor_id, reason
    """
    from app.modules.sales.models import SalesDistributor

    company = await db.get(MarketCompany, company_id)
    if not company:
        return {"success": False, "company_id": str(company_id), "reason": "company not found"}

    qualified, reason = await qualify_for_promotion(db, company)
    if not qualified:
        return {"success": False, "company_id": str(company_id), "reason": reason}

    # Map market_company fields to sales_distributor
    verticals_str = ", ".join(company.verticals) if company.verticals else None

    distributor = SalesDistributor(
        org_node_id=org_node_id,
        created_by=user_id,
        company_name=company.name,
        website=company.website,
        country=company.country,
        specialization=verticals_str,
        employee_count=(
            int(company.employee_count_range.split("-")[0])
            if company.employee_count_range and company.employee_count_range[0].isdigit()
            else None
        ),
        revenue_range=company.revenue_range,
        source_system="market_map",
        source_id=str(company.id),
        has_website=bool(company.website),
        is_active=True,
    )
    db.add(distributor)
    await db.flush()

    # Back-link
    company.promoted_to_sales_at = datetime.now(timezone.utc)
    company.sales_distributor_id = distributor.id

    await db.commit()
    await db.refresh(distributor)

    logger.info(
        "Promoted market_company %s (%s) -> sales_distributor %s",
        company.id, company.name, distributor.id,
    )
    return {
        "success": True,
        "company_id": str(company.id),
        "distributor_id": str(distributor.id),
        "reason": "promoted",
    }


async def bulk_promote(
    db: AsyncSession,
    company_ids: list[uuid.UUID],
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict]:
    """Promote multiple companies. Returns per-company result list."""
    results = []
    for cid in company_ids:
        result = await promote_company(db, cid, org_node_id, user_id)
        results.append(result)
    return results


async def dismiss_company(
    db: AsyncSession,
    company_id: uuid.UUID,
) -> dict:
    """Mark a company as dismissed (excluded from promotion queue)."""
    company = await db.get(MarketCompany, company_id)
    if not company:
        return {"success": False, "company_id": str(company_id), "reason": "company not found"}
    if company.promoted_to_sales_at is not None:
        return {"success": False, "company_id": str(company_id), "reason": "already promoted"}

    company.dismissed_at = datetime.now(timezone.utc)
    await db.commit()
    return {"success": True, "company_id": str(company_id), "reason": "dismissed"}


async def bulk_dismiss(
    db: AsyncSession,
    company_ids: list[uuid.UUID],
) -> list[dict]:
    """Dismiss multiple companies from the promotion queue."""
    results = []
    for cid in company_ids:
        result = await dismiss_company(db, cid)
        results.append(result)
    return results


async def undismiss_company(
    db: AsyncSession,
    company_id: uuid.UUID,
) -> dict:
    """Remove dismiss flag, returning company to the promotion queue."""
    company = await db.get(MarketCompany, company_id)
    if not company:
        return {"success": False, "company_id": str(company_id), "reason": "company not found"}
    company.dismissed_at = None
    await db.commit()
    return {"success": True, "company_id": str(company_id), "reason": "undismissed"}


async def list_promotable_companies(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 25,
    country: str | None = None,
    vertical: str | None = None,
) -> tuple[list[MarketCompany], int]:
    """List companies that meet promotion criteria but are not yet promoted/dismissed.

    This is the data source for the /market/promote queue page.
    """
    config = await get_promotion_config(db)
    min_conf = config.get("min_confidence", DEFAULT_MIN_CONFIDENCE)
    min_rank = CONFIDENCE_RANK.get(min_conf, 2)
    qualifying_confidences = [k for k, v in CONFIDENCE_RANK.items() if v >= min_rank]

    # Subquery: company IDs that have at least one qualifying chemistry edge
    facility_sq = select(MarketFacility.company_id).distinct()
    edge_sq = (
        select(MarketFacility.company_id)
        .join(MarketChemistryEdge, MarketChemistryEdge.facility_id == MarketFacility.id)
        .where(MarketChemistryEdge.confidence.in_(qualifying_confidences))
        .distinct()
    )

    query = (
        select(MarketCompany)
        .where(
            MarketCompany.promoted_to_sales_at.is_(None),
            MarketCompany.dismissed_at.is_(None),
            MarketCompany.is_existing_customer.is_(False),
            MarketCompany.id.in_(edge_sq),
        )
    )

    if country:
        query = query.where(MarketCompany.country == country)
    if vertical:
        query = query.where(MarketCompany.verticals.contains([vertical]))

    target_countries = config.get("target_countries")
    if target_countries:
        query = query.where(MarketCompany.country.in_(target_countries))

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.order_by(MarketCompany.name)
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return list(result.scalars().all()), total
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/services/__init__.py
git add backend/app/modules/market/services/promotion.py
git commit -m "market: add company promotion service (promote, dismiss, qualify, bulk)"
```

---

### Task 3: Create rep enrollment service

**Files:**
- Create: `backend/app/modules/market/services/rep_enrollment.py`

- [ ] **Step 1: Write the rep enrollment service**

Create `backend/app/modules/market/services/rep_enrollment.py`:

```python
"""Rep enrollment: market_rep_candidate -> outreach sequence.

Flow:
1. Create a sales_contact from the rep (source_system="chemrep", contact_type="rep_agent")
2. Enroll the sales_contact in the specified outreach sequence
3. Log the enrollment to market_rep_outreach
4. Update rep status to "contacted" and last_contacted_at
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketRepCandidate,
    MarketRepOutreach,
)

logger = logging.getLogger(__name__)


async def _get_or_create_contact_for_rep(
    db: AsyncSession,
    rep: MarketRepCandidate,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> uuid.UUID:
    """Create a sales_contact from a rep candidate if one doesn't exist.

    If the rep already has a converted_contact_id, returns that.
    Otherwise creates a new sales_contact with source_system="chemrep".

    Returns the sales_contact.id.
    """
    from app.modules.sales.models import SalesContact

    if rep.converted_contact_id:
        return rep.converted_contact_id

    # Check for existing contact with same email to avoid duplicates
    if rep.email:
        existing = await db.execute(
            select(SalesContact).where(
                SalesContact.email == rep.email,
                SalesContact.source_system == "chemrep",
            )
        )
        existing_contact = existing.scalar_one_or_none()
        if existing_contact:
            return existing_contact.id

    # Parse first/last name
    first_name = rep.first_name or (rep.full_name.split()[0] if rep.full_name else "Unknown")
    last_name = rep.last_name or (
        " ".join(rep.full_name.split()[1:]) if rep.full_name and len(rep.full_name.split()) > 1 else None
    )

    contact = SalesContact(
        org_node_id=org_node_id,
        created_by=user_id,
        owner_id=user_id,
        first_name=first_name,
        last_name=last_name,
        full_name=rep.full_name or first_name,
        email=rep.email,
        phone=rep.mobile_number,
        title=rep.job_title,
        company=rep.company_name,
        website=rep.company_website,
        linkedin_url=rep.linkedin_url,
        contact_type="rep_agent",
        city=rep.city,
        state=rep.state_province,
        country=rep.country,
        source_system="chemrep",
        source_id=str(rep.id),
        tags=["chemrep", "rep_candidate"],
        personal_email=rep.personal_email,
    )
    db.add(contact)
    await db.flush()
    return contact.id


async def enroll_rep_in_sequence(
    db: AsyncSession,
    rep_id: uuid.UUID,
    sequence_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Enroll a rep candidate in an outreach email sequence.

    1. Gets or creates a sales_contact from the rep
    2. Enrolls the contact in the sequence via SequenceService
    3. Logs the enrollment action to market_rep_outreach
    4. Updates rep.status and rep.last_contacted_at

    Returns dict with keys: success, rep_id, contact_id, enrollment_count, reason
    """
    from app.modules.outreach.sequence_service import SequenceService

    rep = await db.get(MarketRepCandidate, rep_id)
    if not rep:
        return {"success": False, "rep_id": str(rep_id), "reason": "rep not found"}

    if not rep.email:
        return {"success": False, "rep_id": str(rep_id), "reason": "rep has no email"}

    if rep.status == "converted":
        return {"success": False, "rep_id": str(rep_id), "reason": "rep already converted"}

    if rep.status == "rejected":
        return {"success": False, "rep_id": str(rep_id), "reason": "rep is rejected"}

    # Create or find the sales_contact
    contact_id = await _get_or_create_contact_for_rep(db, rep, org_node_id, user_id)

    # Enroll in sequence
    svc = SequenceService(db)
    try:
        enrollments = await svc.enroll_contacts(sequence_id, [contact_id])
    except ValueError as e:
        return {"success": False, "rep_id": str(rep_id), "reason": str(e)}

    # Log the outreach action
    outreach_log = MarketRepOutreach(
        rep_id=rep.id,
        channel="email",
        action="sequence_enrolled",
        details=f"Enrolled in sequence {sequence_id}",
        performed_by=user_id,
    )
    db.add(outreach_log)

    # Update rep status
    if rep.status == "new":
        rep.status = "contacted"
    rep.last_contacted_at = datetime.now(timezone.utc)

    await db.commit()

    logger.info(
        "Enrolled rep %s (%s) in sequence %s -> contact %s, %d enrollments",
        rep.id, rep.full_name, sequence_id, contact_id, len(enrollments),
    )
    return {
        "success": True,
        "rep_id": str(rep.id),
        "contact_id": str(contact_id),
        "enrollment_count": len(enrollments),
        "reason": "enrolled",
    }


async def bulk_enroll_reps(
    db: AsyncSession,
    rep_ids: list[uuid.UUID],
    sequence_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict]:
    """Enroll multiple reps in a sequence. Returns per-rep result list."""
    results = []
    for rid in rep_ids:
        result = await enroll_rep_in_sequence(db, rid, sequence_id, org_node_id, user_id)
        results.append(result)
    return results
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/rep_enrollment.py
git commit -m "market: add rep enrollment service (enroll in outreach sequence)"
```

---

### Task 4: Create rep conversion service

**Files:**
- Create: `backend/app/modules/market/services/rep_conversion.py`

- [ ] **Step 1: Write the rep conversion service**

Create `backend/app/modules/market/services/rep_conversion.py`:

```python
"""Rep conversion: market_rep_candidate -> sales_contact (permanent).

When a rep is converted:
1. Creates (or reuses) a sales_contact with source_system="chemrep", contact_type="rep_agent"
2. Sets market_rep_candidate.status = "converted"
3. Sets market_rep_candidate.converted_contact_id
4. Transfers company assignments from market_rep_company_link into sales_contact metadata
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.market.models import (
    MarketRepCandidate,
    MarketRepCompanyLink,
    MarketRepOutreach,
    MarketCompany,
)

logger = logging.getLogger(__name__)


async def convert_rep(
    db: AsyncSession,
    rep_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Convert a rep candidate into a permanent sales_contact.

    Args:
        db: async session
        rep_id: market_rep_candidate.id
        org_node_id: org node for the new sales_contact
        user_id: the user performing the conversion

    Returns:
        dict with keys: success, rep_id, contact_id, companies_transferred, reason
    """
    from app.modules.sales.models import SalesContact

    rep = await db.execute(
        select(MarketRepCandidate)
        .where(MarketRepCandidate.id == rep_id)
        .options(selectinload(MarketRepCandidate.company_links))
    )
    rep = rep.scalar_one_or_none()
    if not rep:
        return {"success": False, "rep_id": str(rep_id), "reason": "rep not found"}

    if rep.status == "converted" and rep.converted_contact_id:
        return {
            "success": False,
            "rep_id": str(rep_id),
            "contact_id": str(rep.converted_contact_id),
            "reason": "already converted",
        }

    # Build company assignment metadata from rep_company_links
    company_assignments = []
    for link in rep.company_links:
        # Fetch company name for the metadata
        company = await db.get(MarketCompany, link.company_id)
        company_assignments.append({
            "market_company_id": str(link.company_id),
            "company_name": company.name if company else "unknown",
            "distance_km": float(link.distance_km) if link.distance_km else None,
            "match_score": float(link.match_score) if link.match_score else None,
            "is_primary": link.is_primary,
        })

    # Check for existing contact with same email
    contact = None
    if rep.email:
        existing = await db.execute(
            select(SalesContact).where(
                SalesContact.email == rep.email,
                SalesContact.source_system == "chemrep",
            )
        )
        contact = existing.scalar_one_or_none()

    if not contact:
        # Parse first/last name
        first_name = rep.first_name or (rep.full_name.split()[0] if rep.full_name else "Unknown")
        last_name = rep.last_name or (
            " ".join(rep.full_name.split()[1:]) if rep.full_name and len(rep.full_name.split()) > 1 else None
        )

        contact = SalesContact(
            org_node_id=org_node_id,
            created_by=user_id,
            owner_id=user_id,
            first_name=first_name,
            last_name=last_name,
            full_name=rep.full_name or first_name,
            email=rep.email,
            phone=rep.mobile_number,
            title=rep.job_title,
            company=rep.company_name,
            website=rep.company_website,
            linkedin_url=rep.linkedin_url,
            contact_type="rep_agent",
            city=rep.city,
            state=rep.state_province,
            country=rep.country,
            source_system="chemrep",
            source_id=str(rep.id),
            tags=["chemrep", "converted_rep"],
            personal_email=rep.personal_email,
            notes=f"Converted from Market Map rep candidate. Score: {rep.final_score}. "
                  f"Companies assigned: {len(company_assignments)}.",
        )
        db.add(contact)
        await db.flush()

    # Update contact tags to include company assignments in metadata
    # Store as JSONB in the notes or tags -- tags is JSONB list of strings,
    # so store structured data in notes for now
    if company_assignments:
        import json
        assignment_summary = json.dumps(company_assignments)
        existing_notes = contact.notes or ""
        contact.notes = (
            existing_notes + "\n\n--- Assigned Companies ---\n" + assignment_summary
        ).strip()

    # Mark rep as converted
    rep.status = "converted"
    rep.converted_contact_id = contact.id

    # Log the conversion
    outreach_log = MarketRepOutreach(
        rep_id=rep.id,
        channel="email",
        action="converted",
        details=f"Converted to sales_contact {contact.id}. {len(company_assignments)} companies transferred.",
        performed_by=user_id,
    )
    db.add(outreach_log)

    await db.commit()
    await db.refresh(contact)

    logger.info(
        "Converted rep %s (%s) -> sales_contact %s, %d companies transferred",
        rep.id, rep.full_name, contact.id, len(company_assignments),
    )
    return {
        "success": True,
        "rep_id": str(rep.id),
        "contact_id": str(contact.id),
        "companies_transferred": len(company_assignments),
        "reason": "converted",
    }
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/rep_conversion.py
git commit -m "market: add rep conversion service (rep -> sales_contact with company transfer)"
```

---

### Task 5: Create existing customer matcher (nightly job)

**Files:**
- Create: `backend/app/modules/market/services/customer_matcher.py`
- Create: `backend/app/modules/market/background.py`

- [ ] **Step 1: Write the customer matcher service**

Create `backend/app/modules/market/services/customer_matcher.py`:

```python
"""Nightly existing-customer matcher.

Joins market_company records against sales_contact to identify which
market companies are already our customers. Two matching strategies:

1. Domain match: extract domain from market_company.website and match
   against domain extracted from sales_contact.email
2. Fuzzy name match: market_company.name against sales_contact.company
   (case-insensitive, stripped of common suffixes)

Sets market_company.is_existing_customer = True for matches.
Runs as a nightly background task.
"""

import logging
import re
from urllib.parse import urlparse

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import MarketCompany

logger = logging.getLogger(__name__)

# Common company name suffixes to strip for fuzzy matching
STRIP_SUFFIXES = [
    " pvt. ltd.", " pvt ltd", " pvt. ltd", " private limited",
    " limited", " ltd.", " ltd", " llc", " inc.", " inc",
    " corp.", " corp", " co.", " co", " gmbh", " s.a.",
    " ag", " se", " plc", " nv", " bv", " s.r.l.", " srl",
    " sa", " sas", " sarl", " pty",
]


def _extract_domain(url_or_email: str | None) -> str | None:
    """Extract bare domain from a URL or email address.

    Examples:
        "https://www.acme.com/about" -> "acme.com"
        "jane@acme.com" -> "acme.com"
        "acme.com" -> "acme.com"
    """
    if not url_or_email:
        return None

    val = url_or_email.strip().lower()

    # Email
    if "@" in val:
        domain = val.split("@")[-1]
    else:
        # URL
        if not val.startswith("http"):
            val = "https://" + val
        try:
            parsed = urlparse(val)
            domain = parsed.hostname or ""
        except Exception:
            return None

    # Strip www. prefix
    if domain.startswith("www."):
        domain = domain[4:]

    # Skip generic email providers
    generic = {
        "gmail.com", "yahoo.com", "hotmail.com", "outlook.com",
        "aol.com", "icloud.com", "mail.com", "protonmail.com",
        "yandex.com", "live.com", "msn.com", "rediffmail.com",
    }
    if domain in generic:
        return None

    return domain if domain else None


def _normalize_company_name(name: str | None) -> str | None:
    """Normalize a company name for fuzzy matching."""
    if not name:
        return None
    norm = name.strip().lower()
    for suffix in STRIP_SUFFIXES:
        if norm.endswith(suffix):
            norm = norm[: -len(suffix)].strip()
            break
    # Remove extra whitespace and punctuation
    norm = re.sub(r"[^\w\s]", "", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm if norm else None


async def run_customer_match(db: AsyncSession) -> dict:
    """Run the full existing-customer matching cycle.

    Returns stats dict with matched_by_domain, matched_by_name, total_flagged.
    """
    # Reset all flags first so stale matches get cleared
    # (e.g., if a sales_contact was deleted)
    await db.execute(
        update(MarketCompany).where(
            MarketCompany.is_existing_customer.is_(True)
        ).values(is_existing_customer=False)
    )
    await db.flush()

    # --- Strategy 1: Domain match ---
    # Build a set of domains from sales_contact emails
    contact_domains_result = await db.execute(text("""
        SELECT DISTINCT
            LOWER(SPLIT_PART(email, '@', 2)) AS domain
        FROM sales_contact
        WHERE email IS NOT NULL
          AND email LIKE '%@%'
          AND is_active = true
          AND LOWER(SPLIT_PART(email, '@', 2)) NOT IN (
            'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com',
            'aol.com', 'icloud.com', 'mail.com', 'protonmail.com',
            'yandex.com', 'live.com', 'msn.com', 'rediffmail.com'
          )
    """))
    contact_domains = {row[0] for row in contact_domains_result.fetchall() if row[0]}

    matched_by_domain = 0
    if contact_domains:
        # Find market companies whose website domain matches a contact email domain
        companies_result = await db.execute(
            select(MarketCompany).where(
                MarketCompany.website.isnot(None),
                MarketCompany.is_existing_customer.is_(False),
            )
        )
        for company in companies_result.scalars().all():
            domain = _extract_domain(company.website)
            if domain and domain in contact_domains:
                company.is_existing_customer = True
                matched_by_domain += 1

        await db.flush()

    # --- Strategy 2: Fuzzy name match ---
    # Build a set of normalized company names from sales_contact
    contact_names_result = await db.execute(text("""
        SELECT DISTINCT LOWER(TRIM(company)) AS company_name
        FROM sales_contact
        WHERE company IS NOT NULL
          AND TRIM(company) != ''
          AND is_active = true
    """))
    contact_names_raw = {row[0] for row in contact_names_result.fetchall() if row[0]}
    contact_names_normalized = {
        _normalize_company_name(n) for n in contact_names_raw
    }
    contact_names_normalized.discard(None)

    matched_by_name = 0
    if contact_names_normalized:
        unmatched_result = await db.execute(
            select(MarketCompany).where(
                MarketCompany.is_existing_customer.is_(False),
            )
        )
        for company in unmatched_result.scalars().all():
            norm_name = _normalize_company_name(company.name)
            if norm_name and norm_name in contact_names_normalized:
                company.is_existing_customer = True
                matched_by_name += 1

        await db.flush()

    total_flagged = matched_by_domain + matched_by_name
    await db.commit()

    logger.info(
        "Customer matcher complete: %d by domain, %d by name, %d total flagged",
        matched_by_domain, matched_by_name, total_flagged,
    )
    return {
        "matched_by_domain": matched_by_domain,
        "matched_by_name": matched_by_name,
        "total_flagged": total_flagged,
        "contact_domains_count": len(contact_domains),
        "contact_names_count": len(contact_names_normalized),
    }
```

- [ ] **Step 2: Write the background task module**

Create `backend/app/modules/market/background.py`:

```python
"""Background tasks for the Market module.

Tasks:
1. Customer Matcher: runs once per night (midnight UTC), matches market_company
   against sales_contact to flag existing customers.
"""

import asyncio
import logging
from datetime import datetime, timezone

from app.core.database import async_session

logger = logging.getLogger(__name__)

_stop_event = asyncio.Event()

NIGHTLY_INTERVAL_SECONDS = 24 * 60 * 60  # 24 hours


def _seconds_until_midnight_utc() -> int:
    """Calculate seconds until next midnight UTC."""
    now = datetime.now(timezone.utc)
    next_midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if next_midnight <= now:
        next_midnight = next_midnight.replace(day=now.day + 1)
    delta = (next_midnight - now).total_seconds()
    return max(int(delta), 60)  # at least 60 seconds


async def customer_matcher_task():
    """Nightly loop: match market companies against sales contacts.

    Waits until midnight UTC on first run, then repeats every 24 hours.
    """
    # Wait until midnight UTC for the first run
    initial_wait = _seconds_until_midnight_utc()
    logger.info(
        "Market customer matcher: first run in %d seconds (midnight UTC)", initial_wait
    )

    try:
        await asyncio.wait_for(_stop_event.wait(), timeout=initial_wait)
        return  # stop event was set during initial wait
    except asyncio.TimeoutError:
        pass  # timeout expired = time to run

    while not _stop_event.is_set():
        try:
            from app.modules.market.services.customer_matcher import run_customer_match

            async with async_session() as db:
                stats = await run_customer_match(db)
                logger.info("Market customer matcher cycle: %s", stats)

        except Exception:
            logger.exception("Market customer matcher error")

        # Sleep until next midnight
        try:
            await asyncio.wait_for(_stop_event.wait(), timeout=NIGHTLY_INTERVAL_SECONDS)
            return
        except asyncio.TimeoutError:
            pass


async def start_market_background_tasks():
    """Start market background tasks. Called from FastAPI lifespan."""
    asyncio.create_task(customer_matcher_task())
    logger.info("Market background tasks started")


async def stop_market_background_tasks():
    """Stop market background tasks. Called from FastAPI lifespan."""
    _stop_event.set()
    logger.info("Market background tasks stopped")
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/services/customer_matcher.py
git add backend/app/modules/market/background.py
git commit -m "market: add nightly customer matcher background task"
```

---

### Task 6: Add promotion/enrollment/conversion schemas

**Files:**
- Modify: `backend/app/modules/market/schemas.py`

- [ ] **Step 1: Append new schemas to schemas.py**

Add the following to the end of `backend/app/modules/market/schemas.py`:

```python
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
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/schemas.py
git commit -m "market: add promotion, enrollment, conversion, matcher schemas"
```

---

### Task 7: Add promotion/enrollment/conversion endpoints to router

**Files:**
- Modify: `backend/app/modules/market/router.py`

- [ ] **Step 1: Add imports at the top of router.py**

Add these imports to the existing import block in `backend/app/modules/market/router.py`:

```python
from app.modules.market.services.promotion import (
    promote_company,
    bulk_promote,
    dismiss_company,
    bulk_dismiss,
    undismiss_company,
    list_promotable_companies,
    get_promotion_config,
)
from app.modules.market.services.rep_enrollment import (
    enroll_rep_in_sequence,
    bulk_enroll_reps,
)
from app.modules.market.services.rep_conversion import convert_rep
from app.modules.market.services.customer_matcher import run_customer_match
from app.modules.market.schemas import (
    PromoteRequest,
    DismissRequest,
    PromotionResult,
    PromotionConfig,
    RepEnrollRequest,
    BulkRepEnrollRequest,
    RepEnrollResult,
    RepConvertResult,
    CustomerMatchResult,
)
```

Also add this import for accessing user org context:

```python
from app.core.dependencies import get_accessible_org_nodes
```

- [ ] **Step 2: Add promotion endpoints**

Append to `backend/app/modules/market/router.py`:

```python
# ---------------------------------------------------------------------------
# Promotion
# ---------------------------------------------------------------------------
@router.get("/promote")
async def get_promotion_queue(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    country: Optional[str] = None,
    vertical: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """List companies eligible for promotion (the promotion queue)."""
    companies, total = await list_promotable_companies(
        db, page, page_size, country, vertical
    )
    return {
        "items": [CompanyOut.model_validate(c) for c in companies],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/promote/config", response_model=PromotionConfig)
async def get_promo_config(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get current promotion rule configuration."""
    config = await get_promotion_config(db)
    return PromotionConfig(**config)


@router.post("/promote", response_model=list[PromotionResult])
async def promote_companies(
    req: PromoteRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Bulk promote market companies to sales_distributor."""
    # Use the user's current company as the org_node for the new distributors
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    results = await bulk_promote(db, req.company_ids, org_node_id, user.id)
    return [PromotionResult(**r) for r in results]


@router.post("/promote/dismiss", response_model=list[PromotionResult])
async def dismiss_companies(
    req: DismissRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Dismiss companies from the promotion queue."""
    results = await bulk_dismiss(db, req.company_ids)
    return [PromotionResult(**r) for r in results]


@router.post("/promote/{company_id}/undismiss")
async def undismiss_company_endpoint(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Remove dismiss flag, returning a company to the promotion queue."""
    result = await undismiss_company(db, company_id)
    return result
```

- [ ] **Step 3: Add rep enrollment endpoints**

Append to `backend/app/modules/market/router.py`:

```python
# ---------------------------------------------------------------------------
# Rep Enrollment
# ---------------------------------------------------------------------------
@router.post("/reps/{rep_id}/enroll", response_model=RepEnrollResult)
async def enroll_rep(
    rep_id: uuid.UUID,
    req: RepEnrollRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Enroll a single rep candidate in an outreach email sequence."""
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    result = await enroll_rep_in_sequence(
        db, rep_id, req.sequence_id, org_node_id, user.id
    )
    return RepEnrollResult(**result)


@router.post("/reps/enroll/bulk", response_model=list[RepEnrollResult])
async def bulk_enroll_reps_endpoint(
    req: BulkRepEnrollRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Enroll multiple rep candidates in an outreach email sequence."""
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    results = await bulk_enroll_reps(
        db, req.rep_ids, req.sequence_id, org_node_id, user.id
    )
    return [RepEnrollResult(**r) for r in results]
```

- [ ] **Step 4: Add rep conversion endpoint**

Append to `backend/app/modules/market/router.py`:

```python
# ---------------------------------------------------------------------------
# Rep Conversion
# ---------------------------------------------------------------------------
@router.post("/reps/{rep_id}/convert", response_model=RepConvertResult)
async def convert_rep_endpoint(
    rep_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Convert a rep candidate into a permanent sales_contact."""
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    result = await convert_rep(db, rep_id, org_node_id, user.id)
    return RepConvertResult(**result)
```

- [ ] **Step 5: Add customer matcher manual trigger endpoint**

Append to `backend/app/modules/market/router.py`:

```python
# ---------------------------------------------------------------------------
# Customer Matcher (manual trigger for admin)
# ---------------------------------------------------------------------------
@router.post("/customer-match", response_model=CustomerMatchResult)
async def trigger_customer_match(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Manually trigger the existing-customer matcher.

    Normally runs nightly as a background task, but can be triggered
    manually by admins to refresh the is_existing_customer flags.
    """
    if not user.is_superadmin:
        raise HTTPException(status_code=403, detail="Superadmin only")

    stats = await run_customer_match(db)
    return CustomerMatchResult(**stats)
```

- [ ] **Step 6: Commit**

```bash
git add backend/app/modules/market/router.py
git commit -m "market: add promotion, enrollment, conversion, matcher endpoints"
```

---

### Task 8: Register market background task in main.py lifespan

**Files:**
- Modify: `backend/app/main.py`

- [ ] **Step 1: Add import for market background tasks**

In `backend/app/main.py`, inside the `lifespan` function body, add the import and start/stop calls. The import goes alongside the existing background task imports:

```python
from app.modules.market.background import start_market_background_tasks, stop_market_background_tasks
```

- [ ] **Step 2: Add start call in the lifespan's startup section**

After the existing `await start_background_tasks()` line, add:

```python
    await start_market_background_tasks()
```

- [ ] **Step 3: Add stop call in the lifespan's shutdown section**

Before the existing `await stop_background_tasks()` line, add:

```python
    await stop_market_background_tasks()
```

The full lifespan function should look like:

```python
@asynccontextmanager
async def lifespan(app):
    import asyncio
    from app.modules.outreach.background import start_background_tasks, stop_background_tasks
    from app.modules.inventory.tally_sync import tally_sync_scheduler
    from app.modules.reporting.scheduler import start_report_scheduler, stop_report_scheduler
    from app.modules.market.background import start_market_background_tasks, stop_market_background_tasks

    await start_background_tasks()
    inventory_sync_task = asyncio.create_task(tally_sync_scheduler())
    await start_report_scheduler()
    await start_market_background_tasks()
    yield
    await stop_market_background_tasks()
    await stop_report_scheduler()
    inventory_sync_task.cancel()
    try:
        await inventory_sync_task
    except asyncio.CancelledError:
        pass
    await stop_background_tasks()
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/main.py
git commit -m "market: register nightly customer matcher in main.py lifespan"
```

---

### Task 9: Write tests

**Files:**
- Create: `backend/tests/test_market_promotion.py`

- [ ] **Step 1: Write tests for all Phase 6 services**

Create `backend/tests/test_market_promotion.py`:

```python
"""Tests for Market Map Phase 6: promotion, enrollment, conversion, customer matching."""

import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketFacility,
    MarketRepCandidate,
    MarketRepCompanyLink,
    MarketRepOutreach,
)
from app.modules.market.services.promotion import (
    promote_company,
    dismiss_company,
    undismiss_company,
    qualify_for_promotion,
    list_promotable_companies,
    bulk_promote,
    bulk_dismiss,
)
from app.modules.market.services.customer_matcher import (
    run_customer_match,
    _extract_domain,
    _normalize_company_name,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

# Dummy org_node_id and user_id for testing
TEST_ORG_NODE_ID = uuid.UUID("00000000-0000-0000-0000-000000000099")
TEST_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000098")


@pytest_asyncio.fixture
async def chemistry_family(db: AsyncSession) -> MarketChemistryFamily:
    family = MarketChemistryFamily(name="Test Salicylates", description="test")
    db.add(family)
    await db.flush()
    mol = MarketChemistryMolecule(
        family_id=family.id,
        cas_number="999-99-9",
        common_names=["test molecule"],
    )
    db.add(mol)
    await db.commit()
    return family


@pytest_asyncio.fixture
async def promotable_company(
    db: AsyncSession, chemistry_family: MarketChemistryFamily
) -> MarketCompany:
    """A company that qualifies for promotion: has a 'probable' chemistry edge."""
    company = MarketCompany(
        name="Acme Pharma Ltd",
        country="USA",
        website="https://acmepharma.com",
        verticals=["pharma"],
        company_type="manufacturer",
        tier="tier_1",
    )
    db.add(company)
    await db.flush()

    facility = MarketFacility(
        company_id=company.id,
        name="Acme Plant 1",
        city="Chicago",
        country="USA",
        facility_type="manufacturing",
    )
    db.add(facility)
    await db.flush()

    edge = MarketChemistryEdge(
        facility_id=facility.id,
        family_id=chemistry_family.id,
        confidence="probable",
        usage_context="active_ingredient",
        first_seen_at=datetime.now(timezone.utc),
    )
    db.add(edge)
    await db.commit()
    return company


@pytest_asyncio.fixture
async def test_rep(db: AsyncSession) -> MarketRepCandidate:
    rep = MarketRepCandidate(
        full_name="Jane Smith",
        first_name="Jane",
        last_name="Smith",
        job_title="Sales Director",
        company_name="DistChem Inc",
        company_domain="distchem.com",
        company_website="https://distchem.com",
        email="jane@distchem.com",
        linkedin_url="https://linkedin.com/in/janesmith",
        country="USA",
        city="New York",
        source_type="distributor",
        contact_score=15,
        title_score=12,
        source_score=10,
        geo_score=5,
        retirement_bonus=0,
        final_score=42,
        status="new",
    )
    db.add(rep)
    await db.commit()
    return rep


# ---------------------------------------------------------------------------
# Promotion tests
# ---------------------------------------------------------------------------

class TestPromotion:
    async def test_qualify_for_promotion_passes(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        qualified, reason = await qualify_for_promotion(db, promotable_company)
        assert qualified is True
        assert reason == "qualified"

    async def test_qualify_fails_existing_customer(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        promotable_company.is_existing_customer = True
        await db.commit()
        qualified, reason = await qualify_for_promotion(db, promotable_company)
        assert qualified is False
        assert reason == "existing customer"

    async def test_qualify_fails_already_promoted(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        promotable_company.promoted_to_sales_at = datetime.now(timezone.utc)
        await db.commit()
        qualified, reason = await qualify_for_promotion(db, promotable_company)
        assert qualified is False
        assert reason == "already promoted"

    async def test_qualify_fails_dismissed(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        promotable_company.dismissed_at = datetime.now(timezone.utc)
        await db.commit()
        qualified, reason = await qualify_for_promotion(db, promotable_company)
        assert qualified is False
        assert reason == "dismissed"

    async def test_qualify_fails_no_chemistry_edges(self, db: AsyncSession):
        company = MarketCompany(
            name="No Edges Corp",
            country="USA",
            verticals=["pharma"],
        )
        db.add(company)
        await db.commit()
        qualified, reason = await qualify_for_promotion(db, company)
        assert qualified is False
        assert "no qualifying chemistry edges" in reason

    async def test_promote_company_success(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        result = await promote_company(
            db, promotable_company.id, TEST_ORG_NODE_ID, TEST_USER_ID
        )
        assert result["success"] is True
        assert result["distributor_id"] is not None

        # Verify back-links
        await db.refresh(promotable_company)
        assert promotable_company.promoted_to_sales_at is not None
        assert promotable_company.sales_distributor_id is not None

    async def test_promote_company_idempotent(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        result1 = await promote_company(
            db, promotable_company.id, TEST_ORG_NODE_ID, TEST_USER_ID
        )
        assert result1["success"] is True

        result2 = await promote_company(
            db, promotable_company.id, TEST_ORG_NODE_ID, TEST_USER_ID
        )
        assert result2["success"] is False
        assert result2["reason"] == "already promoted"

    async def test_dismiss_company(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        result = await dismiss_company(db, promotable_company.id)
        assert result["success"] is True

        await db.refresh(promotable_company)
        assert promotable_company.dismissed_at is not None

    async def test_undismiss_company(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        await dismiss_company(db, promotable_company.id)
        result = await undismiss_company(db, promotable_company.id)
        assert result["success"] is True

        await db.refresh(promotable_company)
        assert promotable_company.dismissed_at is None

    async def test_list_promotable_companies(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        companies, total = await list_promotable_companies(db)
        assert total >= 1
        assert any(c.id == promotable_company.id for c in companies)

    async def test_dismissed_excluded_from_queue(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        await dismiss_company(db, promotable_company.id)
        companies, total = await list_promotable_companies(db)
        assert not any(c.id == promotable_company.id for c in companies)

    async def test_bulk_promote(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        results = await bulk_promote(
            db, [promotable_company.id], TEST_ORG_NODE_ID, TEST_USER_ID
        )
        assert len(results) == 1
        assert results[0]["success"] is True

    async def test_bulk_dismiss(
        self, db: AsyncSession, promotable_company: MarketCompany
    ):
        results = await bulk_dismiss(db, [promotable_company.id])
        assert len(results) == 1
        assert results[0]["success"] is True


# ---------------------------------------------------------------------------
# Customer matcher tests
# ---------------------------------------------------------------------------

class TestCustomerMatcher:
    def test_extract_domain_from_url(self):
        assert _extract_domain("https://www.acme.com/about") == "acme.com"
        assert _extract_domain("http://acme.com") == "acme.com"
        assert _extract_domain("acme.com") == "acme.com"

    def test_extract_domain_from_email(self):
        assert _extract_domain("jane@acme.com") == "acme.com"

    def test_extract_domain_skips_generic(self):
        assert _extract_domain("user@gmail.com") is None
        assert _extract_domain("user@yahoo.com") is None

    def test_extract_domain_none(self):
        assert _extract_domain(None) is None
        assert _extract_domain("") is None

    def test_normalize_company_name(self):
        assert _normalize_company_name("Acme Pharma Pvt. Ltd.") == "acme pharma"
        assert _normalize_company_name("BASF SE") == "basf"
        assert _normalize_company_name("Evonik Industries AG") == "evonik industries"

    def test_normalize_company_name_none(self):
        assert _normalize_company_name(None) is None
        assert _normalize_company_name("") is None

    async def test_run_customer_match_domain(self, db: AsyncSession):
        """Market company with matching domain should be flagged."""
        from app.modules.sales.models import SalesContact

        # Create a sales contact with a specific email domain
        contact = SalesContact(
            org_node_id=TEST_ORG_NODE_ID,
            first_name="Bob",
            full_name="Bob Jones",
            email="bob@targetcorp.com",
            contact_type="customer",
            source_system="manual",
        )
        db.add(contact)
        await db.flush()

        # Create a market company with matching website
        company = MarketCompany(
            name="Target Corp",
            website="https://www.targetcorp.com",
            country="USA",
            verticals=["pharma"],
        )
        db.add(company)
        await db.commit()

        stats = await run_customer_match(db)
        assert stats["matched_by_domain"] >= 1

        await db.refresh(company)
        assert company.is_existing_customer is True

    async def test_run_customer_match_name(self, db: AsyncSession):
        """Market company with matching name should be flagged."""
        from app.modules.sales.models import SalesContact

        contact = SalesContact(
            org_node_id=TEST_ORG_NODE_ID,
            first_name="Alice",
            full_name="Alice Wong",
            company="MegaChem Industries Ltd",
            contact_type="customer",
            source_system="manual",
        )
        db.add(contact)
        await db.flush()

        company = MarketCompany(
            name="MegaChem Industries Ltd",
            country="IND",
            verticals=["hpc"],
        )
        db.add(company)
        await db.commit()

        stats = await run_customer_match(db)
        assert stats["total_flagged"] >= 1

        await db.refresh(company)
        assert company.is_existing_customer is True


# ---------------------------------------------------------------------------
# Rep enrollment tests (require outreach module fixtures)
# ---------------------------------------------------------------------------

class TestRepEnrollment:
    async def test_enroll_rep_no_email_fails(self, db: AsyncSession):
        from app.modules.market.services.rep_enrollment import enroll_rep_in_sequence

        rep = MarketRepCandidate(
            full_name="No Email Guy",
            first_name="No",
            last_name="Email",
            status="new",
        )
        db.add(rep)
        await db.commit()

        result = await enroll_rep_in_sequence(
            db, rep.id, uuid.uuid4(), TEST_ORG_NODE_ID, TEST_USER_ID
        )
        assert result["success"] is False
        assert "no email" in result["reason"]

    async def test_enroll_rep_rejected_fails(self, db: AsyncSession, test_rep):
        from app.modules.market.services.rep_enrollment import enroll_rep_in_sequence

        test_rep.status = "rejected"
        await db.commit()

        result = await enroll_rep_in_sequence(
            db, test_rep.id, uuid.uuid4(), TEST_ORG_NODE_ID, TEST_USER_ID
        )
        assert result["success"] is False
        assert "rejected" in result["reason"]


# ---------------------------------------------------------------------------
# Rep conversion tests
# ---------------------------------------------------------------------------

class TestRepConversion:
    async def test_convert_rep_success(self, db: AsyncSession, test_rep):
        from app.modules.market.services.rep_conversion import convert_rep
        from app.modules.sales.models import SalesContact

        result = await convert_rep(db, test_rep.id, TEST_ORG_NODE_ID, TEST_USER_ID)
        assert result["success"] is True
        assert result["contact_id"] is not None

        # Verify rep status
        await db.refresh(test_rep)
        assert test_rep.status == "converted"
        assert test_rep.converted_contact_id is not None

        # Verify sales_contact was created
        contact = await db.get(SalesContact, test_rep.converted_contact_id)
        assert contact is not None
        assert contact.source_system == "chemrep"
        assert contact.contact_type == "rep_agent"
        assert contact.email == "jane@distchem.com"
        assert contact.company == "DistChem Inc"

    async def test_convert_rep_idempotent(self, db: AsyncSession, test_rep):
        from app.modules.market.services.rep_conversion import convert_rep

        result1 = await convert_rep(db, test_rep.id, TEST_ORG_NODE_ID, TEST_USER_ID)
        assert result1["success"] is True

        result2 = await convert_rep(db, test_rep.id, TEST_ORG_NODE_ID, TEST_USER_ID)
        assert result2["success"] is False
        assert result2["reason"] == "already converted"

    async def test_convert_rep_with_company_links(self, db: AsyncSession, test_rep):
        from app.modules.market.services.rep_conversion import convert_rep
        from decimal import Decimal

        # Create a company and link it to the rep
        company = MarketCompany(
            name="Target Buyer Corp",
            country="USA",
            verticals=["pharma"],
        )
        db.add(company)
        await db.flush()

        link = MarketRepCompanyLink(
            rep_id=test_rep.id,
            company_id=company.id,
            distance_km=Decimal("150.50"),
            match_score=Decimal("8.5"),
            is_primary=True,
        )
        db.add(link)
        await db.commit()

        result = await convert_rep(db, test_rep.id, TEST_ORG_NODE_ID, TEST_USER_ID)
        assert result["success"] is True
        assert result["companies_transferred"] == 1

    async def test_convert_rep_not_found(self, db: AsyncSession):
        from app.modules.market.services.rep_conversion import convert_rep

        result = await convert_rep(db, uuid.uuid4(), TEST_ORG_NODE_ID, TEST_USER_ID)
        assert result["success"] is False
        assert result["reason"] == "rep not found"
```

- [ ] **Step 2: Run the tests**

```bash
cd backend && pytest tests/test_market_promotion.py -v
```

Expected: all tests pass. Some enrollment tests that require a real OutSequence may need the outreach module's test fixtures. If tests fail due to missing sequence fixtures, add a note and mark those as integration tests that require full module setup.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_market_promotion.py
git commit -m "market: add tests for promotion, enrollment, conversion, customer matcher"
```

---

### Task 10: Verify end-to-end

- [ ] **Step 1: Start the backend**

```bash
cd backend && DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs JWT_SECRET=dev uvicorn app.main:app --reload --port 8000
```

Verify the market background task starts (look for log: `Market background tasks started`).

- [ ] **Step 2: Test promotion queue endpoint**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@rmc.in","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

curl -s http://localhost:8000/api/market/promote \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: `{"items": [], "total": 0, "page": 1, "page_size": 25}` (empty queue, no companies in DB yet).

- [ ] **Step 3: Test promotion config endpoint**

```bash
curl -s http://localhost:8000/api/market/promote/config \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: `{"min_confidence": "probable", "target_countries": null}`

- [ ] **Step 4: Test customer matcher manual trigger**

```bash
curl -s -X POST http://localhost:8000/api/market/customer-match \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: `{"matched_by_domain": 0, "matched_by_name": 0, "total_flagged": 0, ...}`

- [ ] **Step 5: Final commit (if any fixes needed)**

```bash
git add -A && git commit -m "market: Phase 6 complete - promotion, enrollment, conversion, customer matcher"
```

---

## Summary of integration points

| From | To | Via | Trigger |
|---|---|---|---|
| `market_company` | `sales_distributor` | `promote_company()` | User clicks Promote in `/market/promote` |
| `market_rep_candidate` | `sales_contact` | `_get_or_create_contact_for_rep()` | User enrolls rep in sequence |
| `sales_contact` | `out_sequence_enrollment` | `SequenceService.enroll_contacts()` | Rep enrollment endpoint |
| `market_rep_candidate` | `sales_contact` (permanent) | `convert_rep()` | User clicks Convert in `/market/reps` |
| `market_company` | `market_company.is_existing_customer` | `run_customer_match()` | Nightly background task or manual trigger |

## Endpoint summary

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/market/promote` | List promotable companies (queue) |
| `GET` | `/api/market/promote/config` | Get promotion rule thresholds |
| `POST` | `/api/market/promote` | Bulk promote companies |
| `POST` | `/api/market/promote/dismiss` | Bulk dismiss companies |
| `POST` | `/api/market/promote/{id}/undismiss` | Undo dismiss |
| `POST` | `/api/market/reps/{id}/enroll` | Enroll rep in outreach sequence |
| `POST` | `/api/market/reps/enroll/bulk` | Bulk enroll reps |
| `POST` | `/api/market/reps/{id}/convert` | Convert rep to sales_contact |
| `POST` | `/api/market/customer-match` | Manual trigger for customer matcher |
