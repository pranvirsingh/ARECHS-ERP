"""Normalization + geocoding service for market map entities.

Responsibilities:
1. Company name canonicalization (strip suffixes, normalize unicode)
2. Country name -> ISO 3166-1 alpha-3 conversion
3. Address -> lat/lng via Nominatim (1 req/sec, in-memory cache)
"""

import asyncio
import logging
import re
import time
import unicodedata
from decimal import Decimal
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Company name suffix patterns to strip for matching
# ---------------------------------------------------------------------------
# CONSERVATIVE suffix stripping — only legal entity designations.
# Do NOT strip business words like International, Solutions, Group, Industries.
# MPS RA/SP tracker canonicalize() is the reference for this pattern.
_SUFFIX_PATTERNS = [
    # English legal entity suffixes ONLY
    r"\b(?:inc|incorporated)\b\.?",
    r"\b(?:corp|corporation)\b\.?",
    r"\b(?:ltd|limited)\b\.?",
    r"\b(?:llc|llp|lp)\b\.?",
    r"\b(?:plc)\b\.?",
    r"\b(?:co)\b\.(?!\w)",  # "Co." at end only (not "Company" or "Cosmetics")
    # Indian
    r"\b(?:pvt\.?\s*ltd\.?|private\s+limited)\b\.?",
    # German
    r"\b(?:gmbh|e\.?v\.?)\b\.?",
    # French
    r"\b(?:sarl|eurl)\b\.?",
    # Italian / Spanish
    r"\b(?:s\.?p\.?a\.?|s\.?r\.?l\.?)\b\.?",
    # Japanese
    r"\b(?:k\.?k\.?|kabushiki kaisha)\b\.?",
]

_SUFFIX_RE = re.compile(
    "|".join(f"({p})" for p in _SUFFIX_PATTERNS),
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Country name -> ISO 3166-1 alpha-3 lookup
# ---------------------------------------------------------------------------
_COUNTRY_MAP: dict[str, str] = {
    # Full names
    "united states": "USA", "united states of america": "USA", "us": "USA", "usa": "USA",
    "india": "IND", "in": "IND",
    "china": "CHN", "cn": "CHN", "peoples republic of china": "CHN",
    "germany": "DEU", "de": "DEU", "deutschland": "DEU",
    "france": "FRA", "fr": "FRA",
    "united kingdom": "GBR", "uk": "GBR", "gb": "GBR", "great britain": "GBR", "england": "GBR",
    "italy": "ITA", "it": "ITA", "italia": "ITA",
    "japan": "JPN", "jp": "JPN",
    "south korea": "KOR", "korea": "KOR", "kr": "KOR", "republic of korea": "KOR",
    "brazil": "BRA", "br": "BRA", "brasil": "BRA",
    "canada": "CAN", "ca": "CAN",
    "australia": "AUS", "au": "AUS",
    "spain": "ESP", "es": "ESP", "espana": "ESP",
    "netherlands": "NLD", "nl": "NLD", "holland": "NLD",
    "switzerland": "CHE", "ch": "CHE", "suisse": "CHE", "schweiz": "CHE",
    "sweden": "SWE", "se": "SWE",
    "denmark": "DNK", "dk": "DNK",
    "belgium": "BEL", "be": "BEL",
    "austria": "AUT", "at": "AUT",
    "ireland": "IRL", "ie": "IRL",
    "portugal": "PRT", "pt": "PRT",
    "mexico": "MEX", "mx": "MEX",
    "argentina": "ARG", "ar": "ARG",
    "colombia": "COL", "co": "COL",
    "israel": "ISR", "il": "ISR",
    "iceland": "ISL", "is": "ISL",
    "singapore": "SGP", "sg": "SGP",
    "indonesia": "IDN", "id": "IDN",
    "thailand": "THA", "th": "THA",
    "vietnam": "VNM", "vn": "VNM",
    "pakistan": "PAK", "pk": "PAK",
    "bangladesh": "BGD", "bd": "BGD",
    "turkey": "TUR", "tr": "TUR", "turkiye": "TUR",
    "south africa": "ZAF", "za": "ZAF",
    "egypt": "EGY", "eg": "EGY",
    "nigeria": "NGA", "ng": "NGA",
    "kenya": "KEN", "ke": "KEN",
    "saudi arabia": "SAU", "sa": "SAU",
    "uae": "ARE", "united arab emirates": "ARE", "ae": "ARE",
    "russia": "RUS", "ru": "RUS", "russian federation": "RUS",
    "poland": "POL", "pl": "POL",
    "czech republic": "CZE", "cz": "CZE", "czechia": "CZE",
    "hungary": "HUN", "hu": "HUN",
    "romania": "ROU", "ro": "ROU",
    "greece": "GRC", "gr": "GRC",
    "finland": "FIN", "fi": "FIN",
    "norway": "NOR", "no": "NOR",
    "new zealand": "NZL", "nz": "NZL",
    "taiwan": "TWN", "tw": "TWN",
    "philippines": "PHL", "ph": "PHL",
    "malaysia": "MYS", "my": "MYS",
    "chile": "CHL", "cl": "CHL",
    "peru": "PER", "pe": "PER",
    "jordan": "JOR", "jo": "JOR",
    "iran": "IRN", "ir": "IRN",
    "iraq": "IRQ", "iq": "IRQ",
    "morocco": "MAR", "ma": "MAR",
    "tunisia": "TUN", "tn": "TUN",
    "algeria": "DZA", "dz": "DZA",
    "puerto rico": "PRI", "pr": "PRI",
    "bangladesh": "BGD",
    "sri lanka": "LKA", "lk": "LKA",
    "nepal": "NPL", "np": "NPL",
    "luxembourg": "LUX", "lu": "LUX",
}

# Also accept ISO alpha-3 codes directly
for v in set(_COUNTRY_MAP.values()):
    _COUNTRY_MAP[v.lower()] = v

# ---------------------------------------------------------------------------
# ISO 3166-1 alpha-3 -> alpha-2 for Nominatim countrycodes parameter
# ---------------------------------------------------------------------------
_ISO3_TO_ISO2: dict[str, str] = {
    "USA": "us", "IND": "in", "CHN": "cn", "DEU": "de", "FRA": "fr",
    "GBR": "gb", "ITA": "it", "JPN": "jp", "KOR": "kr", "BRA": "br",
    "CAN": "ca", "AUS": "au", "ESP": "es", "NLD": "nl", "CHE": "ch",
    "SWE": "se", "DNK": "dk", "BEL": "be", "AUT": "at", "IRL": "ie",
    "PRT": "pt", "MEX": "mx", "ARG": "ar", "COL": "co", "ISR": "il",
    "ISL": "is", "SGP": "sg", "IDN": "id", "THA": "th", "VNM": "vn",
    "PAK": "pk", "BGD": "bd", "TUR": "tr", "ZAF": "za", "EGY": "eg",
    "NGA": "ng", "KEN": "ke", "SAU": "sa", "ARE": "ae", "RUS": "ru",
    "POL": "pl", "CZE": "cz", "HUN": "hu", "ROU": "ro", "GRC": "gr",
    "FIN": "fi", "NOR": "no", "NZL": "nz", "TWN": "tw", "PHL": "ph",
    "MYS": "my", "CHL": "cl", "PER": "pe", "JOR": "jo", "IRN": "ir",
    "IRQ": "iq", "MAR": "ma", "TUN": "tn", "DZA": "dz", "PRI": "pr",
    "LKA": "lk", "NPL": "np", "LUX": "lu", "SVN": "si", "HRV": "hr",
    "SVK": "sk", "BGR": "bg", "SRB": "rs", "UKR": "ua", "LTU": "lt",
    "LVA": "lv", "EST": "ee", "CYP": "cy", "MLT": "mt", "ETH": "et",
    "LAO": "la", "MMR": "mm", "KHM": "kh", "DOM": "do", "CRI": "cr",
    "PAN": "pa", "ECU": "ec", "URY": "uy", "BOL": "bo", "PRY": "py",
    "GTM": "gt", "HND": "hn", "SLV": "sv", "NIC": "ni", "CUB": "cu",
    "JAM": "jm", "TTO": "tt", "BHR": "bh", "QAT": "qa", "KWT": "kw",
    "OMN": "om", "LBN": "lb", "GHA": "gh", "TZA": "tz", "UGA": "ug",
    "SEN": "sn", "CMR": "cm", "CIV": "ci", "MDG": "mg", "MOZ": "mz",
    "AGO": "ao", "ZMB": "zm", "ZWE": "zw", "BWA": "bw", "NAM": "na",
    "MUS": "mu",
}

# ---------------------------------------------------------------------------
# ISO 3166-1 alpha-3 -> full country name for Nominatim free-text fallback
# ---------------------------------------------------------------------------
_ISO3_TO_NAME: dict[str, str] = {
    "USA": "United States", "IND": "India", "CHN": "China",
    "DEU": "Germany", "FRA": "France", "GBR": "United Kingdom",
    "ITA": "Italy", "JPN": "Japan", "KOR": "South Korea",
    "BRA": "Brazil", "CAN": "Canada", "AUS": "Australia",
    "ESP": "Spain", "NLD": "Netherlands", "CHE": "Switzerland",
    "SWE": "Sweden", "DNK": "Denmark", "BEL": "Belgium",
    "AUT": "Austria", "IRL": "Ireland", "PRT": "Portugal",
    "MEX": "Mexico", "ARG": "Argentina", "COL": "Colombia",
    "ISR": "Israel", "ISL": "Iceland", "SGP": "Singapore",
    "IDN": "Indonesia", "THA": "Thailand", "VNM": "Vietnam",
    "PAK": "Pakistan", "BGD": "Bangladesh", "TUR": "Turkey",
    "ZAF": "South Africa", "EGY": "Egypt", "NGA": "Nigeria",
    "KEN": "Kenya", "SAU": "Saudi Arabia", "ARE": "United Arab Emirates",
    "RUS": "Russia", "POL": "Poland", "CZE": "Czech Republic",
    "HUN": "Hungary", "ROU": "Romania", "GRC": "Greece",
    "FIN": "Finland", "NOR": "Norway", "NZL": "New Zealand",
    "TWN": "Taiwan", "PHL": "Philippines", "MYS": "Malaysia",
    "CHL": "Chile", "PER": "Peru", "JOR": "Jordan",
    "IRN": "Iran", "IRQ": "Iraq", "MAR": "Morocco",
    "TUN": "Tunisia", "DZA": "Algeria", "PRI": "Puerto Rico",
    "LKA": "Sri Lanka", "NPL": "Nepal", "LUX": "Luxembourg",
    "SVN": "Slovenia", "HRV": "Croatia", "SVK": "Slovakia",
    "BGR": "Bulgaria", "SRB": "Serbia", "UKR": "Ukraine",
    "LTU": "Lithuania", "LVA": "Latvia", "EST": "Estonia",
    "CYP": "Cyprus", "MLT": "Malta", "ETH": "Ethiopia",
    "LAO": "Laos",
}


class NormalizeService:
    """Company name normalization and geocoding utilities."""

    # In-memory geocode cache: "city, country" -> (lat, lng)
    _geocode_cache: dict[str, tuple[Decimal, Decimal] | None] = {}
    _last_geocode_time: float = 0.0
    _NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

    # ------------------------------------------------------------------
    # Company name normalization
    # ------------------------------------------------------------------
    @staticmethod
    def normalize_company_name(name: str) -> str:
        """Canonicalize a company name for matching.

        Steps:
        1. Unicode NFC normalization
        2. Strip common legal suffixes (Ltd, Inc, GmbH, etc.)
        3. Collapse whitespace
        4. Title-case the result
        """
        if not name:
            return ""

        # Unicode normalize
        text = unicodedata.normalize("NFC", name)

        # Remove parenthesized content like "(formerly Xyz)"
        text = re.sub(r"\([^)]*\)", "", text)

        # Strip suffixes
        text = _SUFFIX_RE.sub("", text)

        # Remove trailing dots, commas, dashes
        text = re.sub(r"[.,\-]+$", "", text.strip())

        # Collapse whitespace
        text = re.sub(r"\s+", " ", text).strip()

        # Upper-case for dedup key
        return text.upper()

    @staticmethod
    def normalize_company_name_display(name: str) -> str:
        """Like normalize_company_name but returns title case for display."""
        canonical = NormalizeService.normalize_company_name(name)
        if not canonical:
            return name or ""
        # Title-case but keep acronyms (2+ consecutive uppercase) as-is
        words = canonical.split()
        result = []
        for w in words:
            if len(w) <= 3 and w.isalpha():
                result.append(w.upper())  # Keep short abbreviations uppercase
            else:
                result.append(w.title())
        return " ".join(result)

    # ------------------------------------------------------------------
    # Country normalization
    # ------------------------------------------------------------------
    @staticmethod
    def country_to_iso3(country: str | None) -> str | None:
        """Convert a country name/code to ISO 3166-1 alpha-3.

        Returns None if unrecognized.
        """
        if not country:
            return None

        cleaned = country.strip().lower()
        # Remove trailing dots
        cleaned = cleaned.rstrip(".")

        # Direct lookup
        result = _COUNTRY_MAP.get(cleaned)
        if result:
            return result

        # Try without common qualifiers
        for prefix in ("the ", "republic of "):
            if cleaned.startswith(prefix):
                result = _COUNTRY_MAP.get(cleaned[len(prefix):])
                if result:
                    return result

        # Already a valid 3-letter code?
        if len(cleaned) == 3 and cleaned.upper() in set(_COUNTRY_MAP.values()):
            return cleaned.upper()

        logger.debug("Unrecognized country: %r", country)
        return None

    # ------------------------------------------------------------------
    # Geocoding via Nominatim
    # ------------------------------------------------------------------
    @classmethod
    async def geocode(
        cls,
        city: str | None = None,
        state: str | None = None,
        country: str | None = None,
        address: str | None = None,
    ) -> tuple[Decimal, Decimal] | None:
        """Geocode an address to (latitude, longitude) via Nominatim.

        Rate-limited to 1 request per second. Results are cached in-memory.
        Returns None on failure or if location can't be resolved.

        Uses Nominatim structured query when possible (city/state/country)
        to avoid ISO-3 country codes being misinterpreted as place names
        (e.g. "CAN" matching Canterbury, NZ instead of Canada).
        """
        # Resolve ISO-3 country code to full name for Nominatim
        country_name = None
        country_iso2 = None
        if country:
            country_upper = country.strip().upper()
            country_name = _ISO3_TO_NAME.get(country_upper, country)
            country_iso2 = _ISO3_TO_ISO2.get(country_upper)

        # Build cache key from all inputs
        cache_parts = [p for p in [address, city, state, country] if p]
        if not cache_parts:
            return None
        cache_key = ", ".join(cache_parts).lower().strip()

        # Check cache
        if cache_key in cls._geocode_cache:
            return cls._geocode_cache[cache_key]

        # Rate limit: 1 req/sec
        now = time.monotonic()
        elapsed = now - cls._last_geocode_time
        if elapsed < 1.0:
            await asyncio.sleep(1.0 - elapsed)
        cls._last_geocode_time = time.monotonic()

        try:
            # Prefer structured query (city/state/countrycodes) for accuracy.
            # Fall back to free-text q= only when address is provided.
            use_structured = city and not address
            if use_structured:
                params: dict = {
                    "city": city,
                    "format": "json",
                    "limit": 1,
                }
                if state:
                    params["state"] = state
                if country_iso2:
                    params["countrycodes"] = country_iso2
                elif country_name:
                    params["country"] = country_name
            else:
                # Free-text fallback: use full country name instead of ISO-3
                parts = [p for p in [address, city, state, country_name] if p]
                params = {
                    "q": ", ".join(parts),
                    "format": "json",
                    "limit": 1,
                }

            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    cls._NOMINATIM_URL,
                    params=params,
                    headers={
                        "User-Agent": "ARECHS-MarketMap/1.0 (contact: admin@rmc.in)",
                    },
                )
                resp.raise_for_status()
                data = resp.json()

            if data and len(data) > 0:
                lat = Decimal(str(data[0]["lat"]))
                lng = Decimal(str(data[0]["lon"]))
                cls._geocode_cache[cache_key] = (lat, lng)
                return (lat, lng)

            cls._geocode_cache[cache_key] = None
            return None

        except Exception as exc:
            logger.warning("Geocode failed for %r: %s", cache_key, exc)
            cls._geocode_cache[cache_key] = None
            return None

    @classmethod
    def clear_geocode_cache(cls) -> None:
        """Clear the in-memory geocode cache."""
        cls._geocode_cache.clear()

    # ------------------------------------------------------------------
    # Tier classification
    # ------------------------------------------------------------------
    _TIER_1_COUNTRIES = {"IND", "USA", "DEU", "FRA", "GBR", "ITA", "CHN"}
    _TIER_2_COUNTRIES = {
        "JPN", "KOR", "BRA", "SAU", "ARE", "CAN", "AUS", "ESP", "NLD",
        "EGY", "JOR", "MAR",
    }

    @classmethod
    def classify_tier(cls, country_iso3: str | None) -> str:
        """Classify a country into tier_1, tier_2, or tier_3."""
        if not country_iso3:
            return "tier_3"
        code = country_iso3.upper()
        if code in cls._TIER_1_COUNTRIES:
            return "tier_1"
        if code in cls._TIER_2_COUNTRIES:
            return "tier_2"
        return "tier_3"

    # ------------------------------------------------------------------
    # Address parsing helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_us_state(state_str: str | None) -> str | None:
        """Normalize US state abbreviation."""
        if not state_str:
            return None
        return state_str.strip().upper()[:2] if len(state_str.strip()) <= 3 else state_str.strip()
