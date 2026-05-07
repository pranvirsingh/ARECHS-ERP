"""
Initial Tally stock/godown sync script.

Not a SQL migration. Pulls data from Tally Bridge read API:
  - Stock items from GET /stock-items
  - Godowns from GET /godowns
  - Stock summary from GET /stock-summary (godown-wise balances)

Upserts into inv_stock_item, inv_godown, and inv_godown_stock tables.

This script can be re-run safely; it uses tally_name as the natural key
for upsert (insert on first run, update on subsequent runs).

Run: python -m backend.migrations.data.018_inventory_tally_sync
"""

import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)

# Tally Bridge base URLs (two instances: chemicals + RREPL)
DEFAULT_TALLY_BRIDGE_URL = "http://localhost:8080"


def safe_decimal(val) -> Decimal:
    if val is None:
        return Decimal("0")
    try:
        return Decimal(str(val))
    except Exception:
        return Decimal("0")


def safe_str(val, max_len: int = 255) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s[:max_len] if s else None


# ---------------------------------------------------------------------------
# Fetch from Tally Bridge
# ---------------------------------------------------------------------------

async def fetch_stock_items(bridge_url: str) -> list[dict[str, Any]]:
    """GET /stock-items from Tally Bridge."""
    logger.info("Fetching stock items from %s/stock-items ...", bridge_url)
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.get(f"{bridge_url}/stock-items")
        resp.raise_for_status()
        items = resp.json()
    logger.info("Fetched %d stock items from Tally Bridge", len(items))
    return items


async def fetch_godowns(bridge_url: str) -> list[dict[str, Any]]:
    """GET /godowns from Tally Bridge."""
    logger.info("Fetching godowns from %s/godowns ...", bridge_url)
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.get(f"{bridge_url}/godowns")
        resp.raise_for_status()
        godowns = resp.json()
    logger.info("Fetched %d godowns from Tally Bridge", len(godowns))
    return godowns


async def fetch_stock_summary(bridge_url: str) -> list[dict[str, Any]]:
    """GET /stock-summary from Tally Bridge (godown-wise stock)."""
    logger.info("Fetching stock summary from %s/stock-summary ...", bridge_url)
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.get(f"{bridge_url}/stock-summary")
        resp.raise_for_status()
        summary = resp.json()
    logger.info("Fetched %d stock summary entries from Tally Bridge", len(summary))
    return summary


# ---------------------------------------------------------------------------
# Upsert stock items
# ---------------------------------------------------------------------------

async def upsert_stock_items(
    session: AsyncSession,
    items: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    """Upsert stock items. Uses tally_name as natural key."""
    stats = {"created": 0, "updated": 0, "errors": 0}
    now = datetime.now(timezone.utc)

    for item in items:
        tally_name = safe_str(item.get("name"))
        if not tally_name:
            continue

        try:
            result = await session.execute(
                text("SELECT id FROM inv_stock_item WHERE tally_name = :tally_name AND org_node_id = :org_node_id"),
                {"tally_name": tally_name, "org_node_id": str(org_node_id)},
            )
            existing = result.fetchone()

            if existing:
                await session.execute(
                    text("""
                        UPDATE inv_stock_item SET
                            stock_group = :stock_group,
                            stock_category = :stock_category,
                            base_unit = :base_unit,
                            hsn_code = :hsn_code,
                            gst_rate = :gst_rate,
                            opening_balance = :opening_balance,
                            opening_value = :opening_value,
                            current_stock = :current_stock,
                            last_synced_from_tally = :last_synced,
                            is_synced = true,
                            updated_by = :updated_by,
                            updated_at = :updated_at
                        WHERE id = :id
                    """),
                    {
                        "id": str(existing[0]),
                        "stock_group": safe_str(item.get("stock_group")),
                        "stock_category": safe_str(item.get("stock_category")),
                        "base_unit": safe_str(item.get("base_unit"), 20),
                        "hsn_code": safe_str(item.get("hsn_code"), 20),
                        "gst_rate": safe_decimal(item.get("gst_rate")),
                        "opening_balance": safe_decimal(item.get("opening_balance")),
                        "opening_value": safe_decimal(item.get("opening_value")),
                        "current_stock": safe_decimal(item.get("closing_balance", item.get("opening_balance"))),
                        "last_synced": now,
                        "updated_by": str(system_user_id),
                        "updated_at": now,
                    },
                )
                stats["updated"] += 1
            else:
                new_id = str(uuid.uuid4())
                await session.execute(
                    text("""
                        INSERT INTO inv_stock_item (
                            id, org_node_id, tally_name, item_name,
                            stock_group, stock_category, base_unit,
                            hsn_code, gst_rate,
                            opening_balance, opening_value, current_stock,
                            last_synced_from_tally, is_synced, is_active,
                            created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :tally_name, :item_name,
                            :stock_group, :stock_category, :base_unit,
                            :hsn_code, :gst_rate,
                            :opening_balance, :opening_value, :current_stock,
                            :last_synced, true, true,
                            :created_by, :created_at, :updated_at
                        )
                    """),
                    {
                        "id": new_id,
                        "org_node_id": str(org_node_id),
                        "tally_name": tally_name,
                        "item_name": tally_name,
                        "stock_group": safe_str(item.get("stock_group")),
                        "stock_category": safe_str(item.get("stock_category")),
                        "base_unit": safe_str(item.get("base_unit"), 20),
                        "hsn_code": safe_str(item.get("hsn_code"), 20),
                        "gst_rate": safe_decimal(item.get("gst_rate")),
                        "opening_balance": safe_decimal(item.get("opening_balance")),
                        "opening_value": safe_decimal(item.get("opening_value")),
                        "current_stock": safe_decimal(item.get("closing_balance", item.get("opening_balance"))),
                        "last_synced": now,
                        "created_by": str(system_user_id),
                        "created_at": now,
                        "updated_at": now,
                    },
                )
                stats["created"] += 1
        except Exception:
            logger.exception("Failed to upsert stock item: %s", tally_name)
            stats["errors"] += 1

    return stats


# ---------------------------------------------------------------------------
# Upsert godowns
# ---------------------------------------------------------------------------

async def upsert_godowns(
    session: AsyncSession,
    godowns: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    """Upsert godowns. Uses tally_name as natural key. Handles parent references."""
    stats = {"created": 0, "updated": 0, "errors": 0}
    now = datetime.now(timezone.utc)

    # First pass: create/update all godowns without parent references
    godown_name_to_id: dict[str, str] = {}

    # Load existing godowns for parent resolution
    result = await session.execute(
        text("SELECT id, tally_name FROM inv_godown WHERE org_node_id = :org_node_id"),
        {"org_node_id": str(org_node_id)},
    )
    for row in result.fetchall():
        godown_name_to_id[row[1]] = str(row[0])

    for godown in godowns:
        tally_name = safe_str(godown.get("name"))
        if not tally_name:
            continue

        try:
            if tally_name in godown_name_to_id:
                await session.execute(
                    text("""
                        UPDATE inv_godown SET
                            last_synced_from_tally = :last_synced,
                            updated_by = :updated_by,
                            updated_at = :updated_at
                        WHERE tally_name = :tally_name AND org_node_id = :org_node_id
                    """),
                    {
                        "tally_name": tally_name,
                        "org_node_id": str(org_node_id),
                        "last_synced": now,
                        "updated_by": str(system_user_id),
                        "updated_at": now,
                    },
                )
                stats["updated"] += 1
            else:
                new_id = str(uuid.uuid4())
                godown_name_to_id[tally_name] = new_id

                parent_name = safe_str(godown.get("parent"))
                parent_id = godown_name_to_id.get(parent_name) if parent_name else None

                await session.execute(
                    text("""
                        INSERT INTO inv_godown (
                            id, org_node_id, tally_name, godown_name,
                            parent_godown_id, last_synced_from_tally,
                            is_active, created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :tally_name, :godown_name,
                            :parent_godown_id, :last_synced,
                            true, :created_by, :created_at, :updated_at
                        )
                    """),
                    {
                        "id": new_id,
                        "org_node_id": str(org_node_id),
                        "tally_name": tally_name,
                        "godown_name": tally_name,
                        "parent_godown_id": parent_id,
                        "last_synced": now,
                        "created_by": str(system_user_id),
                        "created_at": now,
                        "updated_at": now,
                    },
                )
                stats["created"] += 1
        except Exception:
            logger.exception("Failed to upsert godown: %s", tally_name)
            stats["errors"] += 1

    # Second pass: update parent references for newly created godowns
    for godown in godowns:
        tally_name = safe_str(godown.get("name"))
        parent_name = safe_str(godown.get("parent"))
        if not tally_name or not parent_name:
            continue

        parent_id = godown_name_to_id.get(parent_name)
        if parent_id:
            try:
                await session.execute(
                    text("""
                        UPDATE inv_godown SET parent_godown_id = :parent_id
                        WHERE tally_name = :tally_name AND org_node_id = :org_node_id
                    """),
                    {
                        "parent_id": parent_id,
                        "tally_name": tally_name,
                        "org_node_id": str(org_node_id),
                    },
                )
            except Exception:
                logger.warning("Could not set parent for godown %s", tally_name)

    return stats


# ---------------------------------------------------------------------------
# Upsert godown stock levels
# ---------------------------------------------------------------------------

async def upsert_godown_stocks(
    session: AsyncSession,
    summary: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    """Upsert godown-wise stock levels from stock summary."""
    stats = {"upserted": 0, "skipped": 0, "errors": 0}
    now = datetime.now(timezone.utc)

    # Build lookups: tally_name -> UUID
    result = await session.execute(
        text("SELECT id, tally_name FROM inv_stock_item WHERE org_node_id = :org_node_id"),
        {"org_node_id": str(org_node_id)},
    )
    item_map = {row[1]: str(row[0]) for row in result.fetchall()}

    result = await session.execute(
        text("SELECT id, tally_name FROM inv_godown WHERE org_node_id = :org_node_id"),
        {"org_node_id": str(org_node_id)},
    )
    godown_map = {row[1]: str(row[0]) for row in result.fetchall()}

    for entry in summary:
        item_name = safe_str(entry.get("stock_item"))
        godown_name = safe_str(entry.get("godown"))
        if not item_name or not godown_name:
            stats["skipped"] += 1
            continue

        item_id = item_map.get(item_name)
        godown_id = godown_map.get(godown_name)
        if not item_id or not godown_id:
            stats["skipped"] += 1
            continue

        try:
            existing = await session.execute(
                text("""
                    SELECT id FROM inv_godown_stock
                    WHERE stock_item_id = :item_id AND godown_id = :godown_id
                """),
                {"item_id": item_id, "godown_id": godown_id},
            )
            row = existing.fetchone()

            if row:
                await session.execute(
                    text("""
                        UPDATE inv_godown_stock SET
                            quantity = :quantity, value = :value,
                            last_synced_from_tally = :last_synced,
                            updated_by = :updated_by, updated_at = :updated_at
                        WHERE id = :id
                    """),
                    {
                        "id": str(row[0]),
                        "quantity": safe_decimal(entry.get("closing_balance")),
                        "value": safe_decimal(entry.get("closing_value")),
                        "last_synced": now,
                        "updated_by": str(system_user_id),
                        "updated_at": now,
                    },
                )
            else:
                await session.execute(
                    text("""
                        INSERT INTO inv_godown_stock (
                            id, stock_item_id, godown_id,
                            quantity, value, last_synced_from_tally,
                            created_by, created_at, updated_at
                        ) VALUES (
                            :id, :stock_item_id, :godown_id,
                            :quantity, :value, :last_synced,
                            :created_by, :created_at, :updated_at
                        )
                    """),
                    {
                        "id": str(uuid.uuid4()),
                        "stock_item_id": item_id,
                        "godown_id": godown_id,
                        "quantity": safe_decimal(entry.get("closing_balance")),
                        "value": safe_decimal(entry.get("closing_value")),
                        "last_synced": now,
                        "created_by": str(system_user_id),
                        "created_at": now,
                        "updated_at": now,
                    },
                )
            stats["upserted"] += 1
        except Exception:
            logger.exception("Failed to upsert godown stock: %s @ %s", item_name, godown_name)
            stats["errors"] += 1

    return stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    bridge_url = os.environ.get("TALLY_BRIDGE_URL", DEFAULT_TALLY_BRIDGE_URL)
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(
        os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001")
    )
    system_user_id = uuid.UUID(
        os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001")
    )

    logger.info("=== Inventory Tally Sync ===")
    logger.info("Tally Bridge: %s", bridge_url)

    if not target_db_url:
        logger.error("DATABASE_URL not set. Cannot proceed.")
        return

    # Fetch from Tally Bridge
    try:
        stock_items = await fetch_stock_items(bridge_url)
        godowns = await fetch_godowns(bridge_url)
        stock_summary = await fetch_stock_summary(bridge_url)
    except httpx.HTTPError as e:
        logger.error("Failed to connect to Tally Bridge: %s", e)
        return

    engine = create_async_engine(target_db_url)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Upsert stock items
        item_stats = await upsert_stock_items(session, stock_items, org_node_id, system_user_id)
        logger.info(
            "Stock items: created=%d, updated=%d, errors=%d",
            item_stats["created"], item_stats["updated"], item_stats["errors"],
        )

        # Upsert godowns
        godown_stats = await upsert_godowns(session, godowns, org_node_id, system_user_id)
        logger.info(
            "Godowns: created=%d, updated=%d, errors=%d",
            godown_stats["created"], godown_stats["updated"], godown_stats["errors"],
        )

        # Upsert godown stock levels
        stock_stats = await upsert_godown_stocks(session, stock_summary, org_node_id, system_user_id)
        logger.info(
            "Godown stocks: upserted=%d, skipped=%d, errors=%d",
            stock_stats["upserted"], stock_stats["skipped"], stock_stats["errors"],
        )

        await session.commit()

    await engine.dispose()

    logger.info("=== Tally Sync Complete ===")
    total_errors = item_stats["errors"] + godown_stats["errors"] + stock_stats["errors"]
    if total_errors > 0:
        logger.warning("Total errors: %d", total_errors)


if __name__ == "__main__":
    asyncio.run(main())
