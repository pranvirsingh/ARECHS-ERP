"""Pharmexcil adapter: Indian pharmaceutical export companies.

Scrapes the Pharmaceutical Export Promotion Council of India (Pharmexcil)
alphabetical member directory at https://pharmexcil.com/members-alpha/
to build a list of Indian pharma companies.

Each letter A-Z page lists member companies with name, membership category,
and optional website URL. We create one market_company per unique company
with country=IND, verticals=["pharma"], and company_type derived from
the membership category.
"""

import asyncio
import logging
import re
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.models import (
    MarketCandidate,
    MarketCompany,
    MarketFacility,
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)

PHARMEXCIL_BASE_URL = "https://pharmexcil.com/members-alpha"
REQUEST_DELAY = 1.0  # polite crawl delay (seconds)

# Membership category -> company_type mapping
_CATEGORY_MAP = {
    "manufacturer exporter": "manufacturer",
    "manufacturer": "manufacturer",
    "merchant exporter": "trader",
    "merchant": "trader",
    "service provider": "service_provider",
    "hospital": "service_provider",
    "r&d": "manufacturer",
    "bulk drug": "manufacturer",
    "formulation": "manufacturer",
    "both": "manufacturer",
}


def _parse_company_type(category: str | None) -> str:
    """Map a Pharmexcil membership category to a market company_type."""
    if not category:
        return "manufacturer"
    cat_lower = category.strip().lower()
    for keyword, ctype in _CATEGORY_MAP.items():
        if keyword in cat_lower:
            return ctype
    return "manufacturer"


def _extract_companies_from_html(html: str, letter_url: str = "") -> list[dict[str, str]]:
    """Parse company entries from the Pharmexcil member listing HTML.

    Pharmexcil structure (verified April 2026):
    - Company names are in <a href="https://pharmexcil.com/user/viewprofile/...">Name</a>
    - Website URLs are in <a href="http://..." target="_blank">url</a>
    - Membership category is in a separate <td> in the same row
    """
    companies: list[dict[str, str]] = []
    seen_names: set[str] = set()

    # Primary strategy: find pharmexcil.com/user/viewprofile/ links (company profile pages)
    profile_pattern = re.compile(
        r'<a\s+href="https?://pharmexcil\.com/user/viewprofile/[^"]*"[^>]*>\s*(.*?)\s*</a>',
        re.DOTALL | re.IGNORECASE,
    )

    for match in profile_pattern.finditer(html):
        raw_name = re.sub(r"<[^>]+>", "", match.group(1)).strip()
        if not raw_name or len(raw_name) < 3:
            continue
        # Skip navigation elements
        if raw_name.lower().startswith("member") or "nbsp" in raw_name.lower():
            continue
        if raw_name.lower() in ("company name", "name", "s.no", "#"):
            continue

        name_key = raw_name.upper().strip()
        if name_key in seen_names:
            continue
        seen_names.add(name_key)

        # Try to find website URL nearby (in same <tr>)
        # Look for target="_blank" links near this match
        pos = match.start()
        nearby = html[pos:pos+1000]
        website = None
        web_match = re.search(
            r'<a\s+href="(https?://(?!pharmexcil)[^"]+)"[^>]*target="_blank"',
            nearby, re.IGNORECASE,
        )
        if web_match:
            website = web_match.group(1)

        # Try to find category in nearby <td> cells
        category = ""
        cat_match = re.search(
            r'(?:Merchant Exporter|Large Scale Manufacturer|Small Scale Manufacturer|'
            r'Medium Scale Manufacturer|Service Provider|Bulk Drug Manufacturer|'
            r'Formulation Manufacturer|Manufacturer|Trader|Exporter)',
            nearby, re.IGNORECASE,
        )
        if cat_match:
            category = cat_match.group(0)

        companies.append({
            "name": raw_name,
            "category": category,
            "website": website,
        })

    return companies


class PharmexcilAdapter(BaseAdapter):
    """Adapter that scrapes the Pharmexcil alphabetical member directory
    to discover Indian pharmaceutical export companies."""

    source_type = "pharmexcil"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        # canonical_name -> company data for dedup
        self._company_map: dict[str, dict] = {}

    async def fetch(self) -> list[dict[str, Any]]:
        """Fetch member listings from Pharmexcil A-Z pages."""
        all_rows: list[dict[str, Any]] = []

        async with httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            headers={
                "User-Agent": "ARECHS-MarketMap/1.0 (contact: admin@rmc.in)",
                "Accept": "text/html,application/xhtml+xml",
            },
        ) as client:
            for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                url = f"{PHARMEXCIL_BASE_URL}/{letter}/"
                try:
                    await asyncio.sleep(REQUEST_DELAY)
                    resp = await client.get(url)
                    if resp.status_code == 404:
                        logger.debug("Pharmexcil: no page for letter %s", letter)
                        continue
                    resp.raise_for_status()

                    companies = _extract_companies_from_html(resp.text)
                    for comp in companies:
                        comp["_letter"] = letter
                        comp["_source_url"] = url
                    all_rows.extend(companies)

                    logger.info(
                        "Pharmexcil [%s]: %d companies found",
                        letter, len(companies),
                    )
                except Exception as exc:
                    logger.warning(
                        "Pharmexcil: failed to fetch letter %s: %s", letter, exc
                    )
                    continue

        logger.info("Pharmexcil: fetched %d total company rows across A-Z", len(all_rows))
        return all_rows

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Deduplicate by canonical name and create one candidate per company."""
        for row in raw_rows:
            raw_name = row.get("name", "").strip()
            if not raw_name or len(raw_name) < 3:
                continue

            canonical = self._normalizer.normalize_company_name(raw_name)
            display_name = self._normalizer.normalize_company_name_display(raw_name)
            if not canonical or len(canonical) < 2:
                continue

            if canonical not in self._company_map:
                self._company_map[canonical] = {
                    "display_name": display_name,
                    "raw_names": set(),
                    "category": row.get("category", ""),
                    "website": row.get("website"),
                }

            entry = self._company_map[canonical]
            entry["raw_names"].add(raw_name)
            # Keep the first non-empty category and website
            if not entry["category"] and row.get("category"):
                entry["category"] = row["category"]
            if not entry["website"] and row.get("website"):
                entry["website"] = row["website"]

        logger.info(
            "Pharmexcil: %d raw rows -> %d unique canonical companies",
            len(raw_rows), len(self._company_map),
        )

        candidates = []
        for canonical, data in self._company_map.items():
            category = data.get("category", "")
            company_type = _parse_company_type(category)

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=data["display_name"],
                raw_country="India",
                raw_payload={
                    "canonical": canonical,
                    "display_name": data["display_name"],
                    "raw_names": list(data["raw_names"]),
                    "category": category,
                    "company_type": company_type,
                    "website": data.get("website"),
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to market_company + market_facility rows."""
        country_iso = self._normalizer.country_to_iso3("India")  # "IND"
        tier = self._normalizer.classify_tier(country_iso)

        for candidate in candidates:
            payload = candidate.raw_payload or {}
            display_name = payload.get("display_name", candidate.raw_name or "")
            if not display_name:
                continue

            company_type = payload.get("company_type", "manufacturer")
            website = payload.get("website")

            # Check for existing company by display name
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == display_name
                ).limit(1)
            )
            company = result.scalar_one_or_none()

            if company:
                # Update existing: merge verticals
                existing_verticals = set(company.verticals or [])
                existing_verticals.add("pharma")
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
                raw_names = payload.get("raw_names", [display_name])
                company = MarketCompany(
                    name=display_name,
                    name_aliases=raw_names if len(raw_names) > 1 else None,
                    country=country_iso,
                    verticals=["pharma"],
                    company_type=company_type,
                    tier=tier,
                    website=website,
                )
                self.db.add(company)
                await self.db.flush()
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "new_entity"
                candidate.resolution_score = 100

            # Create a default facility (India-based)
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
                    name=f"{display_name} (India)",
                    country=country_iso,
                    facility_type="manufacturing",
                )
                self.db.add(facility)
                await self.db.flush()

            candidate.resolved_facility_id = facility.id

        await self.db.flush()
