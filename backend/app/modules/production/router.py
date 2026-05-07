# backend/app/modules/production/router.py
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes, resolve_team_ids
from app.modules.production.schemas import (
    BatchCreateRequest, BatchListResponse, BatchRawMaterialCreate, BatchResponse,
    BatchRMParamCreate, BatchRMParamResponse,
    BatchSampleTestCreate, BatchSampleTestResponse,
    BatchUpdateRequest,
    FPCodeCreateRequest, FPCodeResponse, FPCodeUpdateRequest,
    MaterialIssueCreate, MaterialIssueListResponse, MaterialIssueResponse,
    MSBatchDetailCreate, MSBatchDetailResponse,
    ProductSpecCreateRequest, ProductSpecResponse,
    ReactorCreateRequest, ReactorResponse, ReactorUpdateRequest,
    RecipeCreateRequest, RecipeCostResponse, RecipeResponse, RecordOutputRequest,
    RequisitionSlipCreate, RequisitionSlipListResponse, RequisitionSlipResponse,
    SOPCreateRequest, SOPRawMaterialCreate, SOPResponse, SOPUpdateRequest,
    TimecycleCreateRequest,
)
from app.modules.production.services import ProductionService

router = APIRouter(prefix="/api/production", tags=["production"])


# --- Reactor CRUD ---

@router.post("/reactors", response_model=ReactorResponse, status_code=201)
async def create_reactor(
    data: ReactorCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    reactor = await svc.create_reactor(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return ReactorResponse.model_validate(reactor)


@router.get("/reactors", response_model=list[ReactorResponse])
async def list_reactors(
    plant_type: str | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    reactors = await svc.list_reactors(org_nodes, plant_type=plant_type)
    return [ReactorResponse.model_validate(r) for r in reactors]


@router.get("/reactors/{reactor_id}", response_model=ReactorResponse)
async def get_reactor(
    reactor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    reactor = await svc.get_reactor(reactor_id)
    if not reactor:
        raise HTTPException(404, "Reactor not found")
    return ReactorResponse.model_validate(reactor)


@router.put("/reactors/{reactor_id}", response_model=ReactorResponse)
async def update_reactor(
    reactor_id: uuid.UUID,
    data: ReactorUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    reactor = await svc.update_reactor(reactor_id, data, user.id)
    if not reactor:
        raise HTTPException(404, "Reactor not found")
    await db.commit()
    return ReactorResponse.model_validate(reactor)


# --- SOP CRUD ---

@router.post("/sops", response_model=SOPResponse, status_code=201)
async def create_sop(
    data: SOPCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    sop = await svc.create_sop(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return SOPResponse.model_validate(sop)


@router.get("/sops", response_model=list[SOPResponse])
async def list_sops(
    reactor_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    sops = await svc.list_sops(org_nodes, reactor_id=reactor_id)
    return [SOPResponse.model_validate(s) for s in sops]


@router.post("/sops/{sop_id}/raw-materials", status_code=201)
async def add_sop_raw_material(
    sop_id: uuid.UUID,
    data: SOPRawMaterialCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    rm = await svc.add_sop_raw_material(sop_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(rm.id)}


# --- Recipe CRUD ---

@router.post("/recipes", status_code=201)
async def create_recipe(
    data: RecipeCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    recipe = await svc.create_recipe(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(recipe.id), "recipe_code": recipe.recipe_code}


@router.get("/recipes", response_model=list[RecipeResponse])
async def list_recipes(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    recipes = await svc.list_recipes(org_nodes)
    return [RecipeResponse.model_validate(r) for r in recipes]


@router.get("/recipes/{recipe_id}")
async def get_recipe(
    recipe_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    recipe = await svc.get_recipe(recipe_id, org_nodes)
    if not recipe:
        raise HTTPException(404, "Recipe not found")
    return {
        "id": str(recipe.id),
        "recipe_code": recipe.recipe_code,
        "product_id": recipe.product_id,
        "product_name": recipe.product_name,
        "items": [
            {
                "item_order": item.item_order,
                "raw_material_id": item.raw_material_id,
                "raw_material_name": item.raw_material_name,
                "quantity": str(item.quantity),
                "unit": item.unit,
            }
            for item in recipe.items
        ],
    }


@router.get("/recipes/{recipe_id}/cost")
async def get_recipe_cost(
    recipe_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    """Calculate recipe cost by summing RM costs.
    This returns the raw material items; Procurement's cost sheet applies pricing.
    """
    svc = ProductionService(db)
    items = await svc.get_recipe_items(recipe_id)
    return {
        "recipe_id": str(recipe_id),
        "items": [
            {
                "raw_material_id": item.raw_material_id,
                "raw_material_name": item.raw_material_name,
                "quantity": str(item.quantity),
                "unit": item.unit,
            }
            for item in items
        ],
    }


# --- Batch CRUD + Lifecycle ---

@router.post("/batches", response_model=BatchResponse, status_code=201)
async def create_batch(
    data: BatchCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    batch = await svc.create_batch(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return BatchResponse.model_validate(batch)


@router.get("/batches", response_model=BatchListResponse)
async def list_batches(
    status: str | None = None,
    reactor_id: uuid.UUID | None = None,
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    team_ids = await resolve_team_ids(user, db, scope)
    svc = ProductionService(db)
    items, total = await svc.list_batches(
        org_nodes, status=status, reactor_id=reactor_id, page=page, page_size=page_size, created_by_in=team_ids
    )
    return BatchListResponse(
        items=[BatchResponse.model_validate(b) for b in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/batches/{batch_id}", response_model=BatchResponse)
async def get_batch(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    batch = await svc.get_batch(batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    return BatchResponse.model_validate(batch)


@router.put("/batches/{batch_id}", response_model=BatchResponse)
async def update_batch(
    batch_id: uuid.UUID,
    data: BatchUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.update_batch(batch_id, data, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in planned status")
    await db.commit()
    return BatchResponse.model_validate(batch)


@router.post("/batches/{batch_id}/start")
async def start_production(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.start_production(batch_id, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in planned status")
    await db.commit()
    return {"status": batch.status}


@router.post("/batches/{batch_id}/record-output")
async def record_output(
    batch_id: uuid.UUID,
    data: RecordOutputRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.record_output(batch_id, data, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in progress")
    await db.commit()
    return {"status": batch.status, "yield_percent": str(batch.yield_percent)}


@router.post("/batches/{batch_id}/send-to-qc")
async def send_to_qc(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    batch = await svc.send_to_qc(batch_id, user.id)
    if not batch:
        raise HTTPException(400, "Batch not found or not in produced status")
    await db.commit()
    return {"status": batch.status}


@router.post("/batches/{batch_id}/raw-materials", status_code=201)
async def add_raw_material_usage(
    batch_id: uuid.UUID,
    data: BatchRawMaterialCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    rm = await svc.add_raw_material_usage(batch_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(rm.id)}


@router.post("/batches/{batch_id}/timecycle", status_code=201)
async def record_timecycle(
    batch_id: uuid.UUID,
    data: TimecycleCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    tc = await svc.record_timecycle(batch_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(tc.id)}


@router.post("/batches/{batch_id}/requisition", status_code=201)
async def create_requisition(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    """Create material requisition from batch recipe.
    Source: Alpha ERP/Production/RequisitionSlipAdd.aspx.vb
    """
    svc = ProductionService(db)
    items = await svc.create_requisition_from_recipe(batch_id, user.id)
    await db.commit()
    return {"created_count": len(items)}


# --- Production History ---

@router.get("/history")
async def get_production_history(
    date_from: str | None = None,
    date_to: str | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    from sqlalchemy import select
    from app.modules.production.models import ProductionHistory
    query = select(ProductionHistory).where(ProductionHistory.org_node_id.in_(org_nodes))
    if date_from:
        query = query.where(ProductionHistory.production_date >= date_from)
    if date_to:
        query = query.where(ProductionHistory.production_date <= date_to)
    query = query.order_by(ProductionHistory.production_date.desc())
    result = await db.execute(query)
    rows = result.scalars().all()
    return [
        {
            "id": str(r.id),
            "batch_id": str(r.batch_id),
            "production_date": r.production_date.isoformat(),
            "planned_qty": str(r.planned_qty) if r.planned_qty else None,
            "actual_qty": str(r.actual_qty) if r.actual_qty else None,
            "variance": str(r.variance) if r.variance else None,
            "variance_reason": r.variance_reason,
        }
        for r in rows
    ]


# --- Finished Product Code CRUD ---

@router.post("/fp-codes", response_model=FPCodeResponse, status_code=201)
async def create_fp_code(
    data: FPCodeCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    fp = await svc.create_fp_code(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return FPCodeResponse.model_validate(fp)


@router.get("/fp-codes", response_model=list[FPCodeResponse])
async def list_fp_codes(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    fps = await svc.list_fp_codes(org_nodes)
    return [FPCodeResponse.model_validate(f) for f in fps]


@router.put("/fp-codes/{fp_id}", response_model=FPCodeResponse)
async def update_fp_code(
    fp_id: uuid.UUID,
    data: FPCodeUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    fp = await svc.update_fp_code(fp_id, data, user.id)
    if not fp:
        raise HTTPException(404, "Finished product code not found")
    await db.commit()
    return FPCodeResponse.model_validate(fp)


# --- Product Spec CRUD ---

@router.post("/product-specs", response_model=ProductSpecResponse, status_code=201)
async def create_product_spec(
    data: ProductSpecCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    spec = await svc.create_product_spec(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    # Re-fetch with detail_lines loaded
    spec = await svc.get_product_spec(spec.id)
    return ProductSpecResponse.model_validate(spec)


@router.get("/product-specs", response_model=list[ProductSpecResponse])
async def list_product_specs(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    specs = await svc.list_product_specs(org_nodes)
    return [ProductSpecResponse.model_validate(s) for s in specs]


@router.get("/product-specs/{spec_id}", response_model=ProductSpecResponse)
async def get_product_spec(
    spec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    spec = await svc.get_product_spec(spec_id)
    if not spec:
        raise HTTPException(404, "Product spec not found")
    return ProductSpecResponse.model_validate(spec)


# --- Batch Raw Material Params ---

@router.post("/batches/{batch_id}/rm-params", response_model=list[BatchRMParamResponse], status_code=201)
async def add_batch_rm_params(
    batch_id: uuid.UUID,
    data: list[BatchRMParamCreate],
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    params = await svc.add_batch_rm_params(batch_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return [BatchRMParamResponse.model_validate(p) for p in params]


@router.get("/batches/{batch_id}/rm-params", response_model=list[BatchRMParamResponse])
async def list_batch_rm_params(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    params = await svc.list_batch_rm_params(batch_id)
    return [BatchRMParamResponse.model_validate(p) for p in params]


# --- Batch Sample Tests ---

@router.post("/batches/{batch_id}/sample-tests", response_model=BatchSampleTestResponse, status_code=201)
async def add_batch_sample_test(
    batch_id: uuid.UUID,
    data: BatchSampleTestCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    test = await svc.add_batch_sample_test(batch_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return BatchSampleTestResponse.model_validate(test)


@router.get("/batches/{batch_id}/sample-tests", response_model=list[BatchSampleTestResponse])
async def list_batch_sample_tests(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    tests = await svc.list_batch_sample_tests(batch_id)
    return [BatchSampleTestResponse.model_validate(t) for t in tests]


# --- MS Batch Detail ---

@router.post("/batches/{batch_id}/ms-detail", response_model=MSBatchDetailResponse, status_code=201)
async def create_ms_batch_detail(
    batch_id: uuid.UUID,
    data: MSBatchDetailCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    detail = await svc.create_ms_batch_detail(batch_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return MSBatchDetailResponse.model_validate(detail)


@router.get("/batches/{batch_id}/ms-detail", response_model=MSBatchDetailResponse)
async def get_ms_batch_detail(
    batch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    detail = await svc.get_ms_batch_detail(batch_id)
    if not detail:
        raise HTTPException(404, "MS batch detail not found")
    return MSBatchDetailResponse.model_validate(detail)


# --- Requisition Slips ---

@router.post("/requisition-slips", response_model=RequisitionSlipResponse, status_code=201)
async def create_requisition_slip(
    data: RequisitionSlipCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    slip = await svc.create_requisition_slip(
        data,
        org_node_id=(user.current_company_id or user.org_node_id),
        user_id=user.id,
    )
    await db.commit()
    return RequisitionSlipResponse.model_validate(slip)


@router.get("/requisition-slips", response_model=RequisitionSlipListResponse)
async def list_requisition_slips(
    batch_id: uuid.UUID | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    items, total = await svc.list_requisition_slips(
        org_nodes, batch_id=batch_id, status=status, page=page, page_size=page_size
    )
    return RequisitionSlipListResponse(
        items=[RequisitionSlipResponse.model_validate(s) for s in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/requisition-slips/{slip_id}", response_model=RequisitionSlipResponse)
async def get_requisition_slip(
    slip_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    slip = await svc.get_requisition_slip(slip_id)
    if not slip:
        raise HTTPException(404, "Requisition slip not found")
    return RequisitionSlipResponse.model_validate(slip)


@router.post("/requisition-slips/{slip_id}/acknowledge")
async def acknowledge_requisition_slip(
    slip_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    slip = await svc.acknowledge_slip(slip_id, user.id)
    if not slip:
        raise HTTPException(400, "Slip not found or not in pending status")
    await db.commit()
    return {"status": slip.status, "acknowledged_by": str(slip.acknowledged_by)}


# --- Material Issues ---

@router.post("/material-issues", response_model=MaterialIssueResponse, status_code=201)
async def create_material_issue(
    data: MaterialIssueCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "create")),
):
    svc = ProductionService(db)
    try:
        issue = await svc.create_material_issue(
            data,
            org_node_id=(user.current_company_id or user.org_node_id),
            user_id=user.id,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    await db.commit()
    return MaterialIssueResponse.model_validate(issue)


@router.get("/material-issues", response_model=MaterialIssueListResponse)
async def list_material_issues(
    batch_id: uuid.UUID | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("production", "view")),
):
    svc = ProductionService(db)
    items, total = await svc.list_material_issues(
        org_nodes, batch_id=batch_id, status=status, page=page, page_size=page_size
    )
    return MaterialIssueListResponse(
        items=[MaterialIssueResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/material-issues/{issue_id}/confirm")
async def confirm_material_issue(
    issue_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("production", "edit")),
):
    svc = ProductionService(db)
    issue = await svc.confirm_material_issue(issue_id, user.id)
    if not issue:
        raise HTTPException(400, "Material issue not found or not in draft status")
    await db.commit()
    return {"status": issue.status, "issue_no": issue.issue_no}
