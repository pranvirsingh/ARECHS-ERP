# backend/app/modules/trade/api.py
"""Public interface for the Trade module. Other modules import from here."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.trade.services import TradeService


async def get_import_shipment_status(
    db: AsyncSession, shipment_id: UUID
) -> dict | None:
    """Get import shipment status for cross-module queries."""
    svc = TradeService(db)
    return await svc.get_shipment_status(shipment_id)


async def get_import_shipment(
    db: AsyncSession, shipment_id: UUID
) -> dict | None:
    """Get full import shipment data for cross-module use (e.g. PDF generation)."""
    svc = TradeService(db)
    shipment = await svc.get_import_shipment(shipment_id)
    if not shipment:
        return None
    return {
        "id": shipment.id,
        "po_number": shipment.po_number,
        "vendor_name": shipment.vendor_name,
        "product_description": shipment.product_description,
        "quantity": shipment.quantity,
        "value": shipment.value,
        "currency": shipment.currency,
        "status": shipment.status,
        "current_step": shipment.current_step,
    }
