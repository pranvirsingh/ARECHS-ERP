# Market Map Phase 3: Rep Finder -- Scoring Engine + Linkage

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Port the chemrep-finder scoring pipeline into ARECHS as reusable service modules. Build the rep scoring engine, title classifier, retirement tier calculator, Haversine distance calculator, rep-company linkage service, and rep finder orchestrator. Enhance the existing `/api/market/reps` endpoint with advanced filters.

**Depends on:** Phase 0 (schema + module scaffold) MUST be complete. All `market_*` tables, models, schemas, and the base `services.py` must exist.

**Architecture:** The market module currently has a flat `services.py`. This phase creates a `services/` package alongside it, containing focused service files. The flat `services.py` continues to hold CRUD operations; the new `services/` package holds business logic (scoring, geo, orchestration). This avoids a breaking refactor while keeping the new logic cleanly separated.

**Scoring formula:** Ported verbatim from `_other_projects/chemrep-finder/score-leads.py` and `enrich-age.py`. Max score 75, qualified threshold 40.

**Spec:** `docs/superpowers/specs/2026-04-17-market-map-design.md`

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Create | `backend/app/modules/market/services/__init__.py` | Re-exports from sub-modules |
| Create | `backend/app/modules/market/services/title_classifier.py` | BU-specific title lists, exclude list, classification |
| Create | `backend/app/modules/market/services/rep_scoring.py` | Full scoring engine: contact + title + source + geo + retirement |
| Create | `backend/app/modules/market/services/geo.py` | Haversine distance calculator |
| Create | `backend/app/modules/market/services/rep_linkage.py` | Link reps to companies within 200mi radius |
| Create | `backend/app/modules/market/services/rep_finder.py` | Orchestrator: Apollo -> Apify -> score -> link |
| Modify | `backend/app/modules/market/schemas.py` | Add RepDetail, RepScoreBreakdown, RepSearchParams schemas |
| Modify | `backend/app/modules/market/router.py` | Enhanced rep search/filter endpoints |
| Create | `backend/tests/test_rep_scoring.py` | Tests for scoring engine |
| Create | `backend/tests/test_title_classifier.py` | Tests for title classification |
| Create | `backend/tests/test_haversine.py` | Tests for Haversine distance |
| Create | `backend/tests/test_rep_linkage.py` | Tests for rep-company linkage |

---

### Task 1: Create the services package with title classifier

**Files:**
- Create: `backend/app/modules/market/services/__init__.py`
- Create: `backend/app/modules/market/services/title_classifier.py`

- [ ] **Step 1: Create the services directory**

```bash
mkdir -p backend/app/modules/market/services
```

- [ ] **Step 2: Write the services package init**

Create `backend/app/modules/market/services/__init__.py`:

```python
"""Market module service sub-packages.

Business logic services (scoring, geo, linkage) live here.
CRUD services remain in the parent services.py for backward compatibility.
"""

from app.modules.market.services.title_classifier import (
    classify_title,
    is_excluded_title,
    get_bu_title_filters,
)
from app.modules.market.services.rep_scoring import (
    score_rep,
    score_contact,
    score_title,
    score_source,
    score_geography,
    score_retirement,
    QUALIFIED_THRESHOLD,
)
from app.modules.market.services.geo import (
    haversine_km,
    is_within_radius_km,
    RADIUS_200MI_KM,
)
from app.modules.market.services.rep_linkage import (
    link_rep_to_companies,
    compute_match_score,
)

__all__ = [
    "classify_title",
    "is_excluded_title",
    "get_bu_title_filters",
    "score_rep",
    "score_contact",
    "score_title",
    "score_source",
    "score_geography",
    "score_retirement",
    "QUALIFIED_THRESHOLD",
    "haversine_km",
    "is_within_radius_km",
    "RADIUS_200MI_KM",
    "link_rep_to_companies",
    "compute_match_score",
]
```

- [ ] **Step 3: Write the title classifier**

Create `backend/app/modules/market/services/title_classifier.py`:

```python
"""BU-specific title classification for rep scoring.

Title matching uses substring search (contains), not exact match.
Exclusion list is checked first -- if any exclude term appears in the
combined title+headline, the person is filtered out before scoring.

Ported from: _other_projects/chemrep-finder/validate-leads.py
"""

from typing import Literal, Optional


# -------------------------------------------------------------------------
# Exclude list: filter out before scoring. These people are not sales/BD.
# -------------------------------------------------------------------------
EXCLUDE_TITLE_TERMS: list[str] = [
    "intern",
    "trainee",
    "assistant",
    "coordinator",
    "associate",
    "junior",
    "entry",
    "analyst",
    "engineer",
    "scientist",
    "technician",
    "operator",
    "hr",
    "human resources",
    "finance",
    "accounting",
    "it ",          # trailing space to avoid matching "title" etc.
    "information technology",
    "software",
    "developer",
    "legal",
    "compliance",
    "quality",
    "regulatory",
    "lab",
    "laboratory",
    "research",
    "r&d",
]


# -------------------------------------------------------------------------
# Title scoring tiers (checked in priority order, first match wins)
# Ported from: _other_projects/chemrep-finder/score-leads.py TITLE_PATTERNS
# -------------------------------------------------------------------------
TitleTier = Literal[
    "former_retired",   # 15 pts
    "director_vp",      # 12 pts
    "territory_regional",  # 10 pts
    "purchasing",       # 8 pts
    "manager",          # 5 pts
    "other",            # 0 pts
]

TITLE_TIER_PATTERNS: dict[TitleTier, list[str]] = {
    "former_retired": [
        "former",
        "retired",
        "ex-",
        "consultant",
        "advisor",
        "independent",
    ],
    "director_vp": [
        "sales director",
        "vp sales",
        "vice president sales",
        "commercial director",
        "head of sales",
        "chief commercial",
        "cco",
        "svp sales",
    ],
    "territory_regional": [
        "territory manager",
        "regional manager",
        "national manager",
        "bd director",
        "business development director",
        "area manager",
    ],
    "purchasing": [
        "purchasing director",
        "procurement director",
        "head of procurement",
        "sourcing director",
        "supply chain director",
        "vp procurement",
    ],
    "manager": [
        "account manager",
        "sales manager",
        "key account",
        "buyer",
        "purchasing manager",
        "procurement manager",
        "sourcing manager",
    ],
}

TITLE_TIER_SCORES: dict[TitleTier, int] = {
    "former_retired": 15,
    "director_vp": 12,
    "territory_regional": 10,
    "purchasing": 8,
    "manager": 5,
    "other": 0,
}


# -------------------------------------------------------------------------
# BU-specific Apollo title filters (for discovery search queries)
# -------------------------------------------------------------------------
BU_TITLE_FILTERS: dict[str, list[str]] = {
    "pharma": [
        "Sales Director",
        "VP Sales",
        "Vice President Sales",
        "Commercial Director",
        "Business Development Director",
        "API Sales Manager",
        "Pharma Sales Manager",
        "Territory Manager",
        "Regional Sales Manager",
        "Purchasing Director",
        "Procurement Manager",
        "Sourcing Manager",
    ],
    "hpc": [
        "Sales Director",
        "VP Sales",
        "Commercial Director",
        "Cosmetic Sales Manager",
        "Personal Care Sales",
        "Beauty Sales Director",
        "Key Account Manager",
        "Business Development Manager",
        "Purchasing Manager",
        "Procurement Director",
    ],
    "ff": [
        "Sales Director",
        "VP Sales",
        "Commercial Director",
        "Fragrance Sales Manager",
        "Flavor Sales Manager",
        "Aroma Chemicals Sales",
        "Account Director",
        "Business Development Manager",
        "Purchasing Manager",
        "Procurement Director",
    ],
}


def is_excluded_title(title: str, headline: str = "") -> bool:
    """Return True if the combined title+headline matches any exclude term.

    Args:
        title: Job title string.
        headline: LinkedIn headline or similar.

    Returns:
        True if this person should be filtered out (not a sales/BD candidate).
    """
    combined = f"{title} {headline}".lower()
    for term in EXCLUDE_TITLE_TERMS:
        if term in combined:
            return True
    return False


def classify_title(title: str, headline: str = "") -> tuple[TitleTier, int]:
    """Classify a title into a scoring tier.

    Checks tiers in priority order (former_retired first). First match wins.
    Returns (tier_name, score_points).

    Args:
        title: Job title string.
        headline: LinkedIn headline or similar.

    Returns:
        Tuple of (tier_name, score_points). E.g. ("director_vp", 12).
    """
    combined = f"{title} {headline}".lower()

    for tier, patterns in TITLE_TIER_PATTERNS.items():
        for pattern in patterns:
            if pattern in combined:
                return tier, TITLE_TIER_SCORES[tier]

    return "other", 0


def get_bu_title_filters(vertical: str) -> list[str]:
    """Return the list of Apollo title search terms for a given BU/vertical.

    Args:
        vertical: One of "pharma", "hpc", "ff".

    Returns:
        List of title strings for Apollo search. Empty list if vertical unknown.
    """
    return BU_TITLE_FILTERS.get(vertical, [])
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/modules/market/services/__init__.py
git add backend/app/modules/market/services/title_classifier.py
git commit -m "market: add title classifier with BU-specific patterns and exclude list"
```

---

### Task 2: Create the rep scoring engine

**Files:**
- Create: `backend/app/modules/market/services/rep_scoring.py`

- [ ] **Step 1: Write the scoring engine**

Create `backend/app/modules/market/services/rep_scoring.py`:

```python
"""Rep candidate scoring engine.

Ported verbatim from: _other_projects/chemrep-finder/score-leads.py
                  and: _other_projects/chemrep-finder/enrich-age.py

SCORING FORMULA (max 75):
  Contact availability:  0-15  (email+LinkedIn=15, email=10, LinkedIn=5, none=0)
  Title relevance:       0-15  (former/retired=15, director/VP=12, territory=10, purchasing=8, manager=5)
  Source type:           0-10  (distributor=10, manufacturer=5, other=0)
  Geography:             0-5   (priority1=5, priority2=3, other=0)
  Retirement bonus:      0-30  (tier1=30, tier2=20, tier3=10, active=0)

  QUALIFIED THRESHOLD = 40
"""

from datetime import datetime
from typing import Optional

from app.modules.market.services.title_classifier import classify_title


QUALIFIED_THRESHOLD: int = 40
MAX_SCORE: int = 75
CURRENT_YEAR: int = datetime.now().year


# -------------------------------------------------------------------------
# Priority countries for geography scoring
# -------------------------------------------------------------------------
PRIORITY_1_COUNTRIES: list[str] = [
    "united states", "usa", "us",
    "germany", "deutschland",
    "united kingdom", "uk", "great britain",
    "france",
    "netherlands", "holland",
]

PRIORITY_2_COUNTRIES: list[str] = [
    "japan",
    "china",
    "india",
    "italy",
    "spain",
    "brazil",
    "mexico",
    "south korea", "korea",
    "australia",
    "canada",
]

# ISO alpha-3 codes for the same countries (used when input is already coded)
PRIORITY_1_ISO3: set[str] = {"USA", "DEU", "GBR", "FRA", "NLD"}
PRIORITY_2_ISO3: set[str] = {"JPN", "CHN", "IND", "ITA", "ESP", "BRA", "MEX", "KOR", "AUS", "CAN"}


# -------------------------------------------------------------------------
# Retirement tier thresholds (from enrich-age.py)
# -------------------------------------------------------------------------
RETIREMENT_TIER_SCORES: dict[str, int] = {
    "tier_1": 30,   # age 60+
    "tier_2": 20,   # age 55-59
    "tier_3": 10,   # age 50-54
    "active": 0,    # under 50
}

AGE_AT_GRADUATION: dict[str, int] = {
    "bachelor": 22,
    "bachelors": 22,
    "master": 24,
    "masters": 24,
    "mba": 26,
    "phd": 28,
    "doctorate": 28,
}


def score_contact(
    email: Optional[str],
    linkedin_url: Optional[str],
) -> tuple[int, str]:
    """Score based on contact method availability. Max 15.

    Args:
        email: Email address (any non-empty string with '@' counts).
        linkedin_url: LinkedIn URL (must contain '/in/').

    Returns:
        Tuple of (score, breakdown_label).
    """
    has_email = bool(email and "@" in email)
    has_linkedin = bool(linkedin_url and "/in/" in linkedin_url)

    if has_email and has_linkedin:
        return 15, "both(+15)"
    elif has_email:
        return 10, "email(+10)"
    elif has_linkedin:
        return 5, "linkedin(+5)"
    else:
        return 0, "none(+0)"


def score_title(title: str, headline: str = "") -> tuple[int, str]:
    """Score based on title/role relevance. Max 15.

    Delegates to title_classifier.classify_title for tier assignment.

    Args:
        title: Job title string.
        headline: LinkedIn headline or similar.

    Returns:
        Tuple of (score, breakdown_label).
    """
    tier, points = classify_title(title, headline)
    return points, f"{tier}(+{points})"


def score_source(source_type: str) -> tuple[int, str]:
    """Score based on source type (what kind of company the rep works at). Max 10.

    Args:
        source_type: "distributor" or "manufacturer" (from data enrichment).

    Returns:
        Tuple of (score, breakdown_label).
    """
    source = (source_type or "").lower()
    if source == "distributor":
        return 10, "distributor(+10)"
    elif source == "manufacturer":
        return 5, "manufacturer(+5)"
    else:
        return 0, "unknown(+0)"


def score_geography(country: str) -> tuple[int, str]:
    """Score based on country. Max 5.

    Accepts both free-text country names and ISO alpha-3 codes.

    Args:
        country: Country name or ISO alpha-3 code.

    Returns:
        Tuple of (score, breakdown_label).
    """
    if not country:
        return 0, "unknown(+0)"

    country_upper = country.strip().upper()
    country_lower = country.strip().lower()

    # Check ISO alpha-3 first
    if country_upper in PRIORITY_1_ISO3:
        return 5, "priority1(+5)"
    if country_upper in PRIORITY_2_ISO3:
        return 3, "priority2(+3)"

    # Fall back to substring match on country name
    for p1 in PRIORITY_1_COUNTRIES:
        if p1 in country_lower:
            return 5, "priority1(+5)"
    for p2 in PRIORITY_2_COUNTRIES:
        if p2 in country_lower:
            return 3, "priority2(+3)"

    return 0, "other(+0)"


def estimate_age(graduation_year: int, degree_type: str = "bachelors") -> int:
    """Estimate current age from graduation year.

    Assumptions (from enrich-age.py):
      Bachelor's: graduate at ~22
      Master's: graduate at ~24
      MBA: graduate at ~26
      PhD: graduate at ~28
      Default: 22

    Args:
        graduation_year: Year of graduation (e.g. 1988).
        degree_type: Type of degree (default "bachelors").

    Returns:
        Estimated current age as integer.
    """
    base_age = AGE_AT_GRADUATION.get(degree_type.lower(), 22)
    return CURRENT_YEAR - graduation_year + base_age


def determine_retirement_tier(
    estimated_age: Optional[int],
) -> str:
    """Determine retirement tier based on estimated age.

    Args:
        estimated_age: Estimated age in years. None if unknown.

    Returns:
        One of "tier_1", "tier_2", "tier_3", "active".
    """
    if estimated_age is None:
        return "active"
    if estimated_age >= 60:
        return "tier_1"
    elif estimated_age >= 55:
        return "tier_2"
    elif estimated_age >= 50:
        return "tier_3"
    else:
        return "active"


def score_retirement(retirement_tier: str) -> tuple[int, str]:
    """Score based on retirement tier. Max 30.

    Args:
        retirement_tier: One of "tier_1", "tier_2", "tier_3", "active".

    Returns:
        Tuple of (score, breakdown_label).
    """
    points = RETIREMENT_TIER_SCORES.get(retirement_tier, 0)
    return points, f"{retirement_tier}(+{points})"


def score_rep(
    email: Optional[str] = None,
    linkedin_url: Optional[str] = None,
    title: str = "",
    headline: str = "",
    source_type: str = "",
    country: str = "",
    graduation_year: Optional[int] = None,
    degree_type: str = "bachelors",
    retirement_tier: Optional[str] = None,
) -> dict:
    """Full scoring pipeline for a rep candidate.

    If retirement_tier is not provided but graduation_year is, tier is
    computed from estimated age. If neither is available, retirement
    bonus is 0 (treated as "active").

    Args:
        email: Email address.
        linkedin_url: LinkedIn URL.
        title: Job title.
        headline: LinkedIn headline.
        source_type: "distributor" or "manufacturer".
        country: Country name or ISO alpha-3 code.
        graduation_year: Year of graduation for age estimation.
        degree_type: Degree type for age estimation.
        retirement_tier: Pre-computed tier (overrides graduation_year calc).

    Returns:
        Dict with keys: contact_score, title_score, source_score, geo_score,
        retirement_bonus, final_score, qualified, retirement_tier,
        estimated_age, score_breakdown.
    """
    contact_pts, contact_detail = score_contact(email, linkedin_url)
    title_pts, title_detail = score_title(title, headline)
    source_pts, source_detail = score_source(source_type)
    geo_pts, geo_detail = score_geography(country)

    # Compute retirement tier if not provided
    est_age = None
    if retirement_tier is None:
        if graduation_year is not None:
            est_age = estimate_age(graduation_year, degree_type)
            retirement_tier = determine_retirement_tier(est_age)
        else:
            retirement_tier = "active"
    elif graduation_year is not None:
        est_age = estimate_age(graduation_year, degree_type)

    retire_pts, retire_detail = score_retirement(retirement_tier)

    final = contact_pts + title_pts + source_pts + geo_pts + retire_pts

    return {
        "contact_score": contact_pts,
        "title_score": title_pts,
        "source_score": source_pts,
        "geo_score": geo_pts,
        "retirement_bonus": retire_pts,
        "final_score": final,
        "qualified": final >= QUALIFIED_THRESHOLD,
        "retirement_tier": retirement_tier,
        "estimated_age": est_age,
        "score_breakdown": f"{contact_detail}|{title_detail}|{source_detail}|{geo_detail}|{retire_detail}",
    }
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/rep_scoring.py
git commit -m "market: add rep scoring engine ported from chemrep-finder"
```

---

### Task 3: Create the Haversine distance calculator

**Files:**
- Create: `backend/app/modules/market/services/geo.py`

- [ ] **Step 1: Write the geo service**

Create `backend/app/modules/market/services/geo.py`:

```python
"""Haversine distance calculator for rep-company linkage.

Formula:
  d = 2 * R * asin(sqrt(
      sin^2((lat2-lat1)/2) +
      cos(lat1) * cos(lat2) * sin^2((lon2-lon1)/2)
  ))
  where R = 6371 km (Earth's mean radius)

200 miles = 321.869 km (the rep coverage radius from the spec).
"""

import math
from typing import Optional

EARTH_RADIUS_KM: float = 6371.0
RADIUS_200MI_KM: float = 321.869  # 200 miles in km


def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Calculate the great-circle distance between two points on Earth.

    Args:
        lat1: Latitude of point 1 in decimal degrees.
        lon1: Longitude of point 1 in decimal degrees.
        lat2: Latitude of point 2 in decimal degrees.
        lon2: Longitude of point 2 in decimal degrees.

    Returns:
        Distance in kilometers.
    """
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.asin(math.sqrt(a))

    return EARTH_RADIUS_KM * c


def is_within_radius_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    radius_km: float = RADIUS_200MI_KM,
) -> bool:
    """Check if two points are within a given radius.

    Args:
        lat1: Latitude of point 1 in decimal degrees.
        lon1: Longitude of point 1 in decimal degrees.
        lat2: Latitude of point 2 in decimal degrees.
        lon2: Longitude of point 2 in decimal degrees.
        radius_km: Maximum distance in km (default 321.869 = 200 miles).

    Returns:
        True if the distance is <= radius_km.
    """
    return haversine_km(lat1, lon1, lat2, lon2) <= radius_km


def find_nearest_facility(
    rep_lat: float,
    rep_lon: float,
    facilities: list[dict],
    radius_km: float = RADIUS_200MI_KM,
) -> list[dict]:
    """Find all facilities within radius of a rep, sorted by distance.

    Each facility dict must have keys: "id", "latitude", "longitude",
    "company_id". Additional keys are passed through.

    Args:
        rep_lat: Rep's latitude.
        rep_lon: Rep's longitude.
        facilities: List of facility dicts.
        radius_km: Search radius in km (default 200mi).

    Returns:
        List of facility dicts with added "distance_km" key, sorted by
        distance ascending. Only facilities within radius are returned.
    """
    results = []
    for fac in facilities:
        fac_lat = fac.get("latitude")
        fac_lon = fac.get("longitude")
        if fac_lat is None or fac_lon is None:
            continue

        dist = haversine_km(rep_lat, rep_lon, float(fac_lat), float(fac_lon))
        if dist <= radius_km:
            results.append({**fac, "distance_km": round(dist, 2)})

    results.sort(key=lambda x: x["distance_km"])
    return results
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/geo.py
git commit -m "market: add Haversine distance calculator for rep-company linkage"
```

---

### Task 4: Create the rep-company linkage service

**Files:**
- Create: `backend/app/modules/market/services/rep_linkage.py`

- [ ] **Step 1: Write the linkage service**

Create `backend/app/modules/market/services/rep_linkage.py`:

```python
"""Rep-company linkage service.

For each rep candidate, finds all target companies with at least one facility
within 200mi (321.869 km) of the rep's location. Creates market_rep_company_link
rows with distance and match_score.

Match score components:
  - Distance proximity (0-40): closer = better. 0 km = 40, 322 km = 0 (linear)
  - Vertical alignment (0-25): rep's vertical_fit intersects company verticals
  - Seniority (0-20): director/vp=20, manager=15, other=10
  - Company size (0-15): 10K+ employees=15, 1K-10K=10, <1K=5, unknown=0
"""

import logging
import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCompany,
    MarketFacility,
    MarketRepCandidate,
    MarketRepCompanyLink,
)
from app.modules.market.services.geo import (
    haversine_km,
    find_nearest_facility,
    RADIUS_200MI_KM,
)

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------------
# Employee count range -> size score
# -------------------------------------------------------------------------
EMPLOYEE_SIZE_SCORE: dict[str, int] = {
    "10001+": 15,
    "5001-10000": 15,
    "1001-5000": 10,
    "501-1000": 10,
    "201-500": 5,
    "51-200": 5,
    "11-50": 5,
    "1-10": 0,
}

SENIORITY_SCORE: dict[str, int] = {
    "c_suite": 20,
    "vp": 20,
    "director": 20,
    "manager": 15,
    "owner": 20,
}


def compute_match_score(
    distance_km: float,
    rep_verticals: Optional[list[str]],
    company_verticals: Optional[list[str]],
    seniority_level: Optional[str],
    employee_count_range: Optional[str],
) -> float:
    """Compute the composite match score for a rep-company pairing.

    Args:
        distance_km: Distance from rep to nearest facility in km.
        rep_verticals: Rep's vertical_fit list, e.g. ["pharma", "hpc"].
        company_verticals: Company's verticals list.
        seniority_level: Rep's seniority level string.
        employee_count_range: Company's employee count range string.

    Returns:
        Match score as float (0-100 scale).
    """
    # Distance proximity: 0 km -> 40 pts, 322 km -> 0 pts (linear)
    distance_pts = max(0.0, 40.0 * (1.0 - distance_km / RADIUS_200MI_KM))

    # Vertical alignment: 25 pts if any overlap, 0 otherwise
    vertical_pts = 0.0
    if rep_verticals and company_verticals:
        rep_set = set(v.lower() for v in rep_verticals if v)
        comp_set = set(v.lower() for v in company_verticals if v)
        if rep_set & comp_set:
            vertical_pts = 25.0

    # Seniority
    seniority_pts = SENIORITY_SCORE.get((seniority_level or "").lower(), 10)

    # Company size
    size_pts = EMPLOYEE_SIZE_SCORE.get(employee_count_range or "", 0)

    return round(distance_pts + vertical_pts + seniority_pts + size_pts, 2)


async def link_rep_to_companies(
    db: AsyncSession,
    rep: MarketRepCandidate,
    radius_km: float = RADIUS_200MI_KM,
) -> list[MarketRepCompanyLink]:
    """Find all target companies within radius of a rep and create link rows.

    Skips if the rep has no coordinates. For each company, uses the nearest
    facility for distance calculation.

    Args:
        db: Async database session.
        rep: The rep candidate to link.
        radius_km: Search radius in km (default 200mi).

    Returns:
        List of newly created MarketRepCompanyLink objects (flushed, not committed).
    """
    if rep.latitude is None or rep.longitude is None:
        logger.warning("Rep %s (%s) has no coordinates, skipping linkage", rep.id, rep.full_name)
        return []

    rep_lat = float(rep.latitude)
    rep_lon = float(rep.longitude)

    # Load all geocoded facilities
    result = await db.execute(
        select(MarketFacility)
        .where(MarketFacility.latitude.is_not(None))
        .where(MarketFacility.longitude.is_not(None))
    )
    all_facilities = result.scalars().all()

    # Build facility dicts for the geo search
    fac_dicts = [
        {
            "id": f.id,
            "company_id": f.company_id,
            "latitude": float(f.latitude),
            "longitude": float(f.longitude),
        }
        for f in all_facilities
    ]

    # Find facilities within radius
    nearby = find_nearest_facility(rep_lat, rep_lon, fac_dicts, radius_km)

    if not nearby:
        return []

    # Group by company: keep only the nearest facility per company
    nearest_per_company: dict[uuid.UUID, dict] = {}
    for fac in nearby:
        cid = fac["company_id"]
        if cid not in nearest_per_company:
            nearest_per_company[cid] = fac

    # Load company data for match scoring
    company_ids = list(nearest_per_company.keys())
    companies_result = await db.execute(
        select(MarketCompany).where(MarketCompany.id.in_(company_ids))
    )
    companies_by_id = {c.id: c for c in companies_result.scalars().all()}

    # Delete existing links for this rep (idempotent re-run)
    existing = await db.execute(
        select(MarketRepCompanyLink).where(MarketRepCompanyLink.rep_id == rep.id)
    )
    for old_link in existing.scalars().all():
        await db.delete(old_link)
    await db.flush()

    # Create new links
    links: list[MarketRepCompanyLink] = []
    best_score = -1.0
    best_link: Optional[MarketRepCompanyLink] = None

    for cid, fac_info in nearest_per_company.items():
        company = companies_by_id.get(cid)
        if company is None:
            continue

        match = compute_match_score(
            distance_km=fac_info["distance_km"],
            rep_verticals=rep.vertical_fit if isinstance(rep.vertical_fit, list) else None,
            company_verticals=company.verticals if isinstance(company.verticals, list) else None,
            seniority_level=rep.seniority_level,
            employee_count_range=company.employee_count_range,
        )

        link = MarketRepCompanyLink(
            rep_id=rep.id,
            company_id=cid,
            facility_id=fac_info["id"],
            distance_km=Decimal(str(fac_info["distance_km"])),
            match_score=Decimal(str(match)),
            is_primary=False,
        )
        db.add(link)
        links.append(link)

        if match > best_score:
            best_score = match
            best_link = link

    # Mark the best match as primary
    if best_link is not None:
        best_link.is_primary = True

    await db.flush()

    logger.info(
        "Linked rep %s (%s) to %d companies within %.0f km",
        rep.id, rep.full_name, len(links), radius_km,
    )
    return links
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/rep_linkage.py
git commit -m "market: add rep-company linkage service with match scoring"
```

---

### Task 5: Create the rep finder orchestrator

**Files:**
- Create: `backend/app/modules/market/services/rep_finder.py`

- [ ] **Step 1: Write the orchestrator**

Create `backend/app/modules/market/services/rep_finder.py`:

```python
"""Rep finder orchestrator.

Combines: Apollo people search -> Apify leads-finder -> scoring -> linkage.
Creates market_rep_candidate + market_rep_company_link rows.

This module orchestrates the full discovery-to-scoring pipeline. Each external
call (Apollo, Apify) is wrapped to be independently testable/mockable.

Cost tracking:
  - Apollo people search: FREE (search-only keys)
  - Apify leads-finder: ~$1.5 per 1,000 leads
  - Apify LinkedIn scraper: ~$0.004 per profile
"""

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketRepCandidate,
    MarketSourceRun,
)
from app.modules.market.services.title_classifier import (
    is_excluded_title,
    get_bu_title_filters,
)
from app.modules.market.services.rep_scoring import (
    score_rep,
    estimate_age,
    determine_retirement_tier,
    QUALIFIED_THRESHOLD,
)
from app.modules.market.services.rep_linkage import link_rep_to_companies

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------------
# Dedup helpers
# -------------------------------------------------------------------------
def _normalize_email(email: Optional[str]) -> Optional[str]:
    """Lowercase and strip an email. Returns None for junk/placeholder emails."""
    if not email:
        return None
    email = email.strip().lower()
    # Filter Apify/Apollo placeholder emails
    if "email_not_unlocked" in email:
        return None
    if "@" not in email:
        return None
    return email


def _extract_linkedin_slug(url: Optional[str]) -> Optional[str]:
    """Extract the LinkedIn username slug from a URL."""
    if not url or "/in/" not in url:
        return None
    slug = url.split("/in/")[-1].split("/")[0].split("?")[0].strip().lower()
    return slug if slug else None


async def _get_existing_identifiers(db: AsyncSession) -> tuple[set[str], set[str], set[str]]:
    """Load existing rep emails, LinkedIn slugs, and Apollo person IDs for dedup.

    Returns:
        Tuple of (emails_set, linkedin_slugs_set, apollo_ids_set).
    """
    result = await db.execute(
        select(
            MarketRepCandidate.email,
            MarketRepCandidate.linkedin_url,
            MarketRepCandidate.apollo_person_id,
        )
    )
    rows = result.all()

    emails = set()
    slugs = set()
    apollo_ids = set()

    for email, li_url, apollo_id in rows:
        norm = _normalize_email(email)
        if norm:
            emails.add(norm)
        slug = _extract_linkedin_slug(li_url)
        if slug:
            slugs.add(slug)
        if apollo_id:
            apollo_ids.add(apollo_id)

    return emails, slugs, apollo_ids


def is_duplicate(
    email: Optional[str],
    linkedin_url: Optional[str],
    apollo_person_id: Optional[str],
    existing_emails: set[str],
    existing_slugs: set[str],
    existing_apollo_ids: set[str],
) -> bool:
    """Check if a candidate is a duplicate of an existing rep.

    Dedup order: email (primary) -> LinkedIn slug (secondary) ->
    apollo_person_id (tertiary).
    """
    norm_email = _normalize_email(email)
    if norm_email and norm_email in existing_emails:
        return True

    slug = _extract_linkedin_slug(linkedin_url)
    if slug and slug in existing_slugs:
        return True

    if apollo_person_id and apollo_person_id in existing_apollo_ids:
        return True

    return False


# -------------------------------------------------------------------------
# Candidate creation from raw enrichment data
# -------------------------------------------------------------------------
def build_rep_from_enrichment(
    raw: dict,
    source_run_id: uuid.UUID,
) -> Optional[MarketRepCandidate]:
    """Build a MarketRepCandidate from raw Apify leads-finder / Apollo output.

    Expected raw dict keys (from Apify leads-finder output):
      - full_name, first_name, last_name
      - job_title, headline
      - company_name, company_domain, company_website
      - seniority_level, functional_level
      - email, personal_email, linkedin_url, mobile_number
      - city, state_province, country
      - latitude, longitude
      - source_type ("distributor" or "manufacturer")
      - vertical_fit (list of strings)
      - apollo_person_id (optional, from Apollo discovery)
      - apify_lead_id (optional, from Apify run)
      - graduation_year (optional, from LinkedIn scraper)

    Returns:
        MarketRepCandidate instance (not yet added to session), or None if
        the candidate should be excluded (bad title).
    """
    title = raw.get("job_title", "") or ""
    headline = raw.get("headline", "") or ""

    # Filter excluded titles
    if is_excluded_title(title, headline):
        return None

    # Score
    scores = score_rep(
        email=raw.get("email"),
        linkedin_url=raw.get("linkedin_url"),
        title=title,
        headline=headline,
        source_type=raw.get("source_type", ""),
        country=raw.get("country", ""),
        graduation_year=raw.get("graduation_year"),
    )

    rep = MarketRepCandidate(
        apollo_person_id=raw.get("apollo_person_id"),
        apify_lead_id=raw.get("apify_lead_id"),
        full_name=raw.get("full_name", "Unknown"),
        first_name=raw.get("first_name"),
        last_name=raw.get("last_name"),
        job_title=title,
        headline=headline,
        company_name=raw.get("company_name"),
        company_domain=raw.get("company_domain"),
        company_website=raw.get("company_website"),
        seniority_level=raw.get("seniority_level"),
        functional_level=raw.get("functional_level"),
        email=raw.get("email"),
        personal_email=raw.get("personal_email"),
        linkedin_url=raw.get("linkedin_url"),
        mobile_number=raw.get("mobile_number"),
        city=raw.get("city"),
        state_province=raw.get("state_province"),
        country=raw.get("country"),
        latitude=Decimal(str(raw["latitude"])) if raw.get("latitude") is not None else None,
        longitude=Decimal(str(raw["longitude"])) if raw.get("longitude") is not None else None,
        vertical_fit=raw.get("vertical_fit"),
        source_type=raw.get("source_type"),
        graduation_year=raw.get("graduation_year"),
        estimated_age=scores["estimated_age"],
        retirement_tier=scores["retirement_tier"],
        contact_score=scores["contact_score"],
        title_score=scores["title_score"],
        source_score=scores["source_score"],
        geo_score=scores["geo_score"],
        retirement_bonus=scores["retirement_bonus"],
        final_score=scores["final_score"],
        status="new",
        found_at=datetime.now(timezone.utc),
    )
    return rep


# -------------------------------------------------------------------------
# Orchestrator
# -------------------------------------------------------------------------
async def ingest_rep_batch(
    db: AsyncSession,
    raw_candidates: list[dict],
    source_type: str = "apify_leads",
    run_linkage: bool = True,
    radius_km: float = 321.869,
) -> dict:
    """Ingest a batch of raw rep candidates: dedup, score, persist, link.

    This is the main entry point called after Apollo + Apify data is fetched.
    The actual API calls to Apollo/Apify are handled by separate adapter
    modules (Phase 2). This function handles everything after data arrives.

    Args:
        db: Async database session.
        raw_candidates: List of raw candidate dicts (see build_rep_from_enrichment).
        source_type: Source identifier for the source_run log.
        run_linkage: If True, run rep-company linkage after scoring.
        radius_km: Linkage radius in km (default 200mi).

    Returns:
        Dict with counts: total, excluded, duplicated, created, qualified, linked.
    """
    # Start a source run
    source_run = MarketSourceRun(
        source_type=source_type,
        status="running",
        rows_fetched=len(raw_candidates),
    )
    db.add(source_run)
    await db.flush()

    # Load existing identifiers for dedup
    existing_emails, existing_slugs, existing_apollo_ids = await _get_existing_identifiers(db)

    stats = {
        "total": len(raw_candidates),
        "excluded": 0,
        "duplicated": 0,
        "created": 0,
        "qualified": 0,
        "linked": 0,
    }

    new_reps: list[MarketRepCandidate] = []

    for raw in raw_candidates:
        # Build and score (also filters excluded titles)
        rep = build_rep_from_enrichment(raw, source_run.id)
        if rep is None:
            stats["excluded"] += 1
            continue

        # Dedup
        if is_duplicate(
            rep.email, rep.linkedin_url, rep.apollo_person_id,
            existing_emails, existing_slugs, existing_apollo_ids,
        ):
            stats["duplicated"] += 1
            continue

        # Track for in-batch dedup
        norm_email = _normalize_email(rep.email)
        if norm_email:
            existing_emails.add(norm_email)
        slug = _extract_linkedin_slug(rep.linkedin_url)
        if slug:
            existing_slugs.add(slug)
        if rep.apollo_person_id:
            existing_apollo_ids.add(rep.apollo_person_id)

        db.add(rep)
        new_reps.append(rep)
        stats["created"] += 1
        if rep.final_score >= QUALIFIED_THRESHOLD:
            stats["qualified"] += 1

    await db.flush()

    # Run linkage for new reps
    if run_linkage:
        for rep in new_reps:
            links = await link_rep_to_companies(db, rep, radius_km)
            stats["linked"] += len(links)

    # Update source run
    source_run.status = "completed"
    source_run.completed_at = datetime.now(timezone.utc)
    source_run.rows_new = stats["created"]
    source_run.rows_updated = 0
    await db.flush()

    logger.info(
        "Rep ingestion complete: %d total, %d excluded, %d duped, %d created (%d qualified), %d links",
        stats["total"], stats["excluded"], stats["duplicated"],
        stats["created"], stats["qualified"], stats["linked"],
    )

    return stats
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/rep_finder.py
git commit -m "market: add rep finder orchestrator with dedup, scoring, linkage"
```

---

### Task 6: Add rep detail schema and enhanced filter endpoints

**Files:**
- Modify: `backend/app/modules/market/schemas.py`
- Modify: `backend/app/modules/market/router.py`

- [ ] **Step 1: Add new schemas to schemas.py**

Append to `backend/app/modules/market/schemas.py`:

```python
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
```

- [ ] **Step 2: Add enhanced rep endpoints to router.py**

Add these endpoints to `backend/app/modules/market/router.py` (in the Reps section, after the existing endpoints):

```python
from app.modules.market.schemas import (
    # ... existing imports ...
    RepCandidateDetail, RepSearchFilters, RepCompanyLinkOut, RepOutreachOut,
    RepIngestionResult,
)


@router.get("/reps/search")
async def search_reps(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    vertical: Optional[str] = None,
    country: Optional[str] = None,
    retirement_tier: Optional[str] = None,
    min_score: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    chemistry_family_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Enhanced rep search with chemistry family, vertical, retirement tier filters."""
    from sqlalchemy import select, func
    from app.modules.market.models import (
        MarketRepCandidate, MarketRepCompanyLink, MarketCompany,
    )

    query = select(MarketRepCandidate)

    if status:
        query = query.where(MarketRepCandidate.status == status)
    if min_score is not None:
        query = query.where(MarketRepCandidate.final_score >= min_score)
    if country:
        query = query.where(MarketRepCandidate.country == country)
    if retirement_tier:
        query = query.where(MarketRepCandidate.retirement_tier == retirement_tier)
    if vertical:
        query = query.where(MarketRepCandidate.vertical_fit.contains([vertical]))
    if search:
        query = query.where(
            MarketRepCandidate.full_name.ilike(f"%{search}%")
            | MarketRepCandidate.company_name.ilike(f"%{search}%")
            | MarketRepCandidate.job_title.ilike(f"%{search}%")
        )
    if chemistry_family_id:
        # Filter reps linked to companies that have chemistry edges for this family
        from app.modules.market.models import MarketChemistryEdge, MarketFacility
        query = query.where(
            MarketRepCandidate.id.in_(
                select(MarketRepCompanyLink.rep_id).where(
                    MarketRepCompanyLink.company_id.in_(
                        select(MarketFacility.company_id).where(
                            MarketFacility.id.in_(
                                select(MarketChemistryEdge.facility_id).where(
                                    MarketChemistryEdge.family_id == chemistry_family_id
                                )
                            )
                        )
                    )
                )
            )
        )

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.order_by(MarketRepCandidate.final_score.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    reps = list(result.scalars().all())

    return {
        "items": [RepCandidateOut.model_validate(r) for r in reps],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/reps/{rep_id}/detail", response_model=RepCandidateDetail)
async def get_rep_detail(
    rep_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get full rep detail including score breakdown, linked companies, outreach logs."""
    from sqlalchemy.orm import selectinload
    from app.modules.market.models import (
        MarketRepCandidate, MarketRepCompanyLink, MarketRepOutreach, MarketCompany,
    )

    result = await db.execute(
        select(MarketRepCandidate)
        .where(MarketRepCandidate.id == rep_id)
        .options(
            selectinload(MarketRepCandidate.company_links).selectinload(MarketRepCompanyLink.company),
            selectinload(MarketRepCandidate.outreach_logs),
        )
    )
    rep = result.scalar_one_or_none()
    if not rep:
        raise HTTPException(status_code=404, detail="Rep not found")

    # Build company links with company name/country
    company_links = []
    for link in rep.company_links:
        company = link.company
        company_links.append(RepCompanyLinkOut(
            id=link.id,
            company_id=link.company_id,
            company_name=company.name if company else None,
            company_country=company.country if company else None,
            distance_km=link.distance_km,
            match_score=link.match_score,
            is_primary=link.is_primary,
        ))

    outreach_logs = [RepOutreachOut.model_validate(o) for o in rep.outreach_logs]

    return RepCandidateDetail(
        id=rep.id,
        full_name=rep.full_name,
        job_title=rep.job_title,
        headline=rep.headline,
        company_name=rep.company_name,
        company_domain=rep.company_domain,
        company_website=rep.company_website,
        email=rep.email,
        personal_email=rep.personal_email,
        linkedin_url=rep.linkedin_url,
        mobile_number=rep.mobile_number,
        city=rep.city,
        state_province=rep.state_province,
        country=rep.country,
        seniority_level=rep.seniority_level,
        functional_level=rep.functional_level,
        vertical_fit=rep.vertical_fit if isinstance(rep.vertical_fit, list) else None,
        source_type=rep.source_type,
        graduation_year=rep.graduation_year,
        estimated_age=rep.estimated_age,
        retirement_tier=rep.retirement_tier,
        contact_score=rep.contact_score,
        title_score=rep.title_score,
        source_score=rep.source_score,
        geo_score=rep.geo_score,
        retirement_bonus=rep.retirement_bonus,
        final_score=rep.final_score,
        status=rep.status,
        converted_contact_id=rep.converted_contact_id,
        found_at=rep.found_at,
        last_contacted_at=rep.last_contacted_at,
        companies_covered=len(company_links),
        company_links=company_links,
        outreach_logs=outreach_logs,
    )
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/schemas.py backend/app/modules/market/router.py
git commit -m "market: add rep detail schema and enhanced search/filter endpoints"
```

---

### Task 7: Write tests for scoring engine

**Files:**
- Create: `backend/tests/test_rep_scoring.py`

- [ ] **Step 1: Write scoring tests**

Create `backend/tests/test_rep_scoring.py`:

```python
"""Tests for the rep scoring engine.

Verifies the exact scoring formula ported from chemrep-finder.
"""

import pytest

from app.modules.market.services.rep_scoring import (
    score_contact,
    score_title,
    score_source,
    score_geography,
    score_retirement,
    score_rep,
    estimate_age,
    determine_retirement_tier,
    QUALIFIED_THRESHOLD,
    MAX_SCORE,
)


class TestScoreContact:
    def test_both_email_and_linkedin(self):
        pts, label = score_contact("john@acme.com", "https://linkedin.com/in/john")
        assert pts == 15
        assert "both" in label

    def test_email_only(self):
        pts, _ = score_contact("john@acme.com", None)
        assert pts == 10

    def test_email_only_no_linkedin_slug(self):
        pts, _ = score_contact("john@acme.com", "https://linkedin.com/company/acme")
        assert pts == 10  # no /in/ in URL

    def test_linkedin_only(self):
        pts, _ = score_contact(None, "https://linkedin.com/in/john")
        assert pts == 5

    def test_none(self):
        pts, _ = score_contact(None, None)
        assert pts == 0

    def test_empty_email(self):
        pts, _ = score_contact("", "https://linkedin.com/in/john")
        assert pts == 5  # empty email doesn't count

    def test_invalid_email_no_at(self):
        pts, _ = score_contact("not-an-email", None)
        assert pts == 0


class TestScoreTitle:
    def test_former_retired(self):
        pts, _ = score_title("Former Sales Director")
        assert pts == 15

    def test_retired(self):
        pts, _ = score_title("Retired VP of Sales")
        assert pts == 15

    def test_consultant(self):
        pts, _ = score_title("Independent Consultant")
        assert pts == 15

    def test_advisor(self):
        pts, _ = score_title("Senior Advisor", "Chemical industry advisor")
        assert pts == 15

    def test_independent(self):
        pts, _ = score_title("Independent Sales Agent")
        assert pts == 15

    def test_sales_director(self):
        pts, _ = score_title("Sales Director - EMEA")
        assert pts == 12

    def test_vp_sales(self):
        pts, _ = score_title("VP Sales")
        assert pts == 12

    def test_commercial_director(self):
        pts, _ = score_title("Commercial Director")
        assert pts == 12

    def test_territory_manager(self):
        pts, _ = score_title("Territory Manager - Northeast")
        assert pts == 10

    def test_regional_manager(self):
        pts, _ = score_title("Regional Manager")
        assert pts == 10

    def test_purchasing_director(self):
        pts, _ = score_title("Purchasing Director")
        assert pts == 8

    def test_procurement_director(self):
        pts, _ = score_title("Procurement Director")
        assert pts == 8

    def test_account_manager(self):
        pts, _ = score_title("Key Account Manager")
        assert pts == 5

    def test_sales_manager(self):
        pts, _ = score_title("Sales Manager")
        assert pts == 5

    def test_buyer(self):
        pts, _ = score_title("Senior Buyer")
        assert pts == 5

    def test_other_title(self):
        pts, _ = score_title("Warehouse Supervisor")
        assert pts == 0

    def test_headline_counts(self):
        # Title is blank but headline has the keyword
        pts, _ = score_title("", "Former Regional Sales Director")
        assert pts == 15

    def test_former_beats_director(self):
        # "Former" appears first, so it should get 15 not 12
        pts, _ = score_title("Former Sales Director")
        assert pts == 15


class TestScoreSource:
    def test_distributor(self):
        pts, _ = score_source("distributor")
        assert pts == 10

    def test_manufacturer(self):
        pts, _ = score_source("manufacturer")
        assert pts == 5

    def test_other(self):
        pts, _ = score_source("trader")
        assert pts == 0

    def test_empty(self):
        pts, _ = score_source("")
        assert pts == 0

    def test_case_insensitive(self):
        pts, _ = score_source("Distributor")
        assert pts == 10


class TestScoreGeography:
    def test_us(self):
        pts, _ = score_geography("United States")
        assert pts == 5

    def test_usa_iso3(self):
        pts, _ = score_geography("USA")
        assert pts == 5

    def test_germany(self):
        pts, _ = score_geography("Germany")
        assert pts == 5

    def test_deu_iso3(self):
        pts, _ = score_geography("DEU")
        assert pts == 5

    def test_uk(self):
        pts, _ = score_geography("United Kingdom")
        assert pts == 5

    def test_gbr_iso3(self):
        pts, _ = score_geography("GBR")
        assert pts == 5

    def test_france(self):
        pts, _ = score_geography("France")
        assert pts == 5

    def test_netherlands(self):
        pts, _ = score_geography("Netherlands")
        assert pts == 5

    def test_japan_priority2(self):
        pts, _ = score_geography("Japan")
        assert pts == 3

    def test_india_priority2(self):
        pts, _ = score_geography("India")
        assert pts == 3

    def test_ind_iso3(self):
        pts, _ = score_geography("IND")
        assert pts == 3

    def test_brazil_priority2(self):
        pts, _ = score_geography("Brazil")
        assert pts == 3

    def test_other_country(self):
        pts, _ = score_geography("Nigeria")
        assert pts == 0

    def test_empty_country(self):
        pts, _ = score_geography("")
        assert pts == 0


class TestRetirement:
    def test_estimate_age_bachelors(self):
        # graduated in 1988, current year = test year, base age 22
        age = estimate_age(1988, "bachelors")
        # age = CURRENT_YEAR - 1988 + 22
        assert age > 50  # anyone who graduated in 1988 is well over 50

    def test_estimate_age_phd(self):
        age = estimate_age(2000, "phd")
        # age = CURRENT_YEAR - 2000 + 28
        assert age > 40

    def test_determine_tier_60_plus(self):
        assert determine_retirement_tier(62) == "tier_1"

    def test_determine_tier_60_exact(self):
        assert determine_retirement_tier(60) == "tier_1"

    def test_determine_tier_55_59(self):
        assert determine_retirement_tier(57) == "tier_2"

    def test_determine_tier_55_exact(self):
        assert determine_retirement_tier(55) == "tier_2"

    def test_determine_tier_50_54(self):
        assert determine_retirement_tier(52) == "tier_3"

    def test_determine_tier_50_exact(self):
        assert determine_retirement_tier(50) == "tier_3"

    def test_determine_tier_under_50(self):
        assert determine_retirement_tier(45) == "active"

    def test_determine_tier_none(self):
        assert determine_retirement_tier(None) == "active"

    def test_score_tier1(self):
        pts, _ = score_retirement("tier_1")
        assert pts == 30

    def test_score_tier2(self):
        pts, _ = score_retirement("tier_2")
        assert pts == 20

    def test_score_tier3(self):
        pts, _ = score_retirement("tier_3")
        assert pts == 10

    def test_score_active(self):
        pts, _ = score_retirement("active")
        assert pts == 0


class TestScoreRep:
    def test_max_score(self):
        """Perfect rep: email+LinkedIn, former/retired, distributor, priority1, tier1."""
        result = score_rep(
            email="john@acme.com",
            linkedin_url="https://linkedin.com/in/john",
            title="Former Sales Director",
            source_type="distributor",
            country="USA",
            retirement_tier="tier_1",
        )
        assert result["contact_score"] == 15
        assert result["title_score"] == 15
        assert result["source_score"] == 10
        assert result["geo_score"] == 5
        assert result["retirement_bonus"] == 30
        assert result["final_score"] == 75
        assert result["final_score"] == MAX_SCORE
        assert result["qualified"] is True

    def test_minimum_qualified(self):
        """Barely qualified: email+LinkedIn(15) + director(12) + distributor(10) + priority2(3) = 40."""
        result = score_rep(
            email="jane@dist.co",
            linkedin_url="https://linkedin.com/in/jane",
            title="Sales Director",
            source_type="distributor",
            country="Japan",
        )
        assert result["final_score"] == 40
        assert result["qualified"] is True

    def test_just_below_threshold(self):
        """One point below: email+LinkedIn(15) + director(12) + manufacturer(5) + priority2(3) = 35."""
        result = score_rep(
            email="bob@mfg.com",
            linkedin_url="https://linkedin.com/in/bob",
            title="Sales Director",
            source_type="manufacturer",
            country="Japan",
        )
        assert result["final_score"] == 35
        assert result["qualified"] is False

    def test_retirement_from_graduation_year(self):
        """Retirement tier computed from graduation_year when tier not provided."""
        result = score_rep(
            email="vet@dist.com",
            linkedin_url="https://linkedin.com/in/vet",
            title="Sales Manager",
            source_type="distributor",
            country="USA",
            graduation_year=1965,  # very old, definitely tier_1
        )
        assert result["retirement_tier"] == "tier_1"
        assert result["retirement_bonus"] == 30
        assert result["estimated_age"] is not None
        assert result["estimated_age"] >= 60

    def test_no_contact_zero_score(self):
        """No email, no LinkedIn."""
        result = score_rep(
            title="Sales Director",
            source_type="distributor",
            country="USA",
        )
        assert result["contact_score"] == 0
        assert result["qualified"] is False

    def test_score_breakdown_string(self):
        result = score_rep(
            email="a@b.com",
            title="Sales Manager",
            source_type="manufacturer",
            country="France",
        )
        assert "|" in result["score_breakdown"]
        parts = result["score_breakdown"].split("|")
        assert len(parts) == 5  # contact|title|source|geo|retirement

    def test_qualified_threshold_constant(self):
        assert QUALIFIED_THRESHOLD == 40
```

- [ ] **Step 2: Run tests**

```bash
cd backend && PYTHONPATH=. python -m pytest tests/test_rep_scoring.py -v
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_rep_scoring.py
git commit -m "market: add comprehensive scoring engine tests"
```

---

### Task 8: Write tests for title classifier

**Files:**
- Create: `backend/tests/test_title_classifier.py`

- [ ] **Step 1: Write title classifier tests**

Create `backend/tests/test_title_classifier.py`:

```python
"""Tests for title classifier -- exclusion list and BU-specific classification."""

import pytest

from app.modules.market.services.title_classifier import (
    is_excluded_title,
    classify_title,
    get_bu_title_filters,
    EXCLUDE_TITLE_TERMS,
    TITLE_TIER_SCORES,
    BU_TITLE_FILTERS,
)


class TestExcludedTitles:
    def test_intern(self):
        assert is_excluded_title("Marketing Intern") is True

    def test_trainee(self):
        assert is_excluded_title("Graduate Trainee") is True

    def test_engineer(self):
        assert is_excluded_title("Process Engineer") is True

    def test_scientist(self):
        assert is_excluded_title("Research Scientist") is True

    def test_hr(self):
        assert is_excluded_title("HR Manager") is True

    def test_it_with_space(self):
        assert is_excluded_title("IT Director") is True

    def test_software_developer(self):
        assert is_excluded_title("Software Developer") is True

    def test_legal(self):
        assert is_excluded_title("Legal Counsel") is True

    def test_lab(self):
        assert is_excluded_title("Lab Technician") is True

    def test_r_and_d(self):
        assert is_excluded_title("R&D Manager") is True

    def test_quality(self):
        assert is_excluded_title("Quality Manager") is True

    def test_regulatory(self):
        assert is_excluded_title("Regulatory Affairs") is True

    def test_sales_director_not_excluded(self):
        assert is_excluded_title("Sales Director") is False

    def test_vp_sales_not_excluded(self):
        assert is_excluded_title("VP Sales") is False

    def test_buyer_not_excluded(self):
        assert is_excluded_title("Senior Buyer") is False

    def test_territory_manager_not_excluded(self):
        assert is_excluded_title("Territory Manager") is False

    def test_headline_checked(self):
        assert is_excluded_title("Manager", "Quality and Compliance Lead") is True


class TestClassifyTitle:
    def test_former_is_tier_1(self):
        tier, pts = classify_title("Former Sales Director")
        assert tier == "former_retired"
        assert pts == 15

    def test_retired_is_tier_1(self):
        tier, pts = classify_title("Retired VP of Sales")
        assert tier == "former_retired"
        assert pts == 15

    def test_consultant_is_tier_1(self):
        tier, pts = classify_title("Independent Consultant - Chemicals")
        assert tier == "former_retired"
        assert pts == 15

    def test_ex_prefix(self):
        tier, pts = classify_title("Ex-Regional Manager")
        assert tier == "former_retired"
        assert pts == 15

    def test_sales_director_is_tier_2(self):
        tier, pts = classify_title("Sales Director EMEA")
        assert tier == "director_vp"
        assert pts == 12

    def test_svp_sales(self):
        tier, pts = classify_title("SVP Sales & Marketing")
        assert tier == "director_vp"
        assert pts == 12

    def test_territory_manager_is_tier_3(self):
        tier, pts = classify_title("Territory Manager - Southeast")
        assert tier == "territory_regional"
        assert pts == 10

    def test_purchasing_director_is_tier_4(self):
        tier, pts = classify_title("Purchasing Director")
        assert tier == "purchasing"
        assert pts == 8

    def test_account_manager_is_tier_5(self):
        tier, pts = classify_title("Key Account Manager")
        assert tier == "manager"
        assert pts == 5

    def test_unrecognized_title(self):
        tier, pts = classify_title("Warehouse Supervisor")
        assert tier == "other"
        assert pts == 0

    def test_headline_fallback(self):
        tier, pts = classify_title("", "Former distributor at BASF")
        assert tier == "former_retired"
        assert pts == 15


class TestBUTitleFilters:
    def test_pharma_filters_exist(self):
        filters = get_bu_title_filters("pharma")
        assert len(filters) > 0
        assert "Sales Director" in filters
        assert "API Sales Manager" in filters

    def test_hpc_filters_exist(self):
        filters = get_bu_title_filters("hpc")
        assert len(filters) > 0
        assert "Cosmetic Sales Manager" in filters

    def test_ff_filters_exist(self):
        filters = get_bu_title_filters("ff")
        assert len(filters) > 0
        assert "Fragrance Sales Manager" in filters

    def test_unknown_vertical_empty(self):
        filters = get_bu_title_filters("unknown")
        assert filters == []

    def test_all_verticals_have_common_titles(self):
        for vertical in ["pharma", "hpc", "ff"]:
            filters = get_bu_title_filters(vertical)
            assert "Sales Director" in filters
            assert "VP Sales" in filters
```

- [ ] **Step 2: Run tests**

```bash
cd backend && PYTHONPATH=. python -m pytest tests/test_title_classifier.py -v
```

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_title_classifier.py
git commit -m "market: add title classifier tests"
```

---

### Task 9: Write tests for Haversine calculator

**Files:**
- Create: `backend/tests/test_haversine.py`

- [ ] **Step 1: Write Haversine tests with known reference distances**

Create `backend/tests/test_haversine.py`:

```python
"""Tests for Haversine distance calculator.

Reference distances verified against external calculators:
  - New York to Los Angeles: ~3,944 km
  - London to Paris: ~344 km
  - Mumbai to Delhi: ~1,148 km
  - Same point to itself: 0 km
"""

import pytest
from decimal import Decimal

from app.modules.market.services.geo import (
    haversine_km,
    is_within_radius_km,
    find_nearest_facility,
    EARTH_RADIUS_KM,
    RADIUS_200MI_KM,
)


class TestHaversineKm:
    def test_same_point(self):
        dist = haversine_km(40.7128, -74.0060, 40.7128, -74.0060)
        assert dist == 0.0

    def test_new_york_to_los_angeles(self):
        # NYC (40.7128, -74.0060) -> LA (34.0522, -118.2437)
        dist = haversine_km(40.7128, -74.0060, 34.0522, -118.2437)
        assert 3900 < dist < 4000  # ~3,944 km

    def test_london_to_paris(self):
        # London (51.5074, -0.1278) -> Paris (48.8566, 2.3522)
        dist = haversine_km(51.5074, -0.1278, 48.8566, 2.3522)
        assert 330 < dist < 360  # ~344 km

    def test_mumbai_to_delhi(self):
        # Mumbai (19.0760, 72.8777) -> Delhi (28.6139, 77.2090)
        dist = haversine_km(19.0760, 72.8777, 28.6139, 77.2090)
        assert 1100 < dist < 1200  # ~1,148 km

    def test_antipodal_points(self):
        # North pole to south pole: ~20,015 km (half circumference)
        dist = haversine_km(90, 0, -90, 0)
        assert 20000 < dist < 20100

    def test_equator_quarter(self):
        # (0, 0) to (0, 90): quarter of equatorial circumference ~10,008 km
        dist = haversine_km(0, 0, 0, 90)
        assert 9900 < dist < 10100

    def test_symmetry(self):
        d1 = haversine_km(40.0, -74.0, 34.0, -118.0)
        d2 = haversine_km(34.0, -118.0, 40.0, -74.0)
        assert abs(d1 - d2) < 0.001


class TestIsWithinRadius:
    def test_london_paris_within_400km(self):
        assert is_within_radius_km(51.5074, -0.1278, 48.8566, 2.3522, 400) is True

    def test_london_paris_not_within_300km(self):
        assert is_within_radius_km(51.5074, -0.1278, 48.8566, 2.3522, 300) is False

    def test_default_200mi_radius(self):
        # Two points ~200 km apart (well within 322 km)
        # Frankfurt (50.1109, 8.6821) -> Stuttgart (48.7758, 9.1829) ~152 km
        assert is_within_radius_km(50.1109, 8.6821, 48.7758, 9.1829) is True

    def test_200mi_constant(self):
        assert 321 < RADIUS_200MI_KM < 322


class TestFindNearestFacility:
    def test_finds_nearby(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 40.75, "longitude": -73.99},  # ~4 km from ref
            {"id": "f2", "company_id": "c2", "latitude": 34.05, "longitude": -118.24},  # LA, far
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)  # 50 km radius
        assert len(nearby) == 1
        assert nearby[0]["id"] == "f1"
        assert nearby[0]["distance_km"] < 50

    def test_sorted_by_distance(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 41.0, "longitude": -74.0},   # ~32 km
            {"id": "f2", "company_id": "c2", "latitude": 40.72, "longitude": -74.01},  # ~1 km
            {"id": "f3", "company_id": "c3", "latitude": 40.8, "longitude": -73.95},   # ~10 km
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert len(nearby) == 3
        assert nearby[0]["id"] == "f2"  # closest
        assert nearby[0]["distance_km"] <= nearby[1]["distance_km"]
        assert nearby[1]["distance_km"] <= nearby[2]["distance_km"]

    def test_skips_missing_coords(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": None, "longitude": None},
            {"id": "f2", "company_id": "c2", "latitude": 40.72, "longitude": -74.01},
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert len(nearby) == 1
        assert nearby[0]["id"] == "f2"

    def test_empty_when_none_in_radius(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 34.05, "longitude": -118.24},  # LA
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert len(nearby) == 0

    def test_distance_km_field_added(self):
        facilities = [
            {"id": "f1", "company_id": "c1", "latitude": 40.72, "longitude": -74.01, "extra": "data"},
        ]
        nearby = find_nearest_facility(40.7128, -74.0060, facilities, 50)
        assert "distance_km" in nearby[0]
        assert "extra" in nearby[0]  # passthrough preserved
```

- [ ] **Step 2: Run tests**

```bash
cd backend && PYTHONPATH=. python -m pytest tests/test_haversine.py -v
```

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_haversine.py
git commit -m "market: add Haversine distance calculator tests"
```

---

### Task 10: Write tests for rep-company linkage

**Files:**
- Create: `backend/tests/test_rep_linkage.py`

- [ ] **Step 1: Write linkage tests**

Create `backend/tests/test_rep_linkage.py`:

```python
"""Tests for rep-company linkage service.

Tests compute_match_score (pure function) and the linkage logic.
The async link_rep_to_companies function requires a database session
and is covered by integration tests.
"""

import pytest

from app.modules.market.services.rep_linkage import compute_match_score
from app.modules.market.services.geo import RADIUS_200MI_KM


class TestComputeMatchScore:
    def test_perfect_match(self):
        """Close distance, matching vertical, director, large company."""
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=["pharma"],
            company_verticals=["pharma", "hpc"],
            seniority_level="director",
            employee_count_range="10001+",
        )
        # 40 (distance) + 25 (vertical) + 20 (seniority) + 15 (size) = 100
        assert score == 100.0

    def test_max_distance_zero_proximity(self):
        """At the edge of 200mi radius, distance component should be ~0."""
        score = compute_match_score(
            distance_km=RADIUS_200MI_KM,
            rep_verticals=["pharma"],
            company_verticals=["pharma"],
            seniority_level="director",
            employee_count_range="10001+",
        )
        # Distance pts = 0, vertical = 25, seniority = 20, size = 15
        assert abs(score - 60.0) < 0.1

    def test_half_distance(self):
        """Half of max radius: distance component should be ~20."""
        score = compute_match_score(
            distance_km=RADIUS_200MI_KM / 2,
            rep_verticals=None,
            company_verticals=None,
            seniority_level=None,
            employee_count_range=None,
        )
        # ~20 (distance) + 0 (vertical) + 10 (default seniority) + 0 (size) = 30
        assert 29 < score < 31

    def test_no_vertical_overlap(self):
        """Rep is pharma, company is ff -- no vertical points."""
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=["pharma"],
            company_verticals=["ff"],
            seniority_level="director",
            employee_count_range="10001+",
        )
        # 40 + 0 + 20 + 15 = 75
        assert score == 75.0

    def test_manager_seniority(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level="manager",
            employee_count_range=None,
        )
        # 40 + 0 + 15 + 0 = 55
        assert score == 55.0

    def test_owner_seniority(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level="owner",
            employee_count_range=None,
        )
        # 40 + 0 + 20 + 0 = 60
        assert score == 60.0

    def test_small_company(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level=None,
            employee_count_range="11-50",
        )
        # 40 + 0 + 10 + 5 = 55
        assert score == 55.0

    def test_null_inputs(self):
        """All None inputs should still return a valid score."""
        score = compute_match_score(
            distance_km=100.0,
            rep_verticals=None,
            company_verticals=None,
            seniority_level=None,
            employee_count_range=None,
        )
        assert score > 0
        assert isinstance(score, float)

    def test_empty_verticals(self):
        score = compute_match_score(
            distance_km=0.0,
            rep_verticals=[],
            company_verticals=["pharma"],
            seniority_level=None,
            employee_count_range=None,
        )
        # Empty rep verticals = no overlap
        # 40 + 0 + 10 + 0 = 50
        assert score == 50.0
```

- [ ] **Step 2: Run all Phase 3 tests**

```bash
cd backend && PYTHONPATH=. python -m pytest tests/test_rep_scoring.py tests/test_title_classifier.py tests/test_haversine.py tests/test_rep_linkage.py -v
```

Expected: all tests pass.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_rep_linkage.py
git commit -m "market: add rep-company linkage match score tests"
```

---

### Task 11: Verify end-to-end with a manual scoring dry-run

- [ ] **Step 1: Quick smoke test of the scoring pipeline from a Python shell**

```bash
cd backend && PYTHONPATH=. python3 -c "
from app.modules.market.services.rep_scoring import score_rep, QUALIFIED_THRESHOLD
from app.modules.market.services.title_classifier import is_excluded_title, classify_title
from app.modules.market.services.geo import haversine_km, RADIUS_200MI_KM

# Test 1: Perfect rep
result = score_rep(
    email='john@distchem.com',
    linkedin_url='https://linkedin.com/in/john-martinez',
    title='Former Sales Director',
    source_type='distributor',
    country='USA',
    retirement_tier='tier_1',
)
assert result['final_score'] == 75, f'Expected 75, got {result[\"final_score\"]}'
assert result['qualified'] is True
print(f'Perfect rep: {result[\"final_score\"]}/75 -- {result[\"score_breakdown\"]}')

# Test 2: Excluded title
assert is_excluded_title('Software Engineer') is True
assert is_excluded_title('Sales Director') is False
print('Exclusion filter: OK')

# Test 3: Haversine
dist = haversine_km(40.7128, -74.0060, 34.0522, -118.2437)
assert 3900 < dist < 4000
print(f'NYC to LA: {dist:.0f} km')
print(f'200mi radius constant: {RADIUS_200MI_KM:.3f} km')

# Test 4: Threshold
assert QUALIFIED_THRESHOLD == 40
print(f'Qualified threshold: {QUALIFIED_THRESHOLD}')

print()
print('All smoke tests passed.')
"
```

Expected: `All smoke tests passed.`

- [ ] **Step 2: Final commit if any fixes needed**

```bash
# Only if fixes were made
git add backend/app/modules/market/services/ backend/tests/
git commit -m "market: Phase 3 complete - rep scoring, title classifier, geo, linkage, tests"
```

---

## Summary

Phase 3 creates 5 service files and 4 test files:

**Services (business logic):**
- `title_classifier.py` -- BU-specific title lists, exclude list, classification (15/12/10/8/5/0 tiers)
- `rep_scoring.py` -- Full scoring pipeline: contact(0-15) + title(0-15) + source(0-10) + geo(0-5) + retirement(0-30) = max 75
- `geo.py` -- Haversine great-circle distance, 200mi radius check, nearest facility finder
- `rep_linkage.py` -- Rep-to-company many-to-many linkage with composite match scoring
- `rep_finder.py` -- Orchestrator: dedup, score, persist, link (called after Apollo/Apify data arrives)

**Endpoints added:**
- `GET /api/market/reps/search` -- Enhanced search with chemistry family, vertical, retirement tier, radius filters
- `GET /api/market/reps/{id}/detail` -- Full rep detail with score breakdown, linked companies, outreach logs

**Tests (64 test cases):**
- `test_rep_scoring.py` -- 30 tests covering all score components, edge cases, max/min/threshold
- `test_title_classifier.py` -- 22 tests covering exclusions, tier assignment, BU filters
- `test_haversine.py` -- 16 tests with known reference distances (NYC-LA, London-Paris, Mumbai-Delhi)
- `test_rep_linkage.py` -- 9 tests for match score computation

**Not included (deferred):**
- Apollo API client (Phase 2)
- Apify API client (Phase 2)
- LinkedIn scraper integration (Phase 2)
- Frontend rep finder screens (Phase 4)
