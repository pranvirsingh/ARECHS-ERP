"""
Public interface for the Operations module.
Other modules MUST import from here, never from models/services directly.
"""
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.operations.services import OperationsService


async def get_da_status(db: AsyncSession, da_id: uuid.UUID) -> str | None:
    """Get DA status. Used by Quality module to check dispatch readiness."""
    svc = OperationsService(db)
    da = await svc.get_da(da_id)
    return da.status if da else None


async def get_da_line_items(
    db: AsyncSession, da_id: uuid.UUID
) -> list[dict]:
    """Get line items for a DA. Used by Production to link batches to products."""
    svc = OperationsService(db)
    da = await svc.get_da(da_id)
    if not da:
        return []
    return [
        {
            "product_id": item.product_id,
            "description": item.description_of_goods,
            "quantity": item.quantity,
        }
        for item in da.line_items
    ]


async def get_open_das_for_product(
    db: AsyncSession, product_id: str, org_node_ids: list[uuid.UUID]
) -> int:
    """Count open DAs containing a specific product.
    Used by Procurement for demand planning."""
    svc = OperationsService(db)
    items, total = await svc.list_das(
        org_node_ids, status="factory_approved"
    )
    count = 0
    for da in items:
        for line_item in da.line_items:
            if line_item.product_id == product_id:
                count += 1
                break
    return count
