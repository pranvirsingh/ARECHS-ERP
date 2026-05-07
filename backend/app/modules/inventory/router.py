"""Inventory module HTTP endpoints.

Provides REST API for stock items, godowns, godown stock, stock transfers,
stock alerts, equipment, asset allocations, Tally sync, and dashboard.
"""

import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, get_accessible_org_nodes
from app.modules.inventory.schemas import (
    StockItemUpdate,
    StockItemResponse,
    StockItemList,
    GodownResponse,
    GodownDetailResponse,
    GodownStockResponse,
    GodownStockList,
    StockTransferCreate,
    StockTransferReceive,
    StockTransferResponse,
    StockAlertResponse,
    EquipmentCreate,
    EquipmentUpdate,
    EquipmentResponse,
    AssetCreate,
    AssetReturnRequest,
    AssetResponse,
    TallySyncResponse,
    InventoryDashboard,
)
from app.modules.inventory.services import InventoryService, EquipmentService

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


# =========================================================================
# Stock Items
# =========================================================================

@router.get("/stock-items", response_model=StockItemList)
async def list_stock_items(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    category: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = InventoryService(db)
    items, total = await svc.list_stock_items(
        org_node_ids=org_nodes,
        page=page,
        page_size=page_size,
        search=search,
        category=category,
    )
    return StockItemList(
        items=[StockItemResponse.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/stock-items/{item_id}", response_model=StockItemResponse)
async def get_stock_item(
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = InventoryService(db)
    item = await svc.get_stock_item(item_id, org_nodes)
    if not item:
        raise HTTPException(status_code=404, detail="Stock item not found")
    return StockItemResponse.model_validate(item)


@router.put("/stock-items/{item_id}", response_model=StockItemResponse)
async def update_stock_item(
    item_id: uuid.UUID,
    data: StockItemUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = InventoryService(db)
    item = await svc.update_stock_item(item_id, data, user.id)
    if not item:
        raise HTTPException(status_code=404, detail="Stock item not found")
    return StockItemResponse.model_validate(item)


@router.post("/stock-items/sync", response_model=TallySyncResponse)
async def sync_stock_items(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Trigger Tally sync for stock items."""
    from app.modules.inventory.tally_sync import run_full_tally_sync

    result = await run_full_tally_sync(db)
    return TallySyncResponse(
        status="completed",
        message=f"Synced {result.get('companies_synced', 0)} companies",
        stock_items=result.get("results"),
    )


# =========================================================================
# Godowns
# =========================================================================

@router.get("/godowns", response_model=list[GodownResponse])
async def list_godowns(
    search: Optional[str] = None,
    godown_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = InventoryService(db)
    godowns = await svc.list_godowns(org_node_ids=org_nodes, search=search, godown_type=godown_type)
    return [GodownResponse.model_validate(g) for g in godowns]


@router.get("/godowns/{godown_id}", response_model=GodownDetailResponse)
async def get_godown(
    godown_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = InventoryService(db)
    godown = await svc.get_godown(godown_id)
    if not godown:
        raise HTTPException(status_code=404, detail="Godown not found")
    resp = GodownDetailResponse.model_validate(godown)
    resp.stocks = [
        GodownStockResponse(
            id=gs.id,
            stock_item_id=gs.stock_item_id,
            godown_id=gs.godown_id,
            quantity=gs.quantity,
            value=gs.value,
            last_synced_from_tally=gs.last_synced_from_tally,
        )
        for gs in godown.godown_stocks
    ]
    return resp


@router.post("/godowns/sync", response_model=TallySyncResponse)
async def sync_godowns(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Trigger Tally sync for godowns."""
    from app.modules.inventory.tally_sync import run_full_tally_sync

    result = await run_full_tally_sync(db)
    return TallySyncResponse(
        status="completed",
        message=f"Synced {result.get('companies_synced', 0)} companies",
        godowns=result.get("results"),
    )


# =========================================================================
# Godown Stock
# =========================================================================

@router.get("/godown-stock", response_model=GodownStockList)
async def list_godown_stock(
    godown_id: Optional[uuid.UUID] = None,
    stock_item_id: Optional[uuid.UUID] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = InventoryService(db)
    items, total = await svc.list_godown_stock(
        org_node_ids=org_nodes,
        godown_id=godown_id,
        stock_item_id=stock_item_id,
        page=page,
        page_size=page_size,
    )
    return GodownStockList(
        items=[GodownStockResponse.model_validate(gs) for gs in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/godown-stock/sync", response_model=TallySyncResponse)
async def sync_godown_stock(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Trigger Tally sync for godown stock levels."""
    from app.modules.inventory.tally_sync import run_full_tally_sync

    result = await run_full_tally_sync(db)
    return TallySyncResponse(
        status="completed",
        message=f"Synced {result.get('companies_synced', 0)} companies",
        godown_stock=result.get("results"),
    )


# =========================================================================
# Stock Transfers
# =========================================================================

@router.post("/transfers", response_model=StockTransferResponse, status_code=201)
async def create_transfer(
    data: StockTransferCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = InventoryService(db)
    org_node_id = user.current_company_id or user.org_node_id
    transfer = await svc.create_transfer(data, org_node_id, user.id)
    return StockTransferResponse.model_validate(transfer)


@router.get("/transfers", response_model=list[StockTransferResponse])
async def list_transfers(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = InventoryService(db)
    items, _ = await svc.list_transfers(
        org_node_ids=org_nodes,
        status=status,
        page=page,
        page_size=page_size,
    )
    return [StockTransferResponse.model_validate(t) for t in items]


@router.get("/transfers/{transfer_id}", response_model=StockTransferResponse)
async def get_transfer(
    transfer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = InventoryService(db)
    transfer = await svc.get_transfer(transfer_id)
    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")
    return StockTransferResponse.model_validate(transfer)


@router.post("/transfers/{transfer_id}/approve", response_model=StockTransferResponse)
async def approve_transfer(
    transfer_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = InventoryService(db)
    transfer = await svc.approve_transfer(transfer_id, user.id)
    if not transfer:
        raise HTTPException(status_code=400, detail="Transfer not found or not in pending status")
    return StockTransferResponse.model_validate(transfer)


@router.post("/transfers/{transfer_id}/receive", response_model=StockTransferResponse)
async def receive_transfer(
    transfer_id: uuid.UUID,
    data: StockTransferReceive,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = InventoryService(db)
    transfer = await svc.receive_transfer(transfer_id, data, user.id)
    if not transfer:
        raise HTTPException(status_code=400, detail="Transfer not found or not in approved/in_transit status")
    return StockTransferResponse.model_validate(transfer)


# =========================================================================
# Alerts
# =========================================================================

@router.get("/alerts", response_model=list[StockAlertResponse])
async def list_alerts(
    unacknowledged_only: bool = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = InventoryService(db)
    alerts, _ = await svc.list_alerts(
        org_node_ids=org_nodes,
        unacknowledged_only=unacknowledged_only,
        page=page,
        page_size=page_size,
    )
    return [StockAlertResponse.model_validate(a) for a in alerts]


@router.post("/alerts/{alert_id}/acknowledge", response_model=StockAlertResponse)
async def acknowledge_alert(
    alert_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = InventoryService(db)
    alert = await svc.acknowledge_alert(alert_id, user.id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return StockAlertResponse.model_validate(alert)


@router.post("/alerts/check")
async def run_alert_check(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """Run stock level alert check now."""
    svc = InventoryService(db)
    count = await svc.run_alert_check(org_nodes, user.id)
    return {"alerts_created": count}


# =========================================================================
# Equipment
# =========================================================================

@router.post("/equipment", response_model=EquipmentResponse, status_code=201)
async def create_equipment(
    data: EquipmentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = EquipmentService(db)
    org_node_id = user.current_company_id or user.org_node_id
    equipment = await svc.create_equipment(data, org_node_id, user.id)
    return EquipmentResponse.model_validate(equipment)


@router.get("/equipment", response_model=list[EquipmentResponse])
async def list_equipment(
    category: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = EquipmentService(db)
    items, _ = await svc.list_equipment(
        org_node_ids=org_nodes,
        category=category,
        search=search,
        page=page,
        page_size=page_size,
    )
    return [EquipmentResponse.model_validate(e) for e in items]


@router.get("/equipment/{equipment_id}", response_model=EquipmentResponse)
async def get_equipment(
    equipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = EquipmentService(db)
    equipment = await svc.get_equipment(equipment_id)
    if not equipment:
        raise HTTPException(status_code=404, detail="Equipment not found")
    return EquipmentResponse.model_validate(equipment)


@router.put("/equipment/{equipment_id}", response_model=EquipmentResponse)
async def update_equipment(
    equipment_id: uuid.UUID,
    data: EquipmentUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = EquipmentService(db)
    equipment = await svc.update_equipment(equipment_id, data, user.id)
    if not equipment:
        raise HTTPException(status_code=404, detail="Equipment not found")
    return EquipmentResponse.model_validate(equipment)


# =========================================================================
# Assets
# =========================================================================

@router.post("/assets", response_model=AssetResponse, status_code=201)
async def create_asset(
    data: AssetCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = EquipmentService(db)
    org_node_id = user.current_company_id or user.org_node_id
    asset = await svc.create_asset(data, org_node_id, user.id)
    return AssetResponse.model_validate(asset)


@router.get("/assets", response_model=list[AssetResponse])
async def list_assets(
    assigned_to: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = EquipmentService(db)
    items, _ = await svc.list_assets(
        org_node_ids=org_nodes,
        assigned_to=assigned_to,
        status=status,
        page=page,
        page_size=page_size,
    )
    return [AssetResponse.model_validate(a) for a in items]


@router.post("/assets/{asset_id}/return", response_model=AssetResponse)
async def return_asset(
    asset_id: uuid.UUID,
    data: AssetReturnRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = EquipmentService(db)
    asset = await svc.return_asset(asset_id, data, user.id)
    if not asset:
        raise HTTPException(status_code=400, detail="Asset not found or not in active status")
    return AssetResponse.model_validate(asset)


# =========================================================================
# Manual Full Sync
# =========================================================================

@router.post("/sync-from-tally", response_model=TallySyncResponse)
async def sync_from_tally(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Trigger a full manual sync of stock items, godowns, and godown stock from Tally."""
    from app.modules.inventory.tally_sync import run_full_tally_sync

    result = await run_full_tally_sync(db)
    companies = result.get("companies_synced", 0)
    details = result.get("results", {})

    stock_items_summary = {}
    godowns_summary = {}
    godown_stock_summary = {}
    for company, data in details.items():
        stock_items_summary[company] = data.get("stock_items", {})
        godowns_summary[company] = data.get("godowns", {})
        godown_stock_summary[company] = data.get("godown_stock", {})

    return TallySyncResponse(
        status="completed",
        message=f"Full sync completed for {companies} companies",
        stock_items=stock_items_summary or None,
        godowns=godowns_summary or None,
        godown_stock=godown_stock_summary or None,
    )


# =========================================================================
# Dashboard
# =========================================================================

@router.get("/dashboard", response_model=InventoryDashboard)
async def get_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = InventoryService(db)
    stats = await svc.get_dashboard_stats(org_nodes)
    return InventoryDashboard(**stats)


# =========================================================================
# Aliases and additional endpoints
# =========================================================================

from fastapi import Body  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.modules.inventory.models import InvInward, InvInwardBatch  # noqa: E402


@router.get("/stock", response_model=StockItemList)
async def list_stock_alias(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    category: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """Alias for /stock-items."""
    svc = InventoryService(db)
    items, total = await svc.list_stock_items(
        org_node_ids=org_nodes,
        page=page,
        page_size=page_size,
        search=search,
        category=category,
    )
    return StockItemList(
        items=[StockItemResponse.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


def _inward_to_dict(i: InvInward) -> dict:
    return {
        "id": str(i.id),
        "org_node_id": str(i.org_node_id) if i.org_node_id else None,
        "po_detail_id": str(i.po_detail_id) if i.po_detail_id else None,
        "raw_material_id": i.raw_material_id,
        "raw_material_name": i.raw_material_name,
        "mi_no": i.mi_no,
        "po_date": i.po_date.isoformat() if i.po_date else None,
        "no_of_batches": i.no_of_batches,
        "quantity": float(i.quantity) if i.quantity is not None else None,
        "inward_date": i.inward_date.isoformat() if i.inward_date else None,
        "status": i.status,
        "created_at": i.created_at.isoformat() if i.created_at else None,
    }


@router.get("/inward")
async def list_inward(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    stmt = (
        select(InvInward)
        .where(InvInward.org_node_id.in_(org_nodes))
        .order_by(InvInward.inward_date.desc().nullslast(), InvInward.created_at.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    result = await db.execute(stmt)
    items = result.scalars().all()
    return [_inward_to_dict(i) for i in items]


@router.post("/inward", status_code=201)
async def create_inward(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    from datetime import date as _date

    org_node_id = data.get("org_node_id") or (
        str(user.current_company_id) if getattr(user, "current_company_id", None) else None
    )
    if not org_node_id and org_nodes:
        org_node_id = str(org_nodes[0])
    if not org_node_id:
        raise HTTPException(status_code=400, detail="org_node_id is required")

    po_date = data.get("po_date")
    inward_date = data.get("inward_date")
    if isinstance(po_date, str):
        po_date = _date.fromisoformat(po_date)
    if isinstance(inward_date, str):
        inward_date = _date.fromisoformat(inward_date)

    inward = InvInward(
        id=uuid.uuid4(),
        org_node_id=uuid.UUID(org_node_id),
        po_detail_id=uuid.UUID(data["po_detail_id"]) if data.get("po_detail_id") else None,
        raw_material_id=data.get("raw_material_id"),
        raw_material_name=data.get("raw_material_name"),
        mi_no=data.get("mi_no"),
        po_date=po_date,
        no_of_batches=data.get("no_of_batches"),
        quantity=data.get("quantity"),
        inward_date=inward_date,
        status=data.get("status", "received"),
        created_by=user.id,
    )
    db.add(inward)
    await db.commit()
    await db.refresh(inward)
    return _inward_to_dict(inward)


@router.get("/inward/{inward_id}")
async def get_inward(
    inward_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    result = await db.execute(
        select(InvInward).where(
            InvInward.id == inward_id,
            InvInward.org_node_id.in_(org_nodes),
        )
    )
    inward = result.scalar_one_or_none()
    if not inward:
        raise HTTPException(status_code=404, detail="Inward not found")

    batch_result = await db.execute(
        select(InvInwardBatch).where(InvInwardBatch.inward_id == inward_id)
    )
    batches = batch_result.scalars().all()

    data = _inward_to_dict(inward)
    data["batches"] = [
        {
            "id": str(b.id),
            "bag_no_from": b.bag_no_from,
            "bag_no_to": b.bag_no_to,
            "quantity": float(b.quantity) if b.quantity is not None else None,
            "lot_number": b.lot_number,
        }
        for b in batches
    ]
    return data
