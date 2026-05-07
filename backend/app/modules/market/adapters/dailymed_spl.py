"""DailyMed SPL adapter: enriches market companies with site-level establishment data.

Follows MPS RA/SP tracker pattern to extract REAL manufacturing sites (with DUNS/FEI
numbers and business operations) from FDA drug labels via DailyMed Structured Product
Labeling (SPL) XML documents.

Pipeline steps:
1. For each molecule in our taxonomy, search DailyMed for SPL set_ids
2. Fetch each SPL XML and parse <representedOrganization> / <assignedOrganization> blocks
3. Dedup establishments by (canonical_name, DUNS), create/update facilities + chemistry edges

DailyMed API (free, no auth):
- Search: GET https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json?ingredient={name}
- SPL XML: GET https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{setid}.xml

This adapter does NOT inherit from BaseAdapter. It is a multi-step enrichment pipeline
that manages its own MarketSourceRun lifecycle and writes directly to market_company,
market_facility, market_license, market_chemistry_edge, and market_evidence.
"""

import asyncio
import logging
import re
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.market.models import (
    MarketCandidate,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketEvidence,
    MarketFacility,
    MarketLicense,
    MarketSourceRun,
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DAILYMED_SEARCH_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json"
DAILYMED_SPL_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{setid}.xml"
DAILYMED_SPL_PAGE_URL = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={setid}"

# Rate limiting
REQUEST_DELAY_SECS = 1.0  # 1 req/sec to be polite to DailyMed
MAX_CONCURRENT = 2  # max 2 concurrent HTTP requests
MAX_SETIDS_PER_MOLECULE = 1000  # increased from 500 to match MPS RA/SP depth
SEARCH_PAGE_SIZE = 100  # DailyMed max page size

# DUNS OID in HL7 SPL XML: <id root="1.3.6.1.4.1.519.1" extension="XXXXXXX"/>
DUNS_OID = "1.3.6.1.4.1.519.1"

# FEI OID: <id root="1.3.6.1.4.1.519.1" ... /> can also carry FEI under a different root
# Actually FEI is typically under this OID: 2.16.840.1.113883.4.82
FEI_OID = "2.16.840.1.113883.4.82"

# NCI Thesaurus business operation displayNames -> facility_type
BUSINESS_OPS_MAP = {
    "manufacture": "manufacturing",
    "api manufacture": "manufacturing",
    "manufacture(61105)": "manufacturing",
    "api manufacture(61106)": "manufacturing",
    "analysis": "r_and_d",
    "analysis(61112)": "r_and_d",
    "pack": "warehouse",
    "pack(61109)": "warehouse",
    "label": "warehouse",
    "label(61110)": "warehouse",
    "repack": "warehouse",
    "repack(61111)": "warehouse",
    "relabel": "warehouse",
    "relabel(61113)": "warehouse",
    "sterilize": "manufacturing",
}


# ---------------------------------------------------------------------------
# XML Parsing Helpers (regex-based, no lxml dependency)
# ---------------------------------------------------------------------------
def _strip_xml_ns(xml_text: str) -> str:
    """Remove XML namespace prefixes to simplify regex parsing.
    Converts <v3:name> to <name> and xmlns:v3="..." to nothing."""
    # Remove namespace declarations
    text = re.sub(r'\s+xmlns(?::\w+)?="[^"]*"', "", xml_text)
    # Remove namespace prefixes from tags
    text = re.sub(r"<(/?)[\w.-]+:", r"<\1", text)
    return text


def _strip_control_chars(text: str) -> str:
    """Remove illegal XML control characters (DailyMed SPLs sometimes have these)."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)


def _extract_orgs(xml_text: str) -> list[dict[str, Any]]:
    """Extract organization blocks from SPL XML.

    Looks for both <representedOrganization> (MAH / marketing authorization holder)
    and <assignedOrganization> (manufacturing / testing / packing sites).

    Returns list of dicts with keys: name, duns, fei, city, state, country,
    business_ops (list of displayName strings), org_type (mah|establishment).
    """
    orgs = []

    # Match both org block types
    for org_type, tag in [
        ("mah", "representedOrganization"),
        ("establishment", "assignedOrganization"),
    ]:
        # Find all blocks of this type. Use DOTALL so . matches newlines.
        pattern = rf"<{tag}>(.*?)</{tag}>"
        for match in re.finditer(pattern, xml_text, re.DOTALL):
            block = match.group(1)
            org = _parse_org_block(block, org_type)
            if org and org.get("name"):
                orgs.append(org)

    return orgs


def _parse_org_block(block: str, org_type: str) -> dict[str, Any] | None:
    """Parse a single organization XML block into a dict."""
    org: dict[str, Any] = {"org_type": org_type, "business_ops": []}

    # Extract name
    name_match = re.search(r"<name>(.*?)</name>", block)
    if name_match:
        org["name"] = name_match.group(1).strip()
    else:
        return None

    # Extract DUNS number: <id root="1.3.6.1.4.1.519.1" extension="XXXXXXX"/>
    org["duns"] = None
    org["fei"] = None
    for id_match in re.finditer(
        r'<id\s+root="([^"]+)"\s+extension="([^"]+)"', block
    ):
        root = id_match.group(1)
        ext = id_match.group(2).strip()
        if root == DUNS_OID:
            org["duns"] = ext
        elif root == FEI_OID:
            org["fei"] = ext

    # Also try reversed attribute order: extension before root
    for id_match in re.finditer(
        r'<id\s+extension="([^"]+)"\s+root="([^"]+)"', block
    ):
        ext = id_match.group(1).strip()
        root = id_match.group(2)
        if root == DUNS_OID:
            org["duns"] = ext
        elif root == FEI_OID:
            org["fei"] = ext

    # Extract address components
    org["city"] = None
    org["state"] = None
    org["country"] = None
    addr_match = re.search(r"<addr>(.*?)</addr>", block, re.DOTALL)
    if addr_match:
        addr_block = addr_match.group(1)
        city_m = re.search(r"<city>(.*?)</city>", addr_block)
        state_m = re.search(r"<state>(.*?)</state>", addr_block)
        country_m = re.search(r"<country>(.*?)</country>", addr_block)
        if city_m:
            org["city"] = city_m.group(1).strip()
        if state_m:
            org["state"] = state_m.group(1).strip()
        if country_m:
            org["country"] = country_m.group(1).strip()

    # Extract business operations: <code ... displayName="MANUFACTURE(61105)"/>
    # These appear as attributes on <code> elements inside the org block
    for code_match in re.finditer(r'<code[^>]+displayName="([^"]+)"', block):
        display_name = code_match.group(1).strip()
        if display_name:
            org["business_ops"].append(display_name)

    return org


def _extract_active_ingredients(xml_text: str) -> list[str]:
    """Extract active ingredient names from SPL XML.

    Active ingredients appear in <activeIngredient> blocks with
    <activeMoiety><activeMoiety><name>...</name>
    or directly as <ingredientSubstance><name>...</name>
    """
    ingredients = set()

    # Pattern 1: activeMoiety name (most reliable)
    for match in re.finditer(
        r"<activeMoiety>\s*<activeMoiety>.*?<name>(.*?)</name>",
        xml_text,
        re.DOTALL,
    ):
        name = match.group(1).strip()
        if name:
            ingredients.add(name.upper())

    # Pattern 2: ingredientSubstance name (fallback)
    for match in re.finditer(
        r"<ingredientSubstance>.*?<name>(.*?)</name>",
        xml_text,
        re.DOTALL,
    ):
        name = match.group(1).strip()
        if name:
            ingredients.add(name.upper())

    return list(ingredients)


def _map_business_ops_to_facility_type(ops: list[str]) -> str:
    """Map DailyMed business operation displayNames to our facility_type enum."""
    for op in ops:
        op_lower = op.lower().strip()
        mapped = BUSINESS_OPS_MAP.get(op_lower)
        if mapped:
            return mapped
        # Partial match for ops with parenthesized NCI codes
        for key, value in BUSINESS_OPS_MAP.items():
            if key in op_lower:
                return value
    return "manufacturing"  # default


# ---------------------------------------------------------------------------
# DailyMed SPL Adapter
# ---------------------------------------------------------------------------
class DailyMedSPLAdapter:
    """Multi-step enrichment adapter that parses DailyMed SPL XMLs to extract
    establishment data (manufacturing sites with DUNS/FEI, business operations).

    Unlike BaseAdapter subclasses, this manages its own run lifecycle because
    it is a multi-step pipeline (search -> fetch XML -> parse -> dedup -> resolve)
    rather than a simple fetch-stage-resolve.
    """

    source_type = "dailymed_spl"

    def __init__(self, db: AsyncSession):
        self.db = db
        self.run: MarketSourceRun | None = None
        self._normalizer = NormalizeService()

        # Chemistry taxonomy cache (loaded from DB)
        self._families: dict[str, MarketChemistryFamily] = {}
        self._molecules: dict[str, MarketChemistryMolecule] = {}
        self._search_molecules: list[tuple[str, str]] = []  # (common_name, family_name)

        # Tracking counters
        self._setids_found = 0
        self._xmls_fetched = 0
        self._xmls_failed = 0
        self._orgs_extracted = 0
        self._facilities_created = 0
        self._facilities_updated = 0
        self._edges_created = 0
        self._candidates_created = 0

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    async def execute(self) -> MarketSourceRun:
        """Run the full DailyMed SPL enrichment pipeline.

        Steps:
        1. Load chemistry taxonomy from DB
        2. Search DailyMed for SPL set_ids per molecule
        3. Fetch + parse SPL XMLs
        4. Dedup establishments and create/update companies + facilities
        5. Create chemistry edges + evidence

        Returns the completed MarketSourceRun.
        """
        await self._start_run()
        try:
            await self._load_chemistry_taxonomy()

            # Step 1: Search for SPL set_ids
            molecule_setids = await self._search_all_molecules()
            # molecule_setids: dict[set_id] -> list of molecule names that reference it

            # Step 2: Fetch and parse SPL XMLs
            spl_data = await self._fetch_all_spls(molecule_setids)
            # spl_data: list of {setid, orgs, ingredients, molecule_names}

            # Step 3: Dedup and resolve to companies/facilities/edges
            await self._resolve_establishments(spl_data)

            await self._complete_run()
        except Exception as exc:
            await self._fail_run(str(exc))
            raise
        return self.run

    # ------------------------------------------------------------------
    # Step 1: Search DailyMed for SPL set_ids
    # ------------------------------------------------------------------
    async def _search_all_molecules(self) -> dict[str, list[str]]:
        """For each molecule in taxonomy, search DailyMed and collect set_ids.

        Returns: {set_id: [molecule_name_1, molecule_name_2, ...]}
        """
        setid_molecules: dict[str, list[str]] = defaultdict(list)
        searched: set[str] = set()
        semaphore = asyncio.Semaphore(MAX_CONCURRENT)

        async with httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            headers={"User-Agent": "ARECHS-MarketMap/1.0"},
        ) as client:
            for mol_name, fam_name in self._search_molecules:
                if mol_name.lower() in searched:
                    continue
                searched.add(mol_name.lower())

                setids = await self._search_molecule(client, semaphore, mol_name)
                for sid in setids:
                    setid_molecules[sid].append(mol_name)

                if len(searched) % 10 == 0:
                    logger.info(
                        "DailyMed search progress: %d/%d molecules searched, "
                        "%d unique set_ids so far",
                        len(searched),
                        len(self._search_molecules),
                        len(setid_molecules),
                    )

        self._setids_found = len(setid_molecules)
        logger.info(
            "DailyMed search complete: %d molecules searched, %d unique set_ids found",
            len(searched),
            self._setids_found,
        )
        return setid_molecules

    async def _search_molecule(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        molecule_name: str,
    ) -> list[str]:
        """Search DailyMed for SPLs containing a given ingredient.

        Paginates up to MAX_SETIDS_PER_MOLECULE results.
        Returns list of set_id strings.
        """
        setids: list[str] = []
        page = 1
        max_pages = MAX_SETIDS_PER_MOLECULE // SEARCH_PAGE_SIZE  # 5 pages of 100

        while page <= max_pages:
            async with semaphore:
                await asyncio.sleep(REQUEST_DELAY_SECS)
                try:
                    resp = await client.get(
                        DAILYMED_SEARCH_URL,
                        params={
                            "ingredient": molecule_name,
                            "pagesize": SEARCH_PAGE_SIZE,
                            "page": page,
                        },
                    )
                    if resp.status_code == 404:
                        break
                    resp.raise_for_status()
                    data = resp.json()
                except httpx.HTTPStatusError as exc:
                    logger.warning(
                        "DailyMed search failed for [%s] page %d: HTTP %d",
                        molecule_name, page, exc.response.status_code,
                    )
                    break
                except Exception as exc:
                    logger.warning(
                        "DailyMed search failed for [%s] page %d: %s",
                        molecule_name, page, exc,
                    )
                    break

            metadata = data.get("metadata", {})
            total_pages = metadata.get("total_pages", 0)
            results = data.get("data", [])

            for item in results:
                setid = item.get("setid")
                if setid:
                    setids.append(setid)

            if page >= total_pages:
                break
            page += 1

        if setids:
            logger.debug(
                "DailyMed search [%s]: %d set_ids found", molecule_name, len(setids)
            )
        return setids

    # ------------------------------------------------------------------
    # Step 2: Fetch and parse SPL XMLs
    # ------------------------------------------------------------------
    async def _fetch_all_spls(
        self, setid_molecules: dict[str, list[str]]
    ) -> list[dict[str, Any]]:
        """Fetch SPL XML for each set_id and parse establishments.

        Returns list of dicts: {setid, orgs, ingredients, molecule_names}
        """
        spl_data: list[dict[str, Any]] = []
        total = len(setid_molecules)
        processed = 0
        semaphore = asyncio.Semaphore(MAX_CONCURRENT)

        # In-memory cache to avoid re-fetching within this run
        seen_setids: set[str] = set()

        async with httpx.AsyncClient(
            timeout=60.0,
            follow_redirects=True,
            headers={"User-Agent": "ARECHS-MarketMap/1.0"},
        ) as client:
            for setid, mol_names in setid_molecules.items():
                if setid in seen_setids:
                    continue
                seen_setids.add(setid)

                result = await self._fetch_and_parse_spl(
                    client, semaphore, setid, mol_names
                )
                if result:
                    spl_data.append(result)

                processed += 1
                if processed % 50 == 0:
                    logger.info(
                        "DailyMed XML progress: %d/%d SPLs fetched "
                        "(%d parsed, %d failed)",
                        processed, total,
                        self._xmls_fetched, self._xmls_failed,
                    )

        logger.info(
            "DailyMed XML fetch complete: %d/%d SPLs parsed, %d failed, "
            "%d total orgs extracted",
            self._xmls_fetched, total, self._xmls_failed, self._orgs_extracted,
        )
        return spl_data

    async def _fetch_and_parse_spl(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        setid: str,
        molecule_names: list[str],
    ) -> dict[str, Any] | None:
        """Fetch a single SPL XML and parse organizations + ingredients."""
        async with semaphore:
            await asyncio.sleep(REQUEST_DELAY_SECS)
            try:
                url = DAILYMED_SPL_URL.format(setid=setid)
                resp = await client.get(url)
                if resp.status_code == 404:
                    logger.debug("DailyMed SPL not found: %s", setid)
                    self._xmls_failed += 1
                    return None
                resp.raise_for_status()
                xml_text = resp.text
            except Exception as exc:
                logger.warning("DailyMed SPL fetch failed [%s]: %s", setid, exc)
                self._xmls_failed += 1
                return None

        # Clean and parse
        try:
            xml_text = _strip_control_chars(xml_text)
            xml_text = _strip_xml_ns(xml_text)

            orgs = _extract_orgs(xml_text)
            ingredients = _extract_active_ingredients(xml_text)

            self._xmls_fetched += 1
            self._orgs_extracted += len(orgs)

            if not orgs:
                return None

            return {
                "setid": setid,
                "orgs": orgs,
                "ingredients": ingredients,
                "molecule_names": molecule_names,
            }
        except Exception as exc:
            logger.warning("DailyMed SPL parse failed [%s]: %s", setid, exc)
            self._xmls_failed += 1
            return None

    # ------------------------------------------------------------------
    # Step 3: Dedup and resolve to companies + facilities + edges
    # ------------------------------------------------------------------
    async def _resolve_establishments(
        self, spl_data: list[dict[str, Any]]
    ) -> None:
        """Dedup establishments by (canonical_name, DUNS) and create/update
        market entities (companies, facilities, licenses, chemistry edges, evidence).
        """
        # First, group establishments across all SPLs by (canonical_name, duns)
        # Key: (canonical_name_upper, duns_or_empty)
        # Value: {display_name, duns, fei, city, state, country, business_ops, org_type,
        #         molecule_names (set), setids (set)}
        estab_map: dict[tuple[str, str], dict[str, Any]] = {}

        for spl in spl_data:
            setid = spl["setid"]
            mol_names = spl["molecule_names"]

            for org in spl["orgs"]:
                org_name = org.get("name", "")
                if not org_name or len(org_name.strip()) < 2:
                    continue

                canonical = self._normalizer.normalize_company_name(org_name)
                if not canonical or len(canonical) < 2:
                    continue

                duns = org.get("duns") or ""
                key = (canonical, duns)

                if key not in estab_map:
                    display_name = self._normalizer.normalize_company_name_display(
                        org_name
                    )
                    estab_map[key] = {
                        "display_name": display_name,
                        "canonical": canonical,
                        "duns": duns,
                        "fei": org.get("fei"),
                        "city": org.get("city"),
                        "state": org.get("state"),
                        "country": org.get("country"),
                        "business_ops": set(),
                        "org_type": org.get("org_type", "establishment"),
                        "molecule_names": set(),
                        "setids": set(),
                        "raw_names": set(),
                    }

                entry = estab_map[key]
                entry["raw_names"].add(org_name.strip())
                entry["setids"].add(setid)
                for mol in mol_names:
                    entry["molecule_names"].add(mol)
                for op in org.get("business_ops", []):
                    entry["business_ops"].add(op)
                # Update location if we have more detail
                if org.get("city") and not entry.get("city"):
                    entry["city"] = org["city"]
                if org.get("state") and not entry.get("state"):
                    entry["state"] = org["state"]
                if org.get("country") and not entry.get("country"):
                    entry["country"] = org["country"]
                if org.get("fei") and not entry.get("fei"):
                    entry["fei"] = org["fei"]

        logger.info(
            "DailyMed dedup: %d SPLs -> %d unique establishments",
            len(spl_data), len(estab_map),
        )

        # Now resolve each unique establishment to company + facility
        processed = 0
        for (canonical, duns), estab in estab_map.items():
            try:
                await self._resolve_single_establishment(estab)
            except Exception as exc:
                logger.warning(
                    "Failed to resolve establishment [%s] DUNS=%s: %s",
                    estab.get("display_name"), duns, exc,
                )

            processed += 1
            if processed % 100 == 0:
                logger.info(
                    "DailyMed resolve progress: %d/%d establishments "
                    "(created=%d, updated=%d, edges=%d)",
                    processed, len(estab_map),
                    self._facilities_created,
                    self._facilities_updated,
                    self._edges_created,
                )

        # Create staging candidates for audit trail
        await self._create_candidates(estab_map)

        await self.db.flush()

        logger.info(
            "DailyMed resolve complete: %d establishments -> "
            "%d facilities created, %d updated, %d chemistry edges",
            len(estab_map),
            self._facilities_created,
            self._facilities_updated,
            self._edges_created,
        )

    async def _resolve_single_establishment(self, estab: dict[str, Any]) -> None:
        """Resolve a single deduplicated establishment to company + facility."""
        display_name = estab["display_name"]
        duns = estab.get("duns") or ""
        fei = estab.get("fei") or ""
        city = estab.get("city")
        state = estab.get("state")
        country_raw = estab.get("country")
        business_ops = list(estab.get("business_ops", []))
        molecule_names = estab.get("molecule_names", set())
        setids = estab.get("setids", set())

        country_iso = self._normalizer.country_to_iso3(country_raw) or "USA"
        tier = self._normalizer.classify_tier(country_iso)

        # Find existing company by display name
        result = await self.db.execute(
            select(MarketCompany)
            .where(MarketCompany.name == display_name)
            .limit(1)
        )
        company = result.scalar_one_or_none()

        if company:
            # Update existing company: merge verticals
            existing_verticals = set(company.verticals or [])
            existing_verticals.add("pharma")
            company.verticals = list(existing_verticals)
            if not company.tier:
                company.tier = tier
        else:
            # Create new company
            raw_names = list(estab.get("raw_names", {display_name}))
            company_type = self._infer_company_type(business_ops, estab.get("org_type"))
            company = MarketCompany(
                name=display_name,
                name_aliases=raw_names if len(raw_names) > 1 else None,
                country=country_iso,
                verticals=["pharma"],
                company_type=company_type,
                tier=tier,
            )
            self.db.add(company)
            await self.db.flush()

        # Find or create facility
        facility = await self._find_or_create_facility(
            company, duns, fei, city, state, country_iso, business_ops, display_name
        )

        # Create DUNS license if we have one
        if duns:
            await self._ensure_license(facility, "fda_duns", duns, setids)

        # Create FEI license if we have one
        if fei:
            await self._ensure_license(facility, "fda_fei", fei, setids)

        # Create chemistry edges for each molecule
        for mol_name in molecule_names:
            await self._ensure_chemistry_edge(
                facility, mol_name, setids
            )

    async def _find_or_create_facility(
        self,
        company: MarketCompany,
        duns: str,
        fei: str,
        city: str | None,
        state: str | None,
        country_iso: str,
        business_ops: list[str],
        display_name: str,
    ) -> MarketFacility:
        """Find an existing facility by DUNS match or city/country, or create new."""
        facility = None

        # Try to match by DUNS via license table
        if duns:
            lic_result = await self.db.execute(
                select(MarketLicense)
                .where(
                    MarketLicense.license_type == "fda_duns",
                    MarketLicense.license_number == duns,
                )
                .limit(1)
            )
            existing_lic = lic_result.scalar_one_or_none()
            if existing_lic:
                fac_result = await self.db.execute(
                    select(MarketFacility)
                    .where(MarketFacility.id == existing_lic.facility_id)
                    .limit(1)
                )
                facility = fac_result.scalar_one_or_none()

        # Try to match by city + country under same company
        if not facility and city:
            fac_result = await self.db.execute(
                select(MarketFacility)
                .where(
                    MarketFacility.company_id == company.id,
                    MarketFacility.city == city,
                    MarketFacility.country == country_iso,
                )
                .limit(1)
            )
            facility = fac_result.scalar_one_or_none()

        # Try to match the default "(US)" facility from OpenFDA adapter
        if not facility:
            fac_result = await self.db.execute(
                select(MarketFacility)
                .where(
                    MarketFacility.company_id == company.id,
                    MarketFacility.country == country_iso,
                )
                .limit(1)
            )
            facility = fac_result.scalar_one_or_none()

        facility_type = _map_business_ops_to_facility_type(business_ops)

        if facility:
            # Enrich existing facility with location data
            if city and not facility.city:
                facility.city = city
            if state and not facility.state_province:
                facility.state_province = state
            if facility_type and not facility.facility_type:
                facility.facility_type = facility_type
            # If facility has generic name like "Company (US)", update with city
            if city and facility.name and facility.name.endswith("(US)"):
                facility.name = f"{display_name} ({city}, {country_iso})"
            self._facilities_updated += 1
        else:
            # Create new facility
            name_parts = [display_name]
            if city:
                name_parts.append(f"({city}, {country_iso})")
            else:
                name_parts.append(f"({country_iso})")

            facility = MarketFacility(
                company_id=company.id,
                name=" ".join(name_parts),
                city=city,
                state_province=state,
                country=country_iso,
                facility_type=facility_type,
                gmp_status="FDA-registered" if duns or fei else None,
            )
            self.db.add(facility)
            await self.db.flush()
            self._facilities_created += 1

        return facility

    async def _ensure_license(
        self,
        facility: MarketFacility,
        license_type: str,
        license_number: str,
        setids: set[str],
    ) -> None:
        """Create a license if one doesn't already exist for this facility + type + number."""
        result = await self.db.execute(
            select(MarketLicense)
            .where(
                MarketLicense.facility_id == facility.id,
                MarketLicense.license_type == license_type,
                MarketLicense.license_number == license_number,
            )
            .limit(1)
        )
        existing = result.scalar_one_or_none()
        if existing:
            return

        spl_url = DAILYMED_SPL_PAGE_URL.format(setid=next(iter(setids)))
        lic = MarketLicense(
            facility_id=facility.id,
            license_type=license_type,
            license_number=license_number,
            regulator_url=spl_url,
            status="active",
            raw_payload={
                "source": "dailymed_spl",
                "setids_count": len(setids),
            },
        )
        self.db.add(lic)
        await self.db.flush()

    async def _ensure_chemistry_edge(
        self,
        facility: MarketFacility,
        molecule_name: str,
        setids: set[str],
    ) -> None:
        """Create a chemistry edge + evidence if not already present."""
        mol_key = molecule_name.lower()
        molecule = self._molecules.get(mol_key)
        if not molecule:
            return

        family = self._families.get(molecule.family_id)
        if not family:
            # Look up family by molecule's family_id
            fam_result = await self.db.execute(
                select(MarketChemistryFamily)
                .where(MarketChemistryFamily.id == molecule.family_id)
                .limit(1)
            )
            family = fam_result.scalar_one_or_none()
            if not family:
                return
            self._families[molecule.family_id] = family

        # Check for existing edge
        edge_q = select(MarketChemistryEdge).where(
            MarketChemistryEdge.facility_id == facility.id,
            MarketChemistryEdge.family_id == family.id,
            MarketChemistryEdge.molecule_id == molecule.id,
        )
        existing_edge = (await self.db.execute(edge_q.limit(1))).scalar_one_or_none()

        if existing_edge:
            # Update last_confirmed_at
            existing_edge.last_confirmed_at = datetime.now(timezone.utc)
            if existing_edge.confidence != "confirmed":
                existing_edge.confidence = "confirmed"
            return

        edge = MarketChemistryEdge(
            facility_id=facility.id,
            molecule_id=molecule.id,
            family_id=family.id,
            confidence="confirmed",
            usage_context="active_ingredient",
            first_seen_at=datetime.now(timezone.utc),
            last_confirmed_at=datetime.now(timezone.utc),
        )
        self.db.add(edge)
        await self.db.flush()

        # Add evidence linking back to DailyMed
        first_setid = next(iter(setids))
        evidence = MarketEvidence(
            chemistry_edge_id=edge.id,
            source_type="regulator_label",
            source_id=f"dailymed:{first_setid}",
            source_url=DAILYMED_SPL_PAGE_URL.format(setid=first_setid),
            excerpt=(
                f"DailyMed SPL contains {molecule_name} as active ingredient. "
                f"Confirmed via {len(setids)} SPL document(s)."
            ),
            extracted_at=datetime.now(timezone.utc),
            extractor_version="dailymed_spl_v1",
        )
        self.db.add(evidence)
        self._edges_created += 1

    async def _create_candidates(
        self, estab_map: dict[tuple[str, str], dict[str, Any]]
    ) -> None:
        """Create MarketCandidate rows for audit trail / provenance tracking."""
        for (canonical, duns), estab in estab_map.items():
            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=estab["display_name"],
                raw_country=estab.get("country") or "United States",
                raw_payload={
                    "canonical": canonical,
                    "duns": duns,
                    "fei": estab.get("fei"),
                    "city": estab.get("city"),
                    "state": estab.get("state"),
                    "country": estab.get("country"),
                    "business_ops": list(estab.get("business_ops", [])),
                    "org_type": estab.get("org_type"),
                    "molecule_names": list(estab.get("molecule_names", [])),
                    "setids_count": len(estab.get("setids", set())),
                    "setids_sample": list(estab.get("setids", set()))[:5],
                    "raw_names": list(estab.get("raw_names", set())),
                },
            )
            self.db.add(candidate)
            self._candidates_created += 1

        await self.db.flush()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _infer_company_type(
        self, business_ops: list[str], org_type: str | None
    ) -> str:
        """Infer company_type from business operations and org type."""
        ops_lower = " ".join(business_ops).lower()
        if "repack" in ops_lower or "relabel" in ops_lower:
            return "distributor"
        if "api manufacture" in ops_lower or "manufacture" in ops_lower:
            return "manufacturer"
        if org_type == "mah":
            return "brand_owner"
        return "manufacturer"

    async def _load_chemistry_taxonomy(self) -> None:
        """Load chemistry families and molecules into memory for matching."""
        families = await self.db.execute(
            select(MarketChemistryFamily).options(
                selectinload(MarketChemistryFamily.molecules)
            )
        )
        for fam in families.scalars().all():
            self._families[fam.name.lower()] = fam
            # Also index by ID for edge creation
            self._families[fam.id] = fam
            for mol in fam.molecules:
                self._molecules[mol.cas_number] = mol
                if mol.common_names and mol.common_names[0]:
                    search_name = mol.common_names[0].lower()
                    self._molecules[search_name] = mol
                    self._search_molecules.append((search_name, fam.name))
                # Also index by IUPAC name
                if mol.iupac_name:
                    self._molecules[mol.iupac_name.lower()] = mol

        logger.info(
            "DailyMed: loaded %d families, %d molecules, %d search terms",
            len([k for k in self._families if isinstance(k, str)]),
            len(self._molecules),
            len(self._search_molecules),
        )

    # ------------------------------------------------------------------
    # Run lifecycle
    # ------------------------------------------------------------------
    async def _start_run(self) -> None:
        """Create a new source_run record."""
        self.run = MarketSourceRun(
            source_type=self.source_type,
            status="running",
            started_at=datetime.now(timezone.utc),
        )
        self.db.add(self.run)
        await self.db.flush()
        logger.info("Started DailyMed SPL adapter run: %s", self.run.id)

    async def _complete_run(self) -> None:
        """Mark run as completed with counts."""
        self.run.status = "completed"
        self.run.completed_at = datetime.now(timezone.utc)
        self.run.rows_fetched = self._xmls_fetched
        self.run.rows_new = self._facilities_created
        self.run.rows_updated = self._facilities_updated
        await self.db.commit()
        logger.info(
            "DailyMed SPL adapter completed: "
            "setids=%d, xmls_fetched=%d, xmls_failed=%d, "
            "facilities_created=%d, facilities_updated=%d, "
            "edges_created=%d, candidates=%d",
            self._setids_found,
            self._xmls_fetched,
            self._xmls_failed,
            self._facilities_created,
            self._facilities_updated,
            self._edges_created,
            self._candidates_created,
        )

    async def _fail_run(self, error_message: str) -> None:
        """Mark run as failed."""
        if self.run:
            self.run.status = "failed"
            self.run.completed_at = datetime.now(timezone.utc)
            self.run.rows_fetched = self._xmls_fetched
            self.run.rows_new = self._facilities_created
            self.run.rows_updated = self._facilities_updated
            self.run.error_message = error_message[:2000]
            await self.db.commit()
        logger.error("DailyMed SPL adapter failed: %s", error_message)
