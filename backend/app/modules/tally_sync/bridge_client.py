"""Async HTTP client for tally-bridge."""
from __future__ import annotations

import httpx

from app.core.config import settings
from app.modules.tally_sync.schemas import (
    BridgeDeltaResponse,
    BridgeVoucherDetail,
)


class BridgeClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or settings.TALLY_BRIDGE_URL).rstrip("/")
        self.timeout = timeout or settings.TALLY_BRIDGE_TIMEOUT_SECONDS

    async def health(self) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/health")
            resp.raise_for_status()
            return resp.json()

    async def get_delta(
        self,
        company: str,
        voucher_type: str,
        since_alter_id: int,
        limit: int = 500,
        since_master_id: int = 0,
    ) -> BridgeDeltaResponse:
        # voucher_type "ALL" or "" -> bridge fetches every kind in one pass.
        wire_type = "" if voucher_type in ("", "ALL") else voucher_type
        params = {
            "company": company,
            "voucher_type": wire_type,
            "since_alter_id": since_alter_id,
            "since_master_id": since_master_id,
            "limit": limit,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/vouchers/delta", params=params)
            resp.raise_for_status()
            return BridgeDeltaResponse.model_validate(resp.json())

    async def get_active_company(self) -> str:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/active-company")
            resp.raise_for_status()
            return (resp.json().get("active_company") or "").strip()

    async def probe_company(
        self, company_key: str, from_date: str = "20250101", to_date: str = "20250101"
    ) -> dict:
        """Probe whether SVCURRENTCOMPANY=company_key resolves on Tally.
        Returns {ok: bool, status: int, error: str|None, voucher_count: int, head: str}.
        ok=True means Tally accepted the company (= it's the gateway-active).
        """
        from_d = from_date.replace("-", "")
        to_d = to_date.replace("-", "")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/diag/raw",
                params={"company": company_key, "from_date": from_d, "to_date": to_d},
            )
            resp.raise_for_status()
            d = resp.json()
            head = d.get("response_head", "") or ""
            ok = "<STATUS>1</STATUS>" in head and "LINEERROR" not in head
            err = None
            if not ok:
                # Extract LINEERROR text if present
                import re
                m = re.search(r"<LINEERROR>([^<]+)</LINEERROR>", head)
                err = m.group(1) if m else "Unknown — STATUS != 1"
            return {
                "ok": ok,
                "voucher_count": d.get("voucher_count", 0),
                "error": err,
                "head": head,
            }

    async def get_vouchers_simple(
        self, company: str, from_date: str, to_date: str
    ) -> list[dict]:
        """Hits bridge /vouchers (Day Book) with explicit dates. No cursors."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/vouchers",
                params={"company": company, "from_date": from_date, "to_date": to_date},
            )
            resp.raise_for_status()
            return resp.json().get("vouchers", []) or []

    async def get_voucher_detail(self, company: str, master_id: str) -> BridgeVoucherDetail:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/vouchers/{master_id}/detail",
                params={"company": company},
            )
            resp.raise_for_status()
            return BridgeVoucherDetail.model_validate(resp.json())

    async def list_pull_tables(self) -> dict:
        """Hits bridge /pull — returns {total, by_section: {master, transaction}}."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/pull")
            resp.raise_for_status()
            return resp.json()

    async def pull_table(
        self,
        table_name: str,
        company: str,
        from_date: str | None = None,
        to_date: str | None = None,
        timeout: float | None = None,
    ) -> dict:
        """Hits bridge /pull/{table_name} for a YAML-config table.

        Returns the full response dict {table_name, section, collection, nature,
        company, from_date, to_date, total, rows: [...]}.

        Master tables (mst_*) typically don't pass dates. Transaction tables
        (trn_*) respect SVFROMDATE/SVTODATE; pass YYYY-MM-DD strings.

        timeout overrides the default for tables that may be large
        (trn_voucher / trn_accounting / trn_inventory can take 60-120s).
        """
        params: dict = {"company": company}
        if from_date:
            params["from_date"] = from_date
        if to_date:
            params["to_date"] = to_date
        eff_timeout = timeout or max(self.timeout, 180.0)
        async with httpx.AsyncClient(timeout=eff_timeout) as client:
            resp = await client.get(f"{self.base_url}/pull/{table_name}", params=params)
            resp.raise_for_status()
            return resp.json()
