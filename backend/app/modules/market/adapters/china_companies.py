"""China Pharma + HPC adapter: hardcoded list of major Chinese companies.

China currently has 0 companies in the market map and is classified
as Tier 1. This adapter fills the gap with a curated list of:
1. Chinese pharmaceutical companies (verticals=["pharma"])
2. Chinese personal care / household companies (verticals=["hpc"])
3. Chinese flavour & fragrance companies (verticals=["ff"])

All tagged relationship_type="prospect", country=CHN.

Chemistry edges link pharma companies to Salicylates and Preservatives
families, HPC companies to UV Filters, Anti-Dandruff Actives,
Preservatives, and Salicylates families, and F&F companies to
Salicylates and Preservatives families (loaded from DB at runtime).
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
# Chinese pharmaceutical companies
# ---------------------------------------------------------------------------

_CHINA_PHARMA = [
    {"name": "Sinopharm", "country": "CHN", "website": "https://www.sinopharm.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Shanghai Pharmaceuticals", "country": "CHN", "website": "https://www.sphchina.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "CSPC Pharmaceutical", "country": "CHN", "website": "https://www.cspc.com.hk",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Hengrui Medicine", "country": "CHN", "website": "https://www.hengrui.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Jiangsu Nhwa Pharmaceutical", "country": "CHN", "website": "https://www.nhwa.com.cn",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Zhejiang Hisun Pharmaceutical", "country": "CHN", "website": "https://www.hisunpharm.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Luye Pharma Group", "country": "CHN", "website": "https://www.luye.cn",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Simcere Pharmaceutical", "country": "CHN", "website": "https://www.simcere.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "China Grand Pharmaceutical", "country": "CHN", "website": "https://www.chinagrandpharm.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Northeast Pharmaceutical Group", "country": "CHN", "website": "https://www.nepharm.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Harbin Pharmaceutical", "country": "CHN", "website": "https://www.hayao.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Humanwell Healthcare", "country": "CHN", "website": "https://www.humanwell.com.cn",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Livzon Pharmaceutical", "country": "CHN", "website": "https://www.livzon.com.cn",
     "vertical": "pharma", "company_type": "manufacturer"},
]

# ---------------------------------------------------------------------------
# Chinese personal care / household companies
# ---------------------------------------------------------------------------

_CHINA_HPC = [
    {"name": "Proya Cosmetics", "country": "CHN", "website": "https://www.proya-group.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Shanghai Jahwa United", "country": "CHN", "website": "https://www.jahwa.com.cn",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Jala Group", "country": "CHN", "website": "https://www.jala.com.cn",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Parent company of Chando brand"},
    {"name": "Pechoin", "country": "CHN", "website": "https://www.pechoin.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Marubi", "country": "CHN", "website": "https://www.marubi.cn",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Botanical Beauty", "country": "CHN", "website": "https://www.botanicalbeauty.cn",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Chicmax", "country": "CHN", "website": "https://www.chicmax.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Winona", "country": "CHN", "website": "https://www.winona.cn",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Yunnan Botanee subsidiary"},
    {"name": "Guangzhou Liby Enterprise", "country": "CHN", "website": "https://www.liby.com.cn",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Blue Moon Group", "country": "CHN", "website": "https://www.bluemoon.com.cn",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Nice Group", "country": "CHN", "website": "https://www.nicegroup.com.cn",
     "vertical": "hpc", "company_type": "brand_owner"},
]

# ---------------------------------------------------------------------------
# Chinese flavour & fragrance companies
# ---------------------------------------------------------------------------

_CHINA_FF = [
    {"name": "Anhui Hyea Aromas", "country": "CHN", "website": "https://www.hyea.com",
     "vertical": "ff", "company_type": "manufacturer"},
    {"name": "Zhejiang NHU Company", "country": "CHN", "website": "https://www.nhu.com.cn",
     "vertical": "ff", "company_type": "manufacturer"},
    {"name": "Zhejiang Medicine", "country": "CHN", "website": "https://www.zjmed.com",
     "vertical": "ff", "company_type": "manufacturer"},
    {"name": "Brother Enterprises", "country": "CHN", "website": "https://www.brotherchem.com",
     "vertical": "ff", "company_type": "manufacturer"},
    {"name": "Jiangxi Alpha Hi-Tech Pharmaceutical", "country": "CHN",
     "website": "https://www.jxalpha.com",
     "vertical": "ff", "company_type": "manufacturer"},
]

_ALL_CHINA_COMPANIES = _CHINA_PHARMA + _CHINA_HPC + _CHINA_FF

# Chemistry family patterns per vertical
_PHARMA_FAMILY_PATTERNS = ["salicylat", "preservat"]
_HPC_FAMILY_PATTERNS = ["uv filter", "anti-dandruff", "preservat", "salicylat"]
_FF_FAMILY_PATTERNS = ["salicylat", "preservat"]


class ChinaCompaniesAdapter(BaseAdapter):
    """Adapter for Chinese pharmaceutical, HPC, and F&F companies.

    Uses a hardcoded curated list of major Chinese pharma, personal
    care, and fragrance companies. China is a Tier 1 market currently
    with 0 companies in the map.
    """

    source_type = "china_companies"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        self._pharma_families: list[MarketChemistryFamily] = []
        self._hpc_families: list[MarketChemistryFamily] = []
        self._ff_families: list[MarketChemistryFamily] = []

    async def _load_target_families(self) -> None:
        """Load chemistry families for pharma, HPC, and F&F verticals from DB."""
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
            for pattern in _FF_FAMILY_PATTERNS:
                if pattern in fam_lower:
                    if fam not in self._ff_families:
                        self._ff_families.append(fam)
                    break

        logger.info(
            "China: loaded %d pharma families, %d HPC families, %d F&F families",
            len(self._pharma_families), len(self._hpc_families), len(self._ff_families),
        )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the hardcoded list of Chinese companies."""
        logger.info(
            "China: returning %d hardcoded companies (%d pharma, %d HPC, %d F&F)",
            len(_ALL_CHINA_COMPANIES), len(_CHINA_PHARMA), len(_CHINA_HPC), len(_CHINA_FF),
        )
        return list(_ALL_CHINA_COMPANIES)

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
                    "source_list": "china_companies",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("China: staged %d candidates", len(candidates))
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
                    tags={"source": "china_companies"},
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
            if vertical == "hpc":
                target_families = self._hpc_families
            elif vertical == "ff":
                target_families = self._ff_families
            else:
                target_families = self._pharma_families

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
                    if vertical == "hpc":
                        usage = "consumer_product_formulation"
                    elif vertical == "ff":
                        usage = "fragrance"
                    else:
                        usage = "active_ingredient"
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
                        source_id=f"china_{vertical}:{display_name.lower().replace(' ', '_')}",
                        source_url="https://www.nmpa.gov.cn/"
                        if vertical == "pharma"
                        else "https://www.chinacosmeticsindustry.com/",
                        excerpt=(
                            f"Chinese {vertical.upper()} company: {display_name}. "
                            f"Likely buyer of {family.name}."
                        ),
                        extractor_version="china_companies_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
