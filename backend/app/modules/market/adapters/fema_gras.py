"""FEMA GRAS adapter: major flavor & fragrance manufacturers.

FEMA (Flavor and Extract Manufacturers Association) GRAS data is not
easily scrapable (JS-rendered pages, PDF publications). This adapter
uses a curated list of major F&F/flavor companies that are known FEMA
members or active GRAS users, cross-referenced with chemrep-finder
domain classification data.

Covers US-based flavor houses, European ingredient suppliers, and
Indian spice/flavor extract manufacturers.

All tagged verticals=["ff"], company_type="manufacturer".
Chemistry edges link to "Fragrance Compounds" family when available.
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
# Curated FEMA GRAS / flavor company list
# ---------------------------------------------------------------------------

_FEMA_COMPANIES = [
    # US-based major flavor/food companies
    {"name": "McCormick & Company", "country": "USA", "website": "https://www.mccormick.com"},
    {"name": "ADM", "country": "USA", "website": "https://www.adm.com"},
    {"name": "Cargill", "country": "USA", "website": "https://www.cargill.com"},
    {"name": "Ingredion", "country": "USA", "website": "https://www.ingredion.com"},
    {"name": "Griffith Foods", "country": "USA", "website": "https://www.griffithfoods.com"},
    {"name": "Bell Flavors & Fragrances", "country": "USA", "website": "https://www.bellff.com"},

    # European flavor/ingredient suppliers
    {"name": "Doehler", "country": "DEU", "website": "https://www.doehler.com"},
    {"name": "Naturex", "country": "FRA", "website": "https://www.naturex.com"},

    # Companies also present in IFRA list (duplicated intentionally for FEMA context,
    # resolve() deduplicates by display_name)
    {"name": "Frutarom", "country": "ISR", "website": "https://www.frutarom.com"},
    {"name": "Kerry Group", "country": "IRL", "website": "https://www.kerrygroup.com"},

    # Indian flavor/spice extract manufacturers
    {"name": "Synthite Industries", "country": "IND", "website": "https://www.synthite.com"},
    {"name": "Plant Lipids", "country": "IND", "website": "https://www.plantlipids.com"},
    {"name": "AVT Natural Products", "country": "IND", "website": "https://www.avtnatural.com"},
    {"name": "Kancor Ingredients", "country": "IND", "website": "https://www.kancor.com"},
]


class FEMAGrasAdapter(BaseAdapter):
    """Adapter for FEMA GRAS flavor/fragrance manufacturers.

    Uses a curated list since FEMA data is not scrapable.
    Creates chemistry edges to Fragrance Compounds family when available.
    """

    source_type = "fema_gras"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        self._fragrance_family: MarketChemistryFamily | None = None

    async def _load_fragrance_family(self) -> None:
        """Load the Fragrance Compounds chemistry family from DB."""
        result = await self.db.execute(
            select(MarketChemistryFamily).where(
                MarketChemistryFamily.name.ilike("%fragrance%")
            ).limit(1)
        )
        self._fragrance_family = result.scalar_one_or_none()
        if self._fragrance_family:
            logger.info(
                "Loaded fragrance family: %s (id=%s)",
                self._fragrance_family.name, self._fragrance_family.id,
            )
        else:
            logger.warning(
                "No 'Fragrance Compounds' family found in market_chemistry_family. "
                "Chemistry edges will be skipped."
            )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the hardcoded list of FEMA GRAS flavor companies."""
        logger.info("FEMA GRAS: returning %d hardcoded flavor companies", len(_FEMA_COMPANIES))
        return list(_FEMA_COMPANIES)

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
                    "source_list": "fema_gras",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("FEMA GRAS: staged %d candidates", len(candidates))
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to companies, facilities, and chemistry edges."""
        await self._load_fragrance_family()

        for candidate in candidates:
            payload = candidate.raw_payload or {}
            display_name = payload.get("display_name", candidate.raw_name or "")
            if not display_name:
                continue

            country_code = payload.get("country", "")
            country_iso = self._normalizer.country_to_iso3(country_code) or country_code
            tier = self._normalizer.classify_tier(country_iso)
            website = payload.get("website")

            # Check for existing company by display name (dedup with IFRA adapter)
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == display_name
                ).limit(1)
            )
            company = result.scalar_one_or_none()

            if company:
                # Merge verticals
                existing_verticals = set(company.verticals or [])
                existing_verticals.add("ff")
                company.verticals = list(existing_verticals)
                if not company.tier:
                    company.tier = tier
                if website and not company.website:
                    company.website = website
                # Tag with FEMA GRAS source
                existing_tags = company.tags or {}
                existing_tags["fema_gras"] = True
                company.tags = existing_tags
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_canonical"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                company = MarketCompany(
                    name=display_name,
                    country=country_iso,
                    verticals=["ff"],
                    company_type="manufacturer",
                    tier=tier,
                    website=website,
                    tags={"fema_gras": True},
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

            # Create chemistry edge to Fragrance Compounds family
            if self._fragrance_family:
                edge_result = await self.db.execute(
                    select(MarketChemistryEdge).where(
                        MarketChemistryEdge.facility_id == facility.id,
                        MarketChemistryEdge.family_id == self._fragrance_family.id,
                    ).limit(1)
                )
                existing_edge = edge_result.scalar_one_or_none()

                if not existing_edge:
                    edge = MarketChemistryEdge(
                        facility_id=facility.id,
                        molecule_id=None,
                        family_id=self._fragrance_family.id,
                        confidence="confirmed",
                        usage_context="flavor_manufacturing",
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type="industry_directory",
                        source_id=f"fema_gras:{display_name.lower().replace(' ', '_')}",
                        source_url="https://www.femaflavor.org/",
                        excerpt=f"FEMA GRAS flavor company: {display_name}",
                        extractor_version="fema_gras_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
