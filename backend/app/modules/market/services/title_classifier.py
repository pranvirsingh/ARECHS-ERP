"""BU-specific title classification for rep scoring.

Title matching uses substring search (contains), not exact match.
Exclusion list is checked first -- if any exclude term appears in the
combined title+headline, the person is filtered out before scoring.

Ported from: _other_projects/chemrep-finder/validate-leads.py
"""

from typing import Literal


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
