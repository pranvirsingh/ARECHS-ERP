"""India HPC/FMCG adapter: hardcoded list of Indian home & personal care companies.

These are PROSPECTS (buyers of our raw materials), not competitors.
They consume UV filters, preservatives, anti-dandruff actives, and
salicylates for their consumer products (soaps, shampoos, skincare,
haircare, color cosmetics, oral care, men's grooming).

All companies are tagged verticals=["hpc"], company_type="brand_owner",
relationship_type="prospect".

Chemistry edges link each company to UV Filters, Anti-Dandruff Actives,
Preservatives, and Salicylates families when those families exist in
the taxonomy.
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
# Indian HPC/FMCG companies (domestic)
# ---------------------------------------------------------------------------

_INDIA_DOMESTIC_HPC = [
    {"name": "Hindustan Unilever", "country": "IND", "website": "https://www.hul.co.in",
     "description": "India's largest FMCG company"},
    {"name": "Dabur India", "country": "IND", "website": "https://www.dabur.com",
     "description": "Ayurvedic and personal care"},
    {"name": "Marico", "country": "IND", "website": "https://www.marico.com",
     "description": "Hair oils, skincare"},
    {"name": "Godrej Consumer Products", "country": "IND", "website": "https://www.godrejcp.com",
     "description": "Soaps, haircare"},
    {"name": "Emami", "country": "IND", "website": "https://www.emamiltd.in",
     "description": "Skincare, healthcare"},
    {"name": "Wipro Consumer Care", "country": "IND", "website": "https://www.wiproconsumercare.com",
     "description": "Toiletries (now part of Godrej)"},
    {"name": "Himalaya Wellness", "country": "IND", "website": "https://www.himalayawellness.com",
     "description": "Herbal personal care"},
    {"name": "Patanjali Ayurved", "country": "IND", "website": "https://www.patanjaliayurved.net",
     "description": "Personal care, oral care"},
    {"name": "ITC Personal Care", "country": "IND", "website": "https://www.itcportal.com",
     "description": "Skincare, haircare (Fiama, Vivel, Engage)"},
    {"name": "Bajaj Consumer Care", "country": "IND", "website": "https://www.bajajconsumercare.com",
     "description": "Hair oils"},
    {"name": "Lotus Herbals", "country": "IND", "website": "https://www.lotusherbals.com",
     "description": "Herbal cosmetics"},
    {"name": "VLCC Health Care", "country": "IND", "website": "https://www.vlccwellness.com",
     "description": "Skincare"},
    {"name": "Joy Personal Care", "country": "IND", "website": "https://www.joybeauty.com",
     "description": "Skincare (RSH Global)"},
    {"name": "CavinKare", "country": "IND", "website": "https://www.cavinkare.com",
     "description": "Haircare, skincare"},
    {"name": "Colorbar Cosmetics", "country": "IND", "website": "https://www.colorbarcosmetics.com",
     "description": "Color cosmetics"},
    {"name": "Sugar Cosmetics", "country": "IND", "website": "https://www.sugarcosmetics.com",
     "description": "Color cosmetics"},
    {"name": "Plum Goodness", "country": "IND", "website": "https://www.plumgoodness.com",
     "description": "Clean beauty"},
    {"name": "Biotique", "country": "IND", "website": "https://www.biotique.com",
     "description": "Ayurvedic cosmetics"},
    {"name": "Shahnaz Husain Group", "country": "IND", "website": "https://www.shahnaz.in",
     "description": "Herbal beauty"},
    {"name": "The Man Company", "country": "IND", "website": "https://www.themancompany.com",
     "description": "Men's grooming"},
    {"name": "Bombay Shaving Company", "country": "IND", "website": "https://www.bombayshavingcompany.com",
     "description": "Men's grooming"},
    {"name": "Nykaa", "country": "IND", "website": "https://www.nykaa.com",
     "description": "Private label cosmetics (FSN E-Commerce)"},
    {"name": "Lakme", "country": "IND", "website": "https://www.lakmeindia.com",
     "description": "Color cosmetics (HUL subsidiary, separate manufacturing)"},
]

# Multinational HPC companies with India operations
_MNC_HPC_INDIA = [
    {"name": "L'Oreal India", "country": "IND", "website": "https://www.loreal.co.in"},
    {"name": "Procter & Gamble India", "country": "IND", "website": "https://www.pg.co.in"},
    {"name": "Colgate-Palmolive India", "country": "IND", "website": "https://www.colgatepalmolive.co.in"},
    {"name": "Johnson & Johnson India", "country": "IND", "website": "https://www.jnj.in"},
    {"name": "Reckitt Benckiser India", "country": "IND", "website": "https://www.reckitt.com/in"},
    {"name": "Beiersdorf India", "country": "IND", "website": "https://www.beiersdorf.in",
     "description": "Nivea"},
    {"name": "Henkel India", "country": "IND", "website": "https://www.henkel.in"},
    {"name": "Kao India", "country": "IND", "website": "https://www.kao.com"},
    {"name": "Shiseido India", "country": "IND", "website": "https://www.shiseido.co.in"},
]

_ALL_INDIA_HPC = _INDIA_DOMESTIC_HPC + _MNC_HPC_INDIA

# Chemistry families we want to link to (loaded from DB at runtime)
_TARGET_FAMILY_PATTERNS = [
    "uv filter",
    "anti-dandruff",
    "preservat",
    "salicylat",
]


class IndiaHPCAdapter(BaseAdapter):
    """Adapter for Indian HPC/FMCG companies that buy our raw materials.

    Uses a hardcoded curated list of major Indian personal care and
    cosmetics companies plus multinationals with India operations.
    Creates chemistry edges to UV Filters, Anti-Dandruff Actives,
    Preservatives, and Salicylates families.
    """

    source_type = "india_hpc"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        self._target_families: list[MarketChemistryFamily] = []

    async def _load_target_families(self) -> None:
        """Load chemistry families matching our target patterns from DB."""
        result = await self.db.execute(select(MarketChemistryFamily))
        all_families = result.scalars().all()

        for fam in all_families:
            fam_lower = fam.name.lower()
            for pattern in _TARGET_FAMILY_PATTERNS:
                if pattern in fam_lower:
                    self._target_families.append(fam)
                    break

        if self._target_families:
            names = [f.name for f in self._target_families]
            logger.info("India HPC: loaded %d target families: %s", len(names), names)
        else:
            logger.warning(
                "India HPC: no matching chemistry families found in DB. "
                "Chemistry edges will be skipped."
            )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the hardcoded list of Indian HPC companies."""
        logger.info("India HPC: returning %d hardcoded HPC companies", len(_ALL_INDIA_HPC))
        return list(_ALL_INDIA_HPC)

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
                    "description": row.get("description", ""),
                    "source_list": "india_hpc",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("India HPC: staged %d candidates", len(candidates))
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
                existing_verticals.add("hpc")
                company.verticals = list(existing_verticals)
                if not company.tier:
                    company.tier = tier
                if website and not company.website:
                    company.website = website
                if not company.company_type:
                    company.company_type = "brand_owner"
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
                    verticals=["hpc"],
                    company_type="brand_owner",
                    relationship_type="prospect",
                    tier=tier,
                    website=website,
                    description=description or None,
                    tags={"source": "india_hpc"},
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
                    edge = MarketChemistryEdge(
                        facility_id=facility.id,
                        molecule_id=None,
                        family_id=family.id,
                        confidence="probable",
                        usage_context="consumer_product_formulation",
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type="industry_directory",
                        source_id=f"india_hpc:{display_name.lower().replace(' ', '_')}",
                        source_url="https://www.indianbeautyindustry.com/",
                        excerpt=(
                            f"Indian HPC/FMCG brand owner: {display_name}. "
                            f"Likely buyer of {family.name} for consumer products."
                        ),
                        extractor_version="india_hpc_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
