# backend/app/modules/quality/router.py
import uuid
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes, resolve_team_ids
from app.modules.quality.schemas import (
    ParameterCreate, ParameterResponse, ParameterListResponse,
    SpecificationCreate, SpecificationResponse, SpecificationListResponse,
    BatchTestCreate, BatchTestResponse, BatchTestListResponse,
    BatchTestResultsSubmitRequest, BatchRejectRequest,
    CoaGenerateRequest, CoaResponse, CoaListResponse,
    NonConformanceCreate, NonConformanceUpdate, NonConformanceResponse,
    NonConformanceListResponse,
    CapaCreate, CapaUpdate, CapaResponse, CapaListResponse,
    CustomerComplaintCreate, CustomerComplaintUpdate, CustomerComplaintResponse,
    CustomerComplaintListResponse,
    PdsMsdsUpload, PdsMsdsResponse, PdsMsdsListResponse,
    RdProjectCreate, RdProjectUpdate, RdProjectCommentCreate,
    RdProjectResponse, RdProjectListResponse,
    VendorRatingCreate, VendorRatingResponse, VendorRatingListResponse,
)
from app.modules.quality.services import QualityService

router = APIRouter(prefix="/api/quality", tags=["quality"])


# --- Parameters ---

@router.post("/parameters", response_model=ParameterResponse, status_code=201)
async def create_parameter(
    data: ParameterCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    param = await svc.create_parameter(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    return ParameterResponse.model_validate(param)


@router.get("/parameters", response_model=ParameterListResponse)
async def list_parameters(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_parameters(org_nodes, page=page, page_size=page_size)
    return ParameterListResponse(
        items=[ParameterResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/parameters/{parameter_id}", response_model=ParameterResponse)
async def get_parameter(
    parameter_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    param = await svc.get_parameter(parameter_id)
    if not param:
        raise HTTPException(404, "Parameter not found")
    return ParameterResponse.model_validate(param)


# --- Specifications ---

@router.post("/specifications", response_model=SpecificationResponse, status_code=201)
async def create_specification(
    data: SpecificationCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    spec_data = data.model_dump(exclude_unset=True, exclude={"parameters"})
    params_data = [p.model_dump(exclude_unset=True) for p in data.parameters]
    spec = await svc.create_specification(
        spec_data, params_data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    await db.refresh(spec, attribute_names=["parameters"])
    return SpecificationResponse.model_validate(spec)


@router.get("/specifications", response_model=SpecificationListResponse)
async def list_specifications(
    spec_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_specifications(
        org_nodes, spec_type=spec_type, page=page, page_size=page_size
    )
    return SpecificationListResponse(
        items=[SpecificationResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/specifications/{spec_id}", response_model=SpecificationResponse)
async def get_specification(
    spec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    spec = await svc.get_specification(spec_id)
    if not spec:
        raise HTTPException(404, "Specification not found")
    return SpecificationResponse.model_validate(spec)


# --- Batch Tests ---

@router.post("/batch-tests", response_model=BatchTestResponse, status_code=201)
async def create_batch_test(
    data: BatchTestCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    bt = await svc.create_batch_test(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    # Re-fetch with eager loads to avoid MissingGreenlet on serialization
    bt = await svc.get_batch_test(bt.id)
    return BatchTestResponse.model_validate(bt)


@router.get("/batch-tests", response_model=BatchTestListResponse)
async def list_batch_tests(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_batch_tests(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return BatchTestListResponse(
        items=[BatchTestResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/batch-testing", response_model=BatchTestListResponse)
async def list_batch_testing_alias(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    """Alias for /batch-tests."""
    svc = QualityService(db)
    items, total = await svc.list_batch_tests(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return BatchTestListResponse(
        items=[BatchTestResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/batch-tests/{bt_id}", response_model=BatchTestResponse)
async def get_batch_test(
    bt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    bt = await svc.get_batch_test(bt_id)
    if not bt:
        raise HTTPException(404, "Batch test not found")
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/results", response_model=BatchTestResponse)
async def submit_test_results(
    bt_id: uuid.UUID,
    data: BatchTestResultsSubmitRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    results_data = [r.model_dump(exclude_unset=True) for r in data.results]
    bt = await svc.submit_test_results(
        bt_id, results_data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id
    )
    if not bt:
        raise HTTPException(404, "Batch test not found")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/approve", response_model=BatchTestResponse)
async def qc_approve_batch(
    bt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    bt = await svc.qc_approve_batch(bt_id, user.id)
    if not bt:
        raise HTTPException(400, "Batch test not found or not in pending status")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/reject", response_model=BatchTestResponse)
async def qc_reject_batch(
    bt_id: uuid.UUID,
    data: BatchRejectRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    bt = await svc.qc_reject_batch(bt_id, data.rejection_reason, user.id)
    if not bt:
        raise HTTPException(400, "Batch test not found or not in pending status")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


@router.post("/batch-tests/{bt_id}/qa-approve", response_model=BatchTestResponse)
async def qa_approve_batch(
    bt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    """Second-level QA approval. Source: Alpha ERP ApproveBatches.aspx.vb Case 'Approve'"""
    svc = QualityService(db)
    bt = await svc.qa_approve_batch(bt_id, user.id)
    if not bt:
        raise HTTPException(400, "Batch test not found or not QC-approved yet")
    await db.commit()
    return BatchTestResponse.model_validate(bt)


# --- Incoming RM Tests ---

@router.get("/incoming-rm-tests", response_model=BatchTestListResponse)
async def list_incoming_rm_tests(
    grn_id: uuid.UUID | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    """List incoming raw material QC tests, optionally filtered by GRN."""
    svc = QualityService(db)
    items, total = await svc.list_incoming_rm_tests(
        org_nodes, grn_id=grn_id, status=status, page=page, page_size=page_size
    )
    return BatchTestListResponse(
        items=[BatchTestResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- COA ---

@router.post("/coa/generate", response_model=CoaResponse, status_code=201)
async def generate_coa(
    data: CoaGenerateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    coa = await svc.generate_coa(
        data.batch_test_id, data.customer_name,
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    if not coa:
        raise HTTPException(400, "Batch test not found or not QA-approved. COA requires full QC+QA approval.")
    await db.commit()
    return CoaResponse.model_validate(coa)


@router.get("/coa", response_model=CoaListResponse)
async def list_coas(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_coas(org_nodes, page=page, page_size=page_size)
    return CoaListResponse(
        items=[CoaResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/coa/{coa_id}", response_model=CoaResponse)
async def get_coa(
    coa_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    coa = await svc.get_coa_by_id(coa_id)
    if not coa:
        raise HTTPException(404, "COA not found")
    return CoaResponse.model_validate(coa)


@router.get("/coa/{coa_id}/pdf")
async def download_coa_pdf(
    coa_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    """Download COA PDF."""
    svc = QualityService(db)
    coa = await svc.get_coa_by_id(coa_id)
    if not coa:
        raise HTTPException(404, "COA not found")

    from app.modules.quality.coa_service import get_coa_pdf_bytes
    pdf_bytes = get_coa_pdf_bytes(coa)
    if not pdf_bytes:
        raise HTTPException(404, "COA PDF file not found on disk")
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{coa.coa_number}.pdf"'},
    )


# --- Non-Conformance ---

@router.post("/non-conformance", response_model=NonConformanceResponse, status_code=201)
async def create_non_conformance(
    data: NonConformanceCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    nc = await svc.create_non_conformance(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    return NonConformanceResponse.model_validate(nc)


@router.get("/non-conformance", response_model=NonConformanceListResponse)
async def list_non_conformances(
    batch_test_id: uuid.UUID | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_non_conformances(
        org_nodes, batch_test_id=batch_test_id, status=status,
        page=page, page_size=page_size,
    )
    return NonConformanceListResponse(
        items=[NonConformanceResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/non-conformance/{nc_id}", response_model=NonConformanceResponse)
async def get_non_conformance(
    nc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    nc = await svc.get_non_conformance(nc_id)
    if not nc:
        raise HTTPException(404, "Non-conformance not found")
    return NonConformanceResponse.model_validate(nc)


@router.put("/non-conformance/{nc_id}", response_model=NonConformanceResponse)
async def update_non_conformance(
    nc_id: uuid.UUID,
    data: NonConformanceUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    nc = await svc.update_non_conformance(nc_id, data.model_dump(exclude_unset=True), user.id)
    if not nc:
        raise HTTPException(404, "Non-conformance not found")
    await db.commit()
    return NonConformanceResponse.model_validate(nc)


# --- CAPA ---

@router.post("/capa", response_model=CapaResponse, status_code=201)
async def create_capa(
    data: CapaCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    capa = await svc.create_capa(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    return CapaResponse.model_validate(capa)


@router.get("/capa", response_model=CapaListResponse)
async def list_capas(
    nc_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_capas(
        org_nodes, nc_id=nc_id, page=page, page_size=page_size
    )
    return CapaListResponse(
        items=[CapaResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.put("/capa/{capa_id}", response_model=CapaResponse)
async def update_capa(
    capa_id: uuid.UUID,
    data: CapaUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    capa = await svc.update_capa(capa_id, data.model_dump(exclude_unset=True), user.id)
    if not capa:
        raise HTTPException(404, "CAPA not found")
    await db.commit()
    return CapaResponse.model_validate(capa)


# --- Customer Complaints ---

@router.post("/complaints", response_model=CustomerComplaintResponse, status_code=201)
async def create_complaint(
    data: CustomerComplaintCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    """Source: Alpha ERP/QA/CustomerComplaints.aspx.vb btnSave_Click
    Auto-generates RC-prefixed complaint number.
    """
    svc = QualityService(db)
    complaint = await svc.create_complaint(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    return CustomerComplaintResponse.model_validate(complaint)


@router.get("/complaints", response_model=CustomerComplaintListResponse)
async def list_complaints(
    is_closed: bool | None = None,
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    team_ids = await resolve_team_ids(user, db, scope)
    svc = QualityService(db)
    items, total = await svc.list_complaints(
        org_nodes, is_closed=is_closed, page=page, page_size=page_size, created_by_in=team_ids
    )
    return CustomerComplaintListResponse(
        items=[CustomerComplaintResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/complaints/{complaint_id}", response_model=CustomerComplaintResponse)
async def get_complaint(
    complaint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    complaint = await svc.get_complaint(complaint_id)
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    return CustomerComplaintResponse.model_validate(complaint)


@router.put("/complaints/{complaint_id}", response_model=CustomerComplaintResponse)
async def update_complaint(
    complaint_id: uuid.UUID,
    data: CustomerComplaintUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    complaint = await svc.update_complaint(
        complaint_id, data.model_dump(exclude_unset=True), user.id
    )
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    await db.commit()
    return CustomerComplaintResponse.model_validate(complaint)


@router.post("/complaints/{complaint_id}/close", response_model=CustomerComplaintResponse)
async def close_complaint(
    complaint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    complaint = await svc.close_complaint(complaint_id, user.id)
    if not complaint:
        raise HTTPException(400, "Complaint not found or already closed")
    await db.commit()
    return CustomerComplaintResponse.model_validate(complaint)


# --- PDS/MSDS ---

@router.post("/pds-msds", response_model=PdsMsdsResponse, status_code=201)
async def create_pds_msds(
    data: PdsMsdsUpload,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    doc = await svc.create_pds_msds(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    return PdsMsdsResponse.model_validate(doc)


@router.get("/pds-msds", response_model=PdsMsdsListResponse)
async def list_pds_msds(
    doc_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_pds_msds(
        org_nodes, doc_type=doc_type, page=page, page_size=page_size
    )
    return PdsMsdsListResponse(
        items=[PdsMsdsResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- R&D Projects ---

@router.post("/research/projects", response_model=RdProjectResponse, status_code=201)
async def create_rd_project(
    data: RdProjectCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    project = await svc.create_rd_project(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    return RdProjectResponse.model_validate(project)


@router.get("/research/projects", response_model=RdProjectListResponse)
async def list_rd_projects(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_rd_projects(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return RdProjectListResponse(
        items=[RdProjectResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/research/projects/{project_id}", response_model=RdProjectResponse)
async def get_rd_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    project = await svc.get_rd_project(project_id)
    if not project:
        raise HTTPException(404, "R&D project not found")
    return RdProjectResponse.model_validate(project)


@router.put("/research/projects/{project_id}", response_model=RdProjectResponse)
async def update_rd_project(
    project_id: uuid.UUID,
    data: RdProjectUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    project = await svc.update_rd_project(
        project_id, data.model_dump(exclude_unset=True), user.id
    )
    if not project:
        raise HTTPException(404, "R&D project not found")
    await db.commit()
    return RdProjectResponse.model_validate(project)


@router.post("/research/projects/{project_id}/comments")
async def add_rd_comment(
    project_id: uuid.UUID,
    data: RdProjectCommentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "edit")),
):
    svc = QualityService(db)
    comment = await svc.add_rd_comment(
        project_id, data.model_dump(exclude_unset=True), user.id
    )
    if not comment:
        raise HTTPException(404, "R&D project not found")
    await db.commit()
    return {"status": "comment_added", "id": comment.id}


@router.post("/research/projects/{project_id}/close", response_model=RdProjectResponse)
async def close_rd_project(
    project_id: uuid.UUID,
    close_reason: str = "",
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "approve")),
):
    svc = QualityService(db)
    project = await svc.close_rd_project(project_id, close_reason, user.id)
    if not project:
        raise HTTPException(400, "Project not found or already closed")
    await db.commit()
    return RdProjectResponse.model_validate(project)


# --- Vendor Ratings ---

@router.post("/vendor-ratings", response_model=VendorRatingResponse, status_code=201)
async def create_vendor_rating(
    data: VendorRatingCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("quality", "create")),
):
    svc = QualityService(db)
    rating = await svc.create_vendor_rating(
        data.model_dump(exclude_unset=True),
        org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id,
    )
    await db.commit()
    return VendorRatingResponse.model_validate(rating)


@router.get("/vendor-ratings", response_model=VendorRatingListResponse)
async def list_vendor_ratings(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    items, total = await svc.list_vendor_ratings(
        org_nodes, page=page, page_size=page_size
    )
    return VendorRatingListResponse(
        items=[VendorRatingResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- Dashboard ---

@router.get("/dashboard")
async def quality_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("quality", "view")),
):
    svc = QualityService(db)
    return await svc.get_dashboard_stats(org_nodes)
