"""IFRA Fragrance & Flavour adapter: hardcoded F&F company list.

IFRA (International Fragrance Association) does not expose a scrapable
API or member directory. This adapter uses a curated list of IFRA
regular members, supporting members, and well-known F&F companies
not in IFRA membership.

All companies are tagged verticals=["ff"], company_type="manufacturer".
Chemistry edges link each company to the "Fragrance Compounds" family
when that family exists in the taxonomy.
"""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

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
# Curated F&F company list
# ---------------------------------------------------------------------------

# IFRA Regular members (global majors)
_IFRA_REGULAR_MEMBERS = [
    {"name": "DSM Firmenich", "country": "CHE", "website": "https://www.dsm-firmenich.com"},
    {"name": "BASF", "country": "DEU", "website": "https://www.basf.com"},
    {"name": "Symrise", "country": "DEU", "website": "https://www.symrise.com"},
    {"name": "Givaudan", "country": "CHE", "website": "https://www.givaudan.com"},
    {"name": "IFF", "country": "USA", "website": "https://www.iff.com"},
    {"name": "Robertet SA", "country": "FRA", "website": "https://www.robertet.com"},
    {"name": "Takasago", "country": "JPN", "website": "https://www.takasago.com"},
]

# IFRA Supporting members (India + other)
_IFRA_SUPPORTING_MEMBERS = [
    {"name": "Best Value Chem", "country": "IND"},
    {"name": "ETERNIS Fine Chemicals", "country": "IND", "website": "https://www.eternis.com"},
    {"name": "Fragomatrix Perfumes", "country": "IND"},
    {"name": "Imperial Fragrances", "country": "IND"},
    {"name": "N Ranga Rao & Sons", "country": "IND", "website": "https://www.nrangarao.com"},
    {"name": "Norex Flavours", "country": "IND", "website": "https://www.norexflavours.com"},
    {"name": "Oriental Aromatics", "country": "IND", "website": "https://www.orientalaromatics.com"},
    {"name": "Privi Speciality Chemicals", "country": "IND", "website": "https://www.privi.com"},
    {"name": "S.H.Kelkar & Co", "country": "IND", "website": "https://www.kfrgroup.com"},
    {"name": "Ultra International", "country": "IND", "website": "https://www.ultrainternational.com"},
    {"name": "VIORYL", "country": "GRC", "website": "https://www.vioryl.gr"},
    {"name": "Ajmal", "country": "ARE", "website": "https://www.ajmalperfume.com"},
]

# Well-known F&F companies NOT in IFRA membership
_OTHER_FF_MAJORS = [
    {"name": "Mane SA", "country": "FRA", "website": "https://www.mane.com"},
    {"name": "Sensient Technologies", "country": "USA", "website": "https://www.sensient.com"},
    {"name": "T.Hasegawa", "country": "JPN", "website": "https://www.t-hasegawa.co.jp"},
    {"name": "Frutarom", "country": "ISR", "website": "https://www.frutarom.com"},
    {"name": "Kerry Group", "country": "IRL", "website": "https://www.kerrygroup.com"},
    {"name": "Treatt", "country": "GBR", "website": "https://www.treatt.com"},
]

# Combine all lists
_ALL_FF_COMPANIES = (
    [dict(d, membership="ifra_regular") for d in _IFRA_REGULAR_MEMBERS]
    + [dict(d, membership="ifra_supporting") for d in _IFRA_SUPPORTING_MEMBERS]
    + [dict(d, membership="non_ifra_major") for d in _OTHER_FF_MAJORS]
)


class IFRAAdapter(BaseAdapter):
    """Adapter for IFRA and other well-known F&F companies.

    Uses a hardcoded curated list since IFRA does not have a public API.
    Creates chemistry edges linking companies to the Fragrance Compounds family.
    """

    source_type = "ifra"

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
        """Return the hardcoded list of F&F companies."""
        logger.info("IFRA: returning %d hardcoded F&F companies", len(_ALL_FF_COMPANIES))
        return list(_ALL_FF_COMPANIES)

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
                    "membership": row.get("membership", ""),
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("IFRA: staged %d candidates", len(candidates))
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
            membership = payload.get("membership", "")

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
                existing_verticals.add("ff")
                company.verticals = list(existing_verticals)
                if not company.tier:
                    company.tier = tier
                if website and not company.website:
                    company.website = website
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_canonical"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                tags = {}
                if membership:
                    tags["ifra_membership"] = membership

                company = MarketCompany(
                    name=display_name,
                    country=country_iso,
                    verticals=["ff"],
                    company_type="manufacturer",
                    tier=tier,
                    website=website,
                    tags=tags if tags else None,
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
                        usage_context="fragrance_manufacturing",
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type="industry_directory",
                        source_id=f"ifra:{display_name.lower().replace(' ', '_')}",
                        source_url="https://ifrafragrance.org/",
                        excerpt=f"F&F company ({membership}): {display_name}",
                        extractor_version="ifra_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
