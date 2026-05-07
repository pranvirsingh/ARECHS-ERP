"""UK Pharma + HPC adapter: hardcoded list of major UK companies.

UK is missing from the market map because EMA does not cover UK
post-Brexit and the MHRA adapter URL is broken. This adapter fills
the gap with a curated list of:
1. UK pharmaceutical companies (verticals=["pharma"])
2. UK personal care / household companies (verticals=["hpc"])
3. UK flavour & fragrance companies (verticals=["ff"])

All tagged relationship_type="prospect", country=GBR.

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
# UK pharmaceutical companies
# ---------------------------------------------------------------------------

_UK_PHARMA = [
    {"name": "GlaxoSmithKline", "country": "GBR", "website": "https://www.gsk.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "AstraZeneca", "country": "GBR", "website": "https://www.astrazeneca.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Hikma Pharmaceuticals", "country": "GBR", "website": "https://www.hikma.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Indivior", "country": "GBR", "website": "https://www.indivior.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Genus Pharmaceuticals", "country": "GBR", "website": "https://www.genuspharma.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Alliance Pharma", "country": "GBR", "website": "https://www.alliancepharmaceuticals.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Vectura", "country": "GBR", "website": "https://www.vectura.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Dechra Pharmaceuticals", "country": "GBR", "website": "https://www.dechra.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Clinigen Group", "country": "GBR", "website": "https://www.clinigengroup.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Morningside Healthcare", "country": "GBR", "website": "https://www.morningsidehealthcare.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Accord Healthcare UK", "country": "GBR", "website": "https://www.accord-healthcare.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Teva UK", "country": "GBR", "website": "https://www.tevauk.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Wockhardt UK", "country": "GBR", "website": "https://www.wockhardt.co.uk",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Dr. Reddy's UK", "country": "GBR", "website": "https://www.drreddys.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Cipla UK", "country": "GBR", "website": "https://www.cipla.com",
     "vertical": "pharma", "company_type": "manufacturer"},
    {"name": "Sun Pharma UK", "country": "GBR", "website": "https://www.sunpharma.com",
     "vertical": "pharma", "company_type": "manufacturer"},
]

# ---------------------------------------------------------------------------
# UK personal care / household companies
# ---------------------------------------------------------------------------

_UK_HPC = [
    {"name": "Unilever UK", "country": "GBR", "website": "https://www.unilever.co.uk",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "UK arm of Unilever, separate from US entity"},
    {"name": "Reckitt Benckiser", "country": "GBR", "website": "https://www.reckitt.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "PZ Cussons", "country": "GBR", "website": "https://www.pzcussons.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "The Body Shop", "country": "GBR", "website": "https://www.thebodyshop.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Boots", "country": "GBR", "website": "https://www.boots.com",
     "vertical": "hpc", "company_type": "brand_owner",
     "description": "Walgreens Boots Alliance UK subsidiary"},
    {"name": "Lush Cosmetics", "country": "GBR", "website": "https://www.lush.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Neal's Yard Remedies", "country": "GBR", "website": "https://www.nealsyardremedies.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Molton Brown", "country": "GBR", "website": "https://www.moltonbrown.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Elemis", "country": "GBR", "website": "https://www.elemis.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Charlotte Tilbury", "country": "GBR", "website": "https://www.charlottetilbury.com",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "Church & Dwight UK", "country": "GBR", "website": "https://www.churchdwight.co.uk",
     "vertical": "hpc", "company_type": "brand_owner"},
    {"name": "McBride", "country": "GBR", "website": "https://www.mcbride.co.uk",
     "vertical": "hpc", "company_type": "manufacturer"},
    {"name": "Treatt", "country": "GBR", "website": "https://www.treatt.com",
     "vertical": "hpc", "company_type": "manufacturer",
     "description": "Also active in F&F"},
]

# ---------------------------------------------------------------------------
# UK flavour & fragrance companies
# ---------------------------------------------------------------------------

_UK_FF = [
    {"name": "Treatt PLC", "country": "GBR", "website": "https://www.treatt.com",
     "vertical": "ff", "company_type": "manufacturer"},
    {"name": "Robertet UK", "country": "GBR", "website": "https://www.robertet.com",
     "vertical": "ff", "company_type": "manufacturer"},
    {"name": "Fragrance Oils", "country": "GBR", "website": "https://www.fragranceoils.com",
     "vertical": "ff", "company_type": "manufacturer"},
]

_ALL_UK_COMPANIES = _UK_PHARMA + _UK_HPC + _UK_FF

# Chemistry family patterns per vertical
_PHARMA_FAMILY_PATTERNS = ["salicylat", "preservat"]
_HPC_FAMILY_PATTERNS = ["uv filter", "anti-dandruff", "preservat", "salicylat"]
_FF_FAMILY_PATTERNS = ["salicylat", "preservat"]


class UKCompaniesAdapter(BaseAdapter):
    """Adapter for UK pharmaceutical, HPC, and F&F companies.

    Uses a hardcoded curated list of major UK pharma, personal care,
    and fragrance companies. UK is a key post-Brexit market missing
    from EMA coverage.
    """

    source_type = "uk_companies"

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
            "UK: loaded %d pharma families, %d HPC families, %d F&F families",
            len(self._pharma_families), len(self._hpc_families), len(self._ff_families),
        )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the hardcoded list of UK companies."""
        logger.info(
            "UK: returning %d hardcoded companies (%d pharma, %d HPC, %d F&F)",
            len(_ALL_UK_COMPANIES), len(_UK_PHARMA), len(_UK_HPC), len(_UK_FF),
        )
        return list(_ALL_UK_COMPANIES)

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
                    "source_list": "uk_companies",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("UK: staged %d candidates", len(candidates))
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
                    tags={"source": "uk_companies"},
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
                        source_id=f"uk_{vertical}:{display_name.lower().replace(' ', '_')}",
                        source_url="https://www.abpi.org.uk/"
                        if vertical == "pharma"
                        else "https://www.ctpa.org.uk/",
                        excerpt=(
                            f"UK {vertical.upper()} company: {display_name}. "
                            f"Likely buyer of {family.name}."
                        ),
                        extractor_version="uk_companies_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
