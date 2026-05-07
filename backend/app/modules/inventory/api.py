"""Public interface for the Inventory module.

Other modules (Production, Procurement, Sales, etc.) should import from here,
never from models or services directly. This keeps inter-module coupling to
a thin, stable API surface.
"""

from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inventory.models import InvStockItem, InvGodownStock
from app.modules.inventory.services import InventoryService


async def check_availability(
    db: AsyncSession, item_id: UUID, quantity: Decimal
) -> bool:
    """Check if sufficient stock is available for an item.

    Used by Production module before starting a batch, and by
    Procurement module to validate purchase requisitions.
    """
    svc = InventoryService(db)
    return await svc.check_availability(item_id, quantity)


async def get_stock_item(
    db: AsyncSession, item_id: UUID
) -> Optional[InvStockItem]:
    """Retrieve a stock item by ID.

    Used by Production and Procurement modules to look up item details
    (name, unit, HSN code, GST rate).
    """
    result = await db.execute(
        select(InvStockItem).where(InvStockItem.id == item_id)
    )
    return result.scalar_one_or_none()


async def get_stock_item_by_tally_name(
    db: AsyncSession, tally_name: str, org_node_id: UUID
) -> Optional[InvStockItem]:
    """Retrieve a stock item by its Tally name within an org node.

    Used during Tally voucher processing to map Tally stock items
    to ARECHS inventory records.
    """
    result = await db.execute(
        select(InvStockItem).where(
            InvStockItem.tally_name == tally_name,
            InvStockItem.org_node_id == org_node_id,
        )
    )
    return result.scalar_one_or_none()


async def get_stock_level(
    db: AsyncSession, item_id: UUID, godown_id: Optional[UUID] = None
) -> Decimal:
    """Get current stock level for an item, optionally in a specific godown.

    Used by Production module for BOM availability checks and by
    the Sales module to show stock info on quotes.
    """
    svc = InventoryService(db)
    return await svc.get_stock_level(item_id, godown_id)


async def reserve_stock(
    db: AsyncSession,
    item_id: UUID,
    quantity: Decimal,
    user_id: UUID,
    godown_id: Optional[UUID] = None,
) -> bool:
    """Reserve (deduct) stock for a production batch or sales order.

    Deducts from the item's current_stock. If godown_id is provided,
    also deducts from the specific godown stock record.

    Returns True if stock was sufficient and deducted, False otherwise.
    """
    item = await get_stock_item(db, item_id)
    if not item or item.current_stock < quantity:
        return False

    item.current_stock -= quantity
    item.updated_by = user_id

    if godown_id:
        result = await db.execute(
            select(InvGodownStock).where(
                InvGodownStock.stock_item_id == item_id,
                InvGodownStock.godown_id == godown_id,
            )
        )
        gs = result.scalar_one_or_none()
        if gs and gs.quantity >= quantity:
            gs.quantity -= quantity
            gs.updated_by = user_id
        elif gs:
            # Insufficient godown stock even though total is enough
            item.current_stock += quantity  # rollback
            return False

    await db.commit()
    return True


async def release_stock(
    db: AsyncSession,
    item_id: UUID,
    quantity: Decimal,
    user_id: UUID,
    godown_id: Optional[UUID] = None,
) -> bool:
    """Release previously reserved stock (e.g., cancelled order).

    Adds back to the item's current_stock and optionally to a godown.
    Returns True on success, False if item not found.
    """
    item = await get_stock_item(db, item_id)
    if not item:
        return False

    item.current_stock += quantity
    item.updated_by = user_id

    if godown_id:
        result = await db.execute(
            select(InvGodownStock).where(
                InvGodownStock.stock_item_id == item_id,
                InvGodownStock.godown_id == godown_id,
            )
        )
        gs = result.scalar_one_or_none()
        if gs:
            gs.quantity += quantity
            gs.updated_by = user_id

    await db.commit()
    return True
