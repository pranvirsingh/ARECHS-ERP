# backend/app/modules/samples/router.py
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes, resolve_team_ids
from app.modules.samples.schemas import (
    SampleRequisitionCreate,
    SampleHODApproval,
    SampleQCSpecApproval,
    SampleQCPreparation,
    SampleCOAAttach,
    SampleStoresPacking,
    SampleDispatch,
    SampleReceiptConfirm,
    SamplePOFollowUp,
    SampleRequisitionResponse,
    SampleRequisitionListResponse,
)
from app.modules.samples.services import SampleRequisitionService

router = APIRouter(prefix="/api/samples", tags=["samples"])


# --- Create ---

@router.post("/", response_model=SampleRequisitionResponse, status_code=201)
async def create_requisition(
    data: SampleRequisitionCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "create")),
):
    svc = SampleRequisitionService(db)
    req = await svc.create_requisition(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id),
        user_id=user.id,
        user_name=user.full_name,
    )
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- List ---

@router.get("/", response_model=SampleRequisitionListResponse)
async def list_requisitions(
    status: str | None = Query(None),
    current_step: int | None = Query(None),
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    team_ids = await resolve_team_ids(user, db, scope)
    svc = SampleRequisitionService(db)
    items, total = await svc.list_requisitions(
        org_node_ids=org_nodes,
        status=status,
        current_step=current_step,
        page=page,
        page_size=page_size,
        created_by_in=team_ids,
    )
    return SampleRequisitionListResponse(
        items=[SampleRequisitionResponse.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/requisitions", response_model=SampleRequisitionListResponse)
async def list_requisitions_alias(
    status: str | None = Query(None),
    current_step: int | None = Query(None),
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes: list[uuid.UUID] = Depends(get_accessible_org_nodes),
):
    """Alias for GET /."""
    team_ids = await resolve_team_ids(user, db, scope)
    svc = SampleRequisitionService(db)
    items, total = await svc.list_requisitions(
        org_node_ids=org_nodes,
        status=status,
        current_step=current_step,
        page=page,
        page_size=page_size,
        created_by_in=team_ids,
    )
    return SampleRequisitionListResponse(
        items=[SampleRequisitionResponse.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


# --- Get single ---

@router.get("/{requisition_id}", response_model=SampleRequisitionResponse)
async def get_requisition(
    requisition_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SampleRequisitionService(db)
    req = await svc.get_requisition(requisition_id, org_nodes)
    if not req:
        raise HTTPException(status_code=404, detail="Sample requisition not found")
    return SampleRequisitionResponse.model_validate(req)


# --- Step 2: HOD approve ---

@router.post("/{requisition_id}/hod-approve", response_model=SampleRequisitionResponse)
async def hod_approve(
    requisition_id: uuid.UUID,
    data: SampleHODApproval,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "approve")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.hod_approve(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 2: HOD reject ---

@router.post("/{requisition_id}/hod-reject", response_model=SampleRequisitionResponse)
async def hod_reject(
    requisition_id: uuid.UUID,
    data: SampleHODApproval,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "approve")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.hod_reject(requisition_id, data.remarks, user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 3: QC spec approve ---

@router.post("/{requisition_id}/qc-spec-approve", response_model=SampleRequisitionResponse)
async def qc_spec_approve(
    requisition_id: uuid.UUID,
    data: SampleQCSpecApproval,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "qc_approve")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.qc_approve_spec(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 4: QC prepare ---

@router.post("/{requisition_id}/qc-prepare", response_model=SampleRequisitionResponse)
async def qc_prepare(
    requisition_id: uuid.UUID,
    data: SampleQCPreparation,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "qc_approve")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.qc_prepare(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 5: Attach COA ---

@router.post("/{requisition_id}/attach-coa", response_model=SampleRequisitionResponse)
async def attach_coa(
    requisition_id: uuid.UUID,
    data: SampleCOAAttach,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "qc_approve")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.attach_coa(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 6: Stores pack ---

@router.post("/{requisition_id}/stores-pack", response_model=SampleRequisitionResponse)
async def stores_pack(
    requisition_id: uuid.UUID,
    data: SampleStoresPacking,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "stores")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.stores_pack(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 7: Dispatch ---

@router.post("/{requisition_id}/dispatch", response_model=SampleRequisitionResponse)
async def dispatch(
    requisition_id: uuid.UUID,
    data: SampleDispatch,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "operations")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.dispatch(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 8: Confirm receipt ---

@router.post("/{requisition_id}/confirm-receipt", response_model=SampleRequisitionResponse)
async def confirm_receipt(
    requisition_id: uuid.UUID,
    data: SampleReceiptConfirm,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "create")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.confirm_receipt(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)


# --- Step 9: Record PO ---

@router.post("/{requisition_id}/record-po", response_model=SampleRequisitionResponse)
async def record_po(
    requisition_id: uuid.UUID,
    data: SamplePOFollowUp,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("samples", "create")),
):
    svc = SampleRequisitionService(db)
    try:
        req = await svc.record_po(requisition_id, data.model_dump(), user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await db.commit()
    return SampleRequisitionResponse.model_validate(req)
