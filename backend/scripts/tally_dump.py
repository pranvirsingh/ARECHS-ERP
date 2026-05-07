"""
Simple Tally dump: one company, one date range, no cursor magic.

Operational pattern:
  1. Set the target company active in Tally UI.
  2. Run: python scripts/tally_dump.py --company RMCPL_2526 --from 2025-04-01 --to 2026-03-31
  3. Script verifies active company matches, pulls all vouchers, ingests them.
  4. Repeat for each (company, FY) pair.

No ALTERID cursors, no per-type loops, no lookback windows.
Every voucher is dumped to ops_invoice + tally_link with created_from_tally=true.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tally_dump")


async def dump(company_key: str, from_date: str, to_date: str, skip_active_check: bool) -> None:
    from sqlalchemy import select

    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.core.models.tally_xml import TallyLink
    from app.modules.operations.models import OpsInvoice
    from app.modules.tally_sync.bridge_client import BridgeClient
    from app.modules.tally_sync.schemas import BridgeVoucher

    bridge = BridgeClient()
    h = await bridge.health()
    log.info("Bridge healthy: latency_ms=%s", h.get("latency_ms"))

    # Sanity check: probe with SVCURRENTCOMPANY=this-company and see if Tally
    # accepts it (STATUS=1). If LINEERROR "Could not set 'SVCurrentCompany'",
    # the target is not the gateway-active company — abort before mistagging.
    if not skip_active_check:
        try:
            probe = await bridge.probe_company(company_key)
        except Exception as e:
            log.error("Probe failed: %s", e)
            sys.exit(3)
        if not probe["ok"]:
            log.error(
                "ABORT: Tally rejected SVCURRENTCOMPANY for %s: %s. "
                "In Tally, press F3 -> Select Company and make %s the gateway-active "
                "(BOLD/TOP) company, then re-run.",
                company_key, probe["error"], company_key,
            )
            sys.exit(4)
        log.info("Active-company probe OK for %s", company_key)

    # Resolve org_node by company key
    async with async_session() as db:
        nodes = (await db.execute(select(OrgNode))).scalars().all()
        node = None
        for n in nodes:
            keys = list(n.tally_company_keys or [])
            if not keys and n.tally_company_key:
                keys = [n.tally_company_key]
            if company_key in keys:
                node = n
                break
        if node is None:
            log.error("No org_node has tally_company_key=%s", company_key)
            sys.exit(2)

        log.info("Pulling %s vouchers %s..%s -> org_node %s (%s)",
                 company_key, from_date, to_date, node.name, node.id)
        vouchers_raw = await bridge.get_vouchers_simple(company_key, from_date, to_date)
        log.info("Bridge returned %d vouchers", len(vouchers_raw))

        if len(vouchers_raw) == 0:
            log.warning("Zero vouchers — verify the target company is active in Tally and has data in this range.")
            return

        inserted = skipped = errors = 0
        for raw in vouchers_raw:
            try:
                # Idempotency: skip if a TallyLink already exists for this master_id + company key
                mid = (raw.get("master_id") or "").strip()
                if not mid:
                    skipped += 1
                    continue
                existing = (await db.execute(
                    select(TallyLink).where(
                        TallyLink.tally_master_id == mid,
                        TallyLink.org_node_id == node.id,
                    ).limit(1)
                )).scalar_one_or_none()
                if existing is not None:
                    skipped += 1
                    continue

                async with db.begin_nested():
                    inv = OpsInvoice(
                        id=uuid.uuid4(),
                        org_node_id=node.id,
                        dispatch_advice_id=None,
                        invoice_number=(raw.get("voucher_number") or f"TALLY-{mid[:12]}"),
                        invoice_date=_pdate(raw.get("date")) or date.today(),
                        total_amount=Decimal(str(raw.get("amount") or 0)),
                        status="cancelled" if raw.get("is_cancelled") else "active",
                        in_tally=True,
                        created_from_tally=True,
                    )
                    db.add(inv)
                    await db.flush()

                    link = TallyLink(
                        id=uuid.uuid4(),
                        org_node_id=node.id,
                        arechs_table="ops_invoice",
                        arechs_id=inv.id,
                        tally_voucher_type=(raw.get("type") or "").strip(),
                        tally_voucher_number=(raw.get("voucher_number") or None),
                        tally_date=_pdate(raw.get("date")),
                        tally_amount=f"{float(raw.get('amount') or 0):.2f}",
                        tally_party_ledger=(raw.get("party") or None),
                        tally_narration=(raw.get("narration") or None),
                        tally_master_id=mid,
                        tally_alter_id=int(raw.get("alter_id") or 0),
                        tally_reference=(raw.get("reference") or None),
                        tally_is_cancelled=bool(raw.get("is_cancelled")),
                        voucher_data=raw,
                        match_method="tally_dump",
                        match_confidence="low",
                    )
                    db.add(link)
                inserted += 1
            except Exception:
                errors += 1
                log.exception("Failed voucher %s", raw.get("master_id"))

        await db.commit()
        log.info("Done: inserted=%d skipped=%d errors=%d total_seen=%d",
                 inserted, skipped, errors, len(vouchers_raw))


def _expected_marker(company_key: str) -> tuple[str, str]:
    """Return (company-name-token, fy-suffix) both expected in Tally active name.
    RMCPL_2425 -> ('RISHABH', '(24-25)')
    SCPL_2526  -> ('SIDDHARTH', '(25-26)')
    Returns ('','') if unknown — disables the check.
    """
    key = company_key.upper()
    name = ""
    if key.startswith("RMCPL"):
        name = "RISHABH"
    elif key.startswith("SCPL"):
        name = "SIDDHARTH"
    elif key.startswith("CETL"):
        name = "CETL"
    fy = ""
    if key.endswith("_2425"):
        fy = "(24-25)"
    elif key.endswith("_2526"):
        fy = "(25-26)"
    return (name, fy)


def _pdate(s):
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--company", required=True, help="Tally company key, e.g. RMCPL_2526")
    p.add_argument("--from", dest="from_date", required=True, help="YYYY-MM-DD")
    p.add_argument("--to", dest="to_date", required=True, help="YYYY-MM-DD")
    p.add_argument("--skip-active-check", action="store_true")
    args = p.parse_args()
    asyncio.run(dump(args.company, args.from_date, args.to_date, args.skip_active_check))


if __name__ == "__main__":
    main()
