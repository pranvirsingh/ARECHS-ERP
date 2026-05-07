"""OpenFDA adapter: NDC Directory + Drugs@FDA.

Follows MPS Commercial RA/SP tracker pattern:
1. Fetch products per chemistry from OpenFDA
2. Canonicalize labeler/sponsor names
3. Deduplicate by canonical name (NOT per-NDC)
4. Create ONE market_company per canonical
5. Create chemistry edges linking company to our molecules
6. Assign BU tags and tiers

API docs: https://open.fda.gov/apis/
Rate limit: 240 requests/min without key, 120K/day with key.
"""

import asyncio
import logging
import re
from collections import defaultdict
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.models import (
    MarketCandidate,
    MarketCompany,
    MarketFacility,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketEvidence,
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)

OPENFDA_NDC_URL = "https://api.fda.gov/drug/ndc.json"
OPENFDA_DRUGSFDA_URL = "https://api.fda.gov/drug/drugsfda.json"
OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"
OPENFDA_MAX_LIMIT = 100
OPENFDA_MAX_SKIP = 25000
REQUEST_DELAY = 0.5

# BU keyword classification (from chemrep-finder bu-config.json)
BU_KEYWORDS = {
    "pharma": [
        "pharma", "pharmaceutical", "drug", "api", "generic",
        "biotech", "medicine", "therapeutic", "excipient", "clinical",
        "health", "medical", "diagnostics", "nutraceutical",
    ],
    "hpc": [
        "personal care", "cosmetic", "beauty", "skincare",
        "haircare", "soap", "detergent", "cleaning",
        "household", "toiletries", "oral care", "sunscreen",
        "sun care", "consumer",
    ],
    "ff": [
        "flavor", "fragrance", "aroma", "essential oil",
        "food ingredient", "scent", "perfum", "spice",
    ],
}

# Molecules loaded dynamically from DB taxonomy at runtime.
# Every molecule is searched across ALL BUs since pharma grade works in HPC/F&F.
# The BU tag comes from the product context, not the molecule itself.

# FDA uses different names than our common names. This map provides
# alternate search terms that actually return results on OpenFDA.
# Key = our common name (lowercase), Value = list of FDA-recognized names to also search
FDA_ALTERNATE_NAMES: dict[str, list[str]] = {
    "octyl methoxycinnamate": ["OCTINOXATE", "ETHYLHEXYL METHOXYCINNAMATE"],
    "tocopheryl acetate": ["ALPHA TOCOPHEROL", "TOCOPHEROL ACETATE", "TOCOPHERYL ACETATE"],
    "d-alpha tocopheryl acetate": ["ALPHA TOCOPHEROL", "D-ALPHA TOCOPHERYL ACETATE"],
    "retinyl acetate": ["RETINOL", "VITAMIN A ACETATE", "RETINYL ACETATE"],
    "retinyl palmitate": ["VITAMIN A PALMITATE", "RETINOL", "RETINYL PALMITATE"],
    "para-aminosalicylic acid": ["AMINOSALICYLIC ACID", "4-AMINOSALICYLIC ACID"],
    "benzyl alcohol": ["BENZYL ALCOHOL"],
    "ethanol": ["ALCOHOL", "ETHANOL"],
    "piroctone olamine": ["PIROCTONE OLAMINE", "OCTOPIROX"],
    "zinc pyrithione": ["ZINC PYRITHIONE", "PYRITHIONE ZINC"],
    "phenoxyethanol": ["PHENOXYETHANOL"],
    "ensulizole": ["ENSULIZOLE", "PHENYLBENZIMIDAZOLE SULFONIC ACID"],
    "avobenzone": ["AVOBENZONE", "BUTYL METHOXYDIBENZOYLMETHANE"],
    "triacetin": ["TRIACETIN", "GLYCERYL TRIACETATE"],
    "4-hexylresorcinol": ["HEXYLRESORCINOL"],
    "amylmetacresol": ["AMYLMETACRESOL"],
    "2,4-dichlorobenzyl alcohol": ["DICHLOROBENZYL ALCOHOL"],
    "salicylamide": ["SALICYLAMIDE"],
    "bismuth subsalicylate": ["BISMUTH SUBSALICYLATE"],
}


class OpenFDAAdapter(BaseAdapter):
    """Adapter that fetches OpenFDA data and produces clean, deduplicated companies
    with chemistry links and BU tags — following MPS RA/SP tracker patterns."""

    source_type = "openfda"

    def __init__(self, db: AsyncSession, bus: list[str] | None = None):
        super().__init__(db)
        self.bus = bus or ["pharma", "hpc", "ff"]
        self._normalizer = NormalizeService()
        # Collected during fetch: canonical -> {chemistries, products, raw_names, bus}
        self._company_map: dict[str, dict] = {}
        # Chemistry taxonomy cache
        self._families: dict[str, MarketChemistryFamily] = {}
        self._molecules: dict[str, MarketChemistryMolecule] = {}
        # Molecule search list (loaded from DB)
        self._search_molecules: list[tuple[str, str]] = []  # (common_name, family_name)

    async def _load_chemistry_taxonomy(self):
        """Load chemistry families and molecules into memory for matching.
        Also builds the search list — every molecule gets searched."""
        from sqlalchemy.orm import selectinload

        families = await self.db.execute(
            select(MarketChemistryFamily).options(
                selectinload(MarketChemistryFamily.molecules)
            )
        )
        for fam in families.scalars().all():
            self._families[fam.name.lower()] = fam
            for mol in fam.molecules:
                self._molecules[mol.cas_number] = mol
                # Use first common name as search term
                if mol.common_names and mol.common_names[0]:
                    search_name = mol.common_names[0].lower()
                    self._molecules[search_name] = mol
                    self._search_molecules.append((search_name, fam.name))

        logger.info(
            "Loaded %d families, %d molecules, %d search terms",
            len(self._families), len(self._molecules), len(self._search_molecules),
        )

    async def fetch(self) -> list[dict[str, Any]]:
        """Fetch products from OpenFDA for ALL molecules in our taxonomy.
        Every molecule is searched since pharma grade works across all BUs."""

        await self._load_chemistry_taxonomy()
        all_rows = []
        searched = set()  # avoid duplicate searches for same molecule name

        async with httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            headers={"User-Agent": "ARECHS-MarketMap/1.0"},
        ) as client:
            for molecule_name, family_name in self._search_molecules:
                if molecule_name in searched:
                    continue
                searched.add(molecule_name)

                molecule_bus = self._infer_bus_for_molecule(family_name)

                # Build search terms: original name + FDA alternate names
                search_terms = [molecule_name]
                alt_names = FDA_ALTERNATE_NAMES.get(molecule_name.lower(), [])
                for alt in alt_names:
                    alt_lower = alt.lower()
                    if alt_lower not in searched:
                        search_terms.append(alt)
                        searched.add(alt_lower)

                total_ndc = 0
                total_drugsfda = 0
                total_labels = 0
                for search_term in search_terms:
                    # NDC search
                    ndc_rows = await self._search_ndc(client, search_term)
                    for row in ndc_rows:
                        row["_bus"] = molecule_bus
                        row["_molecule"] = molecule_name
                        row["_family"] = family_name
                    all_rows.extend(ndc_rows)
                    total_ndc += len(ndc_rows)

                    # Drugs@FDA search
                    drugsfda_rows = await self._search_drugsfda(client, search_term)
                    for row in drugsfda_rows:
                        row["_bus"] = molecule_bus
                        row["_molecule"] = molecule_name
                        row["_family"] = family_name
                    all_rows.extend(drugsfda_rows)
                    total_drugsfda += len(drugsfda_rows)

                    # Labels search (richest HPC data — sunscreens, anti-dandruff, etc.)
                    label_rows = await self._search_labels(client, search_term)
                    for row in label_rows:
                        row["_bus"] = molecule_bus
                        row["_molecule"] = molecule_name
                        row["_family"] = family_name
                    all_rows.extend(label_rows)
                    total_labels += len(label_rows)

                logger.info(
                    "Searched [%s] (%s) with %d terms: %d NDC + %d DrugsFDA + %d Labels",
                    molecule_name, family_name, len(search_terms),
                    total_ndc, total_drugsfda, total_labels,
                )

        logger.info("OpenFDA: fetched %d total product rows for %d molecules", len(all_rows), len(searched))
        return all_rows

    def _infer_bus_for_molecule(self, family_name: str) -> list[str]:
        """Determine which BUs a molecule family could serve.
        This is a BROAD tag — refined later by _infer_bus_from_products."""
        family_lower = family_name.lower()
        bus = ["pharma"]  # All molecules are at least pharma-relevant

        if any(kw in family_lower for kw in ["uv filter", "preservat", "anti-dandruff", "polyquat"]):
            bus.append("hpc")
        if any(kw in family_lower for kw in ["fragrance"]):
            bus.append("ff")

        return bus

    def _infer_bus_from_products(self, company_data: dict) -> list[str]:
        """Infer BU tags from actual product context — dosage forms, marketing categories,
        and chemistry families. This is smarter than just molecule family matching.

        Logic from MPS + chemrep-finder patterns:
        - Tablets/capsules/injections = PHARMA
        - Cream/lotion/sunscreen/shampoo/soap = HPC
        - Flavor/fragrance/essential oil = F&F
        - OTC monograph sunscreens with UV filters = HPC
        - If a company ONLY makes tablets, it's pharma-only, not HPC/FF
        """
        bus = set()
        dosage_forms = company_data.get("dosage_forms", set())
        chemistries = company_data.get("chemistries", set())

        # PHARMA indicators (dosage forms)
        pharma_forms = {"tablet", "capsule", "injection", "solution", "suspension",
                       "suppository", "powder", "syrup", "patch", "aerosol"}
        if dosage_forms & pharma_forms:
            bus.add("pharma")

        # HPC indicators (dosage forms + chemistry)
        hpc_forms = {"cream", "lotion", "gel", "ointment", "shampoo", "soap",
                    "stick", "spray", "mousse", "conditioner", "serum"}
        if dosage_forms & hpc_forms:
            bus.add("hpc")

        # Check chemistry families for BU hints
        for mol_name, fam_name in chemistries:
            fam_lower = fam_name.lower()
            if "uv filter" in fam_lower or "anti-dandruff" in fam_lower or "preservat" in fam_lower or "polyquat" in fam_lower:
                bus.add("hpc")
            if "fragrance" in fam_lower:
                bus.add("ff")

        # Methyl salicylate / benzyl salicylate in a cream/lotion = HPC
        # Methyl salicylate in a tablet = pharma
        mol_names = {m.lower() for m, _ in chemistries}
        if {"methyl salicylate", "benzyl salicylate"} & mol_names:
            if dosage_forms & hpc_forms:
                bus.add("hpc")
            bus.add("ff")  # salicylates used in F&F

        # Default: if no dosage form context, use chemistry family as hint
        if not bus:
            for mol_name, fam_name in chemistries:
                bus.update(self._infer_bus_for_molecule(fam_name))

        # Always include pharma as minimum (FDA = pharma regulatory data)
        bus.add("pharma")

        return sorted(bus)

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Group raw rows by canonical company name, then create ONE candidate per company.
        This is the key dedup step — MPS pattern."""

        # Group by canonical name
        for row in raw_rows:
            raw_name = row.get("labeler_name") or row.get("sponsor_name") or ""
            if not raw_name.strip():
                continue

            canonical = self._normalizer.normalize_company_name(raw_name)  # UPPER for dedup key
            display_name = self._normalizer.normalize_company_name_display(raw_name)  # Title-case for display
            if not canonical or len(canonical) < 2:
                continue

            if canonical not in self._company_map:
                self._company_map[canonical] = {
                    "display_name": display_name,
                    "raw_names": set(),
                    "chemistries": set(),  # (molecule_name, family_name)
                    "bus": set(),
                    "products": [],
                    "product_count": 0,
                    "dosage_forms": set(),
                    "marketing_categories": set(),
                }

            entry = self._company_map[canonical]
            entry["raw_names"].add(raw_name.strip())
            entry["chemistries"].add((row.get("_molecule", ""), row.get("_family", "")))
            for bu in row.get("_bus", ["pharma"]):
                entry["bus"].add(bu)
            entry["product_count"] += 1
            # Collect dosage forms and marketing categories for BU inference
            dosage = row.get("dosage_form", "")
            if dosage:
                entry["dosage_forms"].add(dosage.lower())
            mkt_cat = row.get("marketing_category", row.get("marketing_status", ""))
            if mkt_cat:
                entry["marketing_categories"].add(mkt_cat.lower())
            # Keep first 5 products as sample
            if len(entry["products"]) < 5:
                entry["products"].append({
                    "ndc": row.get("product_ndc", ""),
                    "brand": row.get("brand_name", ""),
                    "molecule": row.get("_molecule", ""),
                })

        logger.info(
            "OpenFDA: %d raw rows -> %d unique canonical companies",
            len(raw_rows), len(self._company_map),
        )

        # Create ONE candidate per canonical company
        candidates = []
        for canonical, data in self._company_map.items():
            # Infer BU from product context (dosage forms + marketing categories + chemistry)
            inferred_bus = self._infer_bus_from_products(data)

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=data["display_name"],  # Store title-case display name
                raw_country="United States",
                raw_payload={
                    "canonical": canonical,
                    "display_name": data["display_name"],
                    "raw_names": list(data["raw_names"]),
                    "bus": inferred_bus,
                    "chemistries": [
                        {"molecule": m, "family": f}
                        for m, f in data["chemistries"]
                    ],
                    "product_count": data["product_count"],
                    "dosage_forms": list(data["dosage_forms"]),
                    "marketing_categories": list(data["marketing_categories"]),
                    "sample_products": data["products"],
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to companies with chemistry edges and BU tags.
        Uses canonical name matching — no duplicates."""

        await self._load_chemistry_taxonomy()

        for candidate in candidates:
            payload = candidate.raw_payload or {}
            canonical = payload.get("canonical", "")
            display_name = payload.get("display_name", candidate.raw_name or "")
            if not canonical:
                continue

            bus = payload.get("bus", ["pharma"])
            chemistries = payload.get("chemistries", [])

            # Find existing company by display name (title-case)
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == display_name
                ).limit(1)
            )
            company = result.scalar_one_or_none()

            country_iso = self._normalizer.country_to_iso3("United States")
            tier = self._normalizer.classify_tier(country_iso)

            if company:
                # Update existing: merge BU tags
                existing_verticals = set(company.verticals or [])
                existing_verticals.update(bus)
                company.verticals = list(existing_verticals)
                if not company.tier:
                    company.tier = tier
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_canonical"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                # Create new company with proper data
                raw_names = payload.get("raw_names", [display_name])
                company = MarketCompany(
                    name=display_name,
                    name_aliases=raw_names if len(raw_names) > 1 else None,
                    country=country_iso,
                    verticals=bus,
                    company_type="manufacturer",
                    tier=tier,
                )
                self.db.add(company)
                await self.db.flush()
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "new_entity"
                candidate.resolution_score = 100

            # Create a default facility (FDA = US-based)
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
                    name=f"{display_name} (US)",
                    country=country_iso,
                    facility_type="manufacturing",
                )
                self.db.add(facility)
                await self.db.flush()

            candidate.resolved_facility_id = facility.id

            # Create chemistry edges for each molecule this company uses
            for chem in chemistries:
                mol_name = chem.get("molecule", "").lower()
                fam_name = chem.get("family", "").lower()

                molecule = self._molecules.get(mol_name)
                family = self._families.get(fam_name)

                if not family:
                    continue

                # Check if edge already exists
                edge_q = select(MarketChemistryEdge).where(
                    MarketChemistryEdge.facility_id == facility.id,
                    MarketChemistryEdge.family_id == family.id,
                )
                if molecule:
                    edge_q = edge_q.where(
                        MarketChemistryEdge.molecule_id == molecule.id
                    )
                existing_edge = (await self.db.execute(edge_q.limit(1))).scalar_one_or_none()

                if not existing_edge:
                    edge = MarketChemistryEdge(
                        facility_id=facility.id,
                        molecule_id=molecule.id if molecule else None,
                        family_id=family.id,
                        confidence="confirmed",  # FDA registration = confirmed
                        usage_context="active_ingredient",
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    # Add evidence
                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type="regulator_label",
                        source_id=f"openfda:{mol_name}",
                        source_url="https://api.fda.gov/drug/ndc.json",
                        excerpt=f"FDA-registered product containing {mol_name}",
                        extractor_version="openfda_v2",
                    )
                    self.db.add(evidence)

        await self.db.flush()

    # ------------------------------------------------------------------
    # API query methods
    # ------------------------------------------------------------------
    async def _search_ndc(self, client, molecule, max_results=500):
        search = f'active_ingredients.name:"{molecule.upper()}"'
        rows = await self._paginate(client, OPENFDA_NDC_URL, search, max_results)
        for row in rows:
            row["_source"] = "ndc"
            if "labeler_name" not in row:
                mfg = row.get("openfda", {}).get("manufacturer_name", [""])
                row["labeler_name"] = mfg[0] if mfg else ""
        logger.info("OpenFDA NDC [%s]: %d products", molecule, len(rows))
        return rows

    async def _search_drugsfda(self, client, molecule, max_results=200):
        search = f'products.active_ingredients.name:"{molecule}"'
        rows = await self._paginate(client, OPENFDA_DRUGSFDA_URL, search, max_results)
        result = []
        for row in rows:
            sponsor = row.get("sponsor_name", "")
            for prod in row.get("products", [{}]):
                flat = {
                    "_source": "drugsfda",
                    "labeler_name": sponsor,
                    "brand_name": prod.get("brand_name", ""),
                    "dosage_form": prod.get("dosage_form", ""),
                    "active_ingredients": prod.get("active_ingredients", []),
                }
                result.append(flat)
        logger.info("OpenFDA Drugs@FDA [%s]: %d products", molecule, len(result))
        return result

    async def _search_labels(self, client, molecule, max_results=300):
        """Search OpenFDA Drug Labels for products containing a given substance.
        Labels use openfda.substance_name and return openfda.manufacturer_name.
        This is the richest source for HPC products (sunscreens, anti-dandruff, etc.)."""
        search = f'openfda.substance_name:"{molecule.upper()}"'
        rows = await self._paginate(client, OPENFDA_LABEL_URL, search, max_results)
        result = []
        for row in rows:
            openfda = row.get("openfda", {})
            mfg_names = openfda.get("manufacturer_name", [])
            substance_names = openfda.get("substance_name", [])
            dosage_forms = openfda.get("dosage_form", [])
            routes = openfda.get("route", [])
            product_type = openfda.get("product_type", [""])[0] if openfda.get("product_type") else ""

            for mfg in mfg_names:
                if not mfg or len(mfg.strip()) < 2:
                    continue
                flat = {
                    "_source": "label",
                    "labeler_name": mfg.strip(),
                    "dosage_form": ", ".join(dosage_forms).lower() if dosage_forms else "",
                    "marketing_category": product_type.lower() if product_type else "",
                    "active_ingredients": [{"name": s} for s in substance_names],
                    "route": ", ".join(routes) if routes else "",
                }
                result.append(flat)

        logger.info("OpenFDA Labels [%s]: %d products", molecule, len(result))
        return result

    async def _paginate(self, client, url, search, max_results):
        all_results = []
        skip = 0
        while skip < min(max_results, OPENFDA_MAX_SKIP):
            limit = min(OPENFDA_MAX_LIMIT, max_results - len(all_results))
            if limit <= 0:
                break
            await asyncio.sleep(REQUEST_DELAY)
            try:
                resp = await client.get(
                    url, params={"search": search, "limit": limit, "skip": skip}
                )
                if resp.status_code == 404:
                    break
                resp.raise_for_status()
                data = resp.json()
                results = data.get("results", [])
                if not results:
                    break
                all_results.extend(results)
                total = data.get("meta", {}).get("results", {}).get("total", 0)
                if len(all_results) >= total:
                    break
                skip += OPENFDA_MAX_LIMIT
            except Exception as exc:
                logger.warning("OpenFDA request failed at skip=%d: %s", skip, exc)
                break
        return all_results
