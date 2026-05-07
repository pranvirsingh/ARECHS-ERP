"""ANVISA (Brazil) adapter: Brazilian pharma companies.

Attempts to fetch company data from the ANVISA open data CKAN API at
dados.anvisa.gov.br. If the API call fails or returns unusable data,
falls back to a hardcoded list of major Brazilian pharmaceutical
companies (both domestic and multinationals with Brazil operations).

All companies are tagged verticals=["pharma"], country=BRA,
relationship_type="prospect", company_type="manufacturer".

Chemistry edges link to Salicylates and Preservatives families
when those families exist in the taxonomy.
"""

import logging
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.models import (
    MarketCandidate,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketCompany,
    MarketEvidence,
    MarketFacility,
    MarketLicense,
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)


# ANVISA CKAN API endpoint
ANVISA_CKAN_URL = "https://dados.anvisa.gov.br/dados/api/3/action/package_show"
ANVISA_PACKAGE_ID = "medicamentos"

# Target molecule keywords for filtering ANVISA data
_TARGET_MOLECULE_KEYWORDS = [
    "salicyl", "salicilat", "salicilico",
    "phenoxyethanol", "fenoxietanol",
    "piroctone", "piroctona",
    "zinc pyrithione", "piritionato de zinco",
    "triacetin", "triacetina",
    "benzyl alcohol", "alcool benzilico",
    "avobenzone", "avobenzona",
    "octyl methoxycinnamate", "metoxicinamato de octila",
    "ensulizole",
    "hexylresorcinol", "hexilresorcinol",
]

# ---------------------------------------------------------------------------
# Fallback hardcoded list of major Brazilian pharma companies
# ---------------------------------------------------------------------------

_BRAZIL_DOMESTIC_PHARMA = [
    {"name": "EMS", "country": "BRA", "website": "https://www.ems.com.br",
     "description": "Brazil's largest pharma company by revenue"},
    {"name": "Eurofarma", "country": "BRA", "website": "https://www.eurofarma.com.br",
     "description": "Major Brazilian pharmaceutical company"},
    {"name": "Ache Laboratorios", "country": "BRA", "website": "https://www.ache.com.br",
     "description": "Leading Brazilian pharma manufacturer"},
    {"name": "Cristalia", "country": "BRA", "website": "https://www.cristalia.com.br",
     "description": "Brazilian pharma and API manufacturer"},
    {"name": "Biolab Farmaceutica", "country": "BRA", "website": "https://www.biolabfarma.com.br",
     "description": "Brazilian pharmaceutical company"},
    {"name": "Libbs Farmaceutica", "country": "BRA", "website": "https://www.libbs.com.br",
     "description": "Brazilian pharmaceutical company"},
    {"name": "Hypera Pharma", "country": "BRA", "website": "https://www.hypera.com.br",
     "description": "Major Brazilian pharma (formerly Hypermarcas)"},
    {"name": "Blau Farmaceutica", "country": "BRA", "website": "https://www.blfrm.com.br",
     "description": "Brazilian biological and pharmaceutical company"},
]

_BRAZIL_MNC_PHARMA = [
    {"name": "Pfizer Brazil", "country": "BRA", "website": "https://www.pfizer.com.br"},
    {"name": "Novartis Brazil", "country": "BRA", "website": "https://www.novartis.com.br"},
    {"name": "Roche Brazil", "country": "BRA", "website": "https://www.roche.com.br"},
]

_FALLBACK_COMPANIES = _BRAZIL_DOMESTIC_PHARMA + _BRAZIL_MNC_PHARMA

# Chemistry family patterns for pharma prospects
_PHARMA_FAMILY_PATTERNS = ["salicylat", "preservat"]


class ANVISAAdapter(BaseAdapter):
    """Adapter for Brazilian pharmaceutical companies via ANVISA open data.

    Tries the ANVISA CKAN API first; if that fails or returns no usable
    data, falls back to a hardcoded list of major Brazilian pharma
    companies.
    """

    source_type = "anvisa"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        self._target_families: list[MarketChemistryFamily] = []
        self._used_fallback = False

    async def _load_target_families(self) -> None:
        """Load chemistry families matching our pharma target patterns from DB."""
        result = await self.db.execute(select(MarketChemistryFamily))
        all_families = result.scalars().all()

        for fam in all_families:
            fam_lower = fam.name.lower()
            for pattern in _PHARMA_FAMILY_PATTERNS:
                if pattern in fam_lower:
                    self._target_families.append(fam)
                    break

        if self._target_families:
            names = [f.name for f in self._target_families]
            logger.info("ANVISA: loaded %d target families: %s", len(names), names)
        else:
            logger.warning(
                "ANVISA: no matching chemistry families found in DB. "
                "Chemistry edges will be skipped."
            )

    async def _try_ckan_api(self) -> list[dict[str, Any]]:
        """Attempt to fetch company data from ANVISA CKAN API.

        The CKAN package_show endpoint returns metadata including
        resource URLs for downloadable CSVs/JSONs of registered medicines.
        We parse company names from the resource data.
        """
        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers={"User-Agent": "ARECHS-MarketMap/1.0"},
            ) as client:
                resp = await client.get(
                    ANVISA_CKAN_URL,
                    params={"id": ANVISA_PACKAGE_ID},
                )
                if resp.status_code != 200:
                    logger.warning(
                        "ANVISA CKAN API returned status %d", resp.status_code
                    )
                    return []

                data = resp.json()
                if not data.get("success"):
                    logger.warning("ANVISA CKAN API returned success=false")
                    return []

                package = data.get("result", {})
                resources = package.get("resources", [])
                if not resources:
                    logger.warning("ANVISA CKAN: no resources in package")
                    return []

                # Find a JSON or CSV resource to download
                target_resource = None
                for res in resources:
                    fmt = (res.get("format") or "").upper()
                    if fmt in ("JSON", "CSV"):
                        target_resource = res
                        break

                if not target_resource:
                    logger.warning(
                        "ANVISA CKAN: no JSON/CSV resource found among %d resources",
                        len(resources),
                    )
                    return []

                resource_url = target_resource.get("url", "")
                if not resource_url:
                    return []

                logger.info("ANVISA: downloading resource from %s", resource_url)
                res_resp = await client.get(resource_url, timeout=60.0)
                if res_resp.status_code != 200:
                    logger.warning(
                        "ANVISA resource download failed: status %d",
                        res_resp.status_code,
                    )
                    return []

                return self._parse_anvisa_data(
                    res_resp, target_resource.get("format", "").upper()
                )

        except Exception as exc:
            logger.warning("ANVISA CKAN API call failed: %s", exc)
            return []

    def _parse_anvisa_data(
        self, response: httpx.Response, fmt: str
    ) -> list[dict[str, Any]]:
        """Parse ANVISA resource data and extract company entries.

        Filters for rows containing our target molecule keywords.
        Returns deduplicated company dicts.
        """
        companies: dict[str, dict[str, Any]] = {}

        try:
            if fmt == "JSON":
                rows = response.json()
                if isinstance(rows, dict):
                    rows = rows.get("data", rows.get("results", []))
                if not isinstance(rows, list):
                    return []

                for row in rows:
                    company_name = (
                        row.get("nome_empresa")
                        or row.get("empresa")
                        or row.get("detentor_registro")
                        or row.get("fabricante")
                        or ""
                    ).strip()
                    if not company_name or len(company_name) < 3:
                        continue

                    # Check if row contains target molecules
                    row_text = " ".join(
                        str(v) for v in row.values() if isinstance(v, str)
                    ).lower()
                    has_target = any(
                        kw in row_text for kw in _TARGET_MOLECULE_KEYWORDS
                    )
                    if not has_target:
                        continue

                    canonical = self._normalizer.normalize_company_name(company_name)
                    if canonical and canonical not in companies:
                        companies[canonical] = {
                            "name": company_name,
                            "country": "BRA",
                            "source": "anvisa_ckan",
                            "registro": row.get("numero_registro", ""),
                        }

            elif fmt == "CSV":
                import csv
                import io

                text = response.text
                reader = csv.DictReader(io.StringIO(text), delimiter=";")
                for row in reader:
                    company_name = (
                        row.get("NOME_EMPRESA")
                        or row.get("EMPRESA")
                        or row.get("DETENTOR_REGISTRO")
                        or row.get("FABRICANTE")
                        or ""
                    ).strip()
                    if not company_name or len(company_name) < 3:
                        continue

                    row_text = " ".join(
                        str(v) for v in row.values() if isinstance(v, str)
                    ).lower()
                    has_target = any(
                        kw in row_text for kw in _TARGET_MOLECULE_KEYWORDS
                    )
                    if not has_target:
                        continue

                    canonical = self._normalizer.normalize_company_name(company_name)
                    if canonical and canonical not in companies:
                        companies[canonical] = {
                            "name": company_name,
                            "country": "BRA",
                            "source": "anvisa_ckan",
                            "registro": row.get("NUMERO_REGISTRO", ""),
                        }

        except Exception as exc:
            logger.warning("ANVISA data parse failed: %s", exc)
            return []

        result = list(companies.values())
        logger.info("ANVISA CKAN: extracted %d unique companies", len(result))
        return result

    async def fetch(self) -> list[dict[str, Any]]:
        """Try ANVISA CKAN API first, fall back to hardcoded list."""
        rows = await self._try_ckan_api()

        if rows and len(rows) >= 3:
            logger.info(
                "ANVISA: using %d companies from CKAN API", len(rows)
            )
            self._used_fallback = False
            return rows

        logger.info(
            "ANVISA: CKAN API returned %d rows (insufficient), using fallback list of %d companies",
            len(rows), len(_FALLBACK_COMPANIES),
        )
        self._used_fallback = True
        return list(_FALLBACK_COMPANIES)

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Create one candidate per company, deduplicating by canonical name."""
        seen: dict[str, bool] = {}
        candidates = []

        for row in raw_rows:
            raw_name = row.get("name", "").strip()
            if not raw_name:
                continue

            canonical = self._normalizer.normalize_company_name(raw_name)
            display_name = self._normalizer.normalize_company_name_display(raw_name)
            if not canonical or canonical in seen:
                continue
            seen[canonical] = True

            country_code = row.get("country", "BRA")

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=display_name,
                raw_country=country_code,
                raw_payload={
                    "canonical": canonical,
                    "display_name": display_name,
                    "original_name": raw_name,
                    "country": country_code,
                    "website": row.get("website"),
                    "description": row.get("description", ""),
                    "registro": row.get("registro", ""),
                    "source": row.get("source", "anvisa_fallback"),
                    "used_fallback": self._used_fallback,
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("ANVISA: staged %d candidates", len(candidates))
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to companies, facilities, and chemistry edges."""
        await self._load_target_families()

        for candidate in candidates:
            payload = candidate.raw_payload or {}
            display_name = payload.get("display_name", candidate.raw_name or "")
            if not display_name:
                continue

            country_code = payload.get("country", "BRA")
            country_iso = self._normalizer.country_to_iso3(country_code) or country_code
            tier = self._normalizer.classify_tier(country_iso)
            website = payload.get("website")
            description = payload.get("description", "")
            registro = payload.get("registro", "")

            # Check for existing company by display name
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == display_name
                ).limit(1)
            )
            company = result.scalar_one_or_none()

            if company:
                # Merge verticals
                existing_verticals = set(company.verticals or [])
                existing_verticals.add("pharma")
                company.verticals = list(existing_verticals)
                if not company.tier:
                    company.tier = tier
                if website and not company.website:
                    company.website = website
                if not company.relationship_type:
                    company.relationship_type = "prospect"
                if description and not company.description:
                    company.description = description
                # Tag with ANVISA source
                existing_tags = company.tags or {}
                existing_tags["anvisa"] = True
                company.tags = existing_tags
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_canonical"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                company = MarketCompany(
                    name=display_name,
                    country=country_iso,
                    verticals=["pharma"],
                    company_type="manufacturer",
                    relationship_type="prospect",
                    tier=tier,
                    website=website,
                    description=description or None,
                    tags={"anvisa": True, "source": "anvisa"},
                )
                self.db.add(company)
                await self.db.flush()
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "new_entity"
                candidate.resolution_score = 100

            # Create facility
            fac_result = await self.db.execute(
                select(MarketFacility).where(
                    MarketFacility.company_id == company.id,
                    MarketFacility.country == country_iso,
                ).limit(1)
            )
            facility = fac_result.scalar_one_or_none()
            if not facility:
                facility = MarketFacility(
                    company_id=company.id,
                    name=f"{display_name} ({country_iso})",
                    country=country_iso,
                    facility_type="manufacturing",
                )
                self.db.add(facility)
                await self.db.flush()

            candidate.resolved_facility_id = facility.id

            # Create ANVISA license if we have a registro number
            if registro:
                lic_result = await self.db.execute(
                    select(MarketLicense).where(
                        MarketLicense.facility_id == facility.id,
                        MarketLicense.license_type == "anvisa",
                        MarketLicense.license_number == registro,
                    ).limit(1)
                )
                existing_lic = lic_result.scalar_one_or_none()
                if not existing_lic:
                    await self._create_license(
                        facility=facility,
                        license_type="anvisa",
                        license_number=registro,
                        regulator_url="https://consultas.anvisa.gov.br/",
                        status="active",
                    )

            # Create chemistry edges to each target family
            for family in self._target_families:
                edge_result = await self.db.execute(
                    select(MarketChemistryEdge).where(
                        MarketChemistryEdge.facility_id == facility.id,
                        MarketChemistryEdge.family_id == family.id,
                    ).limit(1)
                )
                existing_edge = edge_result.scalar_one_or_none()

                if not existing_edge:
                    confidence = (
                        "confirmed" if not self._used_fallback else "probable"
                    )
                    edge = MarketChemistryEdge(
                        facility_id=facility.id,
                        molecule_id=None,
                        family_id=family.id,
                        confidence=confidence,
                        usage_context="active_ingredient",
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type=(
                            "regulator_label"
                            if not self._used_fallback
                            else "industry_directory"
                        ),
                        source_id=f"anvisa:{display_name.lower().replace(' ', '_')}",
                        source_url="https://dados.anvisa.gov.br/",
                        excerpt=(
                            f"Brazilian pharma company: {display_name}. "
                            f"{'ANVISA-registered' if registro else 'Major Brazilian manufacturer'}. "
                            f"Likely buyer of {family.name}."
                        ),
                        extractor_version="anvisa_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
