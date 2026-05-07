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
