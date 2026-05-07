"""PharmaCompass manufacturers/suppliers adapter for market map.

Scrapes PharmaCompass manufacturer pages per molecule to enrich existing
market_company rows with real manufacturing site addresses, and optionally
create new companies/facilities when found.

URL pattern:
  https://www.pharmacompass.com/manufacturers-suppliers-exporters/{molecule-slug}

HTML structure (verified April 2026):
  - Company cards with <div class='location'>India</div> for country
  - <span class='addressFirm'>Registrant's Address: ...</span> for full address
  - Company names in card headers
  - DMF numbers, CEP details per company

This is primarily an ENRICHMENT adapter: it updates existing companies
with address data rather than mass-creating new companies.
"""

import asyncio
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.models import (
    MarketCandidate,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketEvidence,
    MarketFacility,
    MarketLicense,
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)

PHARMACOMPASS_BASE = "https://www.pharmacompass.com"
MANUFACTURERS_PATH = "/manufacturers-suppliers-exporters"
REQUEST_DELAY = 2.0  # seconds between requests (polite crawl)

# Patterns for parsing the HTML
_COMPANY_CARD_RE = re.compile(
    r'<div[^>]*class="[^"]*companyCard[^"]*"[^>]*>(.*?)</div>\s*(?:</div>|\Z)',
    re.DOTALL | re.IGNORECASE,
)

# Fallback: broader block pattern for company entries
_COMPANY_BLOCK_RE = re.compile(
    r'<div[^>]*class="[^"]*(?:manufacturer|supplier|company)[^"]*"[^>]*>(.*?)</div>\s*</div>',
    re.DOTALL | re.IGNORECASE,
)


def _slugify_molecule(name: str) -> str:
    """Convert a molecule common name to a PharmaCompass URL slug.

    "Methyl Salicylate" -> "methyl-salicylate"
    "2-Ethylhexyl Salicylate" -> "2-ethylhexyl-salicylate"
    """
    slug = name.lower().strip()
    # Replace spaces and underscores with hyphens
    slug = re.sub(r"[\s_]+", "-", slug)
    # Remove characters that aren't alphanumeric, hyphens, or dots
    slug = re.sub(r"[^a-z0-9\-.]", "", slug)
    # Collapse multiple hyphens
    slug = re.sub(r"-{2,}", "-", slug)
    return slug.strip("-")


def _parse_address_components(
    full_address: str, location_country: str | None = None
) -> dict[str, str | None]:
    """Parse a full address string into components.

    Handles patterns like:
      "Street, City, State, Country"
      "Street, City, State ZIP, Country"
      "Registrant's Address: Street, City, State"

    Uses the location_country from <div class='location'> as definitive
    country when available.
    """
    result: dict[str, str | None] = {
        "street": None,
        "city": None,
        "state": None,
        "country": location_country,
    }

    if not full_address:
        return result

    # Strip common prefixes
    cleaned = re.sub(
        r"^(?:Registrant'?s?\s+Address\s*:\s*|Address\s*:\s*|Mfg\.\s+Site\s*:\s*)",
        "",
        full_address,
        flags=re.IGNORECASE,
    ).strip()

    if not cleaned:
        return result

    # Split on commas
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]

    if len(parts) >= 4:
        # "Street, City, State, Country" or more
        result["street"] = ", ".join(parts[:-3])
        result["city"] = parts[-3]
        result["state"] = parts[-2]
        # Only override country from address if we don't have location_country
        if not location_country:
            result["country"] = parts[-1]
    elif len(parts) == 3:
        # "City, State, Country" or "Street, City, State"
        # If last part looks like a country, use it
        last_lower = parts[-1].lower().strip()
        if NormalizeService.country_to_iso3(last_lower):
            result["city"] = parts[0]
            result["state"] = parts[1]
            if not location_country:
                result["country"] = parts[2]
        else:
            result["street"] = parts[0]
            result["city"] = parts[1]
            result["state"] = parts[2]
    elif len(parts) == 2:
        # "City, Country" or "City, State"
        last_lower = parts[-1].lower().strip()
        if NormalizeService.country_to_iso3(last_lower):
            result["city"] = parts[0]
            if not location_country:
                result["country"] = parts[1]
        else:
            result["city"] = parts[0]
            result["state"] = parts[1]
    elif len(parts) == 1:
        result["city"] = parts[0]

    return result


def _parse_manufacturers_page(html: str, molecule_name: str) -> list[dict[str, Any]]:
    """Parse the PharmaCompass manufacturers page HTML to extract company data.

    Returns a list of dicts, each with keys:
      - company_name: str
      - country: str (from location div)
      - full_address: str (from addressFirm span)
      - dmf_number: str | None
      - cep_number: str | None
      - molecule: str (the molecule we searched for)
      - source_url: str
    """
    entries: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    if not html:
        return entries

    source_url = f"{PHARMACOMPASS_BASE}{MANUFACTURERS_PATH}/{_slugify_molecule(molecule_name)}"

    # -----------------------------------------------------------------
    # Strategy 1: Parse company names from heading/title elements
    # PharmaCompass uses various card layouts. We look for:
    #   - <h2>, <h3>, <h4>, <a> tags within company card contexts
    #   - Adjacent <div class='location'> for country
    #   - <span class='addressFirm'> for address
    # -----------------------------------------------------------------

    # Find all company name candidates: look for heading-like patterns
    # near location and address blocks
    name_patterns = [
        # Company name in heading tags
        re.compile(
            r'<(?:h[2-5]|strong)[^>]*class="[^"]*(?:company|name|title|firm)[^"]*"[^>]*>\s*(.*?)\s*</(?:h[2-5]|strong)>',
            re.DOTALL | re.IGNORECASE,
        ),
        # PharmaCompass verified structure (April 2026):
        # <h3 class="company-name">
        #   <a href="...">Company Name Here</a>
        # </h3>
        # <div class='location'>Country</div>
        # ...
        # <span class='addressFirm'>Full Address</span>
        re.compile(
            r'<h3[^>]*class="[^"]*company-name[^"]*"[^>]*>\s*<a[^>]*>\s*(.*?)\s*</a>',
            re.DOTALL | re.IGNORECASE,
        ),
    ]

    # Location divs
    location_re = re.compile(
        r"""<div[^>]*class=['"]location['"][^>]*>\s*(.*?)\s*</div>""",
        re.DOTALL | re.IGNORECASE,
    )
    # Address spans
    address_re = re.compile(
        r"""<span[^>]*class=['"][^'"]*addressFirm[^'"]*['"][^>]*>\s*(.*?)\s*</span>""",
        re.DOTALL | re.IGNORECASE,
    )
    # DMF number patterns
    dmf_re = re.compile(
        r'(?:DMF\s*(?:No\.?|Number|#)\s*:?\s*)([\w\-/]+)',
        re.IGNORECASE,
    )
    # CEP number patterns
    cep_re = re.compile(
        r'(?:CEP\s*(?:No\.?|Number|#)\s*:?\s*)([\w\-/]+)',
        re.IGNORECASE,
    )

    # Collect all locations and addresses by position
    locations = [(m.start(), _strip_html(m.group(1))) for m in location_re.finditer(html)]
    addresses = [(m.start(), _strip_html(m.group(1))) for m in address_re.finditer(html)]

    # Collect company names ONLY from the verified h3.company-name pattern
    names_with_pos: list[tuple[int, str]] = []
    for pattern in name_patterns:
        for m in pattern.finditer(html):
            name = _strip_html(m.group(1)).strip()
            if not name or len(name) < 3 or len(name) > 150:
                continue
            # Skip obvious non-company text
            if name.lower() in ("company name", "name", "manufacturer", "supplier"):
                continue
            # Skip if it contains HTML artifacts
            if "Usdmf" in name or "Post Enquiry" in name or "Boost" in name:
                continue
            names_with_pos.append((m.start(), name))

    # NO broader fallback strategies — only trust the h3.company-name pattern
    # The old Strategy 2+3 caught garbage navigation text

    # Deduplicate names by position (keep first occurrence)
    names_with_pos.sort(key=lambda x: x[0])
    unique_names: list[tuple[int, str]] = []
    for pos, name in names_with_pos:
        name_key = name.upper().strip()
        if name_key not in seen_names:
            seen_names.add(name_key)
            unique_names.append((pos, name))

    # Match each company name to nearest location and address
    for name_pos, company_name in unique_names:
        # Find nearest location (within 2000 chars after name)
        country = _find_nearest(locations, name_pos, max_distance=2000)
        # Find nearest address (within 3000 chars after name)
        full_address = _find_nearest(addresses, name_pos, max_distance=3000)

        # Look for DMF/CEP in nearby text (2000 chars after name)
        nearby_text = html[name_pos:name_pos + 2000]
        dmf_match = dmf_re.search(nearby_text)
        cep_match = cep_re.search(nearby_text)

        entry = {
            "company_name": company_name,
            "country": country,
            "full_address": full_address,
            "dmf_number": dmf_match.group(1) if dmf_match else None,
            "cep_number": cep_match.group(1) if cep_match else None,
            "molecule": molecule_name,
            "source_url": source_url,
        }
        entries.append(entry)

    return entries


def _find_nearest(
    items: list[tuple[int, str]], ref_pos: int, max_distance: int = 2000
) -> str | None:
    """Find the item nearest to ref_pos (searching forward only, within max_distance)."""
    best: str | None = None
    best_dist = max_distance + 1

    for item_pos, item_val in items:
        dist = item_pos - ref_pos
        if 0 <= dist < best_dist:
            best = item_val
            best_dist = dist

    return best


def _strip_html(text: str) -> str:
    """Remove HTML tags from a string."""
    return re.sub(r"<[^>]+>", "", text).strip()


class PharmaCompassAdapter(BaseAdapter):
    """Scrapes PharmaCompass manufacturer pages per molecule to enrich
    existing market companies with real manufacturing site addresses.

    Pipeline:
    1. Load all molecules from market_chemistry_molecule
    2. For each molecule, scrape the PharmaCompass manufacturers page
    3. Dedup by canonical company name across all molecule pages
    4. Resolve: match to existing market_company, update facility addresses,
       or create new companies when no match exists
    5. Create chemistry edges linking companies to molecules
    """

    source_type = "pharmacompass"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        # canonical_name -> merged company data across molecules
        self._company_map: dict[str, dict[str, Any]] = {}
        # molecule slug -> molecule ORM object (for chemistry edge creation)
        self._molecule_lookup: dict[str, MarketChemistryMolecule] = {}
        self._family_lookup: dict[uuid.UUID, MarketChemistryFamily] = {}

    async def _load_molecules(self) -> list[tuple[str, MarketChemistryMolecule]]:
        """Load all molecules from the DB and return (common_name, molecule) pairs.

        Each molecule may have multiple common names; we return one pair
        per common name so each name gets its own PharmaCompass page fetch.
        We prefer the first common name as the primary slug.
        """
        result = await self.db.execute(
            select(MarketChemistryMolecule)
            .options(selectinload(MarketChemistryMolecule.family))
        )
        molecules = list(result.scalars().all())

        pairs: list[tuple[str, MarketChemistryMolecule]] = []
        seen_slugs: set[str] = set()

        for mol in molecules:
            # Cache for later chemistry edge creation
            if mol.family:
                self._family_lookup[mol.family.id] = mol.family

            common_names = mol.common_names or []
            if mol.iupac_name:
                common_names = common_names + [mol.iupac_name]

            for cn in common_names:
                slug = _slugify_molecule(cn)
                if slug and slug not in seen_slugs:
                    seen_slugs.add(slug)
                    self._molecule_lookup[slug] = mol
                    pairs.append((cn, mol))

        logger.info(
            "PharmaCompass: loaded %d molecules, %d searchable names",
            len(molecules), len(pairs),
        )
        return pairs

    async def fetch(self) -> list[dict[str, Any]]:
        """Fetch manufacturer data from PharmaCompass for each molecule."""
        molecule_pairs = await self._load_molecules()
        if not molecule_pairs:
            logger.warning("PharmaCompass: no molecules in taxonomy, nothing to scrape")
            return []

        all_rows: list[dict[str, Any]] = []
        fetched_count = 0
        skipped_404 = 0
        errors = 0

        async with httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        ) as client:
            for common_name, mol in molecule_pairs:
                slug = _slugify_molecule(common_name)
                url = f"{PHARMACOMPASS_BASE}{MANUFACTURERS_PATH}/{slug}"

                try:
                    await asyncio.sleep(REQUEST_DELAY)
                    resp = await client.get(url)

                    if resp.status_code == 404:
                        logger.debug(
                            "PharmaCompass: 404 for molecule %r (slug=%s)",
                            common_name, slug,
                        )
                        skipped_404 += 1
                        continue

                    if resp.status_code == 429:
                        logger.warning(
                            "PharmaCompass: rate limited (429), backing off 30s"
                        )
                        await asyncio.sleep(30.0)
                        # Retry once
                        resp = await client.get(url)
                        if resp.status_code != 200:
                            logger.warning(
                                "PharmaCompass: retry also failed (%d) for %s",
                                resp.status_code, slug,
                            )
                            errors += 1
                            continue

                    resp.raise_for_status()

                    companies = _parse_manufacturers_page(resp.text, common_name)
                    fetched_count += 1

                    for comp in companies:
                        comp["_molecule_slug"] = slug
                        comp["_cas_number"] = mol.cas_number
                        comp["_molecule_id"] = str(mol.id)
                        comp["_family_id"] = str(mol.family_id)

                    all_rows.extend(companies)

                    logger.info(
                        "PharmaCompass [%s]: %d companies found",
                        common_name, len(companies),
                    )

                except httpx.HTTPStatusError as exc:
                    logger.warning(
                        "PharmaCompass: HTTP %d for %s: %s",
                        exc.response.status_code, slug, exc,
                    )
                    errors += 1
                except Exception as exc:
                    logger.warning(
                        "PharmaCompass: error fetching %s: %s", slug, exc,
                    )
                    errors += 1

        logger.info(
            "PharmaCompass: fetched %d pages, %d companies total, "
            "%d 404s skipped, %d errors",
            fetched_count, len(all_rows), skipped_404, errors,
        )
        return all_rows

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Dedup by canonical company name and create one candidate per company.

        Merges data from multiple molecule pages: if the same company appears
        on 3 molecule pages, we keep the best address and all molecule IDs.
        """
        for row in raw_rows:
            raw_name = (row.get("company_name") or "").strip()
            if not raw_name or len(raw_name) < 3:
                continue

            canonical = NormalizeService.normalize_company_name(raw_name)
            if not canonical or len(canonical) < 2:
                continue

            if canonical not in self._company_map:
                self._company_map[canonical] = {
                    "canonical": canonical,
                    "display_name": NormalizeService.normalize_company_name_display(raw_name),
                    "raw_names": set(),
                    "country": None,
                    "full_address": None,
                    "dmf_numbers": set(),
                    "cep_numbers": set(),
                    "molecule_ids": set(),
                    "family_ids": set(),
                    "molecule_slugs": set(),
                    "source_urls": set(),
                }

            entry = self._company_map[canonical]
            entry["raw_names"].add(raw_name)

            # Keep the first non-empty values
            if not entry["country"] and row.get("country"):
                entry["country"] = row["country"]
            if not entry["full_address"] and row.get("full_address"):
                entry["full_address"] = row["full_address"]

            # Accumulate regulatory numbers
            if row.get("dmf_number"):
                entry["dmf_numbers"].add(row["dmf_number"])
            if row.get("cep_number"):
                entry["cep_numbers"].add(row["cep_number"])

            # Track molecules and families
            if row.get("_molecule_id"):
                entry["molecule_ids"].add(row["_molecule_id"])
            if row.get("_family_id"):
                entry["family_ids"].add(row["_family_id"])
            if row.get("_molecule_slug"):
                entry["molecule_slugs"].add(row["_molecule_slug"])
            if row.get("source_url"):
                entry["source_urls"].add(row["source_url"])

        logger.info(
            "PharmaCompass: %d raw rows -> %d unique canonical companies",
            len(raw_rows), len(self._company_map),
        )

        # Create MarketCandidate rows
        candidates: list[MarketCandidate] = []
        for canonical, data in self._company_map.items():
            # Parse address components
            addr = _parse_address_components(
                data.get("full_address") or "",
                data.get("country"),
            )

            # Serialize sets to lists for JSONB storage
            payload = {
                "canonical": data["canonical"],
                "display_name": data["display_name"],
                "raw_names": sorted(data["raw_names"]),
                "country_raw": data.get("country"),
                "full_address": data.get("full_address"),
                "city": addr.get("city"),
                "state": addr.get("state"),
                "street": addr.get("street"),
                "dmf_numbers": sorted(data["dmf_numbers"]),
                "cep_numbers": sorted(data["cep_numbers"]),
                "molecule_ids": sorted(data["molecule_ids"]),
                "family_ids": sorted(data["family_ids"]),
                "molecule_slugs": sorted(data["molecule_slugs"]),
                "source_urls": sorted(data["source_urls"]),
            }

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=(data["display_name"] or "")[:490],
                raw_address=(data.get("full_address") or "")[:2000] or None,
                raw_country=(data.get("country") or "")[:100] or None,
                raw_payload=payload,
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates: match to existing companies, enrich with addresses,
        create facilities, and create chemistry edges.

        Enrichment priority:
        1. Match by canonical name to existing market_company
        2. If matched: update facility address/city (the main enrichment value)
        3. If not matched: create new company + facility
        4. Always create chemistry edges linking the company to found molecules
        """
        for candidate in candidates:
            payload = candidate.raw_payload or {}
            display_name = payload.get("display_name", candidate.raw_name or "")
            canonical = payload.get("canonical", "")
            if not display_name:
                continue

            country_raw = payload.get("country_raw") or candidate.raw_country
            country_iso = NormalizeService.country_to_iso3(country_raw)
            tier = NormalizeService.classify_tier(country_iso)

            # ---- Try to match existing company ----
            company = await self._match_existing_company(canonical, display_name, country_iso)

            if company:
                # Enrichment: update company metadata if missing
                if country_iso and not company.country:
                    company.country = country_iso
                if not company.tier:
                    company.tier = tier
                existing_verticals = set(company.verticals or [])
                existing_verticals.add("pharma")
                company.verticals = list(existing_verticals)
                # Add alias
                aliases = set(company.name_aliases or [])
                for rn in payload.get("raw_names", []):
                    aliases.add(rn)
                if aliases:
                    company.name_aliases = sorted(aliases)

                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_canonical"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                # Create new company
                raw_names = payload.get("raw_names", [display_name])
                company = MarketCompany(
                    name=display_name[:250],
                    name_aliases=raw_names if len(raw_names) > 1 else None,
                    country=country_iso,
                    verticals=["pharma"],
                    company_type="manufacturer",
                    tier=tier,
                    relationship_type="competitor",
                )
                self.db.add(company)
                await self.db.flush()
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "new_entity"
                candidate.resolution_score = 100

            # ---- Create or update facility with address data ----
            facility = await self._resolve_facility(company, payload, country_iso)
            if facility:
                candidate.resolved_facility_id = facility.id

                # Create DMF license records
                for dmf_num in payload.get("dmf_numbers", []):
                    await self._upsert_license(
                        facility, "fda_dmf", dmf_num,
                        source_urls=payload.get("source_urls", []),
                    )

                # Create CEP license records
                for cep_num in payload.get("cep_numbers", []):
                    await self._upsert_license(
                        facility, "edqm_cep", cep_num,
                        source_urls=payload.get("source_urls", []),
                    )

            # ---- Create chemistry edges ----
            if facility:
                await self._create_chemistry_edges(
                    facility,
                    payload.get("molecule_ids", []),
                    payload.get("family_ids", []),
                    payload.get("source_urls", []),
                    payload.get("display_name", ""),
                )

        await self.db.flush()

    # ------------------------------------------------------------------
    # Resolution helpers
    # ------------------------------------------------------------------
    async def _match_existing_company(
        self,
        canonical: str,
        display_name: str,
        country_iso: str | None,
    ) -> MarketCompany | None:
        """Try to match an existing market_company by canonical name.

        Tries (in order):
        1. Exact match on MarketCompany.name (which is stored as canonical/display)
        2. Case-insensitive match on MarketCompany.name
        """
        # Try exact match on display name
        result = await self.db.execute(
            select(MarketCompany).where(
                MarketCompany.name == display_name
            ).limit(1)
        )
        company = result.scalar_one_or_none()
        if company:
            return company

        # Try exact canonical match (upper case)
        result = await self.db.execute(
            select(MarketCompany).where(
                func.upper(MarketCompany.name) == canonical
            ).limit(1)
        )
        company = result.scalar_one_or_none()
        if company:
            return company

        # Try case-insensitive + country match
        if country_iso:
            result = await self.db.execute(
                select(MarketCompany).where(
                    func.upper(MarketCompany.name) == canonical,
                    MarketCompany.country == country_iso,
                ).limit(1)
            )
            company = result.scalar_one_or_none()
            if company:
                return company

        return None

    async def _resolve_facility(
        self,
        company: MarketCompany,
        payload: dict,
        country_iso: str | None,
    ) -> MarketFacility | None:
        """Find or create a facility, enriching with address data.

        This is the key enrichment step: if we have a facility but it
        lacks city/address, and PharmaCompass provides them, we update it.
        """
        city = (payload.get("city") or "").strip() or None
        state = (payload.get("state") or "").strip() or None
        full_address = payload.get("full_address")
        street = (payload.get("street") or "").strip() or None

        # Try to find existing facility for this company + country
        query = select(MarketFacility).where(
            MarketFacility.company_id == company.id,
        )
        if country_iso:
            query = query.where(MarketFacility.country == country_iso)

        result = await self.db.execute(query.limit(1))
        facility = result.scalar_one_or_none()

        if facility:
            # Enrich existing facility with address data
            updated = False
            if city and not facility.city:
                facility.city = city
                updated = True
            if state and not facility.state_province:
                facility.state_province = state
                updated = True
            if full_address and not facility.address:
                facility.address = full_address
                updated = True
            elif street and not facility.address:
                facility.address = street
                updated = True
            if updated:
                logger.debug(
                    "Enriched facility %s for company %s with address: city=%s",
                    facility.id, company.name, city,
                )
            return facility

        # No existing facility -- create one
        address_str = full_address or street
        facility = MarketFacility(
            company_id=company.id,
            name=f"{company.name[:200]} ({country_iso or 'Unknown'})",
            address=(address_str or "")[:2000] or None,
            city=(city or "")[:100] or None,
            state_province=(state or "")[:100] or None,
            country=country_iso,
            facility_type="manufacturing",
        )
        self.db.add(facility)
        await self.db.flush()
        return facility

    async def _upsert_license(
        self,
        facility: MarketFacility,
        license_type: str,
        license_number: str,
        source_urls: list[str] | None = None,
    ) -> MarketLicense | None:
        """Create a license if it doesn't already exist for this facility."""
        if not license_number:
            return None

        result = await self.db.execute(
            select(MarketLicense).where(
                MarketLicense.facility_id == facility.id,
                MarketLicense.license_type == license_type,
                MarketLicense.license_number == license_number,
            ).limit(1)
        )
        existing = result.scalar_one_or_none()
        if existing:
            return existing

        regulator_url = source_urls[0] if source_urls else None
        lic = MarketLicense(
            facility_id=facility.id,
            license_type=license_type,
            license_number=license_number,
            regulator_url=regulator_url,
            status="active",
            raw_payload={"source": "pharmacompass", "source_urls": source_urls or []},
        )
        self.db.add(lic)
        await self.db.flush()
        return lic

    async def _create_chemistry_edges(
        self,
        facility: MarketFacility,
        molecule_id_strs: list[str],
        family_id_strs: list[str],
        source_urls: list[str],
        company_name: str,
    ) -> None:
        """Create chemistry edges linking this facility to the molecules
        it was found manufacturing on PharmaCompass."""
        now = datetime.now(timezone.utc)

        # Pair molecule_ids with family_ids (they correspond 1:1 from the payload)
        for mol_id_str, fam_id_str in zip(molecule_id_strs, family_id_strs):
            try:
                mol_id = uuid.UUID(mol_id_str)
                fam_id = uuid.UUID(fam_id_str)
            except ValueError:
                continue

            # Check if edge already exists
            result = await self.db.execute(
                select(MarketChemistryEdge).where(
                    MarketChemistryEdge.facility_id == facility.id,
                    MarketChemistryEdge.molecule_id == mol_id,
                    MarketChemistryEdge.family_id == fam_id,
                ).limit(1)
            )
            edge = result.scalar_one_or_none()

            if edge:
                # Update confirmation timestamp
                edge.last_confirmed_at = now
                if edge.confidence == "possible":
                    edge.confidence = "probable"
            else:
                edge = MarketChemistryEdge(
                    facility_id=facility.id,
                    molecule_id=mol_id,
                    family_id=fam_id,
                    confidence="probable",
                    usage_context="active_ingredient",
                    first_seen_at=now,
                    last_confirmed_at=now,
                )
                self.db.add(edge)
                await self.db.flush()

            # Create evidence record
            source_url = source_urls[0] if source_urls else None
            source_id = f"pharmacompass_{facility.company_id}_{mol_id}"

            existing_ev = await self.db.execute(
                select(MarketEvidence).where(
                    MarketEvidence.chemistry_edge_id == edge.id,
                    MarketEvidence.source_id == source_id,
                ).limit(1)
            )
            if not existing_ev.scalar_one_or_none():
                evidence = MarketEvidence(
                    chemistry_edge_id=edge.id,
                    source_type="pharmacompass_mfg",
                    source_id=source_id,
                    source_url=source_url,
                    excerpt=f"PharmaCompass: {company_name} listed as manufacturer/supplier",
                    extracted_at=now,
                    extractor_version="1.0.0",
                )
                self.db.add(evidence)

        await self.db.flush()

    # ------------------------------------------------------------------
    # Inference overrides
    # ------------------------------------------------------------------
    def _infer_verticals(self, payload: dict) -> list[str] | None:
        return ["pharma"]

    def _infer_company_type(self, payload: dict) -> str | None:
        return "manufacturer"
