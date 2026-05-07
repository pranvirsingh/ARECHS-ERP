"""Chemistry extraction service for market map.

Parses regulator labels / NDC data to find which facilities use which
chemistries. Creates market_chemistry_edge + market_evidence rows.

Phase 1 scope (regulator labels only):
- OpenFDA NDC active ingredients -> CAS/molecule match -> confirmed edge
- OpenFDA label substance_name -> CAS/molecule match -> confirmed edge
- EMA Article 57 active substance -> family match -> confirmed edge

Confidence levels:
- confirmed: direct regulator label (DailyMed SPL, NDC, EMA Art.57)
- probable: job posting or trade press mention
- possible: vertical-only inference
"""

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.market.models import (
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketEvidence,
    MarketFacility,
)

logger = logging.getLogger(__name__)

# Version tag for evidence provenance tracking
EXTRACTOR_VERSION = "1.0.0"


class ChemistryExtractionService:
    """Extract chemistry usage signals from regulator data and create edges."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self._families: dict[str, MarketChemistryFamily] | None = None
        self._molecules: dict[str, MarketChemistryMolecule] | None = None
        self._molecule_name_index: dict[str, MarketChemistryMolecule] | None = None

    async def _load_taxonomy(self) -> None:
        """Load chemistry taxonomy into memory for fast lookup."""
        if self._families is not None:
            return

        result = await self.db.execute(
            select(MarketChemistryFamily)
            .options(selectinload(MarketChemistryFamily.molecules))
        )
        families = list(result.scalars().all())

        self._families = {}
        self._molecules = {}
        self._molecule_name_index = {}

        for fam in families:
            self._families[fam.name.lower()] = fam
            for mol in fam.molecules:
                if mol.cas_number:
                    self._molecules[mol.cas_number] = mol
                # Index by common names
                if mol.common_names:
                    for cn in mol.common_names:
                        self._molecule_name_index[cn.lower()] = mol
                if mol.iupac_name:
                    self._molecule_name_index[mol.iupac_name.lower()] = mol

    def _match_molecule(self, substance_name: str) -> MarketChemistryMolecule | None:
        """Match a substance name to a molecule in our taxonomy.

        Tries:
        1. CAS number direct match (if substance looks like a CAS)
        2. Exact common name match
        3. Substring match in common names
        """
        if not substance_name or not self._molecules:
            return None

        cleaned = substance_name.strip().lower()

        # CAS number pattern: digits-digits-digits
        cas_match = re.match(r"^(\d{2,7}-\d{2}-\d)$", cleaned)
        if cas_match:
            return self._molecules.get(cas_match.group(1))

        # Exact name match
        mol = self._molecule_name_index.get(cleaned)
        if mol:
            return mol

        # Substring match (e.g. "aspirin" in "aspirin (acetylsalicylic acid)")
        for name, mol in self._molecule_name_index.items():
            if name in cleaned or cleaned in name:
                return mol

        return None

    def _match_family(self, substance_name: str) -> MarketChemistryFamily | None:
        """Match a substance name to a chemistry family.

        Falls back to family-level when no molecule match is found.
        """
        if not substance_name or not self._families:
            return None

        cleaned = substance_name.strip().lower()

        # Direct family name match
        for fam_name, fam in self._families.items():
            if fam_name in cleaned or cleaned in fam_name:
                return fam

        # Check if substance matches any molecule, return its family
        mol = self._match_molecule(substance_name)
        if mol and mol.family_id:
            for fam in self._families.values():
                if fam.id == mol.family_id:
                    return fam

        return None

    async def extract_from_ndc_record(
        self,
        facility_id: uuid.UUID,
        ndc_record: dict,
        source_type: str = "regulator_label",
    ) -> list[MarketChemistryEdge]:
        """Extract chemistry edges from an OpenFDA NDC record.

        Args:
            facility_id: The facility to attach edges to
            ndc_record: Raw NDC record with active_ingredients list
            source_type: Evidence source type

        Returns:
            List of created/updated chemistry edges
        """
        await self._load_taxonomy()
        edges = []

        active_ingredients = ndc_record.get("active_ingredients", [])
        for ai in active_ingredients:
            name = ai.get("name", "")
            if not name:
                continue

            mol = self._match_molecule(name)
            fam = None
            if mol:
                # Find family from molecule
                for f in (self._families or {}).values():
                    if f.id == mol.family_id:
                        fam = f
                        break
            else:
                fam = self._match_family(name)

            if not fam:
                continue  # Not one of our chemistries

            edge = await self._upsert_edge(
                facility_id=facility_id,
                molecule=mol,
                family=fam,
                confidence="confirmed",
                usage_context=self._infer_usage_context(ndc_record),
            )

            # Create evidence
            ndc_code = ndc_record.get("product_ndc", "")
            await self._create_evidence(
                edge=edge,
                source_type=source_type,
                source_id=ndc_code,
                source_url=f"https://dailymed.nlm.nih.gov/dailymed/search.cfm?labeltype=all&query={ndc_code}" if ndc_code else None,
                excerpt=f"Active ingredient: {name} ({ai.get('strength', '')})",
            )
            edges.append(edge)

        return edges

    async def extract_from_label_record(
        self,
        facility_id: uuid.UUID,
        label_record: dict,
    ) -> list[MarketChemistryEdge]:
        """Extract chemistry edges from an OpenFDA drug label record.

        Args:
            facility_id: The facility to attach edges to
            label_record: Raw OpenFDA label record

        Returns:
            List of created/updated chemistry edges
        """
        await self._load_taxonomy()
        edges = []

        openfda = label_record.get("openfda", {})
        substances = openfda.get("substance_name", [])

        for substance in substances:
            mol = self._match_molecule(substance)
            fam = None
            if mol:
                for f in (self._families or {}).values():
                    if f.id == mol.family_id:
                        fam = f
                        break
            else:
                fam = self._match_family(substance)

            if not fam:
                continue

            edge = await self._upsert_edge(
                facility_id=facility_id,
                molecule=mol,
                family=fam,
                confidence="confirmed",
                usage_context=self._infer_usage_context_from_label(label_record),
            )

            spl_id = label_record.get("id", "")
            await self._create_evidence(
                edge=edge,
                source_type="regulator_label",
                source_id=spl_id,
                source_url=f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={label_record.get('set_id', '')}" if label_record.get("set_id") else None,
                excerpt=f"Substance: {substance}",
            )
            edges.append(edge)

        return edges

    async def extract_from_ema_record(
        self,
        facility_id: uuid.UUID,
        ema_record: dict,
    ) -> list[MarketChemistryEdge]:
        """Extract chemistry edges from an EMA Article 57 record.

        Args:
            facility_id: The facility to attach edges to
            ema_record: Dict with active_substance, product_name, mah_name

        Returns:
            List of created/updated chemistry edges
        """
        await self._load_taxonomy()
        edges = []

        substance = ema_record.get("active_substance", "")
        if not substance:
            return edges

        # EMA may list multiple substances separated by /
        for sub in substance.split("/"):
            sub = sub.strip()
            if not sub:
                continue

            mol = self._match_molecule(sub)
            fam = None
            if mol:
                for f in (self._families or {}).values():
                    if f.id == mol.family_id:
                        fam = f
                        break
            else:
                fam = self._match_family(sub)

            if not fam:
                continue

            edge = await self._upsert_edge(
                facility_id=facility_id,
                molecule=mol,
                family=fam,
                confidence="confirmed",
                usage_context="active_ingredient",
            )

            product_name = ema_record.get("product_name", "")
            await self._create_evidence(
                edge=edge,
                source_type="regulator_label",
                source_id=f"ema_{product_name}",
                source_url="https://www.ema.europa.eu/en/medicines",
                excerpt=f"EMA Art.57: {product_name} contains {sub}",
            )
            edges.append(edge)

        return edges

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    async def _upsert_edge(
        self,
        facility_id: uuid.UUID,
        molecule: MarketChemistryMolecule | None,
        family: MarketChemistryFamily,
        confidence: str,
        usage_context: str | None,
    ) -> MarketChemistryEdge:
        """Find or create a chemistry edge."""
        query = select(MarketChemistryEdge).where(
            MarketChemistryEdge.facility_id == facility_id,
            MarketChemistryEdge.family_id == family.id,
        )
        if molecule:
            query = query.where(MarketChemistryEdge.molecule_id == molecule.id)

        result = await self.db.execute(query.limit(1))
        edge = result.scalar_one_or_none()

        now = datetime.now(timezone.utc)

        if edge:
            # Upgrade confidence if new evidence is stronger
            confidence_rank = {"possible": 0, "probable": 1, "confirmed": 2}
            if confidence_rank.get(confidence, 0) > confidence_rank.get(edge.confidence, 0):
                edge.confidence = confidence
            edge.last_confirmed_at = now
        else:
            edge = MarketChemistryEdge(
                facility_id=facility_id,
                molecule_id=molecule.id if molecule else None,
                family_id=family.id,
                confidence=confidence,
                usage_context=usage_context,
                first_seen_at=now,
                last_confirmed_at=now,
            )
            self.db.add(edge)
            await self.db.flush()

        return edge

    async def _create_evidence(
        self,
        edge: MarketChemistryEdge,
        source_type: str,
        source_id: str | None,
        source_url: str | None,
        excerpt: str | None,
    ) -> MarketEvidence:
        """Create an evidence record for a chemistry edge.

        Skips if evidence with same source_id already exists for this edge.
        """
        if source_id:
            existing_result = await self.db.execute(
                select(MarketEvidence).where(
                    MarketEvidence.chemistry_edge_id == edge.id,
                    MarketEvidence.source_id == source_id,
                ).limit(1)
            )
            existing_row = existing_result.scalar_one_or_none()
            if existing_row:
                return existing_row

        evidence = MarketEvidence(
            chemistry_edge_id=edge.id,
            source_type=source_type,
            source_id=source_id,
            source_url=source_url,
            excerpt=excerpt,
            extracted_at=datetime.now(timezone.utc),
            extractor_version=EXTRACTOR_VERSION,
        )
        self.db.add(evidence)
        await self.db.flush()
        return evidence

    @staticmethod
    def _infer_usage_context(ndc_record: dict) -> str | None:
        """Infer usage context from NDC product data."""
        product_type = (ndc_record.get("product_type", "") or "").lower()
        route = ""
        route_val = ndc_record.get("route", [])
        if isinstance(route_val, list):
            route = " ".join(route_val).lower()
        elif isinstance(route_val, str):
            route = route_val.lower()

        if "sunscreen" in product_type or "topical" in route:
            return "uv_filter"
        if "oral" in route:
            return "active_ingredient"
        if "topical" in route:
            return "active_ingredient"
        return "active_ingredient"

    @staticmethod
    def _infer_usage_context_from_label(label_record: dict) -> str | None:
        """Infer usage context from label data."""
        openfda = label_record.get("openfda", {})
        product_types = openfda.get("product_type", [])
        routes = openfda.get("route", [])

        pt_str = " ".join(product_types).lower()
        route_str = " ".join(routes).lower()

        if "sunscreen" in pt_str:
            return "uv_filter"
        if "cosmetic" in pt_str:
            return "fragrance"
        return "active_ingredient"
