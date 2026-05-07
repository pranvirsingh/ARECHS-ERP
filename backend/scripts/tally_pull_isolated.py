"""
Pull all vouchers + per-voucher inventory details from Tally for ONE company,
when that company is the ONLY one of its name loaded in Tally (sibling FY shut).

Use case: closed-book FY24-25 companies. Procedure:
  1. In Tally on .60: F3 -> Shut Company -> close the (25-26) sibling.
  2. Confirm the (24-25) is now the only loaded company of that name. F3 -> ChanGe -> click it to make active.
  3. Run this script. It auto-discovers the active company's actual Tally name
     via bridge /active-company and uses that exact string for all bridge calls.
  4. After it finishes, F3 -> Select Company -> reload the (25-26) sibling for
     normal FY25-26 sync.

Usage:
  docker compose exec backend python scripts/tally_pull_isolated.py \
      --company-key RMCPL_2425 --expect-name RISHABH \
      --from 2024-04-01 --to 2025-03-31

  --expect-name is a substring sanity-check (RISHABH or SIDDHARTH or CETL) so we
  don't accidentally tag SCPL data as RMCPL_2425 if the wrong company is active.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import uuid
from datetime import date, datetime
from decimal import Decimal

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tally_pull_isolated")


def _dec(v) -> Decimal:
    try:
        return Decimal(str(v if v is not None else 0))
    except Exception:
        return Decimal(0)


def _pdate(s):
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


async def pull(company_key: str, expect_name: str, from_date: str, to_date: str) -> None:
    from sqlalchemy import select

    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.core.models.tally_xml import TallyLink
    from app.modules.operations.models import OpsInvoice
    from app.modules.tally_sync.bridge_client import BridgeClient

    bridge = BridgeClient()
    base = bridge.base_url
    timeout = bridge.timeout

    # Step 1: discover the actual active company name
    async with httpx.AsyncClient(timeout=timeout) as http:
        r = await http.get(f"{base}/active-company")
        r.raise_for_status()
        active = (r.json().get("active_company") or "").strip()
    if not active:
        log.error("Bridge couldn't determine Tally's active company. Is Tally on Gateway with no modal dialogs?")
        sys.exit(2)
    log.info("Tally reports active company: %r", active)

    # Step 2: sanity-check the active matches the expected company family
    if expect_name.upper() not in active.upper():
        log.error(
            "ABORT: active is %r but you said --expect-name=%r. Wrong company is active. "
            "Switch in Tally and re-run.",
            active, expect_name,
        )
        sys.exit(3)
    log.info("Active matches --expect-name=%r", expect_name)

    # Step 3: resolve target org_node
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
            sys.exit(4)
        log.info("Tagging for org_node %s (%s) as %s", node.name, node.id, company_key)

        # Step 4: pull vouchers using the literal active name (bridge passes through)
        async with httpx.AsyncClient(timeout=timeout) as http:
            log.info("Pulling /vouchers for %r %s..%s", active, from_date, to_date)
            r = await http.get(
                f"{base}/vouchers",
                params={"company": active, "from_date": from_date, "to_date": to_date},
            )
            r.raise_for_status()
            vouchers_raw = r.json().get("vouchers", []) or []
            log.info("Bridge returned %d vouchers", len(vouchers_raw))

            v_ins = v_skip = v_err = v_detailed = 0
            for raw in vouchers_raw:
                try:
                    mid = (raw.get("master_id") or "").strip()
                    if not mid:
                        v_skip += 1
                        continue

                    existing_link = (await db.execute(
                        select(TallyLink).where(
                            TallyLink.tally_master_id == mid,
                            TallyLink.org_node_id == node.id,
                        ).limit(1)
                    )).scalar_one_or_none()

                    # Fetch per-voucher detail (line items / inventory entries / ledger entries)
                    detail = None
                    try:
                        dr = await http.get(
                            f"{base}/vouchers/{mid}/detail",
                            params={"company": active},
                        )
                        if dr.status_code == 200:
                            detail = dr.json()
                            v_detailed += 1
                    except Exception:
                        log.exception("Detail fetch failed for %s", mid)

                    # Combine header + detail for storage
                    payload = dict(raw)
                    if detail:
                        payload["detail"] = detail

                    if existing_link is not None:
                        # Enrich existing row with detail if not already enriched
                        if detail and (existing_link.voucher_data or {}).get("detail") is None:
                            existing_link.voucher_data = payload
                            v_ins += 1  # count as enrichment
                        else:
                            v_skip += 1
                        continue

                    vdate = _pdate(raw.get("date"))
                    is_cancelled = bool(raw.get("is_cancelled"))
                    async with db.begin_nested():
                        inv = OpsInvoice(
                            id=uuid.uuid4(), org_node_id=node.id,
                            dispatch_advice_id=None,
                            invoice_number=(raw.get("voucher_number") or f"TALLY-{mid[:12]}"),
                            invoice_date=vdate or date.today(),
                            total_amount=_dec(raw.get("amount")),
                            status="cancelled" if is_cancelled else "active",
                            in_tally=True, created_from_tally=True,
                        )
                        db.add(inv); await db.flush()
                        db.add(TallyLink(
                            id=uuid.uuid4(), org_node_id=node.id,
                            arechs_table="ops_invoice", arechs_id=inv.id,
                            tally_voucher_type=(raw.get("type") or "").strip(),
                            tally_voucher_number=(raw.get("voucher_number") or None),
                            tally_date=vdate,
                            tally_amount=f"{float(raw.get('amount') or 0):.2f}",
                            tally_party_ledger=(raw.get("party") or None),
                            tally_narration=(raw.get("narration") or None),
                            tally_master_id=mid,
                            tally_alter_id=int(raw.get("alter_id") or 0),
                            tally_reference=(raw.get("reference") or None),
                            tally_is_cancelled=is_cancelled,
                            voucher_data=payload,
                            match_method="tally_bridge_isolated",
                            match_confidence="low",
                        ))
                    v_ins += 1

                    if v_ins and v_ins % 200 == 0:
                        await db.commit()
                        log.info("Progress: ins=%d skip=%d detail_fetched=%d errors=%d",
                                 v_ins, v_skip, v_detailed, v_err)
                except Exception:
                    v_err += 1
                    log.exception("Voucher %s failed", raw.get("master_id"))

        await db.commit()
        log.info(
            "Done. Vouchers: ins/enriched=%d skip=%d detail_fetched=%d errors=%d",
            v_ins, v_skip, v_detailed, v_err,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--company-key", required=True, help="ARECHS company key tag, e.g. RMCPL_2425")
    p.add_argument("--expect-name", required=True, help="Substring to verify in active company name (e.g. RISHABH, SIDDHARTH)")
    p.add_argument("--from", dest="from_date", required=True, help="YYYY-MM-DD")
    p.add_argument("--to", dest="to_date", required=True, help="YYYY-MM-DD")
    args = p.parse_args()
    asyncio.run(pull(args.company_key, args.expect_name, args.from_date, args.to_date))


if __name__ == "__main__":
    main()
