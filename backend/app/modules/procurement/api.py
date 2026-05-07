"""
Public interface for the Procurement module.
Other modules MUST import from here, never from models/services directly.
"""
import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.procurement.models import (
    BillApproval,
    CostSheet,
    Indent,
    PaymentApproval,
    Vendor,
)


async def get_vendor_name(db: AsyncSession, vendor_id: uuid.UUID) -> str | None:
    """Get vendor name. Used by Operations for transport billing."""
    result = await db.execute(select(Vendor.company_name).where(Vendor.id == vendor_id))
    return result.scalar_one_or_none()


async def get_vendor(db: AsyncSession, vendor_id: uuid.UUID) -> dict | None:
    """Get full vendor info for cross-module use (e.g. Sales quoting, Operations dispatch)."""
    result = await db.execute(select(Vendor).where(Vendor.id == vendor_id))
    vendor = result.scalar_one_or_none()
    if not vendor:
        return None
    return {
        "id": vendor.id,
        "company_name": vendor.company_name,
        "vendor_name": vendor.vendor_name,
        "vendor_type": vendor.vendor_type,
        "email": vendor.email,
        "phone": vendor.phone,
        "gstin": vendor.gstin,
        "pan": vendor.pan,
        "address": vendor.address,
        "billing_address": vendor.billing_address,
        "shipping_address": vendor.shipping_address,
        "state": vendor.state,
        "country": vendor.country,
        "is_active": vendor.is_active,
    }


async def get_vendor_by_name(
    db: AsyncSession, company_name: str, org_node_id: uuid.UUID
) -> dict | None:
    """Lookup vendor by company name within an org. Used by Sales for vendor matching."""
    result = await db.execute(
        select(Vendor).where(
            Vendor.company_name == company_name,
            Vendor.org_node_id == org_node_id,
        )
    )
    vendor = result.scalar_one_or_none()
    if not vendor:
        return None
    return {
        "id": vendor.id,
        "company_name": vendor.company_name,
        "vendor_type": vendor.vendor_type,
        "is_active": vendor.is_active,
    }


async def list_active_vendors(
    db: AsyncSession, org_node_ids: list[uuid.UUID]
) -> list[dict]:
    """List active vendors. Used by Operations for transporter selection."""
    result = await db.execute(
        select(Vendor)
        .where(Vendor.org_node_id.in_(org_node_ids), Vendor.is_active == True)
        .order_by(Vendor.company_name)
    )
    return [
        {
            "id": v.id,
            "company_name": v.company_name,
            "vendor_type": v.vendor_type,
        }
        for v in result.scalars().all()
    ]


async def get_product_cost(
    db: AsyncSession, product_id: str, org_node_id: uuid.UUID
) -> Decimal | None:
    """Get current finished goods cost for a product.
    Used by Production to show cost on batch detail page.
    """
    result = await db.execute(
        select(CostSheet.finished_good_cost).where(
            CostSheet.product_id == product_id,
            CostSheet.org_node_id == org_node_id,
            CostSheet.is_current == True,
        )
    )
    return result.scalar_one_or_none()


async def get_pending_indents_count(
    db: AsyncSession, org_node_ids: list[uuid.UUID]
) -> int:
    """Count pending indents. Used by dashboard."""
    result = await db.execute(
        select(func.count(Indent.id)).where(
            Indent.org_node_id.in_(org_node_ids),
            Indent.status == "pending_approval",
        )
    )
    return result.scalar_one()


async def get_pending_bills_count(
    db: AsyncSession, org_node_ids: list[uuid.UUID]
) -> int:
    """Count pending bill approvals. Used by dashboard."""
    result = await db.execute(
        select(func.count(BillApproval.id)).where(
            BillApproval.org_node_id.in_(org_node_ids),
            BillApproval.bill_status == "pending",
        )
    )
    return result.scalar_one()


async def get_pending_payments_count(
    db: AsyncSession, org_node_ids: list[uuid.UUID]
) -> int:
    """Count pending payment approvals. Used by dashboard."""
    result = await db.execute(
        select(func.count(PaymentApproval.id)).where(
            PaymentApproval.org_node_id.in_(org_node_ids),
            PaymentApproval.payment_status == "pending",
        )
    )
    return result.scalar_one()


async def get_bill_approval_for_po(
    db: AsyncSession, purchase_order_id: uuid.UUID
) -> dict | None:
    """Get bill approval linked to a PO. Used by Sales for payment tracking."""
    result = await db.execute(
        select(BillApproval).where(BillApproval.purchase_order_id == purchase_order_id)
    )
    bill = result.scalar_one_or_none()
    if not bill:
        return None
    return {
        "id": bill.id,
        "bill_status": bill.bill_status,
        "final_payable_amount": bill.final_payable_amount,
        "invoice_number": bill.invoice_number,
        "invoice_date": bill.invoice_date,
    }


async def get_pending_indents(
    db: AsyncSession, org_node_ids: list[uuid.UUID]
) -> list[dict]:
    """Get pending indents for given org nodes. Used by Inventory/Stores to see their requisitions."""
    from app.modules.procurement.models import Indent
    result = await db.execute(
        select(Indent).where(
            Indent.org_node_id.in_(org_node_ids),
            Indent.status.in_(["draft", "submitted", "pending_approval"]),
        )
    )
    return [
        {
            "id": str(i.id),
            "indent_no": i.indent_no,
            "indent_type": i.indent_type,
            "status": i.status,
            "priority": i.priority,
            "department_name": i.department_name,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in result.scalars().all()
    ]


async def get_indent_items(db: AsyncSession, indent_id: uuid.UUID) -> list[dict]:
    """Get indent line items. Used by Inventory/Stores."""
    from app.modules.procurement.models import IndentItem
    result = await db.execute(
        select(IndentItem).where(IndentItem.indent_id == indent_id)
    )
    return [
        {
            "id": str(item.id),
            "item_name": item.item_name,
            "item_specifications": item.item_specifications,
            "required_qty": str(item.required_qty) if item.required_qty else None,
            "unit": item.unit,
        }
        for item in result.scalars().all()
    ]
