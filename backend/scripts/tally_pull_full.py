"""
Pull EVERYTHING from Tally for one company via the bridge:
  - Day Book vouchers (date range) -> ops_invoice + tally_link
  - All ledgers -> sales_contact (Sundry Debtors) + proc_vendor (Sundry Creditors)
  - All stock items -> inv_stock_item

Idempotent. Active-company probe enforced (aborts if Tally won't switch).

Usage:
  docker compose exec backend python scripts/tally_pull_full.py \
      --company RMCPL_2526 --from 2025-04-01 --to 2026-03-31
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
log = logging.getLogger("tally_pull_full")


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


async def pull(company_key: str, from_date: str, to_date: str) -> None:
    from sqlalchemy import select

    from app.core.config import settings
    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.core.models.tally_xml import TallyLink
    from app.modules.inventory.models import InvStockItem
    from app.modules.operations.models import OpsInvoice
    from app.modules.procurement.models import Vendor
    from app.modules.sales.models import SalesContact
    from app.modules.tally_sync.bridge_client import BridgeClient

    bridge = BridgeClient()
    h = await bridge.health()
    log.info("Bridge healthy: latency_ms=%s", h.get("latency_ms"))

    # Probe — aborts if SVCURRENTCOMPANY can't be set (i.e. not gateway-active)
    probe = await bridge.probe_company(company_key)
    if not probe["ok"]:
        log.error("ABORT: Tally rejected SVCURRENTCOMPANY for %s: %s. "
                  "Switch active in Tally (F3 -> ChanGe -> click) and re-run.",
                  company_key, probe["error"])
        sys.exit(2)
    log.info("Active-company probe OK for %s", company_key)

    base = bridge.base_url
    timeout = bridge.timeout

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
            sys.exit(3)
        log.info("Tagging for org_node %s (%s)", node.name, node.id)

        async with httpx.AsyncClient(timeout=timeout) as http:
            # ---------------- 1. VOUCHERS ----------------
            log.info("Fetching /vouchers %s..%s", from_date, to_date)
            r = await http.get(
                f"{base}/vouchers",
                params={"company": company_key, "from_date": from_date, "to_date": to_date},
            )
            r.raise_for_status()
            vouchers_raw = r.json().get("vouchers", []) or []
            log.info("Bridge returned %d vouchers", len(vouchers_raw))

            v_ins = v_skip = v_err = 0
            for raw in vouchers_raw:
                try:
                    mid = (raw.get("master_id") or "").strip()
                    if not mid:
                        v_skip += 1
                        continue
                    existing = (await db.execute(
                        select(TallyLink).where(
                            TallyLink.tally_master_id == mid,
                            TallyLink.org_node_id == node.id,
                        ).limit(1)
                    )).scalar_one_or_none()
                    if existing is not None:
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
                            voucher_data=raw,
                            match_method="tally_bridge_pull",
                            match_confidence="low",
                        ))
                    v_ins += 1
                except Exception:
                    v_err += 1
                    log.exception("Voucher %s failed", raw.get("master_id"))

            # ---------------- 2. LEDGERS -> contacts/vendors ----------------
            log.info("Fetching /ledgers")
            r = await http.get(f"{base}/ledgers", params={"company": company_key})
            r.raise_for_status()
            ledgers = r.json().get("ledgers", []) or []
            log.info("Bridge returned %d ledgers", len(ledgers))

            l_contacts = l_vendors = l_skip = l_err = 0
            for l in ledgers:
                try:
                    name = (l.get("name") or "").strip()
                    group = (l.get("group") or "").lower()
                    if not name:
                        l_skip += 1
                        continue
                    if "sundry debtor" in group or "customer" in group or "domestic debtor" in group:
                        existing = (await db.execute(
                            select(SalesContact).where(
                                SalesContact.org_node_id == node.id,
                                SalesContact.full_name == name,
                            ).limit(1)
                        )).scalar_one_or_none()
                        if existing is not None:
                            l_skip += 1; continue
                        async with db.begin_nested():
                            db.add(SalesContact(
                                id=uuid.uuid4(), org_node_id=node.id,
                                first_name=name[:100], last_name=None,
                                full_name=name[:255], company=name[:255],
                                contact_type="customer",
                            ))
                        l_contacts += 1
                    elif "sundry creditor" in group or "supplier" in group or "vendor" in group:
                        existing = (await db.execute(
                            select(Vendor).where(
                                Vendor.org_node_id == node.id,
                                Vendor.tally_ledger_name == name,
                            ).limit(1)
                        )).scalar_one_or_none()
                        if existing is not None:
                            l_skip += 1; continue
                        async with db.begin_nested():
                            db.add(Vendor(
                                id=uuid.uuid4(), org_node_id=node.id,
                                company_name=name[:255],
                                tally_ledger_name=name[:255],
                                is_active=True,
                            ))
                        l_vendors += 1
                    else:
                        l_skip += 1
                except Exception:
                    l_err += 1
                    log.exception("Ledger failed")

            # ---------------- 3. STOCK ITEMS ----------------
            log.info("Fetching /stock")
            r = await http.get(f"{base}/stock", params={"company": company_key})
            r.raise_for_status()
            stocks = r.json().get("stock_items", r.json().get("items", [])) or []
            log.info("Bridge returned %d stock items", len(stocks))

            s_ins = s_skip = s_err = 0
            for s in stocks:
                try:
                    sname = (s.get("name") or "").strip()
                    if not sname:
                        s_skip += 1; continue
                    existing = (await db.execute(
                        select(InvStockItem).where(
                            InvStockItem.org_node_id == node.id,
                            InvStockItem.tally_name == sname,
                        ).limit(1)
                    )).scalar_one_or_none()
                    if existing is not None:
                        s_skip += 1; continue
                    async with db.begin_nested():
                        db.add(InvStockItem(
                            id=uuid.uuid4(), org_node_id=node.id,
                            tally_name=sname[:255], item_name=sname[:255],
                            stock_group=((s.get("group") or "")[:255] or None),
                            base_unit=((s.get("unit") or "")[:20] or None),
                            opening_balance=_dec(0),
                            opening_value=_dec(s.get("closing_value")),
                            current_stock=_dec(s.get("closing_value")),
                            is_synced=True, is_active=True,
                            last_synced_from_tally=datetime.now(),
                        ))
                    s_ins += 1
                except Exception:
                    s_err += 1
                    log.exception("Stock item failed")

        await db.commit()
        log.info(
            "Done. Vouchers: ins=%d skip=%d err=%d | Ledgers: contacts=%d vendors=%d skip=%d err=%d | Stock: ins=%d skip=%d err=%d",
            v_ins, v_skip, v_err, l_contacts, l_vendors, l_skip, l_err,
            s_ins, s_skip, s_err,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--company", required=True)
    p.add_argument("--from", dest="from_date", required=True, help="YYYY-MM-DD")
    p.add_argument("--to", dest="to_date", required=True, help="YYYY-MM-DD")
    args = p.parse_args()
    asyncio.run(pull(args.company, args.from_date, args.to_date))


if __name__ == "__main__":
    main()
