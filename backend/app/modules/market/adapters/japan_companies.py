"""Japan Pharma/HPC adapter: hardcoded list of major Japanese companies.

Japan is a major market for specialty chemicals. This adapter covers:
1. Japanese pharmaceutical companies (verticals=["pharma"])
2. Japanese cosmetics/personal care companies (verticals=["hpc"])

All tagged relationship_type="prospect", country=JPN.

Chemistry edges link pharma companies to Salicylates and Preservatives
families, and HPC companies to UV Filters, Anti-Dandruff Actives,
Preservatives, and Salicylates families (loaded from DB at runtime).
"""

import logging
from typing import Any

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
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Japanese pharmaceutical companies
# ---------------------------------------------------------------------------

_JAPAN_PHARMA = [
    {"name": "Takeda Pharmaceutical", "country": "JPN", "website": "https://www.takeda.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Astellas Pharma", "country": "JPN", "website": "https://www.astellas.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Daiichi Sankyo", "country": "JPN", "website": "https://www.daiichisankyo.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Eisai", "country": "JPN", "website": "https://www.eisai.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Otsuka Pharmaceutical", "country": "JPN", "website": "https://www.otsuka.co.jp/en",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Shionogi", "country": "JPN", "website": "https://www.shionogi.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Sumitomo Pharma", "country": "JPN", "website": "https://www.sumitomo-pharma.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Chugai Pharmaceutical", "country": "JPN", "website": "https://www.chugai-pharm.co.jp/english",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Ono Pharmaceutical", "country": "JPN", "website": "https://www.ono.co.jp/eng",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Kyowa Kirin", "country": "JPN", "website": "https://www.kyowakirin.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Taiho Pharmaceutical", "country": "JPN", "website": "https://www.taiho.co.jp/en",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Nippon Shinyaku", "country": "JPN", "website": "https://www.nippon-shinyaku.co.jp/english",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Nichi-Iko Pharmaceutical", "country": "JPN", "website": "https://www.nichiiko.co.jp/english",
     "vertical": "pharma", "company_type": "manufacturer"},
]

# ---------------------------------------------------------------------------
# Japanese cosmetics / personal care companies
# ---------------------------------------------------------------------------

_JAPAN_HPC = [
    {"name": "Shiseido", "country": "JPN", "website": "https://www.shiseidogroup.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Kao Corporation", "country": "JPN", "website": "https://www.kao.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Lion Corporation", "country": "JPN", "website": "https://www.lion.co.jp/en",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Kose Corporation", "country": "JPN", "website": "https://www.kose.co.jp/company/en",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Mandom", "country": "JPN", "website": "https://www.mandom.co.jp/en",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Pola Orbis", "country": "JPN", "website": "https://www.po-holdings.co.jp/en",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Fancl", "country": "JPN", "website": "https://www.fancl.co.jp/en",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "SK-II Japan", "country": "JPN", "website": "https://www.sk-ii.jp",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "P&G Japan premium skincare"},
    {"name": "Kanebo", "country": "JPN", "website": "https://www.kanebo-cosmetics.co.jp",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Kao subsidiary"},
    {"name": "Rohto Pharmaceutical", "country": "JPN", "website": "https://www.rohto.co.jp/en",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "OTC skincare and eye care"},
    {"name": "Sunstar", "country": "JPN", "website": "https://www.sunstar.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Kracie", "country": "JPN", "website": "https://www.kracie.co.jp/eng",
     "vertical": "hpc", "company_type": "brand_owner"},
]

_ALL_JAPAN_COMPANIES = _JAPAN_PHARMA + _JAPAN_HPC

# Chemistry family patterns per vertical
_PHARMA_FAMILY_PATTERNS = ["salicylat", "preservat"]
_HPC_FAMILY_PATTERNS = ["uv filter", "anti-dandruff", "preservat", "salicylat"]


class JapanCompaniesAdapter(BaseAdapter):
    """Adapter for Japanese pharmaceutical and HPC companies.

    Uses a hardcoded curated list of major Japanese pharma and
    cosmetics/personal care companies. Japan is a key market for
    specialty chemicals including UV filters, preservatives, and APIs.
    """

    source_type = "japan_companies"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        self._pharma_families: list[MarketChemistryFamily] = []
        self._hpc_families: list[MarketChemistryFamily] = []

    async def _load_target_families(self) -> None:
        """Load chemistry families for pharma and HPC verticals from DB."""
        result = await self.db.execute(select(MarketChemistryFamily))
        all_families = result.scalars().all()

        for fam in all_families:
            fam_lower = fam.name.lower()
            for pattern in _PHARMA_FAMILY_PATTERNS:
                if pattern in fam_lower:
                    self._pharma_families.append(fam)
                    break
            for pattern in _HPC_FAMILY_PATTERNS:
                if pattern in fam_lower:
                    if fam not in self._hpc_families:
                        self._hpc_families.append(fam)
                    break

        logger.info(
            "Japan: loaded %d pharma families, %d HPC families",
            len(self._pharma_families), len(self._hpc_families),
        )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the hardcoded list of Japanese companies."""
        logger.info(
            "Japan: returning %d hardcoded companies (%d pharma, %d HPC)",
            len(_ALL_JAPAN_COMPANIES), len(_JAPAN_PHARMA), len(_JAPAN_HPC),
        )
        return list(_ALL_JAPAN_COMPANIES)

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

            country_code = row.get("country", "")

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
                    "vertical": row.get("vertical", "pharma"),
                    "company_type": row.get("company_type", "manufacturer"),
                    "description": row.get("description", ""),
                    "source_list": "japan_companies",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("Japan: staged %d candidates", len(candidates))
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to companies, facilities, and chemistry edges."""
        await self._load_target_families()

        for candidate in candidates:
            payload = candidate.raw_payload or {}
            display_name = payload.get("display_name", candidate.raw_name or "")
            if not display_name:
                continue

            country_code = payload.get("country", "")
            country_iso = self._normalizer.country_to_iso3(country_code) or country_code
            tier = self._normalizer.classify_tier(country_iso)
            website = payload.get("website")
            vertical = payload.get("vertical", "pharma")
            company_type = payload.get("company_type", "manufacturer")
            description = payload.get("description", "")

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
                existing_verticals.add(vertical)
                company.verticals = list(existing_verticals)
                if not company.tier:
                    company.tier = tier
                if website and not company.website:
                    company.website = website
                if not company.relationship_type:
                    company.relationship_type = "prospect"
                if description and not company.description:
                    company.description = description
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_canonical"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                company = MarketCompany(
                    name=display_name,
                    country=country_iso,
                    verticals=[vertical],
                    company_type=company_type,
                    relationship_type="prospect",
                    tier=tier,
                    website=website,
                    description=description or None,
                    tags={"source": "japan_companies"},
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

            # Select chemistry families based on vertical
            target_families = (
                self._hpc_families if vertical == "hpc" else self._pharma_families
            )

            # Create chemistry edges to each target family
            for family in target_families:
                edge_result = await self.db.execute(
                    select(MarketChemistryEdge).where(
                        MarketChemistryEdge.facility_id == facility.id,
                        MarketChemistryEdge.family_id == family.id,
                    ).limit(1)
                )
                existing_edge = edge_result.scalar_one_or_none()

                if not existing_edge:
                    usage = (
                        "consumer_product_formulation"
                        if vertical == "hpc"
                        else "active_ingredient"
                    )
                    edge = MarketChemistryEdge(
                        facility_id=facility.id,
                        molecule_id=None,
                        family_id=family.id,
                        confidence="probable",
                        usage_context=usage,
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type="industry_directory",
                        source_id=f"japan_{vertical}:{display_name.lower().replace(' ', '_')}",
                        source_url="https://www.jpma.or.jp/english/"
                        if vertical == "pharma"
                        else "https://www.jcia.org/",
                        excerpt=(
                            f"Japanese {vertical.upper()} company: {display_name}. "
                            f"Likely buyer of {family.name}."
                        ),
                        extractor_version="japan_companies_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
