"""FDA Drug Establishments Current Registration Site (DECRS) adapter.

Downloads the FDA DECRS ZIP file (or cached fallback), parses it,
and stages rows into market_candidate.

Source: http://www.fda.gov/downloads/Drugs/InformationOnDrugs/UCM197817.zip
Alt:    https://www.fda.gov/media/73622/download

Ported from chemrep-finder/fda_establishments.py, rewritten for async + ARECHS.
"""

import csv
import io
import logging
import zipfile
from typing import Any

import httpx

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.models import MarketCandidate, MarketFacility, MarketLicense
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)

FDA_DECRS_URL = "https://www.fda.gov/media/73622/download"
FDA_DECRS_ALT_URL = "http://www.fda.gov/downloads/Drugs/InformationOnDrugs/UCM197817.zip"

# Standard column name mappings for the DECRS file
_COLUMN_MAP = {
    "Firm Name": "firm_name",
    "FIRM NAME": "firm_name",
    "FirmName": "firm_name",
    "FEI Number": "fei_number",
    "FEI NUMBER": "fei_number",
    "FEINumber": "fei_number",
    "Address": "address",
    "ADDRESS": "address",
    "Address Line 1": "address",
    "City": "city",
    "CITY": "city",
    "State": "state",
    "STATE": "state",
    "State/Province": "state",
    "Country": "country",
    "COUNTRY": "country",
    "Zip Code": "zip_code",
    "ZIP CODE": "zip_code",
    "Zip": "zip_code",
    "ZIP": "zip_code",
    "Business Operations": "business_operations",
    "BUSINESS OPERATIONS": "business_operations",
    "Business Operation": "business_operations",
    "Product Categories": "product_categories",
}


class FDADecrsAdapter(BaseAdapter):
    """Adapter for FDA Drug Establishments Registration data (DECRS)."""

    source_type = "fda_decrs"

    async def fetch(self) -> list[dict[str, Any]]:
        """Download and parse the DECRS ZIP file into a list of dicts."""
        raw_text = await self._download_decrs()
        if not raw_text:
            return []

        rows = self._parse_tsv(raw_text)
        logger.info("FDA DECRS: parsed %d establishment rows", len(rows))
        return rows

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Stage DECRS rows, deduplicating by FEI number."""
        candidates = []
        seen_fei: set[str] = set()

        for row in raw_rows:
            fei = row.get("fei_number", "")
            if fei and fei in seen_fei:
                continue
            if fei:
                seen_fei.add(fei)

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=row.get("firm_name"),
                raw_address=self._build_address(row),
                raw_country=row.get("country"),
                raw_payload=row,
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve DECRS candidates, creating license records for FEI numbers."""
        for candidate in candidates:
            if not candidate.raw_name:
                continue

            payload = candidate.raw_payload or {}

            # Create or find company
            company = await self._resolve_company(candidate)
            candidate.resolved_company_id = company.id

            # Create or find facility
            facility = await self._find_or_create_facility(company, candidate)
            if facility:
                candidate.resolved_facility_id = facility.id

                # Create FDA DECRS license
                fei = payload.get("fei_number")
                if fei:
                    await self._create_license(
                        facility=facility,
                        license_type="fda_decrs",
                        license_number=fei,
                        regulator_url=f"https://www.accessdata.fda.gov/scripts/cder/drls/",
                        raw_payload=payload,
                        status="active",
                    )

            if company:
                candidate.resolution_method = "fda_decrs_fei"
                candidate.resolution_score = 100
                self._rows_new += 1

        await self.db.flush()

    async def _resolve_company(self, candidate: MarketCandidate):
        """Resolve candidate to company, creating if needed."""
        from sqlalchemy import select, func
        from app.modules.market.models import MarketCompany

        name = candidate.raw_name or ""
        canonical = NormalizeService.normalize_company_name(name)
        country_iso = NormalizeService.country_to_iso3(candidate.raw_country)

        # Try exact canonical name + country match
        result = await self.db.execute(
            select(MarketCompany).where(
                MarketCompany.name == canonical,
                MarketCompany.country == country_iso,
            ).limit(1)
        )
        company = result.scalar_one_or_none()

        if company:
            # Add alias if new
            aliases = company.name_aliases or []
            if name not in aliases and name != canonical:
                aliases.append(name)
                company.name_aliases = aliases
            self._rows_updated += 1
            return company

        # Create new company
        payload = candidate.raw_payload or {}
        company = MarketCompany(
            name=canonical,
            name_aliases=[name] if name != canonical else None,
            country=country_iso,
            verticals=["pharma"],
            company_type=self._infer_company_type(payload),
            tier=NormalizeService.classify_tier(country_iso),
        )
        self.db.add(company)
        await self.db.flush()
        return company

    # ------------------------------------------------------------------
    # Download + parse helpers
    # ------------------------------------------------------------------
    async def _download_decrs(self) -> str | None:
        """Download DECRS data, handling ZIP or plain text responses."""
        for url in [FDA_DECRS_URL, FDA_DECRS_ALT_URL]:
            try:
                logger.info("FDA DECRS: downloading from %s", url)
                async with httpx.AsyncClient(
                    timeout=120.0,
                    follow_redirects=True,
                ) as client:
                    resp = await client.get(url)
                    resp.raise_for_status()

                content = resp.content

                # Check if ZIP
                if content[:4] == b"PK\x03\x04":
                    return self._extract_from_zip(content)

                # Plain text
                return content.decode("utf-8", errors="replace")

            except Exception as exc:
                logger.warning("FDA DECRS download failed from %s: %s", url, exc)
                continue

        logger.error("FDA DECRS: all download URLs failed")
        return None

    @staticmethod
    def _extract_from_zip(content: bytes) -> str | None:
        """Extract the first .txt/.csv file from a ZIP archive."""
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                for name in zf.namelist():
                    if name.lower().endswith((".txt", ".csv")):
                        return zf.read(name).decode("utf-8", errors="replace")
        except Exception as exc:
            logger.error("FDA DECRS: ZIP extraction failed: %s", exc)
        return None

    @staticmethod
    def _parse_tsv(text: str) -> list[dict[str, Any]]:
        """Parse tab-delimited DECRS data with flexible column detection."""
        rows = []

        # Try tab first, then pipe, then comma
        for delimiter in ["\t", "|", ","]:
            try:
                reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
                test_rows = []
                for i, row in enumerate(reader):
                    if len(row) > 3:
                        test_rows.append(row)
                    if i > 5:
                        break
                if len(test_rows) > 2:
                    # Re-read with this delimiter
                    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
                    for row in reader:
                        # Normalize column names
                        normalized = {}
                        for k, v in row.items():
                            if k and v:
                                mapped_key = _COLUMN_MAP.get(k.strip(), k.strip().lower().replace(" ", "_"))
                                normalized[mapped_key] = v.strip()
                        if normalized.get("firm_name"):
                            rows.append(normalized)
                    break
            except Exception:
                continue

        return rows

    @staticmethod
    def _build_address(row: dict) -> str | None:
        """Build a full address string from DECRS fields."""
        parts = []
        for key in ("address", "city", "state", "zip_code", "country"):
            val = row.get(key, "")
            if val:
                parts.append(val.strip())
        return ", ".join(parts) if parts else None

    def _infer_verticals(self, payload: dict) -> list[str] | None:
        """DECRS is always pharma."""
        return ["pharma"]

    def _infer_company_type(self, payload: dict) -> str | None:
        """Infer company type from DECRS business operations field."""
        ops = str(payload.get("business_operations", "")).lower()
        if "contract" in ops:
            return "cmo"
        if "relabel" in ops or "repack" in ops:
            return "distributor"
        if "api" in ops or "manufacture" in ops:
            return "manufacturer"
        return "manufacturer"
