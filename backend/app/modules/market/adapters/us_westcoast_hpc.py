"""US West Coast HPC ingredient distributors adapter.

These are DISTRIBUTORS of home & personal care (HPC) ingredients on
the US West Coast (CA, OR, WA, NV, AZ).  They distribute UV filters,
surfactants, emulsifiers, preservatives, anti-dandruff actives,
conditioning polymers, silicones, botanicals, fragrances, and
colorants for personal care / cosmetics.

All companies are tagged verticals=["hpc"], company_type="distributor",
relationship_type="channel_partner".

Data format: list of tuples --
  (name, city, state, website_or_empty, ['hpc'], note)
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
# US West Coast HPC ingredient distributors
# Format: (name, city, state, website, verticals, note)
# ---------------------------------------------------------------------------

_US_WESTCOAST_HPC_DISTRIBUTORS: list[tuple[str, str, str, str, list[str], str]] = [

    # --- Major specialty distributors with West Coast HPC focus ---

    (
        "Ross Organic (Azelis Americas)",
        "Santa Fe Springs", "CA",
        "https://rossorg.com",
        ["hpc"],
        "Premier West Coast personal care ingredient distributor; 40K sq ft "
        "NACD-approved facility in LA area.  Exclusive BASF Care Chemicals "
        "distributor for CA/OR/WA/NV/UT/AZ/ID/MT/WY.  Acquired by Azelis.  "
        "Distributes surfactants, emulsifiers, UV filters, preservatives, "
        "botanicals, silicones (Hallstar, Floratech, Sun Chemical, Schulke).",
    ),
    (
        "Glenn Corp (Azelis Americas)",
        "San Diego", "CA",
        "https://glenncorp.com",
        ["hpc"],
        "Specialty personal care ingredient distributor; Azelis company.  "
        "16 technical account managers dedicated to personal care.  "
        "Exclusive US distributor for Evonik Dr. Straetmans preservation line "
        "and Genomatica Brontide.  App lab with e-Lab/iChat digital formulation tools.",
    ),
    (
        "Deveraux Specialties",
        "Sylmar", "CA",
        "https://www.deverauxspecialties.com",
        ["hpc"],
        "CA-based manufacturer and distributor of specialty personal care "
        "ingredients.  Exclusive Lonza Personal Care distributor for western US "
        "(AZ/CA/CO/ID/MT/NV/NM/OR/UT/WA/WY).  CDPH-certified organic handler.  "
        "On-site applications lab; niche in natural, functional, and sustainable ingredients.",
    ),
    (
        "Coast Southwest",
        "Placentia", "CA",
        "https://www.coastsouthwest.com",
        ["hpc"],
        "Full-service chemical distribution and ingredient technology company "
        "with West Coast roots.  Acquired Lubrizol surfactant plant in Paso Robles, CA.  "
        "Manufactures and distributes surfactants, preservatives, anti-aging ingredients.  "
        "ICIS Top 100 Chemical Distributor for 15+ consecutive years.",
    ),
    (
        "IMCD US (Beauty & Personal Care)",
        "Brea", "CA",
        "https://www.imcdus.com",
        ["hpc"],
        "Global specialty chemicals distributor; opened West Coast Beauty & "
        "Personal Care Innovation Hub in Brea, CA.  Formulation lab with expanded "
        "capabilities.  Also maintains LA-area technical teams.  Distributes Micro "
        "Powders and broad personal care portfolio.",
    ),
    (
        "American International Ingredients",
        "Commerce", "CA",
        "https://www.americaninternationalingredients.com",
        ["hpc"],
        "LA-based distributor of 2500+ cosmetic/personal care raw materials: "
        "butters, carrier oils, clays, essential oils, exfoliants, vitamins, waxes.  "
        "Serves color cosmetics, oral care, hair care, skin care, soap manufacturers.  "
        "USDA/USP/FCC/Organic compliant.  25+ years in business.",
    ),
    (
        "Westco Chemicals",
        "North Hollywood", "CA",
        "https://westcochemicals.com",
        ["hpc"],
        "50+ year old B2B ingredient distributor in North Hollywood, CA.  "
        "Distributes personal care, food, pharma, and industrial ingredients "
        "throughout the western US.  Extensive ingredient library from worldwide "
        "suppliers; wholesale bulk ordering and minimum pack sizes.",
    ),
    (
        "Essential Materials",
        "Beaumont", "CA",
        "https://www.essentialmaterialsinc.com",
        ["hpc"],
        "Raw material distributor serving AZ, CA, OR, WA with warehouses in "
        "Beaumont CA, Kent WA, and Phoenix AZ.  Supplies cosmetic & personal care, "
        "CASE, plastics, and construction ingredients.  Technical sales support "
        "across Los Angeles, Seattle, Phoenix, and Portland.",
    ),

    # --- Big-3 global distributors with West Coast personal care ---

    (
        "Univar Solutions (Beauty & Personal Care)",
        "Los Angeles", "CA",
        "https://www.univarsolutions.com",
        ["hpc"],
        "World's largest chemical distributor; 48 Solution Centers and 135+ "
        "formulation experts.  Distributes Evonik, Clariant, Ashland personal care "
        "lines.  ChemPoint subsidiary (Bellevue, WA) handles specialty/digital sales.  "
        "Full West Coast warehouse and lab network.",
    ),
    (
        "Brenntag Specialties (Beauty & Personal Care)",
        "Santa Fe Springs", "CA",
        "https://www.brenntag.com",
        ["hpc"],
        "Second-largest global chemical distributor; 600+ locations in 72 countries.  "
        "Distributes Ashland, Clariant, and other personal care lines.  "
        "State-of-the-art formulation labs.  ICIS Top 100 Distributor.  "
        "Sources surfactants, conditioning agents, preservatives, colorants, emulsifiers.",
    ),

    # --- Principals with direct West Coast sales/labs ---

    (
        "Croda (West Coast Sales Hub)",
        "Chino Hills", "CA",
        "https://www.crodabeauty.com",
        ["hpc"],
        "Global specialty ingredient manufacturer with West Coast sales hub "
        "in Chino Hills, CA and manufacturing in Salinas, CA.  Personal care "
        "portfolio: emollients, surfactants, polymers, proteins, UV filters, "
        "conditioning agents.  HQ in Princeton, NJ.",
    ),
    (
        "Hallstar Beauty",
        "Chicago", "IL",
        "https://www.hallstarbeauty.com",
        ["hpc"],
        "UV filter and personal care ingredient manufacturer; distributed on "
        "West Coast through Ross Organic/Azelis.  Specializes in photostability "
        "science, TiO2/ZnO UV filters, botanical foaming agents, emulsifiers, "
        "solubilizers, conditioners.  Operations in US, Italy, France, China, Brazil.",
    ),
    (
        "Grant Industries",
        "Elmwood Park", "NJ",
        "https://www.grantinc.com",
        ["hpc"],
        "Specialty silicones and surface-treated pigments manufacturer since 1938.  "
        "Products: polysilicone-11 elastomer gels, silicone/active powders, "
        "microsphere powders, UV dispersions, specialty silicone fluids.  "
        "Active at SWSCC Suppliers Day.  Sells direct and through West Coast agents.",
    ),
    (
        "Kobo Products",
        "South Plainfield", "NJ",
        "https://www.koboproductsinc.com",
        ["hpc"],
        "Color cosmetics ingredient manufacturer since 1987.  Surface-treated "
        "pigments, microspheres, suncare/color dispersions, silicone fluids, "
        "effect pigments, boron nitride, delivery systems.  5 global locations.  "
        "Represented on West Coast by independent agents.",
    ),
    (
        "Jeen International (Vantage)",
        "Fairfield", "NJ",
        "https://www.jeen.com",
        ["hpc"],
        "Personal care specialty ingredients; acquired by Vantage Specialty "
        "Chemicals in 2022.  Broad portfolio: botanical extracts, preservatives, "
        "sensory modifiers, texturing agents, sustainable ingredients.  "
        "3000+ customers and 20+ global distributors including West Coast.",
    ),

    # --- Silicone specialists ---

    (
        "Shin-Etsu Silicones of America",
        "Akron", "OH",
        "https://www.shinetsusilicones.com",
        ["hpc"],
        "Major silicone manufacturer for personal care (foundation, skincare, "
        "haircare, sunscreens).  Distributed on West Coast through authorized "
        "partners including Chemical Concepts and Austin Chemical.  "
        "Parent: Shin-Etsu Chemical (Tokyo).",
    ),
    (
        "Momentive Performance Materials",
        "Niskayuna", "NY",
        "https://www.momentive.com",
        ["hpc"],
        "Global silicone manufacturer with California facilities.  Silsoft "
        "silicones for personal care: skin/sun care, body lotion, makeup.  "
        "40+ locations in 20+ countries.  Subsidiary of KCC Corporation.",
    ),

    # --- Specialty / niche West Coast players ---

    (
        "Floratech (Cargill Beauty)",
        "Chandler", "AZ",
        "https://www.floratech.com",
        ["hpc"],
        "Arizona-based botanical ingredient manufacturer; acquired by Cargill.  "
        "45 years expertise in jojoba esters, macadamia oil derivatives, high-oleic "
        "sunflower oil, water-dispersible emollients, specialty particles.  "
        "State-of-the-art mfg, QC lab, and consumer testing lab in Chandler, AZ.",
    ),
    (
        "Sun Chemical (Personal Care Pigments)",
        "Parsippany", "NJ",
        "https://www.sunchemical.com",
        ["hpc"],
        "Major pigment manufacturer for cosmetics; available on West Coast through "
        "Ross Organic/Azelis.  Puricolor range: pigments, dyes, pigment preparations "
        "for personal care.  US-mined mica with full traceability.  562 vegan pigments.",
    ),
    (
        "Clariant (Care Chemicals, West Coast Direct)",
        "Louisville", "KY",
        "https://www.clariant.com",
        ["hpc"],
        "Expanded direct-to-customer personal care sales model on West Coast with "
        "local warehousing.  Surfactants, emollients, emulsifiers, film formers, "
        "conditioning agents, preservatives, pearlisers.  Also distributed by Univar.",
    ),

    # --- West Coast indie / small-batch suppliers ---

    (
        "Lotioncrafter",
        "Eastsound", "WA",
        "https://lotioncrafter.com",
        ["hpc"],
        "FDA-registered, ISO-certified, OTC-licensed cGMP ingredient supplier in "
        "Orcas Island, WA.  Wholesale cosmetic actives, anti-aging cosmeceuticals, "
        "botanical extracts, natural oils/butters, emollients, emulsifiers, "
        "preservatives, silicones, vitamins.  Serves indie brands since 2004.",
    ),
    (
        "Shay and Company",
        "Portland", "OR",
        "https://shayandcompany.com",
        ["hpc"],
        "Portland wholesale supplier of raw oils and plant butters since 1996.  "
        "Organic/conventional bulk natural oils, exotic plant butters, essential oils, "
        "melt-and-pour bases, bath crystals.  Two warehouses plus walk-in retail shop.  "
        "Serves soap makers, toiletries mfrs, skincare formulators.",
    ),
    (
        "MakingCosmetics",
        "Redmond", "WA",
        "https://www.makingcosmetics.com",
        ["hpc"],
        "FDA-registered, ISO-certified cosmetic ingredient supplier since 1997.  "
        "Wholesale natural and specialty ingredients for makeup, skincare, haircare, "
        "homecare.  Second repackaging facility opened in OR (2020).  "
        "E-commerce model serving 100+ countries and indie formulators.",
    ),

    # --- Digital / platform distributors with West Coast HQ ---

    (
        "ChemPoint (Univar Solutions)",
        "Bellevue", "WA",
        "https://www.chempoint.com",
        ["hpc"],
        "Specialty chemical e-commerce platform; Univar subsidiary HQ'd in "
        "Bellevue, WA.  500+ products including preservatives, anti-aging, "
        "fragrances, skincare/hair/nail/sun care ingredients.  90+ supplier "
        "partners.  Two-thirds of sales team holds science degrees.",
    ),

    # --- Fragrance / F&F distributors active in HPC on West Coast ---

    (
        "Sensient Cosmetic Technologies",
        "St. Louis", "MO",
        "https://sensient-beauty.com",
        ["hpc"],
        "Global colorant and dye specialist for cosmetics.  Products: dyes, hair "
        "dyes, pigments, pearls, surface treatments, dispersions, micro-emulsifiers, "
        "UV protectors.  Active at SWSCC and California SCC Suppliers Day.  "
        "Serves West Coast cosmetics manufacturers.",
    ),

    # --- Companies with confirmed West Coast distribution territories ---

    (
        "Ashland Specialty Ingredients",
        "Wilmington", "DE",
        "https://www.ashland.com",
        ["hpc"],
        "Major personal care additives manufacturer; 80%+ portfolio is "
        "nature-derived and biodegradable.  Preservatives, film formers, "
        "thickeners, emulsifiers, surfactants, conditioning agents.  "
        "Distributed on West Coast by Brenntag and Univar.",
    ),
    (
        "Evonik (Personal Care)",
        "Parsippany", "NJ",
        "https://personal-care.evonik.com",
        ["hpc"],
        "Global specialty chemicals manufacturer; personal care portfolio includes "
        "silicones, emulsifiers, ceramides, surfactants, rheology modifiers.  "
        "Distributed on West Coast through Glenn Corp/Azelis (preservation line) "
        "and Univar.  Active at SWSCC.",
    ),
    (
        "Lonza Consumer Product Ingredients",
        "Morristown", "NJ",
        "https://www.lonza.com",
        ["hpc"],
        "Preservatives, actives, and functional ingredients for personal care.  "
        "West Coast distribution through Deveraux Specialties (full PC line) "
        "and Azelis Americas (hygiene/preservation) for CA/AZ/NV/OR/WA/ID/MT/WY.  "
        "Specialty Ingredients division sold; preservatives remain core.",
    ),

    # --- Contract manufacturers / formulators with ingredient distribution ---

    (
        "Cosmetix West",
        "Los Angeles", "CA",
        "https://www.cosmetixwest.com",
        ["hpc"],
        "One of the West Coast's largest fragrance and personal care contract "
        "manufacturers.  Located in Southern California, the principal hub for "
        "the beauty industry with proximity to the Pacific Rim.  "
        "Also supplies fragrance compounds and specialty ingredients.",
    ),
]


# Chemistry families relevant to HPC ingredient distribution
_TARGET_FAMILY_PATTERNS = [
    "uv filter",
    "surfactant",
    "emulsif",
    "preservat",
    "silicone",
    "condition",
    "anti-dandruff",
    "colorant",
    "fragrance",
    "botanical",
]


class USWestcoastHPCAdapter(BaseAdapter):
    """Adapter for US West Coast HPC ingredient distributors.

    Uses a curated list of distributors and principals that sell
    personal care raw materials into CA, OR, WA, NV, AZ.
    """

    source_type = "us_westcoast_hpc"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        self._target_families: list[MarketChemistryFamily] = []

    async def _load_target_families(self) -> None:
        """Load chemistry families matching HPC patterns from DB."""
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
            logger.info(
                "US West Coast HPC: loaded %d target families: %s",
                len(names), names,
            )
        else:
            logger.warning(
                "US West Coast HPC: no matching chemistry families in DB. "
                "Chemistry edges will be skipped."
            )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the curated list of West Coast HPC distributors."""
        rows = []
        for name, city, state, website, verticals, note in _US_WESTCOAST_HPC_DISTRIBUTORS:
            rows.append({
                "name": name,
                "city": city,
                "state": state,
                "country": "USA",
                "website": website,
                "verticals": verticals,
                "description": note,
            })
        logger.info(
            "US West Coast HPC: returning %d curated distributors",
            len(rows),
        )
        return rows

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Create one candidate per distributor, dedup by canonical name."""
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

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=display_name,
                raw_country="USA",
                raw_payload={
                    "canonical": canonical,
                    "display_name": display_name,
                    "original_name": raw_name,
                    "city": row.get("city", ""),
                    "state": row.get("state", ""),
                    "country": "USA",
                    "website": row.get("website"),
                    "description": row.get("description", ""),
                    "verticals": row.get("verticals", ["hpc"]),
                    "source_list": "us_westcoast_hpc",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("US West Coast HPC: staged %d candidates", len(candidates))
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to companies, facilities, and chemistry edges."""
        await self._load_target_families()

        for candidate in candidates:
            payload = candidate.raw_payload or {}
            display_name = payload.get("display_name", candidate.raw_name or "")
            if not display_name:
                continue

            country_iso = "USA"
            tier = "tier_1"
            website = payload.get("website")
            description = payload.get("description", "")
            city = payload.get("city", "")
            state = payload.get("state", "")

            # Check for existing company by display name
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == display_name
                ).limit(1)
            )
            company = result.scalar_one_or_none()

            if company:
                existing_verticals = set(company.verticals or [])
                existing_verticals.add("hpc")
                company.verticals = list(existing_verticals)
                if not company.tier:
                    company.tier = tier
                if website and not company.website:
                    company.website = website
                if not company.company_type:
                    company.company_type = "distributor"
                if not company.relationship_type:
                    company.relationship_type = "channel_partner"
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
                    verticals=payload.get("verticals", ["hpc"]),
                    company_type="distributor",
                    relationship_type="channel_partner",
                    tier=tier,
                    website=website,
                    description=description or None,
                    tags={"source": "us_westcoast_hpc"},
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
                    MarketFacility.city == city,
                ).limit(1)
            )
            facility = fac_result.scalar_one_or_none()
            if not facility:
                facility = MarketFacility(
                    company_id=company.id,
                    name=f"{display_name} ({city}, {state})",
                    city=city or None,
                    state_province=state or None,
                    country=country_iso,
                    facility_type="warehouse",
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
                        usage_context="ingredient_distribution",
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type="industry_directory",
                        source_id=(
                            f"us_westcoast_hpc:"
                            f"{display_name.lower().replace(' ', '_')}"
                        ),
                        source_url=website or "",
                        excerpt=(
                            f"US West Coast HPC ingredient distributor: "
                            f"{display_name} ({city}, {state}).  "
                            f"Distributes {family.name} for personal care."
                        ),
                        extractor_version="us_westcoast_hpc_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
