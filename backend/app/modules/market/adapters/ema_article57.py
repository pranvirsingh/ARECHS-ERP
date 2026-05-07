"""EMA Article 57 Database adapter.

Downloads the EMA's public XLSX file of all EEA-authorized medicines,
filters for our target chemistries, and stages market_candidate rows.

Source: https://www.ema.europa.eu/en/documents/report/medicines-output-medicines-report_en.xlsx
Backup: https://www.ema.europa.eu/sites/default/files/Medicines_output_authorised_2.xlsx

Ported from chemrep-finder/eu_ema_extractor.py, rewritten for async + ARECHS.

Note: openpyxl is required for XLSX parsing. Add to requirements.txt if missing.
"""

import io
import logging
import re
from typing import Any

import httpx

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.models import MarketCandidate, MarketCompany
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)

EMA_XLSX_URL = "https://www.ema.europa.eu/en/documents/other/article-57-product-data_en.xlsx"
EMA_XLSX_BACKUP_URLS = [
    "https://www.ema.europa.eu/system/files/documents/other/article-57-product-data-en_0.xlsx",
    "https://www.ema.europa.eu/sites/default/files/Medicines_output_authorised_2.xlsx",
]

# Target ingredients loaded dynamically from DB at runtime.
# Fallback static list covers the basics if DB is unavailable.
_FALLBACK_INGREDIENTS = [
    "aspirin", "acetylsalicylic acid", "salicylic acid", "methyl salicylate",
    "octisalate", "octyl salicylate", "ethylhexyl salicylate", "homosalate",
    "sodium salicylate", "benzyl salicylate", "hexyl salicylate",
    "octocrylene", "oxybenzone", "benzophenone", "avobenzone",
    "octinoxate", "ethylhexyl methoxycinnamate", "ensulizole",
    "benzyl alcohol", "phenoxyethanol",
    "guaifenesin", "guaiphenesin", "lidocaine",
    "zinc pyrithione", "pyrithione zinc", "piroctone olamine", "climbazole",
    "alpha tocopherol", "tocopheryl acetate", "retinol", "vitamin a palmitate",
    "acetic acid", "sodium acetate", "zinc acetate", "calcium acetate",
    "salicylamide", "aminosalicylic acid", "sulfasalazine", "diflunisal",
    "bismuth subsalicylate", "phenyl salicylate",
]


class EMAArticle57Adapter(BaseAdapter):
    """Adapter for EMA Article 57 public medicines database."""

    source_type = "ema_article57"

    def __init__(self, db, ingredients: list[str] | None = None):
        super().__init__(db)
        self._custom_ingredients = ingredients
        self.ingredients: list[str] = []

    async def _load_ingredients_from_db(self):
        """Load all molecule common names from DB for comprehensive filtering."""
        from sqlalchemy import select
        from app.modules.market.models import MarketChemistryMolecule

        result = await self.db.execute(select(MarketChemistryMolecule))
        names = set()
        for mol in result.scalars().all():
            if mol.common_names:
                for name in mol.common_names:
                    names.add(name.lower())
        # Add FDA alternate names too
        from app.modules.market.adapters.openfda import FDA_ALTERNATE_NAMES
        for alts in FDA_ALTERNATE_NAMES.values():
            for alt in alts:
                names.add(alt.lower())

        self.ingredients = list(names) if names else _FALLBACK_INGREDIENTS
        logger.info("EMA Art.57: loaded %d ingredient search terms from DB", len(self.ingredients))

    async def fetch(self) -> list[dict[str, Any]]:
        """Download and parse the EMA Article 57 XLSX, filtering for target ingredients."""
        if self._custom_ingredients:
            self.ingredients = self._custom_ingredients
        else:
            await self._load_ingredients_from_db()

        xlsx_bytes = await self._download_xlsx()
        if not xlsx_bytes:
            return []

        rows = self._parse_xlsx(xlsx_bytes)
        logger.info(
            "EMA Art.57: parsed %d rows matching target ingredients (from full file)",
            len(rows),
        )
        return rows

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Stage EMA rows, deduplicating by MAH name + product name."""
        candidates = []
        seen: set[str] = set()

        for row in raw_rows:
            mah = row.get("mah_name", "")
            product = row.get("product_name", "")
            dedup_key = f"{mah}:{product}"

            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            # EMA data covers EU/EEA -- try to extract country from MAH
            country = row.get("country", "")

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=mah,
                raw_address=None,
                raw_country=country or None,
                raw_payload=row,
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve EMA candidates to companies with facilities, licenses, and chemistry edges."""
        from sqlalchemy import select
        from app.modules.market.models import (
            MarketFacility, MarketChemistryEdge, MarketChemistryMolecule,
            MarketChemistryFamily, MarketEvidence,
        )

        # Load chemistry taxonomy for matching
        families_by_name = {}
        result = await self.db.execute(select(MarketChemistryFamily))
        for fam in result.scalars().all():
            families_by_name[fam.name.lower()] = fam

        molecules_by_name = {}
        result = await self.db.execute(select(MarketChemistryMolecule))
        for mol in result.scalars().all():
            if mol.common_names:
                for name in mol.common_names:
                    molecules_by_name[name.lower()] = mol

        for candidate in candidates:
            if not candidate.raw_name:
                continue

            payload = candidate.raw_payload or {}
            display_name = NormalizeService.normalize_company_name_display(candidate.raw_name)
            country_iso = NormalizeService.country_to_iso3(candidate.raw_country)

            # Find or create company
            query = select(MarketCompany).where(MarketCompany.name == display_name)
            if country_iso:
                query = query.where(MarketCompany.country == country_iso)
            result = await self.db.execute(query.limit(1))
            company = result.scalar_one_or_none()

            if not company:
                result = await self.db.execute(
                    select(MarketCompany).where(MarketCompany.name == display_name).limit(1)
                )
                company = result.scalar_one_or_none()

            if company:
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_name"
                candidate.resolution_score = 100
                self._rows_updated += 1
                verticals = company.verticals or []
                if "pharma" not in verticals:
                    verticals.append("pharma")
                    company.verticals = verticals
            else:
                company = MarketCompany(
                    name=display_name,
                    name_aliases=[candidate.raw_name] if candidate.raw_name != display_name else None,
                    country=country_iso,
                    verticals=["pharma"],
                    company_type="manufacturer",
                    tier=NormalizeService.classify_tier(country_iso),
                )
                self.db.add(company)
                await self.db.flush()
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "new_entity"
                candidate.resolution_score = 100

            # ALWAYS create a facility — use country even if no address
            fac_result = await self.db.execute(
                select(MarketFacility).where(
                    MarketFacility.company_id == company.id,
                    MarketFacility.country == (country_iso or company.country),
                ).limit(1)
            )
            facility = fac_result.scalar_one_or_none()
            if not facility:
                facility = MarketFacility(
                    company_id=company.id,
                    name=f"{display_name} ({country_iso or 'EU'})",
                    country=country_iso or company.country,
                    facility_type="manufacturing",
                )
                self.db.add(facility)
                await self.db.flush()

            candidate.resolved_facility_id = facility.id

            # Create EMA license
            await self._create_license(
                facility=facility,
                license_type="ema_article57",
                license_number=payload.get("procedure_number"),
                regulator_url="https://www.ema.europa.eu/en/medicines",
                raw_payload=payload,
                status=self._map_status(payload.get("authorisation_status", "Authorised")),
            )

            # Create chemistry edges from active_substance
            active_substance = payload.get("active_substance", "")
            if active_substance:
                # EMA uses "/" to separate multiple substances
                substances = [s.strip().lower() for s in re.split(r'[/;,]', active_substance)]
                for sub in substances:
                    if not sub or len(sub) < 3:
                        continue
                    # Try to match to our molecules
                    matched_mol = molecules_by_name.get(sub)
                    matched_fam = None
                    if matched_mol:
                        # Find family
                        for fname, fobj in families_by_name.items():
                            if matched_mol.family_id == fobj.id:
                                matched_fam = fobj
                                break
                    else:
                        # Try partial match against our ingredient list
                        for mol_name, mol_obj in molecules_by_name.items():
                            if mol_name in sub or sub in mol_name:
                                matched_mol = mol_obj
                                for fname, fobj in families_by_name.items():
                                    if matched_mol.family_id == fobj.id:
                                        matched_fam = fobj
                                        break
                                break

                    if not matched_fam:
                        continue

                    # Check if edge exists
                    edge_q = select(MarketChemistryEdge).where(
                        MarketChemistryEdge.facility_id == facility.id,
                        MarketChemistryEdge.family_id == matched_fam.id,
                    )
                    if matched_mol:
                        edge_q = edge_q.where(MarketChemistryEdge.molecule_id == matched_mol.id)
                    existing = (await self.db.execute(edge_q.limit(1))).scalar_one_or_none()

                    if not existing:
                        edge = MarketChemistryEdge(
                            facility_id=facility.id,
                            molecule_id=matched_mol.id if matched_mol else None,
                            family_id=matched_fam.id,
                            confidence="confirmed",
                            usage_context="active_ingredient",
                        )
                        self.db.add(edge)
                        await self.db.flush()

                        evidence = MarketEvidence(
                            chemistry_edge_id=edge.id,
                            source_type="regulator_label",
                            source_id=f"ema:{payload.get('procedure_number', 'unknown')}",
                            source_url="https://www.ema.europa.eu/en/medicines",
                            excerpt=f"EMA authorised medicine containing {sub}",
                            extractor_version="ema_v2",
                        )
                        self.db.add(evidence)

        await self.db.flush()

    # ------------------------------------------------------------------
    # Download helpers
    # ------------------------------------------------------------------
    async def _download_xlsx(self) -> bytes | None:
        """Download the EMA Article 57 XLSX file."""
        urls = [EMA_XLSX_URL] + EMA_XLSX_BACKUP_URLS

        for url in urls:
            try:
                logger.info("EMA Art.57: downloading from %s", url)
                async with httpx.AsyncClient(
                    timeout=120.0,
                    follow_redirects=True,
                    headers={"User-Agent": "ARECHS-MarketMap/1.0 (Pharmaceutical Research)"},
                ) as client:
                    resp = await client.get(url)
                    resp.raise_for_status()

                    content_type = resp.headers.get("content-type", "")
                    # Accept XLSX, generic octet-stream, or anything that worked
                    if resp.status_code == 200 and len(resp.content) > 10000:
                        logger.info("EMA Art.57: downloaded %d bytes", len(resp.content))
                        return resp.content

            except Exception as exc:
                logger.warning("EMA Art.57 download failed from %s: %s", url, exc)
                continue

        logger.error("EMA Art.57: all download URLs failed")
        return None

    def _parse_xlsx(self, xlsx_bytes: bytes) -> list[dict[str, Any]]:
        """Parse the EMA XLSX file, filtering for target ingredients.

        The EMA file has metadata rows at the top. The actual header
        row varies (typically row 8 or 9). We detect it by looking
        for a row containing expected column names.
        """
        try:
            import openpyxl
        except ImportError:
            logger.error(
                "openpyxl not installed. Install with: pip install openpyxl"
            )
            return []

        try:
            wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
            ws = wb.active
            if ws is None:
                logger.error("EMA Art.57: no active worksheet found")
                return []
        except Exception as exc:
            logger.error("EMA Art.57: failed to parse XLSX: %s", exc)
            return []

        # Read all rows
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return []

        # Find header row (contains "Active substance" or similar)
        header_idx = None
        for i, row in enumerate(all_rows):
            row_strs = [str(c).lower() if c else "" for c in row]
            joined = " ".join(row_strs)
            if "active substance" in joined or "substance" in joined:
                header_idx = i
                break

        if header_idx is None:
            # Fallback: assume row 8 (0-indexed)
            header_idx = min(8, len(all_rows) - 1)

        headers = [str(c).strip() if c else f"col_{j}" for j, c in enumerate(all_rows[header_idx])]

        # Find relevant column indices
        col_map = self._detect_columns(headers)

        # Build ingredient regex
        pattern = re.compile(
            "|".join(re.escape(ing) for ing in self.ingredients),
            re.IGNORECASE,
        )

        rows = []
        data_rows = all_rows[header_idx + 1:]

        for row_values in data_rows:
            if not row_values or all(v is None for v in row_values):
                continue

            # Check active substance column for target ingredients
            substance_idx = col_map.get("active_substance")
            if substance_idx is not None:
                substance = str(row_values[substance_idx] or "")
                if not pattern.search(substance):
                    continue
            else:
                # No substance column found, include all (but this shouldn't happen)
                substance = ""

            # Build row dict
            row_dict: dict[str, Any] = {}
            for key, idx in col_map.items():
                if idx < len(row_values):
                    val = row_values[idx]
                    row_dict[key] = str(val).strip() if val is not None else None

            # Ensure key fields exist
            if not row_dict.get("mah_name"):
                continue

            rows.append(row_dict)

        return rows

    @staticmethod
    def _detect_columns(headers: list[str]) -> dict[str, int]:
        """Map known EMA column names to indices."""
        col_map: dict[str, int] = {}

        for i, h in enumerate(headers):
            hl = h.lower()

            if "active substance" in hl or "active_substance" in hl:
                col_map["active_substance"] = i
            elif "medicine name" in hl or "product name" in hl or h.lower() == "name":
                col_map["product_name"] = i
            elif "authorisation holder" in hl or "mah" in hl or "holder" in hl:
                col_map["mah_name"] = i
            elif "country" in hl or "member state" in hl:
                col_map["country"] = i
            elif "pharmaceutical form" in hl or "dosage form" in hl:
                col_map["pharmaceutical_form"] = i
            elif "route" in hl:
                col_map["route"] = i
            elif "authorisation status" in hl or "status" in hl:
                col_map["authorisation_status"] = i
            elif "authorisation date" in hl or "date of auth" in hl:
                col_map["authorisation_date"] = i
            elif "atc" in hl:
                col_map["atc_code"] = i
            elif "procedure" in hl:
                col_map["procedure_number"] = i

        return col_map

    @staticmethod
    def _map_status(ema_status: str | None) -> str:
        """Map EMA authorisation status to our license status."""
        if not ema_status:
            return "active"
        s = ema_status.lower()
        if "authorised" in s or "valid" in s:
            return "active"
        if "withdrawn" in s or "revoked" in s:
            return "expired"
        if "suspended" in s:
            return "suspended"
        return "active"

    def _infer_verticals(self, payload: dict) -> list[str] | None:
        return ["pharma"]
