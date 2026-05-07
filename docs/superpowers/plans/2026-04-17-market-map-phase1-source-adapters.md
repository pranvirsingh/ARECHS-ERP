# Market Map Phase 1: Source Adapters + Chemistry Extraction + Nightly Jobs

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the source adapter framework, port three regulator adapters from chemrep-finder (FDA DECRS, OpenFDA, EMA Article 57), implement the normalize+geocode service, extract chemistry edges from regulator labels, and wire up nightly background jobs for coverage snapshots and `is_existing_customer` matching.

**Architecture:** Adapters follow a base class pattern (fetch -> parse -> normalize -> stage into `market_candidate` + `market_source_run`). Each adapter is a self-contained async class that can run independently. Chemistry extraction from regulator labels (Step 4a in the spec) happens inline during adapter parsing -- DailyMed SPL active/inactive ingredients and EMA compositions produce `market_chemistry_edge` + `market_evidence` rows with confidence=confirmed. Nightly jobs follow the FastAPI lifespan + asyncio pattern established in `outreach/background.py`.

**Tech Stack:** Python 3.11+, httpx (async HTTP), SQLAlchemy 2.0 async, Nominatim (free geocoding), openpyxl (EMA XLSX parsing), pycountry (ISO country codes)

**Spec:** `docs/superpowers/specs/2026-04-17-market-map-design.md`
**Phase 0 (prerequisite):** `docs/superpowers/plans/2026-04-17-market-map-phase0-schema.md`
**chemrep-finder sources (porting from):**
- `_other_projects/chemrep-finder/fda_establishments.py` (FDA DECRS)
- `_other_projects/chemrep-finder/fda_extractor.py` + `fda_api_client.py` (OpenFDA)
- `_other_projects/chemrep-finder/eu_ema_extractor.py` (EMA Article 57)

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Create | `backend/app/modules/market/adapters/__init__.py` | Adapter subpackage init |
| Create | `backend/app/modules/market/adapters/base.py` | Abstract base adapter class |
| Create | `backend/app/modules/market/adapters/fda_decrs.py` | FDA DECRS establishments adapter |
| Create | `backend/app/modules/market/adapters/openfda.py` | OpenFDA NDC + Drugs@FDA + Labels adapter |
| Create | `backend/app/modules/market/adapters/ema_article57.py` | EMA Article 57 adapter |
| Create | `backend/app/modules/market/services/__init__.py` | Services subpackage init |
| Create | `backend/app/modules/market/services/normalize.py` | Name normalization + ISO country + Nominatim geocoding |
| Create | `backend/app/modules/market/services/chemistry.py` | Chemistry extraction from regulator labels |
| Create | `backend/app/modules/market/background.py` | Nightly jobs: coverage snapshot, is_existing_customer matcher |
| Create | `backend/tests/test_market_adapters.py` | Tests for adapters + normalize + chemistry extraction |
| Modify | `backend/app/main.py` | Register market background tasks in lifespan |
| Modify | `backend/app/modules/market/router.py` | Add trigger endpoints for manual adapter runs |

---

### Task 1: Create base adapter class

**Files:**
- Create: `backend/app/modules/market/adapters/__init__.py`
- Create: `backend/app/modules/market/adapters/base.py`

- [ ] **Step 1: Create adapters directory**

```bash
mkdir -p backend/app/modules/market/adapters
touch backend/app/modules/market/adapters/__init__.py
```

- [ ] **Step 2: Write the abstract base adapter**

Create `backend/app/modules/market/adapters/base.py`:

```python
"""Base class for all Market Map source adapters.

Every adapter:
1. Creates a market_source_run row (status=running)
2. Fetches raw data from the external source
3. Parses raw data into a list of candidate dicts
4. Normalizes each candidate (company name, country, geocode)
5. Writes market_candidate rows (staging)
6. Updates market_source_run with final counts and status

Adapters are idempotent: re-running writes new candidates with a new
source_run_id. Entity resolution (dedup into market_company) happens
separately.
"""

import abc
import logging
import traceback
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.modules.market.models import MarketCandidate, MarketSourceRun

logger = logging.getLogger(__name__)


class SourceRunContext:
    """Manages the lifecycle of a market_source_run row."""

    def __init__(self, db: AsyncSession, source_type: str):
        self.db = db
        self.source_type = source_type
        self.run: MarketSourceRun | None = None
        self.rows_fetched = 0
        self.rows_new = 0
        self.rows_updated = 0

    async def start(self) -> "SourceRunContext":
        self.run = MarketSourceRun(
            source_type=self.source_type,
            started_at=datetime.now(timezone.utc),
            status="running",
        )
        self.db.add(self.run)
        await self.db.flush()
        return self

    async def complete(self) -> None:
        if self.run:
            self.run.completed_at = datetime.now(timezone.utc)
            self.run.status = "completed"
            self.run.rows_fetched = self.rows_fetched
            self.run.rows_new = self.rows_new
            self.run.rows_updated = self.rows_updated
            await self.db.commit()

    async def fail(self, error_message: str) -> None:
        if self.run:
            self.run.completed_at = datetime.now(timezone.utc)
            self.run.status = "failed"
            self.run.rows_fetched = self.rows_fetched
            self.run.rows_new = self.rows_new
            self.run.rows_updated = self.rows_updated
            self.run.error_message = error_message[:5000]
            await self.db.commit()


class BaseAdapter(abc.ABC):
    """Abstract base class for source adapters.

    Subclasses must implement:
    - source_type: str class attribute
    - fetch(self) -> list[dict]: fetch raw data from external source
    - parse(self, raw_records) -> list[dict]: parse into candidate dicts
      Each dict must have at minimum: raw_name, raw_address, raw_country, raw_payload
    """

    source_type: str = ""

    @abc.abstractmethod
    async def fetch(self) -> list[dict[str, Any]]:
        """Fetch raw records from the external data source.

        Returns:
            List of raw record dicts (source-specific format).
        """
        ...

    @abc.abstractmethod
    def parse(self, raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Parse raw records into normalized candidate dicts.

        Each dict must contain:
        - raw_name: str - company/establishment name as-is from source
        - raw_address: str | None - address as-is
        - raw_country: str | None - country as-is (will be normalized later)
        - raw_payload: dict - full original record for audit trail

        Returns:
            List of candidate dicts.
        """
        ...

    async def run(self) -> MarketSourceRun:
        """Execute the full adapter pipeline: fetch -> parse -> stage.

        Creates its own DB session so adapters can run independently
        (from background tasks, CLI, or HTTP triggers).

        Returns:
            The completed MarketSourceRun row.
        """
        async with async_session() as db:
            ctx = SourceRunContext(db, self.source_type)
            await ctx.start()

            try:
                # Step 1: Fetch
                logger.info("[%s] Fetching data...", self.source_type)
                raw_records = await self.fetch()
                ctx.rows_fetched = len(raw_records)
                logger.info("[%s] Fetched %d raw records", self.source_type, len(raw_records))

                # Step 2: Parse
                candidates = self.parse(raw_records)
                logger.info("[%s] Parsed %d candidates", self.source_type, len(candidates))

                # Step 3: Stage into market_candidate
                new_count = 0
                for candidate_dict in candidates:
                    candidate = MarketCandidate(
                        source_run_id=ctx.run.id,
                        source_type=self.source_type,
                        raw_name=candidate_dict.get("raw_name", "")[:500],
                        raw_address=candidate_dict.get("raw_address"),
                        raw_country=candidate_dict.get("raw_country", "")[:100],
                        raw_payload=candidate_dict.get("raw_payload", {}),
                    )
                    db.add(candidate)
                    new_count += 1

                    # Flush every 500 rows to avoid memory buildup
                    if new_count % 500 == 0:
                        await db.flush()

                ctx.rows_new = new_count
                await ctx.complete()
                logger.info(
                    "[%s] Run complete: fetched=%d, staged=%d",
                    self.source_type, ctx.rows_fetched, ctx.rows_new,
                )
                return ctx.run

            except Exception as e:
                error_msg = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
                logger.error("[%s] Run failed: %s", self.source_type, error_msg[:500])
                await ctx.fail(error_msg)
                return ctx.run
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/adapters/__init__.py backend/app/modules/market/adapters/base.py
git commit -m "market: add base adapter class with source_run lifecycle"
```

---

### Task 2: Create normalize + geocode service

**Files:**
- Create: `backend/app/modules/market/services/__init__.py`
- Create: `backend/app/modules/market/services/normalize.py`

- [ ] **Step 1: Create services directory**

```bash
mkdir -p backend/app/modules/market/services
touch backend/app/modules/market/services/__init__.py
```

- [ ] **Step 2: Write the normalize service**

Create `backend/app/modules/market/services/normalize.py`:

```python
"""Company name normalization, ISO country mapping, and Nominatim geocoding.

Nominatim rate limit: 1 request/second (OSM policy). We cache results in a
simple dict keyed by (city, state, country) to avoid repeated lookups.
In production this cache should be replaced with a DB table or Redis,
but an in-process dict is sufficient for batch runs of ~10K addresses.
"""

import asyncio
import logging
import re
import time
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Company name normalization
# ---------------------------------------------------------------------------

# Suffixes to strip (case-insensitive, order matters: longer first)
_COMPANY_SUFFIXES = [
    r"\bprivate\s+limited\b",
    r"\bpvt\.?\s*ltd\.?\b",
    r"\bltd\.?\b",
    r"\blimited\b",
    r"\binc\.?\b",
    r"\bincorporated\b",
    r"\bcorp\.?\b",
    r"\bcorporation\b",
    r"\bco\.?\b",
    r"\bcompany\b",
    r"\bgmbh\b",
    r"\bag\b",
    r"\bsa\b",
    r"\bs\.a\.?\b",
    r"\bs\.r\.l\.?\b",
    r"\bsrl\b",
    r"\bb\.v\.?\b",
    r"\bbv\b",
    r"\bn\.v\.?\b",
    r"\bnv\b",
    r"\bllc\b",
    r"\bllp\b",
    r"\bplc\b",
    r"\bkg\b",
    r"\bmbh\b",
    r"\bpty\.?\b",
    r"\bhf\.?\b",
    r"\bse\b",
    r"\bsas\b",
    r"\bspa\b",
    r"\bab\b",
    r"\basa\b",
    r"\boyj\b",
    r"\ba/s\b",
    r"\baps\b",
]

_SUFFIX_PATTERN = re.compile(
    r"(?:" + "|".join(_COMPANY_SUFFIXES) + r")[\s,.\-]*",
    re.IGNORECASE,
)


def normalize_company_name(name: str) -> str:
    """Strip legal suffixes, normalize whitespace and unicode.

    Args:
        name: Raw company name from source.

    Returns:
        Cleaned canonical name (still mixed-case, just normalized).
    """
    if not name:
        return ""

    # Strip leading/trailing whitespace
    result = name.strip()

    # Remove legal suffixes
    result = _SUFFIX_PATTERN.sub("", result)

    # Collapse multiple spaces
    result = re.sub(r"\s+", " ", result).strip()

    # Remove trailing punctuation
    result = result.rstrip(" ,.-&")

    return result


# ---------------------------------------------------------------------------
# ISO country normalization
# ---------------------------------------------------------------------------

# Common country name -> ISO 3166-1 alpha-3 mapping
# This covers the most common variations seen in FDA/EMA data.
# For comprehensive mapping, use pycountry as a fallback.
_COUNTRY_MAP: dict[str, str] = {
    # Full names
    "united states": "USA",
    "united states of america": "USA",
    "us": "USA",
    "usa": "USA",
    "united kingdom": "GBR",
    "uk": "GBR",
    "great britain": "GBR",
    "england": "GBR",
    "scotland": "GBR",
    "wales": "GBR",
    "germany": "DEU",
    "deutschland": "DEU",
    "france": "FRA",
    "italy": "ITA",
    "italia": "ITA",
    "spain": "ESP",
    "espana": "ESP",
    "netherlands": "NLD",
    "the netherlands": "NLD",
    "holland": "NLD",
    "belgium": "BEL",
    "switzerland": "CHE",
    "austria": "AUT",
    "sweden": "SWE",
    "denmark": "DNK",
    "norway": "NOR",
    "finland": "FIN",
    "ireland": "IRL",
    "portugal": "PRT",
    "poland": "POL",
    "czech republic": "CZE",
    "czechia": "CZE",
    "hungary": "HUN",
    "romania": "ROU",
    "greece": "GRC",
    "croatia": "HRV",
    "bulgaria": "BGR",
    "slovakia": "SVK",
    "slovenia": "SVN",
    "luxembourg": "LUX",
    "estonia": "EST",
    "latvia": "LVA",
    "lithuania": "LTU",
    "malta": "MLT",
    "cyprus": "CYP",
    "iceland": "ISL",
    "liechtenstein": "LIE",
    "india": "IND",
    "china": "CHN",
    "japan": "JPN",
    "south korea": "KOR",
    "korea": "KOR",
    "republic of korea": "KOR",
    "taiwan": "TWN",
    "singapore": "SGP",
    "australia": "AUS",
    "new zealand": "NZL",
    "canada": "CAN",
    "mexico": "MEX",
    "brazil": "BRA",
    "argentina": "ARG",
    "colombia": "COL",
    "chile": "CHL",
    "peru": "PER",
    "israel": "ISR",
    "turkey": "TUR",
    "south africa": "ZAF",
    "egypt": "EGY",
    "saudi arabia": "SAU",
    "uae": "ARE",
    "united arab emirates": "ARE",
    "russia": "RUS",
    "russian federation": "RUS",
    "ukraine": "UKR",
    "pakistan": "PAK",
    "bangladesh": "BGD",
    "indonesia": "IDN",
    "thailand": "THA",
    "vietnam": "VNM",
    "malaysia": "MYS",
    "philippines": "PHL",
    "nigeria": "NGA",
    "kenya": "KEN",
    "morocco": "MAR",
    "jordan": "JOR",
}


def normalize_country(raw_country: str) -> str:
    """Convert free-text country to ISO 3166-1 alpha-3 code.

    Args:
        raw_country: Country name/code from source data.

    Returns:
        3-letter ISO code, or the original string upper-cased if no match.
    """
    if not raw_country:
        return ""

    cleaned = raw_country.strip().lower()

    # Direct lookup
    if cleaned in _COUNTRY_MAP:
        return _COUNTRY_MAP[cleaned]

    # Already a 3-letter code?
    if len(cleaned) == 3 and cleaned.upper().isalpha():
        return cleaned.upper()

    # Try pycountry as fallback
    try:
        import pycountry

        # Try by name
        result = pycountry.countries.lookup(raw_country.strip())
        return result.alpha_3
    except (LookupError, ImportError):
        pass

    # Return uppercased original as last resort
    return raw_country.strip().upper()[:3]


# ---------------------------------------------------------------------------
# Nominatim geocoding with rate limiting and caching
# ---------------------------------------------------------------------------

# In-process cache: (city, state, country) -> (lat, lng) or None
_geocode_cache: dict[tuple[str, str, str], tuple[float, float] | None] = {}

# Last request timestamp for rate limiting
_last_nominatim_request: float = 0.0

# Lock for thread/task safety
_nominatim_lock = asyncio.Lock()

# Nominatim requires a valid User-Agent identifying the application
_NOMINATIM_USER_AGENT = "ARECHS-MarketMap/1.0 (contact: admin@rmc.in)"
_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


async def geocode_address(
    city: str | None = None,
    state: str | None = None,
    country: str | None = None,
    full_address: str | None = None,
) -> tuple[float, float] | None:
    """Geocode an address to (latitude, longitude) using Nominatim.

    Rate-limited to 1 request/second per OSM policy. Results are cached
    in-process by (city, state, country) key.

    Args:
        city: City name.
        state: State/province name.
        country: Country name or ISO code.
        full_address: Full address string (used if city/state/country not provided).

    Returns:
        (latitude, longitude) tuple or None if geocoding fails.
    """
    global _last_nominatim_request

    # Build cache key
    cache_key = (
        (city or "").strip().lower(),
        (state or "").strip().lower(),
        (country or "").strip().lower(),
    )

    # Check cache first
    if cache_key in _geocode_cache:
        return _geocode_cache[cache_key]

    # Build query
    if full_address:
        query_params = {"q": full_address, "format": "json", "limit": 1}
    else:
        parts = {}
        if city:
            parts["city"] = city
        if state:
            parts["state"] = state
        if country:
            parts["country"] = country
        if not parts:
            _geocode_cache[cache_key] = None
            return None
        query_params = {**parts, "format": "json", "limit": 1}

    # Rate limit: 1 req/sec
    async with _nominatim_lock:
        now = time.monotonic()
        elapsed = now - _last_nominatim_request
        if elapsed < 1.0:
            await asyncio.sleep(1.0 - elapsed)

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    _NOMINATIM_URL,
                    params=query_params,
                    headers={"User-Agent": _NOMINATIM_USER_AGENT},
                    timeout=10.0,
                )
                _last_nominatim_request = time.monotonic()

                if resp.status_code != 200:
                    logger.warning("Nominatim returned %d for %s", resp.status_code, query_params)
                    _geocode_cache[cache_key] = None
                    return None

                results = resp.json()
                if not results:
                    _geocode_cache[cache_key] = None
                    return None

                lat = float(results[0]["lat"])
                lon = float(results[0]["lon"])
                _geocode_cache[cache_key] = (lat, lon)
                return (lat, lon)

        except Exception as e:
            logger.warning("Nominatim error for %s: %s", query_params, e)
            _geocode_cache[cache_key] = None
            return None


def clear_geocode_cache() -> None:
    """Clear the in-process geocode cache."""
    _geocode_cache.clear()


def get_geocode_cache_stats() -> dict:
    """Return geocode cache hit/miss stats."""
    total = len(_geocode_cache)
    hits = sum(1 for v in _geocode_cache.values() if v is not None)
    return {"total_cached": total, "with_coordinates": hits, "no_result": total - hits}
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/market/services/__init__.py backend/app/modules/market/services/normalize.py
git commit -m "market: add normalize + geocode service with Nominatim rate limiting"
```

---

### Task 3: FDA DECRS adapter (port from chemrep-finder)

**Files:**
- Create: `backend/app/modules/market/adapters/fda_decrs.py`

The chemrep-finder `fda_establishments.py` downloads a ZIP from `http://www.fda.gov/downloads/Drugs/InformationOnDrugs/UCM197817.zip`, parses the tab-delimited text inside, and uses rapidfuzz for labeler-to-facility matching. We port this as an async adapter that fetches the ZIP, parses establishments, and writes them as `market_candidate` rows.

- [ ] **Step 1: Write the FDA DECRS adapter**

Create `backend/app/modules/market/adapters/fda_decrs.py`:

```python
"""FDA Drug Establishment Current Registration Site (DECRS) adapter.

Ported from chemrep-finder fda_establishments.py.

Data source: FDA publishes a ZIP file containing all registered drug
establishments (manufacturing sites) in the US and abroad.

Primary URL: https://www.fda.gov/media/73622/download
Fallback URL: http://www.fda.gov/downloads/Drugs/InformationOnDrugs/UCM197817.zip

The ZIP contains a tab-delimited text file with columns:
- Firm Name, FEI Number, Address, City, State, Country, Zip Code, Business Operations

Each row becomes a market_candidate with source_type="fda_decrs".
"""

import csv
import io
import logging
import zipfile
from typing import Any

import httpx

from app.modules.market.adapters.base import BaseAdapter

logger = logging.getLogger(__name__)

# Download URLs (tried in order)
_FDA_DECRS_URLS = [
    "https://www.fda.gov/media/73622/download",
    "http://www.fda.gov/downloads/Drugs/InformationOnDrugs/UCM197817.zip",
]

# User-Agent for FDA requests
_USER_AGENT = "ARECHS-MarketMap/1.0 (Pharmaceutical Market Research)"


class FDADecrsAdapter(BaseAdapter):
    """Adapter for FDA Drug Establishment Registration (DECRS) data."""

    source_type = "fda_decrs"

    async def fetch(self) -> list[dict[str, Any]]:
        """Download and extract the DECRS ZIP file.

        Returns:
            List of dicts, each representing one establishment row.
        """
        raw_text = await self._download_decrs_file()
        if not raw_text:
            return []

        return self._parse_tsv(raw_text)

    def parse(self, raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert raw establishment rows to candidate dicts.

        Args:
            raw_records: List of dicts from TSV parsing.

        Returns:
            List of candidate dicts with raw_name, raw_address, raw_country, raw_payload.
        """
        candidates = []

        for row in raw_records:
            firm_name = (row.get("firm_name") or "").strip()
            if not firm_name:
                continue

            # Build address from available fields
            address_parts = []
            if row.get("address"):
                address_parts.append(row["address"].strip())
            city = (row.get("city") or "").strip()
            state = (row.get("state") or "").strip()
            zip_code = (row.get("zip_code") or "").strip()
            country = (row.get("country") or "").strip()

            if city:
                address_parts.append(city)
            if state:
                address_parts.append(state)
            if zip_code:
                address_parts.append(zip_code)

            raw_address = ", ".join(address_parts) if address_parts else None

            candidates.append({
                "raw_name": firm_name,
                "raw_address": raw_address,
                "raw_country": country or "United States",
                "raw_payload": {
                    "firm_name": firm_name,
                    "fei_number": (row.get("fei_number") or "").strip(),
                    "address": (row.get("address") or "").strip(),
                    "city": city,
                    "state": state,
                    "country": country,
                    "zip_code": zip_code,
                    "business_operations": (row.get("business_operations") or "").strip(),
                },
            })

        return candidates

    async def _download_decrs_file(self) -> str | None:
        """Download the DECRS ZIP and extract the text file.

        Returns:
            The raw text content of the establishments file, or None on failure.
        """
        async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
            for url in _FDA_DECRS_URLS:
                try:
                    logger.info("[fda_decrs] Downloading from %s", url)
                    resp = await client.get(
                        url,
                        headers={"User-Agent": _USER_AGENT},
                    )
                    resp.raise_for_status()

                    content = resp.content

                    # Check if ZIP
                    if content[:4] == b"PK\x03\x04":
                        return self._extract_zip(content)

                    # Plain text/CSV
                    return content.decode("utf-8", errors="replace")

                except Exception as e:
                    logger.warning("[fda_decrs] Download failed from %s: %s", url, e)
                    continue

        logger.error("[fda_decrs] All download URLs failed")
        return None

    def _extract_zip(self, zip_bytes: bytes) -> str | None:
        """Extract the first .txt or .csv file from a ZIP archive.

        Args:
            zip_bytes: Raw ZIP file content.

        Returns:
            Text content of the extracted file, or None.
        """
        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                for name in zf.namelist():
                    if name.lower().endswith((".txt", ".csv")):
                        return zf.read(name).decode("utf-8", errors="replace")

            logger.error("[fda_decrs] No .txt/.csv file found in ZIP")
            return None
        except zipfile.BadZipFile as e:
            logger.error("[fda_decrs] Invalid ZIP file: %s", e)
            return None

    def _parse_tsv(self, text: str) -> list[dict[str, Any]]:
        """Parse the tab-delimited establishments file.

        The file has a header row with column names. Column names vary between
        releases so we normalize them.

        Args:
            text: Raw text content of the file.

        Returns:
            List of row dicts with normalized keys.
        """
        # Column name normalization map (source variations -> canonical key)
        column_map = {
            "firm name": "firm_name",
            "firmname": "firm_name",
            "fei number": "fei_number",
            "feinumber": "fei_number",
            "fei_number": "fei_number",
            "address": "address",
            "address line 1": "address",
            "city": "city",
            "state": "state",
            "state/province": "state",
            "country": "country",
            "zip code": "zip_code",
            "zip": "zip_code",
            "business operations": "business_operations",
            "business operation": "business_operations",
        }

        rows = []

        # Try tab delimiter first, then pipe, then comma
        for delimiter in ["\t", "|", ","]:
            reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
            if reader.fieldnames and len(reader.fieldnames) > 3:
                # Normalize column names
                normalized_fields = {}
                for field in reader.fieldnames:
                    key = field.strip().lower()
                    if key in column_map:
                        normalized_fields[field] = column_map[key]
                    else:
                        normalized_fields[field] = key

                for raw_row in reader:
                    row = {}
                    for orig_key, val in raw_row.items():
                        norm_key = normalized_fields.get(orig_key, orig_key.strip().lower())
                        row[norm_key] = val
                    rows.append(row)

                break

        logger.info("[fda_decrs] Parsed %d establishment rows", len(rows))
        return rows
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/adapters/fda_decrs.py
git commit -m "market: add FDA DECRS adapter (ported from chemrep-finder fda_establishments.py)"
```

---

### Task 4: OpenFDA adapter (NDC + Drugs@FDA + Labels)

**Files:**
- Create: `backend/app/modules/market/adapters/openfda.py`

Ported from chemrep-finder `fda_extractor.py` + `fda_api_client.py`. The original uses synchronous `requests`; we port to async `httpx`. The adapter queries three OpenFDA endpoints (NDC, Drugs@FDA, Labels) for each molecule in the chemistry taxonomy, then stages labeler/manufacturer names as candidates.

- [ ] **Step 1: Write the OpenFDA adapter**

Create `backend/app/modules/market/adapters/openfda.py`:

```python
"""OpenFDA adapter: NDC Directory + Drugs@FDA + Drug Labeling.

Ported from chemrep-finder fda_extractor.py + fda_api_client.py.

Queries three OpenFDA REST endpoints for each chemistry molecule in our
taxonomy. Extracts labeler names (from NDC), sponsor names (from Drugs@FDA),
and manufacturer names (from Labels). Each unique company name becomes a
market_candidate row.

OpenFDA API:
- No auth required (public API)
- Rate limit: ~240 requests/minute without API key
- Max 1000 results per request, pagination via skip param
- skip + limit <= 26000 hard ceiling

The adapter also extracts chemistry evidence from label data (active
ingredients + inactive ingredients) for the chemistry extraction service.
"""

import asyncio
import logging
from typing import Any

import httpx

from app.modules.market.adapters.base import BaseAdapter

logger = logging.getLogger(__name__)

_OPENFDA_BASE_URLS = {
    "ndc": "https://api.fda.gov/drug/ndc.json",
    "drugsfda": "https://api.fda.gov/drug/drugsfda.json",
    "label": "https://api.fda.gov/drug/label.json",
}

_USER_AGENT = "ARECHS-MarketMap/1.0 (Pharmaceutical Market Research)"

# Rate limit: ~4 requests/second to stay well under 240/min
_REQUEST_DELAY = 0.3

# We search for molecules from the chemistry taxonomy. In Phase 1 we
# hard-code the key ingredient names. Phase 2 will read from the DB.
_TARGET_INGREDIENTS = [
    "aspirin",
    "salicylic acid",
    "methyl salicylate",
    "octisalate",
    "homosalate",
    "sodium salicylate",
    "lidocaine",
    "guaifenesin",
    "benzyl alcohol",
    "zinc pyrithione",
    "tocopheryl acetate",
]


class OpenFDAAdapter(BaseAdapter):
    """Adapter for OpenFDA NDC + Drugs@FDA + Labels."""

    source_type = "openfda"

    def __init__(self, ingredients: list[str] | None = None, max_per_ingredient: int = 5000):
        """Initialize the adapter.

        Args:
            ingredients: Override the default ingredient list.
            max_per_ingredient: Max results to fetch per ingredient per endpoint.
        """
        self.ingredients = ingredients or _TARGET_INGREDIENTS
        self.max_per_ingredient = max_per_ingredient

    async def fetch(self) -> list[dict[str, Any]]:
        """Fetch data from all three OpenFDA endpoints for all target ingredients.

        Returns:
            Combined list of raw records tagged with their source endpoint.
        """
        all_records: list[dict[str, Any]] = []

        async with httpx.AsyncClient(
            timeout=30.0,
            headers={"User-Agent": _USER_AGENT},
        ) as client:

            for ingredient in self.ingredients:
                # NDC Directory
                ndc_records = await self._search_endpoint(
                    client, "ndc",
                    f'active_ingredients.name:"{ingredient.upper()}"',
                    ingredient,
                )
                for rec in ndc_records:
                    rec["_openfda_endpoint"] = "ndc"
                    rec["_search_ingredient"] = ingredient
                all_records.extend(ndc_records)

                # Drugs@FDA
                drugsfda_records = await self._search_endpoint(
                    client, "drugsfda",
                    f'products.active_ingredients.name:"{ingredient}"',
                    ingredient,
                )
                for rec in drugsfda_records:
                    rec["_openfda_endpoint"] = "drugsfda"
                    rec["_search_ingredient"] = ingredient
                all_records.extend(drugsfda_records)

                # Labels
                label_records = await self._search_endpoint(
                    client, "label",
                    f'openfda.substance_name:"{ingredient.upper().replace(" ", "+")}"',
                    ingredient,
                    max_results=min(self.max_per_ingredient, 500),
                )
                for rec in label_records:
                    rec["_openfda_endpoint"] = "label"
                    rec["_search_ingredient"] = ingredient
                all_records.extend(label_records)

        logger.info(
            "[openfda] Total fetched: %d records across %d ingredients",
            len(all_records), len(self.ingredients),
        )
        return all_records

    def parse(self, raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Parse OpenFDA records into candidate dicts.

        Extracts unique company names from:
        - NDC: labeler_name
        - Drugs@FDA: sponsor_name
        - Labels: openfda.manufacturer_name

        Args:
            raw_records: Combined records from all endpoints.

        Returns:
            List of candidate dicts (deduplicated by company name within this run).
        """
        seen_names: set[str] = set()
        candidates: list[dict[str, Any]] = []

        for record in raw_records:
            endpoint = record.get("_openfda_endpoint", "")
            ingredient = record.get("_search_ingredient", "")

            company_names = self._extract_company_names(record, endpoint)

            for name in company_names:
                name_key = name.strip().upper()
                if not name_key or name_key in seen_names:
                    continue
                seen_names.add(name_key)

                candidates.append({
                    "raw_name": name.strip(),
                    "raw_address": None,
                    "raw_country": "United States",
                    "raw_payload": {
                        "openfda_endpoint": endpoint,
                        "search_ingredient": ingredient,
                        "company_name": name.strip(),
                        "record_summary": self._summarize_record(record, endpoint),
                    },
                })

        return candidates

    def _extract_company_names(self, record: dict, endpoint: str) -> list[str]:
        """Extract company names from an OpenFDA record.

        Args:
            record: Raw API response record.
            endpoint: Which endpoint this came from (ndc/drugsfda/label).

        Returns:
            List of company name strings found.
        """
        names = []

        if endpoint == "ndc":
            labeler = record.get("labeler_name", "")
            if labeler:
                names.append(labeler)

        elif endpoint == "drugsfda":
            sponsor = record.get("sponsor_name", "")
            if sponsor:
                names.append(sponsor)

        elif endpoint == "label":
            openfda = record.get("openfda", {})
            mfr_names = openfda.get("manufacturer_name", [])
            if isinstance(mfr_names, list):
                names.extend(mfr_names)
            elif isinstance(mfr_names, str):
                names.append(mfr_names)

        return names

    def _summarize_record(self, record: dict, endpoint: str) -> dict:
        """Create a compact summary of the record for raw_payload.

        We avoid storing the full record (which can be very large for labels)
        and instead keep key identifiers.

        Args:
            record: Raw API record.
            endpoint: Endpoint name.

        Returns:
            Summary dict.
        """
        if endpoint == "ndc":
            return {
                "product_ndc": record.get("product_ndc", ""),
                "generic_name": record.get("generic_name", ""),
                "brand_name": record.get("brand_name", ""),
                "labeler_name": record.get("labeler_name", ""),
                "dosage_form": record.get("dosage_form", ""),
                "marketing_category": record.get("marketing_category", ""),
                "active_ingredients": [
                    {"name": ai.get("name", ""), "strength": ai.get("strength", "")}
                    for ai in record.get("active_ingredients", [])
                ],
            }

        elif endpoint == "drugsfda":
            return {
                "application_number": record.get("application_number", ""),
                "sponsor_name": record.get("sponsor_name", ""),
                "products": [
                    {
                        "brand_name": p.get("brand_name", ""),
                        "dosage_form": p.get("dosage_form", ""),
                        "marketing_status": p.get("marketing_status", ""),
                    }
                    for p in record.get("products", [])[:5]
                ],
            }

        elif endpoint == "label":
            openfda = record.get("openfda", {})
            return {
                "spl_id": record.get("id", ""),
                "set_id": record.get("set_id", ""),
                "brand_name": ", ".join(openfda.get("brand_name", [])[:3]),
                "generic_name": ", ".join(openfda.get("generic_name", [])[:3]),
                "manufacturer_name": ", ".join(openfda.get("manufacturer_name", [])[:3]),
                "substance_name": ", ".join(openfda.get("substance_name", [])[:10]),
                "product_type": ", ".join(openfda.get("product_type", [])[:3]),
            }

        return {}

    async def _search_endpoint(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        search_query: str,
        ingredient: str,
        max_results: int | None = None,
    ) -> list[dict]:
        """Paginate through an OpenFDA endpoint.

        Args:
            client: httpx async client.
            endpoint: Endpoint key (ndc/drugsfda/label).
            search_query: OpenFDA search string.
            ingredient: Ingredient being searched (for logging).
            max_results: Override max results for this call.

        Returns:
            List of result records.
        """
        url = _OPENFDA_BASE_URLS[endpoint]
        max_res = max_results or self.max_per_ingredient
        all_results: list[dict] = []
        skip = 0
        page_size = 1000

        while True:
            params = {
                "search": search_query,
                "limit": min(page_size, 1000),
                "skip": skip,
            }

            await asyncio.sleep(_REQUEST_DELAY)

            try:
                resp = await client.get(url, params=params)

                if resp.status_code == 404:
                    # No results
                    break

                resp.raise_for_status()
                data = resp.json()

                results = data.get("results", [])
                if not results:
                    break

                all_results.extend(results)

                total = data.get("meta", {}).get("results", {}).get("total", 0)

                if len(all_results) >= total or len(all_results) >= max_res:
                    break

                skip += page_size

                # OpenFDA hard limit
                if skip >= 25000:
                    logger.info(
                        "[openfda] Hit pagination ceiling for %s/%s at %d records",
                        endpoint, ingredient, len(all_results),
                    )
                    break

            except httpx.HTTPStatusError as e:
                logger.warning(
                    "[openfda] HTTP %d for %s/%s skip=%d: %s",
                    e.response.status_code, endpoint, ingredient, skip, e,
                )
                break
            except Exception as e:
                logger.warning(
                    "[openfda] Error for %s/%s skip=%d: %s",
                    endpoint, ingredient, skip, e,
                )
                break

        if all_results:
            logger.info(
                "[openfda] %s/%s: %d records",
                endpoint, ingredient, len(all_results),
            )

        return all_results[:max_res]
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/adapters/openfda.py
git commit -m "market: add OpenFDA adapter for NDC + Drugs@FDA + Labels (ported from chemrep-finder)"
```

---

### Task 5: EMA Article 57 adapter

**Files:**
- Create: `backend/app/modules/market/adapters/ema_article57.py`

Ported from chemrep-finder `eu_ema_extractor.py`. Downloads the EMA Article 57 XLSX (all EEA authorized medicines), parses it with openpyxl, filters for target ingredients, extracts Marketing Authorization Holders (MAHs) as candidates.

- [ ] **Step 1: Write the EMA Article 57 adapter**

Create `backend/app/modules/market/adapters/ema_article57.py`:

```python
"""EMA Article 57 Database adapter.

Ported from chemrep-finder eu_ema_extractor.py.

Data source: EMA publishes an XLSX file containing all medicines authorized
in the EEA (European Economic Area), submitted by Marketing Authorization Holders
under Article 57 of Regulation (EC) No 726/2004.

Download URL: https://www.ema.europa.eu/en/documents/report/medicines-output-medicines-report_en.xlsx

The XLSX has metadata rows at the top; actual data header starts at row 9
(0-indexed row 8). Key columns:
- Active substance
- Marketing authorisation holder (MAH)
- Medicine name
- Country (Member State)
- Pharmaceutical form
- Route of administration
- Authorisation status
- Authorisation date

Each unique MAH becomes a market_candidate row with source_type="ema_article57".
"""

import io
import logging
import re
from typing import Any

import httpx

from app.modules.market.adapters.base import BaseAdapter

logger = logging.getLogger(__name__)

_DOWNLOAD_URLS = [
    "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines-report_en.xlsx",
    "https://www.ema.europa.eu/sites/default/files/Medicines_output_authorised_2.xlsx",
]

_USER_AGENT = "ARECHS-MarketMap/1.0 (Pharmaceutical Market Research)"

# Target ingredients (combined from salicylates, UV filters, intermediates, etc.)
_TARGET_INGREDIENTS = [
    "aspirin", "acetylsalicylic acid",
    "salicylic acid",
    "methyl salicylate",
    "octisalate", "octyl salicylate", "ethylhexyl salicylate",
    "homosalate",
    "sodium salicylate",
    "lidocaine",
    "guaifenesin", "guaiphenesin",
    "benzyl alcohol",
    "tocopheryl acetate", "vitamin e acetate",
    "retinyl acetate", "vitamin a acetate",
    "zinc pyrithione",
    "piroctone olamine",
]

# Build regex pattern for ingredient matching (case-insensitive)
_INGREDIENT_PATTERN = re.compile(
    "|".join(re.escape(ing) for ing in _TARGET_INGREDIENTS),
    re.IGNORECASE,
)


class EMAArticle57Adapter(BaseAdapter):
    """Adapter for EMA Article 57 Database (EEA authorized medicines)."""

    source_type = "ema_article57"

    def __init__(self, ingredients: list[str] | None = None):
        """Initialize the adapter.

        Args:
            ingredients: Override the default ingredient list.
        """
        if ingredients:
            self._pattern = re.compile(
                "|".join(re.escape(ing) for ing in ingredients),
                re.IGNORECASE,
            )
        else:
            self._pattern = _INGREDIENT_PATTERN

    async def fetch(self) -> list[dict[str, Any]]:
        """Download the EMA Article 57 XLSX and parse into row dicts.

        Returns:
            List of dicts, one per row matching target ingredients.
        """
        xlsx_bytes = await self._download_xlsx()
        if not xlsx_bytes:
            return []

        return self._parse_xlsx(xlsx_bytes)

    def parse(self, raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert EMA medicine rows to candidate dicts.

        Deduplicates by MAH name within this run (one candidate per unique MAH).

        Args:
            raw_records: Parsed XLSX rows matching target ingredients.

        Returns:
            List of candidate dicts.
        """
        seen_mahs: set[str] = set()
        candidates: list[dict[str, Any]] = []

        for row in raw_records:
            mah_name = (row.get("mah_name") or "").strip()
            if not mah_name:
                continue

            mah_key = mah_name.upper()
            if mah_key in seen_mahs:
                continue
            seen_mahs.add(mah_key)

            country = (row.get("country") or "").strip()

            candidates.append({
                "raw_name": mah_name,
                "raw_address": None,
                "raw_country": country,
                "raw_payload": {
                    "mah_name": mah_name,
                    "country": country,
                    "sample_product": row.get("product_name", ""),
                    "sample_substance": row.get("active_substance", ""),
                    "authorisation_status": row.get("authorisation_status", ""),
                },
            })

        return candidates

    async def _download_xlsx(self) -> bytes | None:
        """Download the Article 57 XLSX file.

        Returns:
            Raw XLSX bytes or None on failure.
        """
        async with httpx.AsyncClient(
            timeout=120.0,
            follow_redirects=True,
        ) as client:
            for url in _DOWNLOAD_URLS:
                try:
                    logger.info("[ema_article57] Downloading from %s", url)
                    resp = await client.get(
                        url,
                        headers={"User-Agent": _USER_AGENT},
                    )
                    resp.raise_for_status()

                    content = resp.content
                    if len(content) < 10000:
                        logger.warning(
                            "[ema_article57] Suspiciously small file (%d bytes) from %s",
                            len(content), url,
                        )
                        continue

                    logger.info(
                        "[ema_article57] Downloaded %.1f MB from %s",
                        len(content) / 1_048_576, url,
                    )
                    return content

                except Exception as e:
                    logger.warning("[ema_article57] Download failed from %s: %s", url, e)
                    continue

        logger.error("[ema_article57] All download URLs failed")
        return None

    def _parse_xlsx(self, xlsx_bytes: bytes) -> list[dict[str, Any]]:
        """Parse the Article 57 XLSX and filter for target ingredients.

        The EMA file has metadata rows at the top. The real header is at row 9
        (0-indexed row 8 in openpyxl).

        Args:
            xlsx_bytes: Raw XLSX content.

        Returns:
            List of row dicts matching target ingredients.
        """
        try:
            from openpyxl import load_workbook
        except ImportError:
            logger.error(
                "[ema_article57] openpyxl not installed. "
                "Run: pip install openpyxl"
            )
            return []

        wb = load_workbook(filename=io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
        ws = wb.active

        # Find the header row by scanning for a row containing "Active substance" or similar
        header_row_idx = None
        headers: list[str] = []

        for row_idx, row in enumerate(ws.iter_rows(max_row=15, values_only=True), start=1):
            row_strs = [str(cell or "").strip().lower() for cell in row]
            if any("substance" in s or "active" in s for s in row_strs):
                header_row_idx = row_idx
                headers = [str(cell or "").strip() for cell in row]
                break

        if header_row_idx is None:
            # Fallback: assume row 9
            header_row_idx = 9
            for row in ws.iter_rows(min_row=9, max_row=9, values_only=True):
                headers = [str(cell or "").strip() for cell in row]

        logger.info(
            "[ema_article57] Header at row %d, %d columns: %s",
            header_row_idx, len(headers), headers[:5],
        )

        # Find key column indices
        col_map = self._map_columns(headers)

        # Parse data rows
        matching_rows: list[dict[str, Any]] = []
        total_rows = 0

        for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
            total_rows += 1
            row_dict = {
                "product_name": self._cell_val(row, col_map.get("product_name")),
                "active_substance": self._cell_val(row, col_map.get("active_substance")),
                "mah_name": self._cell_val(row, col_map.get("mah_name")),
                "country": self._cell_val(row, col_map.get("country")),
                "pharmaceutical_form": self._cell_val(row, col_map.get("pharmaceutical_form")),
                "route": self._cell_val(row, col_map.get("route")),
                "authorisation_status": self._cell_val(row, col_map.get("authorisation_status")),
                "authorisation_date": self._cell_val(row, col_map.get("authorisation_date")),
                "atc_code": self._cell_val(row, col_map.get("atc_code")),
            }

            # Filter by target ingredients
            substance = row_dict.get("active_substance") or ""
            if self._pattern.search(substance):
                matching_rows.append(row_dict)

        wb.close()

        logger.info(
            "[ema_article57] Parsed %d total rows, %d match target ingredients",
            total_rows, len(matching_rows),
        )
        return matching_rows

    def _map_columns(self, headers: list[str]) -> dict[str, int]:
        """Map standardized column names to column indices.

        Args:
            headers: Raw header strings from the XLSX.

        Returns:
            Dict mapping canonical name -> column index.
        """
        mappings = {
            "product_name": ["medicine name", "product name", "name"],
            "active_substance": ["active substance", "active substances", "substance"],
            "mah_name": [
                "marketing authorisation holder",
                "marketing authorization holder",
                "mah",
                "holder",
            ],
            "country": ["country", "member state"],
            "pharmaceutical_form": ["pharmaceutical form", "dosage form"],
            "route": ["route of administration", "route"],
            "authorisation_status": ["authorisation status", "authorization status", "status"],
            "authorisation_date": ["authorisation date", "date of authorisation", "authorization date"],
            "atc_code": ["atc code", "atc"],
        }

        col_map: dict[str, int] = {}
        header_lower = [h.lower() for h in headers]

        for canonical, candidates in mappings.items():
            for candidate in candidates:
                try:
                    idx = header_lower.index(candidate)
                    col_map[canonical] = idx
                    break
                except ValueError:
                    continue

            # Fuzzy fallback: check if any header contains the key word
            if canonical not in col_map:
                for candidate in candidates:
                    for i, h in enumerate(header_lower):
                        if candidate in h:
                            col_map[canonical] = i
                            break
                    if canonical in col_map:
                        break

        return col_map

    @staticmethod
    def _cell_val(row: tuple, idx: int | None) -> str:
        """Safely extract a cell value as string.

        Args:
            row: Tuple of cell values.
            idx: Column index (None if column not found).

        Returns:
            String value or empty string.
        """
        if idx is None or idx >= len(row):
            return ""
        val = row[idx]
        if val is None:
            return ""
        return str(val).strip()
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/adapters/ema_article57.py
git commit -m "market: add EMA Article 57 adapter (ported from chemrep-finder eu_ema_extractor.py)"
```

---

### Task 6: Chemistry extraction service

**Files:**
- Create: `backend/app/modules/market/services/chemistry.py`

This is Step 4a from the spec: extract chemistry edges from regulator data that comes through the adapters. When an OpenFDA label record contains active/inactive ingredients matching our taxonomy molecules, we create `market_chemistry_edge` + `market_evidence` rows with confidence=confirmed.

- [ ] **Step 1: Write the chemistry extraction service**

Create `backend/app/modules/market/services/chemistry.py`:

```python
"""Chemistry extraction from regulator labels.

Step 4a in the spec: parse active/inactive ingredients from OpenFDA labels
and EMA Article 57 compositions to create market_chemistry_edge +
market_evidence rows with confidence=confirmed.

This runs after entity resolution has linked market_candidate rows to
market_company/market_facility. For Phase 1, we provide the extraction
logic that can be called per-candidate or in batch.

The core function is:
  extract_chemistry_from_payload(payload, source_type) -> list[ChemistryMatch]

It matches ingredient names from the raw_payload against our chemistry
taxonomy (market_chemistry_molecule.common_names + cas_number).
"""

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketEvidence,
)

logger = logging.getLogger(__name__)


@dataclass
class ChemistryMatch:
    """A single chemistry match found in a source record."""

    molecule_id: uuid.UUID | None  # None if matched at family level only
    family_id: uuid.UUID
    family_name: str
    molecule_name: str  # The matched name/CAS
    cas_number: str | None
    usage_context: str  # active_ingredient, excipient, etc.
    confidence: str  # confirmed, probable, possible
    source_type: str  # regulator_label, patent, etc.
    source_id: str  # SPL ID, patent number, etc.
    source_url: str | None
    excerpt: str  # The text snippet proving the match


# In-memory molecule lookup (built once per process lifetime)
_molecule_lookup: dict[str, tuple[uuid.UUID, uuid.UUID, str, str]] | None = None
# key = lowercase name or CAS -> (molecule_id, family_id, family_name, cas_number)


async def _build_molecule_lookup(db: AsyncSession) -> dict[str, tuple[uuid.UUID, uuid.UUID, str, str]]:
    """Build or refresh the in-memory molecule lookup table.

    Indexes molecules by:
    - CAS number (e.g. "119-36-8")
    - Each common_name entry (lowercased)
    - IUPAC name (lowercased)

    Args:
        db: Database session.

    Returns:
        Lookup dict: lowercase_key -> (molecule_id, family_id, family_name, cas_number).
    """
    global _molecule_lookup

    result = await db.execute(
        select(MarketChemistryMolecule, MarketChemistryFamily.name)
        .join(MarketChemistryFamily, MarketChemistryMolecule.family_id == MarketChemistryFamily.id)
    )

    lookup: dict[str, tuple[uuid.UUID, uuid.UUID, str, str]] = {}

    for mol, family_name in result.all():
        entry = (mol.id, mol.family_id, family_name, mol.cas_number)

        # Index by CAS
        if mol.cas_number:
            lookup[mol.cas_number.strip().lower()] = entry

        # Index by common names
        if mol.common_names:
            names = mol.common_names if isinstance(mol.common_names, list) else []
            for name in names:
                if name:
                    lookup[name.strip().lower()] = entry

        # Index by IUPAC
        if mol.iupac_name:
            lookup[mol.iupac_name.strip().lower()] = entry

    _molecule_lookup = lookup
    logger.info("Built molecule lookup with %d index entries", len(lookup))
    return lookup


async def get_molecule_lookup(db: AsyncSession) -> dict[str, tuple[uuid.UUID, uuid.UUID, str, str]]:
    """Get the molecule lookup, building it if needed.

    Args:
        db: Database session.

    Returns:
        The molecule lookup dict.
    """
    global _molecule_lookup
    if _molecule_lookup is None:
        return await _build_molecule_lookup(db)
    return _molecule_lookup


def invalidate_molecule_lookup() -> None:
    """Force rebuild of the molecule lookup on next access."""
    global _molecule_lookup
    _molecule_lookup = None


def extract_chemistry_from_openfda_label(
    payload: dict[str, Any],
    molecule_lookup: dict[str, tuple[uuid.UUID, uuid.UUID, str, str]],
) -> list[ChemistryMatch]:
    """Extract chemistry matches from an OpenFDA label record's raw_payload.

    Checks the substance_name list from the openfda section, plus any
    active_ingredients from NDC records.

    Args:
        payload: The raw_payload dict from a market_candidate row.
        molecule_lookup: The pre-built molecule lookup.

    Returns:
        List of ChemistryMatch instances.
    """
    matches: list[ChemistryMatch] = []
    seen_molecules: set[str] = set()

    spl_id = payload.get("spl_id", "") or payload.get("record_summary", {}).get("spl_id", "")
    endpoint = payload.get("openfda_endpoint", "")

    # Extract substance names from label summary
    summary = payload.get("record_summary", payload)
    substance_str = summary.get("substance_name", "")
    substances = [s.strip() for s in substance_str.split(",") if s.strip()] if substance_str else []

    # Also check active_ingredients from NDC records
    active_ings = summary.get("active_ingredients", [])
    if isinstance(active_ings, list):
        for ai in active_ings:
            name = ai.get("name", "") if isinstance(ai, dict) else str(ai)
            if name:
                substances.append(name.strip())

    for substance in substances:
        substance_lower = substance.lower().strip()

        if substance_lower in molecule_lookup:
            mol_id, fam_id, fam_name, cas = molecule_lookup[substance_lower]
            mol_key = str(mol_id)

            if mol_key in seen_molecules:
                continue
            seen_molecules.add(mol_key)

            # Determine usage context
            usage_context = "active_ingredient"
            search_ingredient = payload.get("search_ingredient", "")
            if search_ingredient:
                si_lower = search_ingredient.lower()
                if any(kw in si_lower for kw in ["salicylate", "homosalate", "octisalate"]):
                    if "sunscreen" in summary.get("product_type", "").lower():
                        usage_context = "uv_filter"
                elif any(kw in si_lower for kw in ["fragrance", "flavor"]):
                    usage_context = "flavoring_agent"

            source_url = None
            if spl_id:
                source_url = f"https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={spl_id}"

            matches.append(ChemistryMatch(
                molecule_id=mol_id,
                family_id=fam_id,
                family_name=fam_name,
                molecule_name=substance,
                cas_number=cas,
                usage_context=usage_context,
                confidence="confirmed",
                source_type="regulator_label",
                source_id=spl_id or endpoint,
                source_url=source_url,
                excerpt=f"Active substance '{substance}' found in OpenFDA {endpoint} record",
            ))

    return matches


def extract_chemistry_from_ema_record(
    payload: dict[str, Any],
    molecule_lookup: dict[str, tuple[uuid.UUID, uuid.UUID, str, str]],
) -> list[ChemistryMatch]:
    """Extract chemistry matches from an EMA Article 57 record's raw_payload.

    Checks the sample_substance field against our molecule lookup.

    Args:
        payload: The raw_payload dict from a market_candidate row.
        molecule_lookup: The pre-built molecule lookup.

    Returns:
        List of ChemistryMatch instances.
    """
    matches: list[ChemistryMatch] = []
    seen_molecules: set[str] = set()

    substance_str = payload.get("sample_substance", "")
    if not substance_str:
        return []

    # EMA substances can be semicolon or comma separated
    substances = re.split(r"[;,]", substance_str)

    for substance in substances:
        substance = substance.strip()
        substance_lower = substance.lower()

        if substance_lower in molecule_lookup:
            mol_id, fam_id, fam_name, cas = molecule_lookup[substance_lower]
            mol_key = str(mol_id)

            if mol_key in seen_molecules:
                continue
            seen_molecules.add(mol_key)

            product_name = payload.get("sample_product", "")
            mah_name = payload.get("mah_name", "")

            matches.append(ChemistryMatch(
                molecule_id=mol_id,
                family_id=fam_id,
                family_name=fam_name,
                molecule_name=substance,
                cas_number=cas,
                usage_context="active_ingredient",
                confidence="confirmed",
                source_type="regulator_label",
                source_id=f"ema_art57:{mah_name}:{product_name}"[:255],
                source_url="https://www.ema.europa.eu/en/medicines",
                excerpt=f"Active substance '{substance}' in EMA Article 57 product '{product_name}' by {mah_name}",
            ))

    return matches


async def create_chemistry_edges(
    db: AsyncSession,
    facility_id: uuid.UUID,
    matches: list[ChemistryMatch],
) -> int:
    """Create market_chemistry_edge + market_evidence rows from matches.

    Idempotent: checks for existing edge by (facility_id, molecule_id, family_id)
    before creating. If edge exists, adds evidence if the source_id is new.

    Args:
        db: Database session (caller manages transaction).
        facility_id: The resolved facility for this company.
        matches: List of ChemistryMatch from extraction.

    Returns:
        Number of new edges created.
    """
    new_edges = 0

    for match in matches:
        # Check for existing edge
        edge_query = select(MarketChemistryEdge).where(
            MarketChemistryEdge.facility_id == facility_id,
            MarketChemistryEdge.family_id == match.family_id,
        )
        if match.molecule_id:
            edge_query = edge_query.where(
                MarketChemistryEdge.molecule_id == match.molecule_id,
            )

        result = await db.execute(edge_query)
        edge = result.scalar_one_or_none()

        now = datetime.now(timezone.utc)

        if edge is None:
            # Create new edge
            edge = MarketChemistryEdge(
                facility_id=facility_id,
                molecule_id=match.molecule_id,
                family_id=match.family_id,
                confidence=match.confidence,
                usage_context=match.usage_context,
                first_seen_at=now,
                last_confirmed_at=now,
            )
            db.add(edge)
            await db.flush()
            new_edges += 1
        else:
            # Update last_confirmed
            edge.last_confirmed_at = now
            # Upgrade confidence if higher
            confidence_rank = {"possible": 0, "probable": 1, "confirmed": 2}
            if confidence_rank.get(match.confidence, 0) > confidence_rank.get(edge.confidence, 0):
                edge.confidence = match.confidence

        # Check for existing evidence with same source_id
        existing_evidence = await db.execute(
            select(MarketEvidence).where(
                MarketEvidence.chemistry_edge_id == edge.id,
                MarketEvidence.source_id == match.source_id,
            )
        )
        if existing_evidence.scalar_one_or_none() is None:
            evidence = MarketEvidence(
                chemistry_edge_id=edge.id,
                source_type=match.source_type,
                source_id=match.source_id,
                source_url=match.source_url,
                excerpt=match.excerpt[:2000] if match.excerpt else None,
                extracted_at=now,
                extractor_version="phase1",
            )
            db.add(evidence)

    return new_edges
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/services/chemistry.py
git commit -m "market: add chemistry extraction service for regulator labels"
```

---

### Task 7: Coverage snapshot and is_existing_customer nightly jobs

**Files:**
- Create: `backend/app/modules/market/background.py`

Follows the pattern from `outreach/background.py`: asyncio tasks controlled by a stop event, registered in FastAPI lifespan.

- [ ] **Step 1: Write the background tasks module**

Create `backend/app/modules/market/background.py`:

```python
"""Background tasks for the Market module.

Tasks:
1. Coverage Snapshot: nightly, computes per (vertical x tier x country) counts
   and writes to market_coverage_snapshot.
2. Existing Customer Matcher: nightly, joins market_company against sales_contact
   by domain/company name and sets is_existing_customer flag.

Pattern follows outreach/background.py:
- asyncio tasks controlled by _stop_event
- Each task uses its own async_session
- Registered in FastAPI lifespan via start/stop functions
"""

import asyncio
import logging
from datetime import date, datetime, timezone

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.modules.market.models import (
    MarketChemistryEdge,
    MarketCompany,
    MarketCoverageSnapshot,
    MarketFacility,
)

logger = logging.getLogger(__name__)

_stop_event = asyncio.Event()

# Run nightly tasks at ~2:00 AM. The loop sleeps in 5-minute increments
# and checks the hour. This avoids drift from fixed sleep intervals.
_NIGHTLY_TARGET_HOUR = 2
_CHECK_INTERVAL_SECONDS = 300  # 5 minutes


async def _wait_until_target_hour_or_stop() -> bool:
    """Sleep until the target hour or until stop is signaled.

    Returns:
        True if we should proceed (target hour reached), False if stop was signaled.
    """
    while not _stop_event.is_set():
        now = datetime.now(timezone.utc)
        if now.hour == _NIGHTLY_TARGET_HOUR:
            return True
        await asyncio.sleep(_CHECK_INTERVAL_SECONDS)
    return False


async def coverage_snapshot_job():
    """Compute and store nightly coverage snapshot.

    Per (vertical x tier x country):
    - companies_count: distinct companies
    - facilities_count: distinct facilities
    - chemistry_edges_count: total edges
    - confirmed_edges_count: edges with confidence=confirmed
    - source_types_active: distinct source_types from recent candidates

    One snapshot per day; if already run today, skip.
    """
    while not _stop_event.is_set():
        should_run = await _wait_until_target_hour_or_stop()
        if not should_run:
            break

        try:
            async with async_session() as db:
                today = date.today()

                # Check if already run today
                existing = await db.execute(
                    select(func.count(MarketCoverageSnapshot.id)).where(
                        MarketCoverageSnapshot.snapshot_date == today
                    )
                )
                if (existing.scalar() or 0) > 0:
                    logger.info("Coverage snapshot already exists for %s, skipping", today)
                    await asyncio.sleep(3600)  # Sleep 1 hour to avoid re-check
                    continue

                logger.info("Computing coverage snapshot for %s", today)

                # Build snapshot data by querying companies grouped by vertical x tier x country
                # Since verticals is a JSONB array, we need to unnest it
                query = """
                    SELECT
                        v.vertical,
                        c.tier,
                        c.country,
                        COUNT(DISTINCT c.id) as companies_count,
                        COUNT(DISTINCT f.id) as facilities_count,
                        COUNT(DISTINCT ce.id) as chemistry_edges_count,
                        COUNT(DISTINCT CASE WHEN ce.confidence = 'confirmed' THEN ce.id END) as confirmed_edges_count
                    FROM market_company c
                    CROSS JOIN LATERAL jsonb_array_elements_text(c.verticals) AS v(vertical)
                    LEFT JOIN market_facility f ON f.company_id = c.id
                    LEFT JOIN market_chemistry_edge ce ON ce.facility_id = f.id
                    WHERE c.tier IS NOT NULL
                      AND c.country IS NOT NULL
                      AND c.country != ''
                    GROUP BY v.vertical, c.tier, c.country
                """

                from sqlalchemy import text

                result = await db.execute(text(query))
                rows = result.fetchall()

                if not rows:
                    logger.info("No companies with tier+country set, skipping snapshot")
                    await asyncio.sleep(3600)
                    continue

                for row in rows:
                    snapshot = MarketCoverageSnapshot(
                        snapshot_date=today,
                        vertical=row[0],
                        tier=row[1],
                        country=row[2],
                        companies_count=row[3] or 0,
                        facilities_count=row[4] or 0,
                        chemistry_edges_count=row[5] or 0,
                        confirmed_edges_count=row[6] or 0,
                        source_types_active=None,
                    )
                    db.add(snapshot)

                await db.commit()
                logger.info("Coverage snapshot saved: %d dimension rows for %s", len(rows), today)

        except Exception:
            logger.exception("Coverage snapshot job error")

        # Sleep 1 hour after running to avoid re-triggering within the same hour
        await asyncio.sleep(3600)


async def existing_customer_matcher_job():
    """Match market_company against sales_contact to set is_existing_customer.

    Matching strategy:
    1. Domain match: market_company.website domain vs sales_contact email domain
    2. Name match: case-insensitive LIKE on company_name

    Runs nightly. Resets all is_existing_customer=False first, then sets True
    for matches. This ensures removed contacts don't leave stale flags.
    """
    while not _stop_event.is_set():
        # Offset by 30 minutes from coverage snapshot to avoid DB contention
        should_run = await _wait_until_target_hour_or_stop()
        if not should_run:
            break

        # Wait extra 30 minutes to stagger with coverage snapshot
        await asyncio.sleep(1800)
        if _stop_event.is_set():
            break

        try:
            async with async_session() as db:
                from sqlalchemy import text

                logger.info("Running is_existing_customer matcher")

                # Step 1: Reset all flags
                await db.execute(
                    update(MarketCompany).values(is_existing_customer=False)
                )

                # Step 2: Domain match
                # Extract domain from market_company.website and match against
                # sales_contact.email domain
                domain_match_query = """
                    UPDATE market_company mc
                    SET is_existing_customer = TRUE
                    WHERE EXISTS (
                        SELECT 1 FROM sales_contact sc
                        WHERE sc.email IS NOT NULL
                          AND sc.email != ''
                          AND mc.website IS NOT NULL
                          AND mc.website != ''
                          AND LOWER(
                              REGEXP_REPLACE(
                                  REGEXP_REPLACE(mc.website, '^https?://(www\\.)?', ''),
                                  '/.*$', ''
                              )
                          ) = LOWER(SPLIT_PART(sc.email, '@', 2))
                    )
                """
                result1 = await db.execute(text(domain_match_query))
                domain_matches = result1.rowcount
                logger.info("Domain match: %d companies matched", domain_matches)

                # Step 3: Company name match (fuzzy via ILIKE)
                # Match market_company.name against sales_contact.company_name
                name_match_query = """
                    UPDATE market_company mc
                    SET is_existing_customer = TRUE
                    WHERE is_existing_customer = FALSE
                      AND EXISTS (
                        SELECT 1 FROM sales_contact sc
                        WHERE sc.company_name IS NOT NULL
                          AND sc.company_name != ''
                          AND (
                              LOWER(mc.name) = LOWER(sc.company_name)
                              OR LOWER(mc.name) LIKE '%' || LOWER(sc.company_name) || '%'
                              OR LOWER(sc.company_name) LIKE '%' || LOWER(mc.name) || '%'
                          )
                    )
                """
                result2 = await db.execute(text(name_match_query))
                name_matches = result2.rowcount
                logger.info("Name match: %d additional companies matched", name_matches)

                await db.commit()
                logger.info(
                    "Existing customer matcher complete: %d domain + %d name = %d total",
                    domain_matches, name_matches, domain_matches + name_matches,
                )

        except Exception:
            logger.exception("Existing customer matcher error")

        # Sleep 23 hours (will re-check target hour)
        await asyncio.sleep(82800)


async def start_market_background_tasks():
    """Start all market background tasks. Called from FastAPI lifespan."""
    asyncio.create_task(coverage_snapshot_job())
    asyncio.create_task(existing_customer_matcher_job())
    logger.info("Market background tasks started")


async def stop_market_background_tasks():
    """Stop all market background tasks. Called from FastAPI lifespan."""
    _stop_event.set()
    logger.info("Market background tasks stopped")
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/background.py
git commit -m "market: add nightly coverage snapshot and is_existing_customer matcher jobs"
```

---

### Task 8: Register background tasks in main.py lifespan

**Files:**
- Modify: `backend/app/main.py`

- [ ] **Step 1: Add market background task imports to the lifespan function**

In `backend/app/main.py`, inside the existing `lifespan` async context manager, add the market background task start/stop calls. Modify the lifespan function:

Find this block at the top of the lifespan function:

```python
@asynccontextmanager
async def lifespan(app):
    import asyncio
    from app.modules.outreach.background import start_background_tasks, stop_background_tasks
    from app.modules.inventory.tally_sync import tally_sync_scheduler
    from app.modules.reporting.scheduler import start_report_scheduler, stop_report_scheduler

    await start_background_tasks()
    inventory_sync_task = asyncio.create_task(tally_sync_scheduler())
    await start_report_scheduler()
    yield
    await stop_report_scheduler()
    inventory_sync_task.cancel()
    try:
        await inventory_sync_task
    except asyncio.CancelledError:
        pass
    await stop_background_tasks()
```

Replace with:

```python
@asynccontextmanager
async def lifespan(app):
    import asyncio
    from app.modules.outreach.background import start_background_tasks, stop_background_tasks
    from app.modules.inventory.tally_sync import tally_sync_scheduler
    from app.modules.reporting.scheduler import start_report_scheduler, stop_report_scheduler
    from app.modules.market.background import start_market_background_tasks, stop_market_background_tasks

    await start_background_tasks()
    await start_market_background_tasks()
    inventory_sync_task = asyncio.create_task(tally_sync_scheduler())
    await start_report_scheduler()
    yield
    await stop_report_scheduler()
    inventory_sync_task.cancel()
    try:
        await inventory_sync_task
    except asyncio.CancelledError:
        pass
    await stop_market_background_tasks()
    await stop_background_tasks()
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/main.py
git commit -m "market: register market background tasks in FastAPI lifespan"
```

---

### Task 9: Add manual trigger endpoints to router

**Files:**
- Modify: `backend/app/modules/market/router.py`

Add endpoints to manually trigger adapter runs (for the Pipeline Admin screen and testing).

- [ ] **Step 1: Add trigger endpoints**

Append the following to `backend/app/modules/market/router.py`, after the existing pipeline endpoints:

```python
# ---------------------------------------------------------------------------
# Adapter trigger endpoints (manual runs for Pipeline Admin)
# ---------------------------------------------------------------------------
@router.post("/pipeline/run/{source_type}")
async def trigger_adapter_run(
    source_type: str,
    user=Depends(get_current_user),
):
    """Trigger a manual adapter run. Returns immediately; run executes in background.

    Supported source_type values: fda_decrs, openfda, ema_article57
    """
    import asyncio

    adapter = _get_adapter(source_type)
    if not adapter:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown source_type: {source_type}. "
                   f"Supported: fda_decrs, openfda, ema_article57",
        )

    # Run adapter in background task
    asyncio.create_task(_run_adapter_async(adapter))

    return {"status": "started", "source_type": source_type}


def _get_adapter(source_type: str):
    """Get adapter instance by source_type string."""
    from app.modules.market.adapters.fda_decrs import FDADecrsAdapter
    from app.modules.market.adapters.openfda import OpenFDAAdapter
    from app.modules.market.adapters.ema_article57 import EMAArticle57Adapter

    adapters = {
        "fda_decrs": FDADecrsAdapter,
        "openfda": OpenFDAAdapter,
        "ema_article57": EMAArticle57Adapter,
    }

    adapter_cls = adapters.get(source_type)
    if adapter_cls:
        return adapter_cls()
    return None


async def _run_adapter_async(adapter):
    """Run an adapter and log the result."""
    import logging
    log = logging.getLogger(__name__)
    try:
        run = await adapter.run()
        log.info(
            "Manual adapter run complete: %s status=%s fetched=%d new=%d",
            adapter.source_type, run.status, run.rows_fetched, run.rows_new,
        )
    except Exception as e:
        log.error("Manual adapter run failed: %s %s", adapter.source_type, e)
```

Also add the missing import for `HTTPException` if not already present at the top of the file. The existing router already imports it from the Phase 0 plan.

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/market/router.py
git commit -m "market: add manual adapter trigger endpoints to router"
```

---

### Task 10: Tests for adapters, normalize, and chemistry extraction

**Files:**
- Create: `backend/tests/test_market_adapters.py`

- [ ] **Step 1: Write comprehensive tests**

Create `backend/tests/test_market_adapters.py`:

```python
"""Tests for Market Map Phase 1: adapters, normalize, chemistry extraction.

Uses the existing conftest.py pattern (test DB, fixtures for db session).
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCandidate,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCoverageSnapshot,
    MarketEvidence,
    MarketFacility,
    MarketCompany,
    MarketSourceRun,
)


# ---------------------------------------------------------------------------
# Normalize service tests
# ---------------------------------------------------------------------------
class TestNormalizeCompanyName:
    def test_strip_ltd(self):
        from app.modules.market.services.normalize import normalize_company_name

        assert normalize_company_name("Bayer US LLC") == "Bayer US"
        assert normalize_company_name("Sun Pharmaceutical Industries Ltd") == "Sun Pharmaceutical Industries"
        assert normalize_company_name("Cipla Limited") == "Cipla"

    def test_strip_gmbh(self):
        from app.modules.market.services.normalize import normalize_company_name

        assert normalize_company_name("Boehringer Ingelheim GmbH") == "Boehringer Ingelheim"

    def test_strip_pvt_ltd(self):
        from app.modules.market.services.normalize import normalize_company_name

        assert normalize_company_name("RMCPL Pvt. Ltd.") == "RMCPL"
        assert normalize_company_name("Ipca Laboratories Pvt Ltd") == "Ipca Laboratories"

    def test_strip_inc(self):
        from app.modules.market.services.normalize import normalize_company_name

        assert normalize_company_name("Pfizer Inc.") == "Pfizer"
        assert normalize_company_name("Johnson & Johnson Consumer Inc") == "Johnson & Johnson Consumer"

    def test_no_suffix(self):
        from app.modules.market.services.normalize import normalize_company_name

        assert normalize_company_name("Bayer") == "Bayer"

    def test_empty_string(self):
        from app.modules.market.services.normalize import normalize_company_name

        assert normalize_company_name("") == ""
        assert normalize_company_name("  ") == ""

    def test_collapse_whitespace(self):
        from app.modules.market.services.normalize import normalize_company_name

        assert normalize_company_name("  Sun   Pharma   Ltd  ") == "Sun Pharma"


class TestNormalizeCountry:
    def test_full_name(self):
        from app.modules.market.services.normalize import normalize_country

        assert normalize_country("United States") == "USA"
        assert normalize_country("united states of america") == "USA"
        assert normalize_country("India") == "IND"
        assert normalize_country("Germany") == "DEU"
        assert normalize_country("United Kingdom") == "GBR"

    def test_abbreviation(self):
        from app.modules.market.services.normalize import normalize_country

        assert normalize_country("US") == "USA"
        assert normalize_country("UK") == "GBR"

    def test_already_alpha3(self):
        from app.modules.market.services.normalize import normalize_country

        assert normalize_country("USA") == "USA"
        assert normalize_country("IND") == "IND"

    def test_empty(self):
        from app.modules.market.services.normalize import normalize_country

        assert normalize_country("") == ""


# ---------------------------------------------------------------------------
# FDA DECRS adapter tests
# ---------------------------------------------------------------------------
class TestFDADecrsAdapter:
    def test_parse_tsv_rows(self):
        from app.modules.market.adapters.fda_decrs import FDADecrsAdapter

        adapter = FDADecrsAdapter()

        raw_records = [
            {
                "firm_name": "BAYER US LLC",
                "fei_number": "3002806516",
                "address": "100 BAYER BLVD",
                "city": "WHIPPANY",
                "state": "NJ",
                "country": "United States",
                "zip_code": "07981",
                "business_operations": "Manufacture/Processing",
            },
            {
                "firm_name": "SUN PHARMACEUTICAL INDUSTRIES LTD",
                "fei_number": "3004148271",
                "address": "SUN HOUSE PLOT NO 201 B/1",
                "city": "VADODARA",
                "state": "GUJARAT",
                "country": "India",
                "zip_code": "382210",
                "business_operations": "Manufacture of API",
            },
            {
                "firm_name": "",  # Empty firm name - should be skipped
                "fei_number": "999",
                "address": "",
                "city": "",
                "state": "",
                "country": "",
                "zip_code": "",
                "business_operations": "",
            },
        ]

        candidates = adapter.parse(raw_records)

        assert len(candidates) == 2  # Empty firm name skipped

        assert candidates[0]["raw_name"] == "BAYER US LLC"
        assert candidates[0]["raw_country"] == "United States"
        assert "WHIPPANY" in candidates[0]["raw_address"]
        assert candidates[0]["raw_payload"]["fei_number"] == "3002806516"

        assert candidates[1]["raw_name"] == "SUN PHARMACEUTICAL INDUSTRIES LTD"
        assert candidates[1]["raw_country"] == "India"

    def test_parse_empty_input(self):
        from app.modules.market.adapters.fda_decrs import FDADecrsAdapter

        adapter = FDADecrsAdapter()
        candidates = adapter.parse([])
        assert candidates == []


# ---------------------------------------------------------------------------
# OpenFDA adapter tests
# ---------------------------------------------------------------------------
class TestOpenFDAAdapter:
    def test_parse_ndc_records(self):
        from app.modules.market.adapters.openfda import OpenFDAAdapter

        adapter = OpenFDAAdapter()

        raw_records = [
            {
                "_openfda_endpoint": "ndc",
                "_search_ingredient": "aspirin",
                "labeler_name": "Bayer US LLC",
                "product_ndc": "0280-1000",
                "generic_name": "ASPIRIN",
                "brand_name": "BAYER ASPIRIN",
                "dosage_form": "TABLET",
                "marketing_category": "OTC MONOGRAPH",
                "active_ingredients": [
                    {"name": "ASPIRIN", "strength": "325 mg"}
                ],
            },
            {
                "_openfda_endpoint": "drugsfda",
                "_search_ingredient": "aspirin",
                "application_number": "NDA020157",
                "sponsor_name": "BAYER",
                "products": [
                    {"brand_name": "BAYER ASPIRIN", "dosage_form": "TABLET"}
                ],
            },
        ]

        candidates = adapter.parse(raw_records)

        # Should produce 2 unique companies (Bayer US LLC and BAYER)
        assert len(candidates) == 2
        names = {c["raw_name"] for c in candidates}
        assert "Bayer US LLC" in names
        assert "BAYER" in names

    def test_parse_deduplicates_within_run(self):
        from app.modules.market.adapters.openfda import OpenFDAAdapter

        adapter = OpenFDAAdapter()

        raw_records = [
            {
                "_openfda_endpoint": "ndc",
                "_search_ingredient": "aspirin",
                "labeler_name": "Bayer US LLC",
            },
            {
                "_openfda_endpoint": "ndc",
                "_search_ingredient": "salicylic acid",
                "labeler_name": "BAYER US LLC",  # Same company, different case
            },
        ]

        candidates = adapter.parse(raw_records)
        assert len(candidates) == 1  # Dedup by upper-case name

    def test_parse_label_records(self):
        from app.modules.market.adapters.openfda import OpenFDAAdapter

        adapter = OpenFDAAdapter()

        raw_records = [
            {
                "_openfda_endpoint": "label",
                "_search_ingredient": "aspirin",
                "openfda": {
                    "manufacturer_name": ["Pfizer Consumer Healthcare", "Pfizer Inc"],
                    "brand_name": ["ADVIL"],
                    "substance_name": ["ASPIRIN"],
                },
                "id": "spl-123",
                "set_id": "set-456",
            },
        ]

        candidates = adapter.parse(raw_records)
        assert len(candidates) == 2  # Two manufacturer names
        names = {c["raw_name"] for c in candidates}
        assert "Pfizer Consumer Healthcare" in names
        assert "Pfizer Inc" in names


# ---------------------------------------------------------------------------
# EMA Article 57 adapter tests
# ---------------------------------------------------------------------------
class TestEMAArticle57Adapter:
    def test_parse_filtered_rows(self):
        from app.modules.market.adapters.ema_article57 import EMAArticle57Adapter

        adapter = EMAArticle57Adapter()

        raw_records = [
            {
                "product_name": "Aspirin Bayer 500mg",
                "active_substance": "acetylsalicylic acid",
                "mah_name": "Bayer AG",
                "country": "Germany",
                "authorisation_status": "Authorised",
            },
            {
                "product_name": "Another Product",
                "active_substance": "lidocaine",
                "mah_name": "Bayer AG",  # Same MAH - should be deduped
                "country": "France",
                "authorisation_status": "Authorised",
            },
            {
                "product_name": "Sanofi Aspirin",
                "active_substance": "aspirin",
                "mah_name": "Sanofi SA",
                "country": "France",
                "authorisation_status": "Authorised",
            },
        ]

        candidates = adapter.parse(raw_records)

        # 2 unique MAHs (Bayer AG deduped)
        assert len(candidates) == 2
        names = {c["raw_name"] for c in candidates}
        assert "Bayer AG" in names
        assert "Sanofi SA" in names

    def test_parse_skips_empty_mah(self):
        from app.modules.market.adapters.ema_article57 import EMAArticle57Adapter

        adapter = EMAArticle57Adapter()

        raw_records = [
            {
                "product_name": "Test",
                "active_substance": "aspirin",
                "mah_name": "",
                "country": "Germany",
            },
        ]

        candidates = adapter.parse(raw_records)
        assert len(candidates) == 0


# ---------------------------------------------------------------------------
# Chemistry extraction tests
# ---------------------------------------------------------------------------
class TestChemistryExtraction:
    @pytest_asyncio.fixture
    async def chemistry_fixtures(self, db: AsyncSession):
        """Create chemistry family + molecule for testing."""
        family = MarketChemistryFamily(name="Salicylates", description="Test")
        db.add(family)
        await db.flush()

        mol = MarketChemistryMolecule(
            family_id=family.id,
            cas_number="50-78-2",
            iupac_name="2-acetoxybenzoic acid",
            common_names=["aspirin", "acetylsalicylic acid"],
        )
        db.add(mol)
        await db.commit()
        return {"family": family, "molecule": mol}

    async def test_extract_from_openfda_label(self, db: AsyncSession, chemistry_fixtures):
        from app.modules.market.services.chemistry import (
            extract_chemistry_from_openfda_label,
            get_molecule_lookup,
            invalidate_molecule_lookup,
        )

        invalidate_molecule_lookup()
        lookup = await get_molecule_lookup(db)

        payload = {
            "openfda_endpoint": "label",
            "search_ingredient": "aspirin",
            "record_summary": {
                "spl_id": "test-spl-001",
                "substance_name": "ASPIRIN, CAFFEINE",
                "manufacturer_name": "Test Pharma",
                "product_type": "HUMAN OTC DRUG",
            },
        }

        matches = extract_chemistry_from_openfda_label(payload, lookup)

        assert len(matches) == 1
        assert matches[0].molecule_name == "ASPIRIN"
        assert matches[0].confidence == "confirmed"
        assert matches[0].source_type == "regulator_label"
        assert matches[0].family_name == "Salicylates"
        assert matches[0].cas_number == "50-78-2"

    async def test_extract_from_ema_record(self, db: AsyncSession, chemistry_fixtures):
        from app.modules.market.services.chemistry import (
            extract_chemistry_from_ema_record,
            get_molecule_lookup,
            invalidate_molecule_lookup,
        )

        invalidate_molecule_lookup()
        lookup = await get_molecule_lookup(db)

        payload = {
            "mah_name": "Bayer AG",
            "sample_product": "Aspirin Bayer 500mg",
            "sample_substance": "acetylsalicylic acid",
        }

        matches = extract_chemistry_from_ema_record(payload, lookup)

        assert len(matches) == 1
        assert matches[0].molecule_name == "acetylsalicylic acid"
        assert matches[0].confidence == "confirmed"
        assert matches[0].cas_number == "50-78-2"

    async def test_create_chemistry_edges(self, db: AsyncSession, chemistry_fixtures):
        from app.modules.market.services.chemistry import (
            ChemistryMatch,
            create_chemistry_edges,
        )

        # Create a company + facility to attach edges to
        company = MarketCompany(name="Test Pharma", country="USA")
        db.add(company)
        await db.flush()

        facility = MarketFacility(
            company_id=company.id, name="Test Plant", country="USA",
        )
        db.add(facility)
        await db.flush()

        fam = chemistry_fixtures["family"]
        mol = chemistry_fixtures["molecule"]

        matches = [
            ChemistryMatch(
                molecule_id=mol.id,
                family_id=fam.id,
                family_name="Salicylates",
                molecule_name="aspirin",
                cas_number="50-78-2",
                usage_context="active_ingredient",
                confidence="confirmed",
                source_type="regulator_label",
                source_id="test-spl-001",
                source_url="https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=test-spl-001",
                excerpt="Active substance 'aspirin' found in test record",
            ),
        ]

        new_count = await create_chemistry_edges(db, facility.id, matches)
        await db.commit()

        assert new_count == 1

        # Verify edge was created
        edges = (await db.execute(
            select(MarketChemistryEdge).where(MarketChemistryEdge.facility_id == facility.id)
        )).scalars().all()
        assert len(edges) == 1
        assert edges[0].confidence == "confirmed"
        assert edges[0].molecule_id == mol.id

        # Verify evidence was created
        evidence = (await db.execute(
            select(MarketEvidence).where(MarketEvidence.chemistry_edge_id == edges[0].id)
        )).scalars().all()
        assert len(evidence) == 1
        assert evidence[0].source_id == "test-spl-001"

    async def test_create_chemistry_edges_idempotent(self, db: AsyncSession, chemistry_fixtures):
        """Running create_chemistry_edges twice should not duplicate edges."""
        from app.modules.market.services.chemistry import (
            ChemistryMatch,
            create_chemistry_edges,
        )

        company = MarketCompany(name="Test Pharma 2", country="USA")
        db.add(company)
        await db.flush()
        facility = MarketFacility(company_id=company.id, name="Plant 2", country="USA")
        db.add(facility)
        await db.flush()

        fam = chemistry_fixtures["family"]
        mol = chemistry_fixtures["molecule"]

        match = ChemistryMatch(
            molecule_id=mol.id,
            family_id=fam.id,
            family_name="Salicylates",
            molecule_name="aspirin",
            cas_number="50-78-2",
            usage_context="active_ingredient",
            confidence="confirmed",
            source_type="regulator_label",
            source_id="test-spl-dup",
            source_url=None,
            excerpt="Test",
        )

        # First run
        count1 = await create_chemistry_edges(db, facility.id, [match])
        await db.commit()
        assert count1 == 1

        # Second run - same match
        count2 = await create_chemistry_edges(db, facility.id, [match])
        await db.commit()
        assert count2 == 0  # No new edges

        # Verify only 1 edge exists
        edges = (await db.execute(
            select(MarketChemistryEdge).where(MarketChemistryEdge.facility_id == facility.id)
        )).scalars().all()
        assert len(edges) == 1

    async def test_no_match_returns_empty(self, db: AsyncSession, chemistry_fixtures):
        from app.modules.market.services.chemistry import (
            extract_chemistry_from_openfda_label,
            get_molecule_lookup,
            invalidate_molecule_lookup,
        )

        invalidate_molecule_lookup()
        lookup = await get_molecule_lookup(db)

        payload = {
            "openfda_endpoint": "label",
            "search_ingredient": "unknown_drug",
            "record_summary": {
                "substance_name": "TOTALLY_UNKNOWN_SUBSTANCE",
            },
        }

        matches = extract_chemistry_from_openfda_label(payload, lookup)
        assert len(matches) == 0


# ---------------------------------------------------------------------------
# Base adapter + source run lifecycle tests
# ---------------------------------------------------------------------------
class TestBaseAdapterLifecycle:
    async def test_successful_run(self, db: AsyncSession):
        """Test that a successful adapter run creates source_run + candidates."""
        from app.modules.market.adapters.base import BaseAdapter

        class FakeAdapter(BaseAdapter):
            source_type = "test_fake"

            async def fetch(self):
                return [{"name": "Company A"}, {"name": "Company B"}]

            def parse(self, raw_records):
                return [
                    {
                        "raw_name": r["name"],
                        "raw_address": None,
                        "raw_country": "USA",
                        "raw_payload": r,
                    }
                    for r in raw_records
                ]

        adapter = FakeAdapter()
        run = await adapter.run()

        assert run.status == "completed"
        assert run.rows_fetched == 2
        assert run.rows_new == 2
        assert run.error_message is None

    async def test_failed_run(self, db: AsyncSession):
        """Test that adapter failure records error in source_run."""
        from app.modules.market.adapters.base import BaseAdapter

        class FailingAdapter(BaseAdapter):
            source_type = "test_failing"

            async def fetch(self):
                raise RuntimeError("API down")

            def parse(self, raw_records):
                return []

        adapter = FailingAdapter()
        run = await adapter.run()

        assert run.status == "failed"
        assert "RuntimeError" in run.error_message
        assert "API down" in run.error_message


# ---------------------------------------------------------------------------
# Geocoding tests (mocked)
# ---------------------------------------------------------------------------
class TestGeocode:
    @pytest.mark.asyncio
    async def test_geocode_with_mock(self):
        from app.modules.market.services.normalize import (
            clear_geocode_cache,
            geocode_address,
        )

        clear_geocode_cache()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{"lat": "40.7128", "lon": "-74.0060"}]

        with patch("app.modules.market.services.normalize.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_client_cls.return_value = mock_client

            result = await geocode_address(city="New York", state="NY", country="US")

            assert result is not None
            lat, lon = result
            assert abs(lat - 40.7128) < 0.001
            assert abs(lon - (-74.0060)) < 0.001

    @pytest.mark.asyncio
    async def test_geocode_cache_hit(self):
        from app.modules.market.services.normalize import (
            _geocode_cache,
            clear_geocode_cache,
            geocode_address,
        )

        clear_geocode_cache()

        # Pre-populate cache
        _geocode_cache[("mumbai", "maharashtra", "india")] = (19.076, 72.8777)

        # Should return cached value without making HTTP request
        result = await geocode_address(city="Mumbai", state="Maharashtra", country="India")

        assert result is not None
        assert abs(result[0] - 19.076) < 0.001

    @pytest.mark.asyncio
    async def test_geocode_empty_input(self):
        from app.modules.market.services.normalize import (
            clear_geocode_cache,
            geocode_address,
        )

        clear_geocode_cache()

        result = await geocode_address()
        assert result is None
```

- [ ] **Step 2: Run the tests**

```bash
cd backend && pytest tests/test_market_adapters.py -v
```

Expected: all tests pass. The adapter fetch() methods are not called in tests (those hit external APIs); we test parse() with synthetic data and mock the HTTP layer for geocoding.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/test_market_adapters.py
git commit -m "market: add tests for adapters, normalize, chemistry extraction, geocoding"
```

---

### Task 11: Add httpx and openpyxl to requirements

**Files:**
- Modify: `backend/requirements.txt` (or `pyproject.toml`)

- [ ] **Step 1: Check which dependency file exists and add packages**

```bash
ls backend/requirements*.txt backend/pyproject.toml 2>/dev/null
```

Add these dependencies (if not already present):

```
httpx>=0.27.0
openpyxl>=3.1.0
pycountry>=24.6.1
```

For `requirements.txt`, append the lines. For `pyproject.toml`, add to the `[project.dependencies]` list.

- [ ] **Step 2: Install dependencies**

```bash
cd backend && pip install httpx openpyxl pycountry
```

- [ ] **Step 3: Commit**

```bash
git add backend/requirements*.txt backend/pyproject.toml 2>/dev/null
git commit -m "market: add httpx, openpyxl, pycountry to backend dependencies"
```

---

### Task 12: Verify end-to-end

- [ ] **Step 1: Start the backend and verify no import errors**

```bash
cd backend && DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs JWT_SECRET=dev uvicorn app.main:app --reload --port 8000
```

Expected: server starts without import errors, logs "Market background tasks started".

- [ ] **Step 2: Test the adapter trigger endpoint**

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@rmc.in","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Trigger FDA DECRS adapter (runs in background)
curl -s -X POST http://localhost:8000/api/market/pipeline/run/fda_decrs \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: `{"status": "started", "source_type": "fda_decrs"}`

- [ ] **Step 3: Check source runs after adapter completes**

Wait ~30 seconds for the FDA DECRS download to complete, then:

```bash
curl -s http://localhost:8000/api/market/pipeline/runs \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

Expected: at least one run with `source_type=fda_decrs`, status=completed, rows_fetched > 0.

- [ ] **Step 4: Verify candidates were staged**

```bash
docker compose exec -T postgres psql -U arechs -d arechs -c \
  "SELECT source_type, COUNT(*) FROM market_candidate GROUP BY source_type;"
```

Expected: `fda_decrs | <some count>`

- [ ] **Step 5: Run full test suite**

```bash
cd backend && pytest tests/test_market_adapters.py tests/test_market_models.py -v
```

Expected: all tests pass.

- [ ] **Step 6: Final commit**

```bash
git add -A && git commit -m "market: Phase 1 complete - source adapters, chemistry extraction, nightly jobs"
```
