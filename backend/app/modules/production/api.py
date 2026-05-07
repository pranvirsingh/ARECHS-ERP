# backend/app/modules/production/api.py
"""
Public interface for the Production module.
Other modules MUST import from here, never from models/services directly.
"""
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.production.services import ProductionService


async def get_batch_status(db: AsyncSession, batch_id: uuid.UUID) -> str | None:
    """Get batch status. Used by Quality module."""
    svc = ProductionService(db)
    batch = await svc.get_batch(batch_id)
    return batch.status if batch else None


async def get_batches_for_product(
    db: AsyncSession, product_id: str, org_node_ids: list[uuid.UUID]
) -> list[dict]:
    """Get batches for a product. Used by Operations/Quality."""
    svc = ProductionService(db)
    batches, _ = await svc.list_batches(org_node_ids)
    return [
        {"id": str(b.id), "batch_no": b.batch_no, "status": b.status}
        for b in batches if b.product_id == product_id
    ]


async def get_recipe_items(
    db: AsyncSession, product_id: str
) -> list[dict]:
    """Get recipe RM items for a product.
    Called by Procurement to build cost sheets.
    Procurement imports RM quantities from recipe, then applies current market prices.
    """
    svc = ProductionService(db)
    items = await svc.get_recipe_items_for_product(product_id)
    return [
        {
            "raw_material_id": item.raw_material_id,
            "raw_material_name": item.raw_material_name,
            "quantity": item.quantity,
            "unit": item.unit,
        }
        for item in items
    ]


async def get_recipe_cost(db: AsyncSession, recipe_id: uuid.UUID) -> dict | None:
    """Get recipe with cost overhead fields. Used by Procurement cost sheet.
    Returns dict with total_finished_good, power_fuel, labor, packing_cost,
    other_overhead, and recipe items with quantities.
    """
    svc = ProductionService(db)
    recipe = await svc.get_recipe_with_cost(recipe_id)
    if not recipe:
        return None
    return {
        "recipe_id": recipe.id,
        "product_id": recipe.product_id,
        "total_finished_good": recipe.total_finished_good,
        "power_fuel": recipe.power_fuel,
        "labor": recipe.labor,
        "packing_cost": recipe.packing_cost,
        "other_overhead": recipe.other_overhead,
        "items": [
            {
                "raw_material_id": item.raw_material_id,
                "raw_material_name": item.raw_material_name,
                "quantity": item.quantity,
                "unit": item.unit,
            }
            for item in recipe.items
        ],
    }


async def get_sop(db: AsyncSession, sop_id: uuid.UUID) -> dict | None:
    """Get SOP details. Used by Quality module for batch testing against specs."""
    from app.modules.production.models import SOP
    result = await db.execute(select(SOP).where(SOP.id == sop_id))
    sop = result.scalar_one_or_none()
    if not sop:
        return None
    return {
        "id": str(sop.id),
        "sop_name": sop.sop_name,
        "reactor_id": str(sop.reactor_id) if sop.reactor_id else None,
        "product_id": sop.product_id,
        "description": sop.description,
        "plant_type": sop.plant_type,
    }


async def get_sop_raw_materials(db: AsyncSession, sop_id: uuid.UUID) -> list[dict]:
    """Get SOP raw material specs. Used by Quality for parameter range validation."""
    from app.modules.production.models import SOPRawMaterial
    result = await db.execute(select(SOPRawMaterial).where(SOPRawMaterial.sop_id == sop_id))
    return [
        {
            "raw_material_id": str(rm.raw_material_id) if rm.raw_material_id else None,
            "raw_material_name": rm.raw_material_name,
            "parameter_id": rm.parameter_id,
            "parameter_name": rm.parameter_name,
            "param_range_min": rm.param_range_min,
            "param_range_max": rm.param_range_max,
        }
        for rm in result.scalars().all()
    ]


async def get_reactor(db: AsyncSession, reactor_id: uuid.UUID) -> dict | None:
    """Get reactor details. Used by Quality module."""
    from app.modules.production.models import Reactor
    result = await db.execute(select(Reactor).where(Reactor.id == reactor_id))
    r = result.scalar_one_or_none()
    if not r:
        return None
    return {
        "id": str(r.id),
        "reactor_name": r.reactor_name,
        "description": r.description,
        "capacity": str(r.capacity) if r.capacity else None,
        "plant_type": r.plant_type,
        "is_active": r.is_active,
    }
