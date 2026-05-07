"""
One-shot 12-month historical backfill for Sales vouchers.
Idempotent — uses ALTERID upsert. Safe to re-run.

Usage:
  cd backend
  DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs \\
    PYTHONPATH=. python3 scripts/tally_backfill_sales.py --months 12

  # Single company:
  python3 scripts/tally_backfill_sales.py --months 12 --company RMCPL

  # Tiny test batch:
  python3 scripts/tally_backfill_sales.py --months 1 --company RMCPL --batch 10
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import date, timedelta

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("backfill")


async def backfill(months: int, only_company: str | None = None, batch: int = 500) -> None:
    # Imports inside the function so logging is configured before SQLAlchemy logs
    from sqlalchemy import select

    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.modules.tally_sync.bridge_client import BridgeClient
    from app.modules.tally_sync.services import sync_one_company_voucher_type

    cutoff = date.today() - timedelta(days=months * 31)
    log.info("Backfilling Sales vouchers since %s (months=%d, batch=%d)", cutoff, months, batch)
    if only_company:
        log.info("Filtering to single company: %s", only_company)

    bridge = BridgeClient()

    # Health check first
    try:
        h = await bridge.health()
        log.info("Bridge healthy: tally_host=%s tally_port=%s latency_ms=%s",
                 h.get("host"), h.get("port"), h.get("latency_ms"))
    except Exception as e:
        log.error("Bridge unreachable: %s", e)
        sys.exit(1)

    async with async_session() as db:
        q = select(OrgNode).where(OrgNode.tally_company_key.isnot(None))
        if only_company:
            q = q.where(OrgNode.tally_company_key == only_company)
        nodes = (await db.execute(q)).scalars().all()

        if not nodes:
            log.error(
                "No org_nodes with tally_company_key set%s",
                f" (filter={only_company!r})" if only_company else "",
            )
            sys.exit(2)

        for node in nodes:
            log.info("=== %s (%s) ===", node.tally_company_key, node.id)
            total_pulled = 0
            iteration = 0
            while True:
                iteration += 1
                r = await sync_one_company_voucher_type(
                    db,
                    org_node_id=node.id,
                    tally_company_key=node.tally_company_key,
                    voucher_type="Sales",
                    bridge_client=bridge,
                    batch_limit=batch,
                )
                log.info(
                    "%s iter %d: pulled=%d matched=%d unmatched=%d updated=%d cancelled=%d errors=%d max_alter=%d",
                    node.tally_company_key, iteration,
                    r.pulled, r.matched, r.unmatched, r.updated, r.cancelled, r.errors,
                    r.new_max_alter_id,
                )
                total_pulled += r.pulled
                # Termination: bridge returned fewer than batch (drained) or zero (caught up)
                if r.pulled < batch:
                    break
                # Safety: bail if we somehow loop forever
                if iteration > 200:
                    log.error("%s: aborting after %d iterations (safety)", node.tally_company_key, iteration)
                    break
            log.info("%s done: total_pulled=%d", node.tally_company_key, total_pulled)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--months", type=int, default=12, help="How many months of history to pull (default: 12)")
    p.add_argument("--company", type=str, default=None, help="Single company key (RMCPL/SCPL/CETL/RMCPCPL)")
    p.add_argument("--batch", type=int, default=500, help="Max vouchers per delta call (default: 500)")
    args = p.parse_args()
    asyncio.run(backfill(args.months, args.company, args.batch))


if __name__ == "__main__":
    main()
