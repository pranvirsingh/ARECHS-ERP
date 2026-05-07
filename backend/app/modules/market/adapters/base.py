"""Base adapter class for market map source ingestion.

Every adapter:
1. Creates a market_source_run row (status=running) at start
2. Fetches data from its source
3. Writes market_candidate rows (raw staging)
4. Optionally resolves candidates to company/facility
5. Updates source_run (status=completed/failed, row counts)

Adapters are async and use httpx for HTTP requests.
"""

import abc
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCandidate,
    MarketCompany,
    MarketFacility,
    MarketLicense,
    MarketSourceRun,
)

logger = logging.getLogger(__name__)


class BaseAdapter(abc.ABC):
    """Abstract base class for all market map source adapters."""

    source_type: str = ""  # Override in subclass, e.g. "fda_decrs"

    def __init__(self, db: AsyncSession):
        self.db = db
        self.run: MarketSourceRun | None = None
        self._rows_fetched = 0
        self._rows_new = 0
        self._rows_updated = 0

    async def execute(self) -> MarketSourceRun:
        """Run the full adapter pipeline: fetch -> stage -> resolve.

        Returns the completed MarketSourceRun row.
        """
        await self._start_run()
        try:
            raw_rows = await self.fetch()
            self._rows_fetched = len(raw_rows)

            candidates = await self.stage(raw_rows)
            self._rows_new = len(candidates)

            await self.resolve(candidates)

            await self._complete_run()
        except Exception as exc:
            await self._fail_run(str(exc))
            raise
        return self.run

    # ------------------------------------------------------------------
    # Abstract methods -- subclasses implement these
    # ------------------------------------------------------------------
    @abc.abstractmethod
    async def fetch(self) -> list[dict[str, Any]]:
        """Fetch raw records from the external source.

        Returns a list of dicts, each representing one raw row.
        """

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Write raw rows to market_candidate staging table.

        Default implementation creates one MarketCandidate per raw row.
        Override for source-specific transformations.
        """
        candidates = []
        for row in raw_rows:
            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=self._extract_name(row),
                raw_address=self._extract_address(row),
                raw_country=self._extract_country(row),
                raw_payload=row,
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to market_company / market_facility.

        Default implementation does exact-name + country match.
        Subclasses can override for source-specific resolution.
        """
        for candidate in candidates:
            if not candidate.raw_name:
                continue

            name_upper = candidate.raw_name.strip().upper()

            # Try exact name match first
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == name_upper
                ).limit(1)
            )
            company = result.scalar_one_or_none()

            if company:
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_name"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                # Create new company + facility
                company = await self._create_company_from_candidate(candidate)
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "new_entity"
                candidate.resolution_score = 100

            # Create or find facility
            facility = await self._find_or_create_facility(company, candidate)
            if facility:
                candidate.resolved_facility_id = facility.id

        await self.db.flush()

    # ------------------------------------------------------------------
    # Extraction helpers -- subclasses can override
    # ------------------------------------------------------------------
    def _extract_name(self, row: dict) -> str | None:
        """Extract company/firm name from raw row."""
        for key in ("firm_name", "name", "company_name", "labeler_name",
                     "manufacturer_name", "mah_name", "applicant"):
            if key in row and row[key]:
                return str(row[key]).strip()
        return None

    def _extract_address(self, row: dict) -> str | None:
        """Extract address from raw row."""
        parts = []
        for key in ("address", "street", "address_line_1"):
            if key in row and row[key]:
                parts.append(str(row[key]).strip())
        for key in ("city", "state", "state_province", "zip_code", "postal_code"):
            if key in row and row[key]:
                parts.append(str(row[key]).strip())
        return ", ".join(parts) if parts else None

    def _extract_country(self, row: dict) -> str | None:
        """Extract country from raw row."""
        for key in ("country", "country_name", "country_code"):
            if key in row and row[key]:
                return str(row[key]).strip()
        return None

    # ------------------------------------------------------------------
    # Entity creation helpers
    # ------------------------------------------------------------------
    async def _create_company_from_candidate(
        self, candidate: MarketCandidate
    ) -> MarketCompany:
        """Create a new MarketCompany from a candidate row."""
        from app.modules.market.services.normalize import NormalizeService

        name = candidate.raw_name or "Unknown"
        canonical_name = NormalizeService.normalize_company_name(name)
        country_iso = NormalizeService.country_to_iso3(candidate.raw_country)

        company = MarketCompany(
            name=canonical_name,
            name_aliases=[name] if name != canonical_name else None,
            country=country_iso,
            verticals=self._infer_verticals(candidate.raw_payload or {}),
            company_type=self._infer_company_type(candidate.raw_payload or {}),
        )
        self.db.add(company)
        await self.db.flush()
        return company

    async def _find_or_create_facility(
        self, company: MarketCompany, candidate: MarketCandidate
    ) -> MarketFacility | None:
        """Find existing facility or create one from candidate data."""
        if not candidate.raw_address and not (candidate.raw_payload or {}).get("city"):
            return None

        payload = candidate.raw_payload or {}
        city = payload.get("city", "")
        country = company.country

        # Check for existing facility at same city/country
        if city:
            result = await self.db.execute(
                select(MarketFacility).where(
                    MarketFacility.company_id == company.id,
                    MarketFacility.city == city,
                    MarketFacility.country == country,
                ).limit(1)
            )
            existing = result.scalar_one_or_none()
            if existing:
                return existing

        from app.modules.market.services.normalize import NormalizeService
        country_iso = NormalizeService.country_to_iso3(
            candidate.raw_country
        ) or company.country

        facility = MarketFacility(
            company_id=company.id,
            name=payload.get("facility_name", candidate.raw_name or company.name),
            address=candidate.raw_address,
            city=city or None,
            state_province=payload.get("state", payload.get("state_province")),
            country=country_iso,
            facility_type=self._infer_facility_type(payload),
        )
        self.db.add(facility)
        await self.db.flush()
        return facility

    async def _create_license(
        self,
        facility: MarketFacility,
        license_type: str,
        license_number: str | None = None,
        regulator_url: str | None = None,
        raw_payload: dict | None = None,
        status: str = "active",
    ) -> MarketLicense:
        """Create a MarketLicense for a facility."""
        lic = MarketLicense(
            facility_id=facility.id,
            license_type=license_type,
            license_number=license_number,
            regulator_url=regulator_url,
            raw_payload=raw_payload,
            status=status,
        )
        self.db.add(lic)
        await self.db.flush()
        return lic

    # ------------------------------------------------------------------
    # Vertical / type inference helpers
    # ------------------------------------------------------------------
    def _infer_verticals(self, payload: dict) -> list[str] | None:
        """Infer verticals from source data. Override in subclass."""
        return ["pharma"]  # default for regulator sources

    def _infer_company_type(self, payload: dict) -> str | None:
        """Infer company type from source data. Override in subclass."""
        ops = str(payload.get("business_operations", "")).lower()
        if "contract" in ops or "cmo" in ops:
            return "cmo"
        if "relabel" in ops or "repack" in ops:
            return "distributor"
        if "manufactur" in ops:
            return "manufacturer"
        return "manufacturer"

    def _infer_facility_type(self, payload: dict) -> str | None:
        """Infer facility type from source data."""
        ops = str(payload.get("business_operations", "")).lower()
        if "api" in ops:
            return "manufacturing"
        if "r&d" in ops or "research" in ops:
            return "r_and_d"
        if "warehouse" in ops or "distribut" in ops:
            return "warehouse"
        return "manufacturing"

    # ------------------------------------------------------------------
    # Run tracking
    # ------------------------------------------------------------------
    async def _start_run(self) -> None:
        """Create a new source_run record."""
        self.run = MarketSourceRun(
            source_type=self.source_type,
            status="running",
            started_at=datetime.now(timezone.utc),
        )
        self.db.add(self.run)
        await self.db.flush()
        logger.info("Started %s adapter run: %s", self.source_type, self.run.id)

    async def _complete_run(self) -> None:
        """Mark run as completed with counts."""
        self.run.status = "completed"
        self.run.completed_at = datetime.now(timezone.utc)
        self.run.rows_fetched = self._rows_fetched
        self.run.rows_new = self._rows_new
        self.run.rows_updated = self._rows_updated
        await self.db.commit()
        logger.info(
            "%s adapter completed: fetched=%d new=%d updated=%d",
            self.source_type,
            self._rows_fetched,
            self._rows_new,
            self._rows_updated,
        )

    async def _fail_run(self, error_message: str) -> None:
        """Mark run as failed."""
        if self.run:
            self.run.status = "failed"
            self.run.completed_at = datetime.now(timezone.utc)
            self.run.rows_fetched = self._rows_fetched
            self.run.rows_new = self._rows_new
            self.run.rows_updated = self._rows_updated
            self.run.error_message = error_message[:2000]
            await self.db.commit()
        logger.error("%s adapter failed: %s", self.source_type, error_message)
