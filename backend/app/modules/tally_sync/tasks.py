"""APScheduler registration for tally_sync periodic jobs."""
from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.core.database import async_session
from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.services import sync_all_companies_sales

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _run_sales_sync_job():
    bridge = BridgeClient()
    async with async_session() as db:
        results = await sync_all_companies_sales(db, bridge)
        for r in results:
            logger.info(
                "tally_sync %s/%s pulled=%d matched=%d unmatched=%d updated=%d cancelled=%d errors=%d",
                r.org_node_id, r.voucher_type,
                r.pulled, r.matched, r.unmatched, r.updated, r.cancelled, r.errors,
            )


def start_scheduler():
    global _scheduler
    if not settings.TALLY_SYNC_ENABLED:
        logger.info("tally_sync disabled via TALLY_SYNC_ENABLED=false")
        return None
    if _scheduler is not None:
        return _scheduler

    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _run_sales_sync_job,
        trigger=IntervalTrigger(seconds=settings.TALLY_SYNC_INTERVAL_SECONDS),
        id="tally_sync_sales",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60,
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "tally_sync scheduler started, interval=%ds", settings.TALLY_SYNC_INTERVAL_SECONDS
    )
    return _scheduler


def stop_scheduler():
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
