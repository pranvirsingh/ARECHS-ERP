"""Korea HPC + Pharma adapter: hardcoded list of major Korean companies.

Korea is a major cosmetics/K-beauty market currently with 0 companies
in the market map. This adapter fills the gap with a curated list of:
1. Korean HPC / K-beauty companies (verticals=["hpc"])
2. Korean pharmaceutical / biotech companies (verticals=["pharma"])

All tagged relationship_type="prospect", country=KOR.

Chemistry edges link HPC companies to UV Filters, Anti-Dandruff Actives,
Preservatives, and Salicylates families (K-beauty is heavy on sunscreen),
and pharma companies to Salicylates and Preservatives families
(loaded from DB at runtime).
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
# Korean HPC / K-beauty companies
# ---------------------------------------------------------------------------

_KOREA_HPC = [
    {"name": "Amorepacific Corporation", "country": "KOR",
     "website": "https://www.apgroup.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "LG Household & Health Care", "country": "KOR",
     "website": "https://www.lgcare.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Kolmar Korea", "country": "KOR",
     "website": "https://www.kolmar.co.kr",
     "vertical": "hpc", "company_type": "cmo",
     "description": "Major K-beauty OEM/ODM manufacturer"},
    {"name": "Cosmax", "country": "KOR",
     "website": "https://www.cosmax.com",
     "vertical": "hpc", "company_type": "cmo",
     "description": "Leading cosmetics OEM/ODM manufacturer"},
    {"name": "Hanbul Cosmetics", "country": "KOR",
     "website": "https://www.kolmarbnh.co.kr",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Now Kolmar BNH"},
    {"name": "Able C&C", "country": "KOR",
     "website": "https://www.ablecnc.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Clio Cosmetics", "country": "KOR",
     "website": "https://www.cliocosmetic.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Missha", "country": "KOR",
     "website": "https://www.missha.net",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Able C&C subsidiary"},
    {"name": "Innisfree", "country": "KOR",
     "website": "https://www.innisfree.com",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Amorepacific subsidiary"},
    {"name": "Etude", "country": "KOR",
     "website": "https://www.etude.com",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Amorepacific subsidiary"},
    {"name": "Laneige", "country": "KOR",
     "website": "https://www.laneige.com",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Amorepacific subsidiary"},
    {"name": "Sulwhasoo", "country": "KOR",
     "website": "https://www.sulwhasoo.com",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Amorepacific subsidiary"},
    {"name": "The Face Shop", "country": "KOR",
     "website": "https://www.thefaceshop.com",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "LG H&H subsidiary"},
    {"name": "Nature Republic", "country": "KOR",
     "website": "https://www.naturerepublic.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Tony Moly", "country": "KOR",
     "website": "https://www.tonymoly.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Skin Food", "country": "KOR",
     "website": "https://www.theskinfood.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Holika Holika", "country": "KOR",
     "website": "https://www.holikaholika.co.kr",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Cosrx", "country": "KOR",
     "website": "https://www.cosrx.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Dr. Jart+", "country": "KOR",
     "website": "https://www.drjart.com",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Owned by Estee Lauder"},
    {"name": "Banila Co", "country": "KOR",
     "website": "https://www.banilaco.com",
     "vertical": "hpc", "company_type": "brand_owner"},
]

# ---------------------------------------------------------------------------
# Korean pharmaceutical / biotech companies
# ---------------------------------------------------------------------------

_KOREA_PHARMA = [
    {"name": "Samsung BioLogics", "country": "KOR",
     "website": "https://www.samsungbiologics.com",
     "vertical": "pharma", "company_type": "cmo"},
    {"name": "Celltrion", "country": "KOR",
     "website": "https://www.celltrion.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Yuhan Corporation", "country": "KOR",
     "website": "https://www.yuhan.co.kr",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Daewoong Pharmaceutical", "country": "KOR",
     "website": "https://www.daewoong.co.kr",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Hanmi Pharmaceutical", "country": "KOR",
     "website": "https://www.hanmi.co.kr",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Green Cross", "country": "KOR",
     "website": "https://www.greencross.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "JW Pharmaceutical", "country": "KOR",
     "website": "https://www.jw-group.co.kr",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Boryung Pharmaceutical", "country": "KOR",
     "website": "https://www.boryung.co.kr",
     "vertical": "pharma", "company_type": "manufacturer"},
]

_ALL_KOREA_COMPANIES = _KOREA_HPC + _KOREA_PHARMA

# Chemistry family patterns per vertical
# K-beauty is heavy on sunscreen, so UV Filters is prioritised for HPC
_PHARMA_FAMILY_PATTERNS = ["salicylat", "preservat"]
_HPC_FAMILY_PATTERNS = ["uv filter", "anti-dandruff", "preservat", "salicylat"]


class KoreaCompaniesAdapter(BaseAdapter):
    """Adapter for Korean HPC/K-beauty and pharmaceutical companies.

    Uses a hardcoded curated list of major Korean cosmetics brands,
    OEM/ODM manufacturers, and pharma companies. Korea is a key
    market for UV filters and preservatives driven by the K-beauty
    industry.
    """

    source_type = "korea_companies"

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
            "Korea: loaded %d pharma families, %d HPC families",
            len(self._pharma_families), len(self._hpc_families),
        )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the hardcoded list of Korean companies."""
        logger.info(
            "Korea: returning %d hardcoded companies (%d HPC, %d pharma)",
            len(_ALL_KOREA_COMPANIES), len(_KOREA_HPC), len(_KOREA_PHARMA),
        )
        return list(_ALL_KOREA_COMPANIES)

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
                    "vertical": row.get("vertical", "hpc"),
                    "company_type": row.get("company_type", "brand_owner"),
                    "description": row.get("description", ""),
                    "source_list": "korea_companies",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("Korea: staged %d candidates", len(candidates))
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
            vertical = payload.get("vertical", "hpc")
            company_type = payload.get("company_type", "brand_owner")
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
                    tags={"source": "korea_companies"},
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
                        source_id=f"korea_{vertical}:{display_name.lower().replace(' ', '_')}",
                        source_url="https://www.mfds.go.kr/eng/"
                        if vertical == "pharma"
                        else "https://kcia.or.kr/",
                        excerpt=(
                            f"Korean {vertical.upper()} company: {display_name}. "
                            f"Likely buyer of {family.name}."
                        ),
                        extractor_version="korea_companies_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
