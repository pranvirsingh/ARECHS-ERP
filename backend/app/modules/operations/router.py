import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes, resolve_team_ids
from app.modules.operations.schemas import (
    BulkUploadConfirmRequest, BulkUploadConfirmResponse, BulkUploadPreviewResponse,
    DACreateRequest, DAListResponse, DAResponse, DAUpdateRequest,
    DispatchRecordRequest, FactoryApprovalRequest, InvoiceCreateRequest, InvoiceResponse,
    ScheduleCreateRequest, TransportBillSubmitRequest, TransportBillActionRequest,
    TransportLogCreateRequest, GatePassCreateRequest,
)
from app.modules.operations.services import OperationsService
from app.modules.operations.bulk_upload_service import BulkUploadService

router = APIRouter(prefix="/api/operations", tags=["operations"])


# --- Dispatch Advice CRUD ---

@router.get("/dispatch-advice")
async def list_dispatch_advice(
    status: str | None = None,
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("operations", "view")),
):
    team_ids = await resolve_team_ids(user, db, scope)
    svc = OperationsService(db)
    items, total = await svc.list_das(org_nodes, status=status, page=page, page_size=page_size, created_by_in=team_ids)

    # Enrich with has_tally_link flag (set of DA ids that have any tally_link row)
    da_ids = [str(i.id) for i in items]
    linked_ids: set[str] = set()
    if da_ids:
        result = await db.execute(text("""
            SELECT DISTINCT arechs_id::text FROM tally_link
            WHERE arechs_table = 'ops_dispatch_advice'
              AND arechs_id::text = ANY(:ids)
        """), {"ids": da_ids})
        linked_ids = {row[0] for row in result.fetchall()}

    enriched = []
    for i in items:
        d = DAResponse.model_validate(i).model_dump()
        d["has_tally_link"] = str(i.id) in linked_ids
        enriched.append(d)

    return {
        "items": enriched,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/dispatch-advice", response_model=DAResponse, status_code=201)
async def create_dispatch_advice(
    data: DACreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    da = await svc.create_da(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return DAResponse.model_validate(da)


@router.get("/dispatch-advice/{da_id}", response_model=DAResponse)
async def get_dispatch_advice(
    da_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "view")),
):
    svc = OperationsService(db)
    da = await svc.get_da(da_id)
    if not da:
        raise HTTPException(404, "DA not found")
    return DAResponse.model_validate(da)


@router.put("/dispatch-advice/{da_id}", response_model=DAResponse)
async def update_dispatch_advice(
    da_id: uuid.UUID,
    data: DAUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "edit")),
):
    svc = OperationsService(db)
    da = await svc.update_da(da_id, data, user.id)
    if not da:
        raise HTTPException(400, "DA not found or not in draft status")
    await db.commit()
    return DAResponse.model_validate(da)


# --- DA Workflow ---

@router.post("/dispatch-advice/{da_id}/submit")
async def submit_da_for_approval(
    da_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    da = await svc.submit_for_approval(da_id, user.id)
    if not da:
        raise HTTPException(400, "DA not found or not in draft status")
    await db.commit()
    return {"status": "submitted", "da_number": da.da_number}


@router.post("/dispatch-advice/{da_id}/factory-approve")
async def factory_approve_da(
    da_id: uuid.UUID,
    data: FactoryApprovalRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "approve")),
):
    svc = OperationsService(db)
    da = await svc.factory_approve(da_id, data, user.id)
    if not da:
        raise HTTPException(400, "DA not found or not pending approval")
    await db.commit()
    return {"status": "factory_approved", "da_number": da.da_number}


@router.post("/dispatch-advice/{da_id}/cancel")
async def cancel_da(
    da_id: uuid.UUID,
    remark: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "delete")),
):
    svc = OperationsService(db)
    da = await svc.cancel_da(da_id, remark, user.id)
    if not da:
        raise HTTPException(400, "DA cannot be cancelled")
    await db.commit()
    return {"status": "cancelled", "da_number": da.da_number}


@router.post("/dispatch-advice/{da_id}/dispatch")
async def record_dispatch(
    da_id: uuid.UUID,
    data: DispatchRecordRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "edit")),
):
    svc = OperationsService(db)
    da = await svc.record_dispatch(
        da_id,
        mode_of_dispatch=data.mode_of_dispatch,
        lr_copy=data.lr_number,
        invoice_number=data.invoice_number,
        invoice_date=data.lr_date,
        user_id=user.id,
        remarks=data.remarks,
        vehicle_number=data.vehicle_number,
        transporter_name=data.transporter_name,
    )
    if not da:
        raise HTTPException(400, "DA not found or not factory approved")
    await db.commit()
    return {"status": "dispatched", "da_number": da.da_number}


# --- DA PDF Generation ---

@router.get("/dispatch-advice/{da_id}/pdf")
async def get_da_pdf(
    da_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "view")),
):
    svc = OperationsService(db)
    pdf_data = await svc.build_da_pdf_data(da_id)
    if not pdf_data:
        raise HTTPException(404, "DA not found")

    from app.core.export import generate_pdf
    pdf_bytes = await generate_pdf(pdf_data)

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=DA-{pdf_data['da_number']}.pdf"},
    )


# --- Invoice ---

@router.get("/invoices")
async def list_invoices(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("operations", "view")),
):
    from app.modules.operations.models import OpsInvoice
    query = select(OpsInvoice).where(OpsInvoice.org_node_id.in_(org_nodes))
    if status:
        query = query.where(OpsInvoice.status == status)
    query = query.order_by(OpsInvoice.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "dispatch_advice_id": str(i.dispatch_advice_id) if i.dispatch_advice_id else None,
            "invoice_number": i.invoice_number,
            "invoice_date": i.invoice_date.isoformat() if i.invoice_date else None,
            "doer_name": i.doer_name,
            "file_path": i.file_path,
            "total_amount": str(i.total_amount) if i.total_amount is not None else None,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/invoices", response_model=InvoiceResponse, status_code=201)
async def create_invoice(
    data: InvoiceCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    inv = await svc.create_invoice(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return InvoiceResponse.model_validate(inv)


@router.get("/invoices/{invoice_id}/pdf")
async def get_invoice_pdf(
    invoice_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "view")),
):
    svc = OperationsService(db)
    pdf_data = await svc.build_invoice_pdf_data(invoice_id)
    if not pdf_data:
        raise HTTPException(404, "Invoice not found")

    from app.core.export import generate_pdf
    pdf_bytes = await generate_pdf(pdf_data)

    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=INV-{pdf_data['invoice_number']}.pdf"},
    )


# --- Schedule ---

@router.post("/schedules", status_code=201)
async def create_schedule(
    data: ScheduleCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    sched = await svc.create_schedule(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(sched.id)}


# --- Transport ---

@router.get("/transport-logs")
async def list_transport_logs(
    direction: str | None = None,
    bill_status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("operations", "view")),
):
    from app.modules.operations.models import TransportLog
    query = select(TransportLog).where(TransportLog.org_node_id.in_(org_nodes))
    if direction:
        query = query.where(TransportLog.direction == direction)
    if bill_status:
        query = query.where(TransportLog.bill_status == bill_status)
    query = query.order_by(TransportLog.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(t.id),
            "direction": t.direction,
            "dispatch_advice_id": str(t.dispatch_advice_id) if t.dispatch_advice_id else None,
            "transporter_name": t.transporter_name,
            "vehicle_number": t.vehicle_number,
            "lr_number": t.lr_number,
            "lr_date": t.lr_date.isoformat() if t.lr_date else None,
            "destination": t.destination,
            "weight": str(t.weight) if t.weight is not None else None,
            "freight_amount": str(t.freight_amount) if t.freight_amount is not None else None,
            "bill_number": t.bill_number,
            "bill_amount": str(t.bill_amount) if t.bill_amount is not None else None,
            "payment_status": t.payment_status,
            "bill_status": t.bill_status,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in items
    ]


@router.post("/transport-logs", status_code=201)
async def create_transport_log(
    data: TransportLogCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    log = await svc.create_transport_log(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(log.id)}


@router.post("/transport-logs/{id}/submit-bill")
async def submit_transport_bill(
    id: uuid.UUID,
    data: TransportBillSubmitRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    log = await svc.submit_transport_bill(id, data, user.id)
    if not log:
        raise HTTPException(400, "Transport log not found or bill already submitted")
    await db.commit()
    return {"id": str(log.id), "bill_status": log.bill_status}


@router.post("/transport-logs/{id}/approve-bill")
async def approve_transport_bill(
    id: uuid.UUID,
    data: TransportBillActionRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "approve")),
):
    svc = OperationsService(db)
    log = await svc.approve_transport_bill(id, data, user.id)
    if not log:
        raise HTTPException(400, "Transport log not found or no approval in progress")
    await db.commit()
    return {"id": str(log.id), "bill_status": log.bill_status}


# --- Gate Pass ---

@router.get("/gate-passes")
async def list_gate_passes(
    status: str | None = None,
    pass_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("operations", "view")),
):
    from app.modules.operations.models import GatePass
    query = select(GatePass).where(GatePass.org_node_id.in_(org_nodes))
    if status:
        query = query.where(GatePass.status == status)
    if pass_type:
        query = query.where(GatePass.pass_type == pass_type)
    query = query.order_by(GatePass.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(g.id),
            "pass_number": g.pass_number,
            "pass_type": g.pass_type,
            "dispatch_advice_id": str(g.dispatch_advice_id) if g.dispatch_advice_id else None,
            "vehicle_number": g.vehicle_number,
            "driver_name": g.driver_name,
            "material_description": g.material_description,
            "authorized_by": str(g.authorized_by) if g.authorized_by else None,
            "gate_in_time": g.gate_in_time.isoformat() if g.gate_in_time else None,
            "gate_out_time": g.gate_out_time.isoformat() if g.gate_out_time else None,
            "status": g.status,
            "remarks": g.remarks,
            "created_at": g.created_at.isoformat() if g.created_at else None,
        }
        for g in items
    ]


@router.post("/gate-passes", status_code=201)
async def create_gate_pass(
    data: GatePassCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = OperationsService(db)
    gp = await svc.create_gate_pass(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(gp.id), "pass_number": gp.pass_number}


# --- Bulk Upload Endpoints ---

@router.post("/bulk-upload/da", response_model=BulkUploadPreviewResponse)
async def bulk_upload_da_preview(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    content = (await file.read()).decode("utf-8")
    svc = BulkUploadService(db)
    return await svc.preview_da_upload(content, org_node_id=(user.current_company_id or user.org_node_id))


@router.post("/bulk-upload/da/confirm", response_model=BulkUploadConfirmResponse)
async def bulk_upload_da_confirm(
    data: BulkUploadConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = BulkUploadService(db)
    created, skipped, errors = await svc.confirm_da_upload(
        data.upload_id, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id
    )
    await db.commit()
    return BulkUploadConfirmResponse(created_count=created, skipped_count=skipped, errors=errors)


@router.post("/bulk-upload/invoice", response_model=BulkUploadPreviewResponse)
async def bulk_upload_invoice_preview(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    content = (await file.read()).decode("utf-8")
    svc = BulkUploadService(db)
    return await svc.preview_invoice_upload(content, org_node_id=(user.current_company_id or user.org_node_id))


@router.post("/bulk-upload/invoice/confirm", response_model=BulkUploadConfirmResponse)
async def bulk_upload_invoice_confirm(
    data: BulkUploadConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = BulkUploadService(db)
    created, skipped, errors = await svc.confirm_invoice_upload(
        data.upload_id, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id
    )
    await db.commit()
    return BulkUploadConfirmResponse(created_count=created, skipped_count=skipped, errors=errors)


@router.post("/bulk-upload/payment", response_model=BulkUploadPreviewResponse)
async def bulk_upload_payment_preview(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    content = (await file.read()).decode("utf-8")
    svc = BulkUploadService(db)
    return await svc.preview_payment_upload(content, org_node_id=(user.current_company_id or user.org_node_id))


@router.post("/bulk-upload/payment/confirm", response_model=BulkUploadConfirmResponse)
async def bulk_upload_payment_confirm(
    data: BulkUploadConfirmRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("operations", "create")),
):
    svc = BulkUploadService(db)
    created, skipped, errors = await svc.confirm_payment_upload(
        data.upload_id, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id
    )
    await db.commit()
    return BulkUploadConfirmResponse(created_count=created, skipped_count=skipped, errors=errors)
