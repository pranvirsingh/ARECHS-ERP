"""
Historical backfill for Tally vouchers — every voucher kind, every per-FY company.

Idempotent: ALTERID + master_id dedup. Safe to re-run.

Usage:
  docker compose exec backend python scripts/tally_backfill.py --months 24
  docker compose exec backend python scripts/tally_backfill.py --kinds Sales,Purchase
  docker compose exec backend python scripts/tally_backfill.py --company RMCPL_2425
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import date, timedelta

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("backfill")


DEFAULT_KINDS = ("ALL",)  # one pass per company, every Tally voucher type


async def backfill(
    months: int,
    only_company: str | None,
    kinds: tuple[str, ...],
    batch: int,
) -> None:
    from sqlalchemy import select

    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.modules.tally_sync.bridge_client import BridgeClient
    from app.modules.tally_sync.services import sync_one_company_voucher_type

    cutoff = date.today() - timedelta(days=months * 31)
    log.info("Backfilling %s since %s (months=%d, batch=%d)", ", ".join(kinds), cutoff, months, batch)

    bridge = BridgeClient()
    try:
        h = await bridge.health()
        log.info("Bridge healthy: tally_host=%s tally_port=%s latency_ms=%s",
                 h.get("host"), h.get("port"), h.get("latency_ms"))
    except Exception as e:
        log.error("Bridge unreachable: %s", e)
        sys.exit(1)

    async with async_session() as db:
        nodes = (await db.execute(select(OrgNode))).scalars().all()

        # Build (org_node, key) pairs
        pairs: list[tuple] = []
        for node in nodes:
            keys = list(node.tally_company_keys or [])
            if not keys and node.tally_company_key:
                keys = [node.tally_company_key]
            for k in keys:
                if only_company and k != only_company:
                    continue
                pairs.append((node, k))

        if not pairs:
            log.error("No (org_node, tally_company_key) pairs found%s",
                      f" matching {only_company!r}" if only_company else "")
            sys.exit(2)

        for node, key in pairs:
            log.info("=== %s on %s (%s) ===", key, node.name, node.id)
            for kind in kinds:
                total_pulled = 0
                iteration = 0
                # In-memory master_id cursor — backfill paginates by master_id
                # because most existing vouchers have alter_id=0 (unmodified).
                cursor_master_id = 0
                while True:
                    iteration += 1
                    r = await sync_one_company_voucher_type(
                        db,
                        org_node_id=node.id,
                        tally_company_key=key,
                        voucher_type=kind,
                        bridge_client=bridge,
                        batch_limit=batch,
                        since_master_id_override=cursor_master_id,
                    )
                    log.info(
                        "%s/%s iter %d: pulled=%d matched=%d unmatched=%d updated=%d cancelled=%d errors=%d max_alter=%d max_master=%d",
                        key, kind, iteration,
                        r.pulled, r.matched, r.unmatched, r.updated, r.cancelled, r.errors,
                        r.new_max_alter_id, r.new_max_master_id,
                    )
                    total_pulled += r.pulled
                    if r.pulled < batch:
                        break
                    if r.new_max_master_id <= cursor_master_id:
                        log.warning("%s/%s: cursor stalled at master_id=%d, breaking",
                                    key, kind, cursor_master_id)
                        break
                    cursor_master_id = r.new_max_master_id
                    if iteration > 500:
                        log.error("%s/%s: aborting after %d iterations (safety)", key, kind, iteration)
                        break
                log.info("%s/%s done: total_pulled=%d final_master_id=%d", key, kind, total_pulled, cursor_master_id)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--months", type=int, default=24)
    p.add_argument("--company", type=str, default=None,
                   help="Single tally_company_key (e.g. RMCPL_2425, SCPL_2526, CETL)")
    p.add_argument("--kinds", type=str, default=",".join(DEFAULT_KINDS),
                   help="Comma-separated voucher kinds")
    p.add_argument("--batch", type=int, default=500)
    args = p.parse_args()

    kinds = tuple(k.strip() for k in args.kinds.split(",") if k.strip())
    asyncio.run(backfill(args.months, args.company, kinds, args.batch))


if __name__ == "__main__":
    main()
