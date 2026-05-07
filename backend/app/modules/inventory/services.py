"""Inventory module services.

Contains business logic for stock items, godowns, stock transfers, min/max
alerts, equipment tracking, and asset allocations.
"""

import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.inventory.models import (
    InvStockItem,
    InvGodown,
    InvGodownStock,
    InvStockTransfer,
    InvStockAlert,
    InvEquipment,
    InvAsset,
)
from app.modules.inventory.schemas import (
    StockItemUpdate,
    StockTransferCreate,
    StockTransferReceive,
    EquipmentCreate,
    EquipmentUpdate,
    AssetCreate,
    AssetReturnRequest,
)

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _generate_transfer_number() -> str:
    """Generate a unique transfer number: ST-YYYYMMDD-XXXX."""
    now = _utcnow()
    short_id = uuid.uuid4().hex[:6].upper()
    return f"ST-{now.strftime('%Y%m%d')}-{short_id}"


class InventoryService:
    """Core inventory service for stock items, godowns, transfers, and alerts."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # Stock Items
    # ------------------------------------------------------------------

    async def list_stock_items(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 50,
        search: Optional[str] = None,
        category: Optional[str] = None,
        is_active: Optional[bool] = True,
    ) -> tuple[list[InvStockItem], int]:
        query = select(InvStockItem).where(
            InvStockItem.org_node_id.in_(org_node_ids),
        )
        if is_active is not None:
            query = query.where(InvStockItem.is_active == is_active)
        if search:
            pattern = f"%{search}%"
            query = query.where(
                InvStockItem.item_name.ilike(pattern)
                | InvStockItem.tally_name.ilike(pattern)
                | InvStockItem.item_code.ilike(pattern)
            )
        if category:
            query = query.where(InvStockItem.category == category)

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(InvStockItem.item_name)
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_stock_item(self, item_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> Optional[InvStockItem]:
        query = select(InvStockItem).where(InvStockItem.id == item_id)
        if org_node_ids is not None:
            query = query.where(InvStockItem.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def update_stock_item(
        self, item_id: uuid.UUID, data: StockItemUpdate, user_id: uuid.UUID
    ) -> Optional[InvStockItem]:
        item = await self.get_stock_item(item_id)
        if not item:
            return None
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        item.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(item)
        return item

    async def get_stock_level(
        self, item_id: uuid.UUID, godown_id: Optional[uuid.UUID] = None
    ) -> Decimal:
        """Get current stock level for an item, optionally in a specific godown."""
        if godown_id:
            result = await self.db.execute(
                select(InvGodownStock.quantity).where(
                    InvGodownStock.stock_item_id == item_id,
                    InvGodownStock.godown_id == godown_id,
                )
            )
            qty = result.scalar_one_or_none()
            return qty if qty is not None else Decimal("0")

        item = await self.get_stock_item(item_id)
        return item.current_stock if item else Decimal("0")

    async def check_availability(
        self, item_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        """Check if sufficient stock is available."""
        current = await self.get_stock_level(item_id)
        return current >= quantity

    # ------------------------------------------------------------------
    # Godowns
    # ------------------------------------------------------------------

    async def list_godowns(
        self,
        org_node_ids: list[uuid.UUID],
        search: Optional[str] = None,
        is_active: Optional[bool] = True,
        godown_type: Optional[str] = None,
    ) -> list[InvGodown]:
        query = select(InvGodown).where(
            InvGodown.org_node_id.in_(org_node_ids),
        )
        if is_active is not None:
            query = query.where(InvGodown.is_active == is_active)
        if search:
            query = query.where(InvGodown.godown_name.ilike(f"%{search}%"))
        if godown_type:
            query = query.where(InvGodown.godown_type == godown_type)
        query = query.order_by(InvGodown.godown_name)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_godown(self, godown_id: uuid.UUID) -> Optional[InvGodown]:
        result = await self.db.execute(
            select(InvGodown)
            .where(InvGodown.id == godown_id)
            .options(selectinload(InvGodown.godown_stocks))
        )
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Godown Stock
    # ------------------------------------------------------------------

    async def list_godown_stock(
        self,
        org_node_ids: list[uuid.UUID],
        godown_id: Optional[uuid.UUID] = None,
        stock_item_id: Optional[uuid.UUID] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[InvGodownStock], int]:
        query = (
            select(InvGodownStock)
            .join(InvStockItem, InvGodownStock.stock_item_id == InvStockItem.id)
            .where(InvStockItem.org_node_id.in_(org_node_ids))
        )
        if godown_id:
            query = query.where(InvGodownStock.godown_id == godown_id)
        if stock_item_id:
            query = query.where(InvGodownStock.stock_item_id == stock_item_id)

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------
    # Stock Transfers
    # ------------------------------------------------------------------

    async def create_transfer(
        self,
        data: StockTransferCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> InvStockTransfer:
        transfer = InvStockTransfer(
            id=uuid.uuid4(),
            org_node_id=org_node_id,
            transfer_number=_generate_transfer_number(),
            transfer_date=data.transfer_date,
            stock_item_id=data.stock_item_id,
            from_godown_id=data.from_godown_id,
            to_godown_id=data.to_godown_id,
            quantity=data.quantity,
            status="pending",
            remarks=data.remarks,
            created_by=user_id,
        )
        self.db.add(transfer)
        await self.db.commit()
        await self.db.refresh(transfer)
        return transfer

    async def list_transfers(
        self,
        org_node_ids: list[uuid.UUID],
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[InvStockTransfer], int]:
        query = select(InvStockTransfer).where(
            InvStockTransfer.org_node_id.in_(org_node_ids),
        )
        if status:
            query = query.where(InvStockTransfer.status == status)

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(InvStockTransfer.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_transfer(self, transfer_id: uuid.UUID) -> Optional[InvStockTransfer]:
        result = await self.db.execute(
            select(InvStockTransfer).where(InvStockTransfer.id == transfer_id)
        )
        return result.scalar_one_or_none()

    async def approve_transfer(
        self, transfer_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[InvStockTransfer]:
        transfer = await self.get_transfer(transfer_id)
        if not transfer or transfer.status != "pending":
            return None
        transfer.status = "approved"
        transfer.approved_by = user_id
        transfer.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(transfer)
        return transfer

    async def receive_transfer(
        self,
        transfer_id: uuid.UUID,
        data: StockTransferReceive,
        user_id: uuid.UUID,
    ) -> Optional[InvStockTransfer]:
        """Mark transfer as received and update godown stock levels."""
        transfer = await self.get_transfer(transfer_id)
        if not transfer or transfer.status not in ("approved", "in_transit"):
            return None

        transfer.status = "received"
        transfer.received_by = user_id
        transfer.received_date = date.today()
        transfer.received_qty = data.received_qty
        if data.remarks:
            transfer.remarks = (transfer.remarks or "") + f"\nReceived: {data.remarks}"
        transfer.updated_by = user_id

        # Deduct from source godown
        from_stock = await self._get_or_create_godown_stock(
            transfer.stock_item_id, transfer.from_godown_id, user_id
        )
        from_stock.quantity -= data.received_qty
        from_stock.updated_by = user_id

        # Add to destination godown
        to_stock = await self._get_or_create_godown_stock(
            transfer.stock_item_id, transfer.to_godown_id, user_id
        )
        to_stock.quantity += data.received_qty
        to_stock.updated_by = user_id

        await self.db.commit()
        await self.db.refresh(transfer)
        return transfer

    async def _get_or_create_godown_stock(
        self,
        stock_item_id: uuid.UUID,
        godown_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> InvGodownStock:
        result = await self.db.execute(
            select(InvGodownStock).where(
                InvGodownStock.stock_item_id == stock_item_id,
                InvGodownStock.godown_id == godown_id,
            )
        )
        gs = result.scalar_one_or_none()
        if gs:
            return gs
        gs = InvGodownStock(
            id=uuid.uuid4(),
            stock_item_id=stock_item_id,
            godown_id=godown_id,
            quantity=Decimal("0"),
            value=Decimal("0"),
            created_by=user_id,
        )
        self.db.add(gs)
        await self.db.flush()
        return gs

    # ------------------------------------------------------------------
    # Stock Alerts
    # ------------------------------------------------------------------

    async def list_alerts(
        self,
        org_node_ids: list[uuid.UUID],
        unacknowledged_only: bool = True,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[InvStockAlert], int]:
        query = select(InvStockAlert).where(
            InvStockAlert.org_node_id.in_(org_node_ids),
        )
        if unacknowledged_only:
            query = query.where(InvStockAlert.is_acknowledged == False)  # noqa: E712

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(InvStockAlert.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def acknowledge_alert(
        self, alert_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[InvStockAlert]:
        result = await self.db.execute(
            select(InvStockAlert).where(InvStockAlert.id == alert_id)
        )
        alert = result.scalar_one_or_none()
        if not alert:
            return None
        alert.is_acknowledged = True
        alert.acknowledged_by = user_id
        alert.acknowledged_at = _utcnow()
        alert.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(alert)
        return alert

    async def run_alert_check(
        self,
        org_node_ids: list[uuid.UUID],
        user_id: uuid.UUID,
    ) -> int:
        """Check all stock items for min/max/reorder violations. Create alerts for new violations."""
        items_result = await self.db.execute(
            select(InvStockItem).where(
                InvStockItem.org_node_id.in_(org_node_ids),
                InvStockItem.is_active == True,  # noqa: E712
            )
        )
        items = items_result.scalars().all()
        alerts_created = 0

        for item in items:
            violations = []
            if item.min_stock_level is not None and item.current_stock < item.min_stock_level:
                violations.append(("below_min", item.min_stock_level))
            if item.max_stock_level is not None and item.current_stock > item.max_stock_level:
                violations.append(("above_max", item.max_stock_level))
            if item.reorder_level is not None and item.current_stock <= item.reorder_level:
                violations.append(("below_reorder", item.reorder_level))

            for alert_type, threshold in violations:
                # Check if an unacknowledged alert of this type already exists
                existing = await self.db.execute(
                    select(InvStockAlert).where(
                        InvStockAlert.stock_item_id == item.id,
                        InvStockAlert.alert_type == alert_type,
                        InvStockAlert.is_acknowledged == False,  # noqa: E712
                    )
                )
                if existing.scalar_one_or_none():
                    continue

                alert = InvStockAlert(
                    id=uuid.uuid4(),
                    org_node_id=item.org_node_id,
                    stock_item_id=item.id,
                    alert_type=alert_type,
                    current_level=item.current_stock,
                    threshold_level=threshold,
                    created_by=user_id,
                )
                self.db.add(alert)
                alerts_created += 1

        if alerts_created > 0:
            await self.db.commit()
        return alerts_created

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------

    async def get_dashboard_stats(
        self, org_node_ids: list[uuid.UUID]
    ) -> dict:
        total_items = (await self.db.execute(
            select(func.count()).where(
                InvStockItem.org_node_id.in_(org_node_ids),
            )
        )).scalar() or 0

        active_items = (await self.db.execute(
            select(func.count()).where(
                InvStockItem.org_node_id.in_(org_node_ids),
                InvStockItem.is_active == True,  # noqa: E712
            )
        )).scalar() or 0

        total_godowns = (await self.db.execute(
            select(func.count()).where(
                InvGodown.org_node_id.in_(org_node_ids),
                InvGodown.is_active == True,  # noqa: E712
            )
        )).scalar() or 0

        active_alerts = (await self.db.execute(
            select(func.count()).where(
                InvStockAlert.org_node_id.in_(org_node_ids),
                InvStockAlert.is_acknowledged == False,  # noqa: E712
            )
        )).scalar() or 0

        pending_transfers = (await self.db.execute(
            select(func.count()).where(
                InvStockTransfer.org_node_id.in_(org_node_ids),
                InvStockTransfer.status.in_(["pending", "approved", "in_transit"]),
            )
        )).scalar() or 0

        total_equipment = (await self.db.execute(
            select(func.count()).where(
                InvEquipment.org_node_id.in_(org_node_ids),
            )
        )).scalar() or 0

        low_stock = (await self.db.execute(
            select(func.count()).where(
                InvStockItem.org_node_id.in_(org_node_ids),
                InvStockItem.is_active == True,  # noqa: E712
                InvStockItem.min_stock_level.isnot(None),
                InvStockItem.current_stock < InvStockItem.min_stock_level,
            )
        )).scalar() or 0

        return {
            "total_stock_items": total_items,
            "active_stock_items": active_items,
            "total_godowns": total_godowns,
            "active_alerts": active_alerts,
            "pending_transfers": pending_transfers,
            "total_equipment": total_equipment,
            "low_stock_items": low_stock,
        }


class EquipmentService:
    """Service for equipment and asset allocation tracking."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # Equipment
    # ------------------------------------------------------------------

    async def create_equipment(
        self,
        data: EquipmentCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> InvEquipment:
        equipment = InvEquipment(
            id=uuid.uuid4(),
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(),
        )
        self.db.add(equipment)
        await self.db.commit()
        await self.db.refresh(equipment)
        return equipment

    async def list_equipment(
        self,
        org_node_ids: list[uuid.UUID],
        category: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[InvEquipment], int]:
        query = select(InvEquipment).where(
            InvEquipment.org_node_id.in_(org_node_ids),
        )
        if category:
            query = query.where(InvEquipment.category == category)
        if search:
            pattern = f"%{search}%"
            query = query.where(
                InvEquipment.equipment_name.ilike(pattern)
                | InvEquipment.equipment_code.ilike(pattern)
                | InvEquipment.serial_number.ilike(pattern)
            )

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(InvEquipment.equipment_name)
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_equipment(self, equipment_id: uuid.UUID) -> Optional[InvEquipment]:
        result = await self.db.execute(
            select(InvEquipment).where(InvEquipment.id == equipment_id)
        )
        return result.scalar_one_or_none()

    async def update_equipment(
        self,
        equipment_id: uuid.UUID,
        data: EquipmentUpdate,
        user_id: uuid.UUID,
    ) -> Optional[InvEquipment]:
        equipment = await self.get_equipment(equipment_id)
        if not equipment:
            return None
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(equipment, field, value)
        equipment.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(equipment)
        return equipment

    # ------------------------------------------------------------------
    # Asset Allocations
    # ------------------------------------------------------------------

    async def create_asset(
        self,
        data: AssetCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> InvAsset:
        asset = InvAsset(
            id=uuid.uuid4(),
            org_node_id=org_node_id,
            equipment_id=data.equipment_id,
            assigned_to=data.assigned_to,
            assigned_date=data.assigned_date,
            status="active",
            remarks=data.remarks,
            created_by=user_id,
        )
        self.db.add(asset)

        # Update equipment assigned_to
        equipment = await self.get_equipment(data.equipment_id)
        if equipment:
            equipment.assigned_to = data.assigned_to
            equipment.updated_by = user_id

        await self.db.commit()
        await self.db.refresh(asset)
        return asset

    async def list_assets(
        self,
        org_node_ids: list[uuid.UUID],
        assigned_to: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[InvAsset], int]:
        query = select(InvAsset).where(
            InvAsset.org_node_id.in_(org_node_ids),
        )
        if assigned_to:
            query = query.where(InvAsset.assigned_to == assigned_to)
        if status:
            query = query.where(InvAsset.status == status)

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(InvAsset.assigned_date.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def return_asset(
        self,
        asset_id: uuid.UUID,
        data: AssetReturnRequest,
        user_id: uuid.UUID,
    ) -> Optional[InvAsset]:
        result = await self.db.execute(
            select(InvAsset).where(InvAsset.id == asset_id)
        )
        asset = result.scalar_one_or_none()
        if not asset or asset.status != "active":
            return None

        asset.status = "returned"
        asset.returned_date = date.today()
        asset.return_condition = data.return_condition
        if data.remarks:
            asset.remarks = (asset.remarks or "") + f"\nReturn: {data.remarks}"
        asset.updated_by = user_id

        # Clear equipment assignment
        equipment = await self.get_equipment(asset.equipment_id)
        if equipment:
            equipment.assigned_to = None
            equipment.condition = data.return_condition
            equipment.updated_by = user_id

        await self.db.commit()
        await self.db.refresh(asset)
        return asset
