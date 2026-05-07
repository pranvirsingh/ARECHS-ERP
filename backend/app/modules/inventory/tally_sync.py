"""Sync stock items, godowns, and stock levels from Tally Bridge.

Uses app.core.tally_client to call Tally Bridge read endpoints.
Runs as a background task on startup and repeats every 15 minutes.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.core.models.tally import TallyCompanyMap
from app.core.tally_client import TallyBridgeClient
from app.modules.inventory.models import InvStockItem, InvGodown, InvGodownStock

logger = logging.getLogger(__name__)

# System user UUID for automated sync operations
SYSTEM_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")

SYNC_INTERVAL_SECONDS = 15 * 60  # 15 minutes


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def sync_stock_items_from_tally(
    db: AsyncSession,
    client: TallyBridgeClient,
    tally_company: str,
    org_node_id: uuid.UUID,
) -> dict:
    """Fetch stock items from Tally Bridge and upsert into inv_stock_item.

    Matches by tally_name within the org_node. Creates new or updates existing.
    """
    try:
        items = await client.get_stock(company=tally_company)
    except Exception as exc:
        logger.error("Failed to fetch stock items from Tally for %s: %s", tally_company, exc)
        return {"error": str(exc), "synced_count": 0, "created": 0, "updated": 0}

    created_count = 0
    updated_count = 0

    for item_data in items:
        tally_name = item_data.get("name", "")
        if not tally_name:
            continue

        result = await db.execute(
            select(InvStockItem).where(
                InvStockItem.tally_name == tally_name,
                InvStockItem.org_node_id == org_node_id,
            )
        )
        existing = result.scalar_one_or_none()

        now = _utcnow()
        if existing:
            existing.stock_group = item_data.get("stock_group") or existing.stock_group
            existing.stock_category = item_data.get("stock_category") or existing.stock_category
            existing.base_unit = item_data.get("base_unit") or existing.base_unit
            existing.opening_balance = Decimal(str(item_data.get("opening_balance", 0)))
            existing.opening_value = Decimal(str(item_data.get("opening_value", 0)))
            existing.current_stock = Decimal(str(item_data.get("closing_balance", item_data.get("opening_balance", 0))))
            existing.hsn_code = item_data.get("hsn_code") or existing.hsn_code
            existing.gst_rate = Decimal(str(item_data["gst_rate"])) if item_data.get("gst_rate") else existing.gst_rate
            existing.last_synced_from_tally = now
            existing.is_synced = True
            existing.updated_by = SYSTEM_USER_ID
            updated_count += 1
        else:
            new_item = InvStockItem(
                id=uuid.uuid4(),
                org_node_id=org_node_id,
                tally_name=tally_name,
                item_name=tally_name,
                stock_group=item_data.get("stock_group"),
                stock_category=item_data.get("stock_category"),
                base_unit=item_data.get("base_unit"),
                opening_balance=Decimal(str(item_data.get("opening_balance", 0))),
                opening_value=Decimal(str(item_data.get("opening_value", 0))),
                current_stock=Decimal(str(item_data.get("closing_balance", item_data.get("opening_balance", 0)))),
                hsn_code=item_data.get("hsn_code"),
                gst_rate=Decimal(str(item_data["gst_rate"])) if item_data.get("gst_rate") else None,
                last_synced_from_tally=now,
                is_synced=True,
                is_active=True,
                created_by=SYSTEM_USER_ID,
            )
            db.add(new_item)
            created_count += 1

    await db.flush()
    logger.info(
        "Stock items sync for %s: %d total, %d created, %d updated",
        tally_company, len(items), created_count, updated_count,
    )
    return {"synced_count": len(items), "created": created_count, "updated": updated_count}


async def sync_godowns_from_tally(
    db: AsyncSession,
    client: TallyBridgeClient,
    tally_company: str,
    org_node_id: uuid.UUID,
) -> dict:
    """Fetch godowns from Tally Bridge and upsert into inv_godown.

    Two-pass approach:
    1. Create/update all godowns without parent linkage
    2. Link parent godowns by name
    """
    try:
        godowns = await client.get_godowns(company=tally_company)
    except Exception as exc:
        logger.error("Failed to fetch godowns from Tally for %s: %s", tally_company, exc)
        return {"error": str(exc), "synced_count": 0, "created": 0, "updated": 0}

    created_count = 0
    updated_count = 0
    godown_map: dict[str, InvGodown] = {}

    # Pass 1: Create/update godowns without parent linkage
    now = _utcnow()
    for gd_data in godowns:
        tally_name = gd_data.get("name", "")
        if not tally_name:
            continue

        result = await db.execute(
            select(InvGodown).where(
                InvGodown.tally_name == tally_name,
                InvGodown.org_node_id == org_node_id,
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.last_synced_from_tally = now
            existing.address = gd_data.get("address") or existing.address
            existing.updated_by = SYSTEM_USER_ID
            godown_map[tally_name] = existing
            updated_count += 1
        else:
            new_godown = InvGodown(
                id=uuid.uuid4(),
                org_node_id=org_node_id,
                tally_name=tally_name,
                godown_name=tally_name,
                address=gd_data.get("address"),
                last_synced_from_tally=now,
                is_active=True,
                created_by=SYSTEM_USER_ID,
            )
            db.add(new_godown)
            godown_map[tally_name] = new_godown
            created_count += 1

    await db.flush()

    # Pass 2: Link parent godowns
    for gd_data in godowns:
        tally_name = gd_data.get("name", "")
        parent_name = gd_data.get("parent")
        if not parent_name or not tally_name:
            continue

        godown = godown_map.get(tally_name)
        parent = godown_map.get(parent_name)
        if godown and parent:
            godown.parent_godown_id = parent.id

    await db.flush()
    logger.info(
        "Godowns sync for %s: %d total, %d created, %d updated",
        tally_company, len(godowns), created_count, updated_count,
    )
    return {"synced_count": len(godowns), "created": created_count, "updated": updated_count}


async def sync_godown_stock_from_tally(
    db: AsyncSession,
    client: TallyBridgeClient,
    tally_company: str,
    org_node_id: uuid.UUID,
) -> dict:
    """Sync per-godown stock levels from Tally Bridge.

    Uses the /stock endpoint which returns items with godown-wise breakdowns.
    Upserts InvGodownStock rows keyed by (stock_item, godown).
    """
    try:
        stock_data = await client.get_stock(company=tally_company)
    except Exception as exc:
        logger.error("Failed to fetch godown stock from Tally for %s: %s", tally_company, exc)
        return {"error": str(exc), "synced_count": 0, "created": 0, "updated": 0}

    # Pre-load lookup maps for this org
    items_result = await db.execute(
        select(InvStockItem).where(
            InvStockItem.org_node_id == org_node_id,
            InvStockItem.is_synced == True,  # noqa: E712
        )
    )
    item_by_name: dict[str, InvStockItem] = {
        si.tally_name: si for si in items_result.scalars().all() if si.tally_name
    }

    godowns_result = await db.execute(
        select(InvGodown).where(InvGodown.org_node_id == org_node_id)
    )
    godown_by_name: dict[str, InvGodown] = {
        gd.tally_name: gd for gd in godowns_result.scalars().all() if gd.tally_name
    }

    created_count = 0
    updated_count = 0
    now = _utcnow()

    for item_data in stock_data:
        item_name = item_data.get("name", "")
        stock_item = item_by_name.get(item_name)
        if not stock_item:
            continue

        godown_details = item_data.get("godown_details") or item_data.get("godowns") or []
        for gd_detail in godown_details:
            gd_name = gd_detail.get("name") or gd_detail.get("godown_name", "")
            godown = godown_by_name.get(gd_name)
            if not godown:
                continue

            qty = Decimal(str(gd_detail.get("quantity", gd_detail.get("closing_balance", 0))))
            value = Decimal(str(gd_detail.get("value", gd_detail.get("closing_value", 0))))

            result = await db.execute(
                select(InvGodownStock).where(
                    InvGodownStock.stock_item_id == stock_item.id,
                    InvGodownStock.godown_id == godown.id,
                )
            )
            existing = result.scalar_one_or_none()

            if existing:
                existing.quantity = qty
                existing.value = value
                existing.last_synced_from_tally = now
                existing.updated_by = SYSTEM_USER_ID
                updated_count += 1
            else:
                new_gs = InvGodownStock(
                    id=uuid.uuid4(),
                    stock_item_id=stock_item.id,
                    godown_id=godown.id,
                    quantity=qty,
                    value=value,
                    last_synced_from_tally=now,
                    created_by=SYSTEM_USER_ID,
                )
                db.add(new_gs)
                created_count += 1

    await db.flush()
    logger.info(
        "Godown stock sync for %s: %d created, %d updated",
        tally_company, created_count, updated_count,
    )
    return {"synced_count": created_count + updated_count, "created": created_count, "updated": updated_count}


async def run_full_tally_sync(db: AsyncSession) -> dict:
    """Run a full inventory sync for all active Tally company mappings.

    Iterates TallyCompanyMap, connects to the correct bridge per company,
    and syncs stock items, godowns, then godown stock in order.
    """
    result = await db.execute(
        select(TallyCompanyMap).where(TallyCompanyMap.is_active.is_(True))
    )
    mappings = result.scalars().all()

    if not mappings:
        logger.info("No active Tally company mappings found, skipping sync")
        return {"companies_synced": 0}

    all_results: dict[str, dict] = {}

    for mapping in mappings:
        company_name = mapping.tally_company_name
        org_node_id = mapping.org_node_id
        client = TallyBridgeClient(mapping.tally_bridge_url)

        logger.info("Starting Tally inventory sync for company: %s", company_name)

        items_result = await sync_stock_items_from_tally(db, client, company_name, org_node_id)
        godowns_result = await sync_godowns_from_tally(db, client, company_name, org_node_id)
        godown_stock_result = await sync_godown_stock_from_tally(db, client, company_name, org_node_id)

        await db.commit()

        all_results[company_name] = {
            "stock_items": items_result,
            "godowns": godowns_result,
            "godown_stock": godown_stock_result,
        }
        logger.info("Completed Tally inventory sync for company: %s", company_name)

    return {"companies_synced": len(mappings), "results": all_results}


async def tally_sync_scheduler() -> None:
    """Background loop that runs full Tally inventory sync every 15 minutes.

    Called from the application lifespan. Catches all exceptions to prevent
    the loop from dying.
    """
    logger.info("Tally inventory sync scheduler started (interval: %ds)", SYNC_INTERVAL_SECONDS)

    while True:
        try:
            async with async_session() as db:
                result = await run_full_tally_sync(db)
                logger.info("Scheduled inventory sync completed: %s", result)
        except asyncio.CancelledError:
            logger.info("Tally inventory sync scheduler cancelled")
            break
        except Exception:
            logger.exception("Error in scheduled Tally inventory sync")

        await asyncio.sleep(SYNC_INTERVAL_SECONDS)
