"""HTTP client for Tally Bridge instances.

This system has two Tally Bridge instances:
- Chemicals (RMCPL/SCPL): typically http://tally-bridge-chemicals:9090
- RREPL/others: typically http://tally-bridge-rrepl:9091

The TallyBridgeClient takes a base_url in its constructor so it can point
to either bridge. The factory function ``get_tally_client_for_company``
resolves the correct bridge URL from the TallyCompanyMap table.
"""

from __future__ import annotations

import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.tally import TallyCompanyMap

DEFAULT_TIMEOUT = 10.0
HEALTH_TIMEOUT = 5.0


class TallyBridgeClient:
    """Async HTTP wrapper around a single Tally Bridge instance."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    async def _get(self, path: str, params: dict | None = None, timeout: float = DEFAULT_TIMEOUT) -> dict | list:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.base_url}{path}",
                params=params,
                timeout=timeout,
            )
            resp.raise_for_status()
            return resp.json()

    def _company_params(self, company: str | None) -> dict | None:
        return {"company": company} if company else None

    async def health(self) -> dict:
        result = await self._get("/health", timeout=HEALTH_TIMEOUT)
        assert isinstance(result, dict)
        return result

    async def get_dashboard(self, company: str | None = None) -> dict:
        result = await self._get("/dashboard", self._company_params(company))
        assert isinstance(result, dict)
        return result

    async def get_customers(self, company: str | None = None) -> list:
        result = await self._get("/customers", self._company_params(company))
        assert isinstance(result, list)
        return result

    async def get_vendors(self, company: str | None = None) -> list:
        result = await self._get("/vendors", self._company_params(company))
        assert isinstance(result, list)
        return result

    async def get_stock(self, company: str | None = None) -> list:
        result = await self._get("/stock", self._company_params(company))
        assert isinstance(result, list)
        return result

    async def get_outstanding_receivables(self, company: str | None = None) -> list:
        result = await self._get("/outstanding/receivables", self._company_params(company))
        assert isinstance(result, list)
        return result

    async def get_outstanding_payables(self, company: str | None = None) -> list:
        result = await self._get("/outstanding/payables", self._company_params(company))
        assert isinstance(result, list)
        return result

    async def get_trial_balance(self, company: str | None = None) -> list:
        result = await self._get("/trial-balance", self._company_params(company))
        assert isinstance(result, list)
        return result

    async def get_godowns(self, company: str | None = None) -> list:
        result = await self._get("/godowns", self._company_params(company))
        assert isinstance(result, list)
        return result


async def get_tally_client_for_company(
    db: AsyncSession, org_node_id: uuid.UUID
) -> tuple[TallyBridgeClient, str] | None:
    """Look up the TallyCompanyMap for *org_node_id* and return a configured
    client together with the Tally company name.

    Returns ``None`` if the company has no active Tally mapping.
    """
    result = await db.execute(
        select(TallyCompanyMap).where(
            TallyCompanyMap.org_node_id == org_node_id,
            TallyCompanyMap.is_active.is_(True),
        )
    )
    mapping = result.scalar_one_or_none()
    if mapping is None:
        return None
    return TallyBridgeClient(mapping.tally_bridge_url), mapping.tally_company_name
