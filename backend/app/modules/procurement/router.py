# backend/app/modules/procurement/router.py
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    get_current_user,
    has_permission,
    get_accessible_org_nodes,
    get_shared_master_org_nodes,
    resolve_team_ids,
)
from app.modules.procurement.schemas import (
    BillApprovalCreate, BillApprovalResponse, BillApprovalStatusUpdate,
    ChequeHandoverCreate, ChequeHandoverResponse,
    ConvertToPORequest, CostSheetCalculateResponse, CostSheetCreateRequest,
    CostSheetResponse, EntryReleaseCreate, EntryReleaseResponse,
    FollowUpCreate, FollowUpResponse,
    FreightApprovalCreate, FreightApprovalResponse,
    GoodsAcceptanceCreate, GoodsAcceptanceResponse,
    GRNCreateRequest, GRNResponse,
    HelpTicketCreate, HelpTicketResolveClose, HelpTicketResponse,
    IndentCreateRequest, IndentListResponse, IndentResponse, IndentUpdateRequest,
    MDChequeCreate, MDChequeResponse,
    PaymentApprovalCreate, PaymentApprovalResponse, PaymentApprovalStatusUpdate,
    POCreateRequest, POListResponse, POResponse,
    QCInspectionCreate, QCInspectionResponse,
    RejectedReturnCreate, RejectedReturnResponse,
    VendorCreateRequest, VendorRatingRequest, VendorResponse, VendorUpdateRequest,
)
from app.modules.procurement.services import ProcurementService

router = APIRouter(prefix="/api/procurement", tags=["procurement"])


# --- Indent CRUD ---

@router.post("/indents", response_model=IndentResponse, status_code=201)
async def create_indent(
    data: IndentCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    indent = await svc.create_indent(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return IndentResponse.model_validate(indent)


@router.get("/indents", response_model=IndentListResponse)
async def list_indents(
    status: str | None = None,
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    team_ids = await resolve_team_ids(user, db, scope)
    svc = ProcurementService(db)
    items, total = await svc.list_indents(org_nodes, status=status, page=page, page_size=page_size, created_by_in=team_ids)
    return IndentListResponse(
        items=[IndentResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/indents/{indent_id}", response_model=IndentResponse)
async def get_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    indent = await svc.get_indent(indent_id)
    if not indent:
        raise HTTPException(404, "Indent not found")
    return IndentResponse.model_validate(indent)


@router.post("/indents/{indent_id}/submit")
async def submit_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    indent = await svc.submit_indent(indent_id, user.id)
    if not indent:
        raise HTTPException(400, "Indent not found or not in draft status")
    await db.commit()
    return {"status": "pending_approval", "indent_no": indent.indent_no}


@router.post("/indents/{indent_id}/approve")
async def approve_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    indent = await svc.approve_indent(indent_id, user.id)
    if not indent:
        raise HTTPException(400, "Indent not found or not pending approval")
    await db.commit()
    # Notify creator
    from app.core.models.notification import Notification
    if indent.created_by:
        db.add(Notification(
            user_id=indent.created_by, title="Indent Approved",
            body=f"Indent {indent.indent_no} has been approved.",
            module="procurement", entity_type="indent", entity_id=str(indent.id),
        ))
        await db.commit()
    return {"status": "approved", "indent_no": indent.indent_no}


@router.post("/indents/{indent_id}/reject")
async def reject_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    indent = await svc.get_indent(indent_id)
    if not indent or indent.status not in ("pending_approval", "submitted"):
        raise HTTPException(400, "Indent not found or not pending")
    indent.status = "rejected"
    from app.core.models.notification import Notification
    if indent.created_by:
        db.add(Notification(
            user_id=indent.created_by, title="Indent Rejected",
            body=f"Indent {indent.indent_no} has been rejected.",
            module="procurement", entity_type="indent", entity_id=str(indent.id),
        ))
    await db.commit()
    return {"status": "rejected", "indent_no": indent.indent_no}


@router.post("/indents/{indent_id}/send-back")
async def send_back_indent(
    indent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    indent = await svc.get_indent(indent_id)
    if not indent or indent.status not in ("pending_approval", "submitted"):
        raise HTTPException(400, "Indent not found or not pending")
    indent.status = "draft"
    from app.core.models.notification import Notification
    if indent.created_by:
        db.add(Notification(
            user_id=indent.created_by, title="Indent Returned for Changes",
            body=f"Indent {indent.indent_no} needs modifications. Please review and resubmit.",
            module="procurement", entity_type="indent", entity_id=str(indent.id),
        ))
    await db.commit()
    return {"status": "returned", "indent_no": indent.indent_no}


@router.post("/indents/{indent_id}/convert-to-po", response_model=POResponse, status_code=201)
async def convert_indent_to_po(
    indent_id: uuid.UUID,
    data: ConvertToPORequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    po = await svc.convert_indent_to_po(indent_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    if not po:
        raise HTTPException(400, "Indent not found or not in approved status")
    await db.commit()
    return POResponse.model_validate(po)


# --- Purchase Order ---

@router.post("/purchase-orders", response_model=POResponse, status_code=201)
async def create_po(
    data: POCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    # Create PO directly (without indent)
    convert_data = ConvertToPORequest(vendor_id=data.vendor_id, items=data.items)
    po_number = await svc._generate_po_number(user.current_company_id or user.org_node_id)
    from decimal import Decimal
    total = sum((item.quantity * (item.unit_price or Decimal("0"))) for item in data.items)
    from app.modules.procurement.models import PurchaseOrder, POItem
    po = PurchaseOrder(
        org_node_id=(user.current_company_id or user.org_node_id),
        indent_id=data.indent_id,
        vendor_id=data.vendor_id,
        po_number=po_number,
        total_amount=total,
        terms_and_conditions=data.terms_and_conditions,
        delivery_address=data.delivery_address,
        expected_delivery_date=data.expected_delivery_date,
        basic_amount=data.basic_amount,
        gst_amount=data.gst_amount,
        other_charges=data.other_charges,
        department=data.department,
        credit_period=data.credit_period,
        category=data.category,
        vendor_email=data.vendor_email,
        is_approved_vendor=data.is_approved_vendor,
        is_management_approval_required=data.is_management_approval_required,
        comparative_path=data.comparative_path,
        six_months_trend_path=data.six_months_trend_path,
        technical_assessment_path=data.technical_assessment_path,
        coa_path=data.coa_path,
        po_approval_path=data.po_approval_path,
        po_file_path=data.po_file_path,
        doer_name=data.doer_name,
        status="draft",
        created_by=user.id,
    )
    svc.db.add(po)
    await svc.db.flush()
    for item_data in data.items:
        item = POItem(
            org_node_id=(user.current_company_id or user.org_node_id),
            purchase_order_id=po.id,
            item_description=item_data.item_description,
            quantity=item_data.quantity,
            unit_price=item_data.unit_price,
            total_price=(item_data.quantity * (item_data.unit_price or Decimal("0"))),
            expected_delivery=item_data.expected_delivery,
            remark=item_data.remark,
            created_by=user.id,
        )
        svc.db.add(item)
    await db.commit()
    return POResponse.model_validate(po)


@router.get("/purchase-orders", response_model=POListResponse)
async def list_pos(
    status: str | None = None,
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    team_ids = await resolve_team_ids(user, db, scope)
    svc = ProcurementService(db)
    items, total = await svc.list_pos(org_nodes, status=status, page=page, page_size=page_size, created_by_in=team_ids)
    return POListResponse(
        items=[POResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/purchase-orders/{po_id}", response_model=POResponse)
async def get_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    po = await svc.get_po(po_id)
    if not po:
        raise HTTPException(404, "PO not found")
    return POResponse.model_validate(po)


@router.post("/purchase-orders/{po_id}/submit")
async def submit_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    po = await svc.submit_po(po_id, user.id)
    if not po:
        raise HTTPException(400, "PO not found or not in draft status")
    await db.commit()
    return {"status": "pending_approval", "po_number": po.po_number}


@router.post("/purchase-orders/{po_id}/approve")
async def approve_po(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    po = await svc.approve_po(po_id, user.id)
    if not po:
        raise HTTPException(400, "PO not found or not pending approval")
    await db.commit()
    return {"status": "approved", "po_number": po.po_number}


@router.get("/purchase-orders/{po_id}/items")
async def get_po_items(
    po_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    po = await svc.get_po(po_id)
    if not po:
        raise HTTPException(404, "PO not found")
    return [
        {
            "id": str(item.id),
            "item_description": item.item_description,
            "quantity": str(item.quantity),
            "unit_price": str(item.unit_price) if item.unit_price else None,
            "total_price": str(item.total_price) if item.total_price else None,
            "is_received": item.is_received,
            "received_qty": str(item.received_qty) if item.received_qty else None,
        }
        for item in po.items
    ]


# --- Vendor ---

@router.post("/vendors", response_model=VendorResponse, status_code=201)
async def create_vendor(
    data: VendorCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    vendor = await svc.create_vendor(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return VendorResponse.model_validate(vendor)


@router.get("/vendors", response_model=list[VendorResponse])
async def list_vendors(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    # Vendor master is shared across RMCPL + SCPL; CETL stays isolated
    org_nodes=Depends(get_shared_master_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    vendors = await svc.list_vendors(org_nodes)
    return [VendorResponse.model_validate(v) for v in vendors]


@router.get("/vendors/{vendor_id}", response_model=VendorResponse)
async def get_vendor(
    vendor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    vendor = await svc.get_vendor(vendor_id)
    if not vendor:
        raise HTTPException(404, "Vendor not found")
    return VendorResponse.model_validate(vendor)


@router.post("/vendors/{vendor_id}/rate", status_code=201)
async def rate_vendor(
    vendor_id: uuid.UUID,
    data: VendorRatingRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    rating = await svc.rate_vendor(vendor_id, data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return {"id": str(rating.id), "overall_score": str(rating.overall_score)}


@router.get("/vendors/{vendor_id}/ratings")
async def get_vendor_ratings(
    vendor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import VendorRating
    result = await db.execute(
        select(VendorRating).where(VendorRating.vendor_id == vendor_id).order_by(VendorRating.rating_period.desc())
    )
    ratings = result.scalars().all()
    return [
        {
            "id": str(r.id),
            "rating_period": r.rating_period,
            "delivery_score": str(r.delivery_score) if r.delivery_score else None,
            "quality_score": str(r.quality_score) if r.quality_score else None,
            "price_score": str(r.price_score) if r.price_score else None,
            "overall_score": str(r.overall_score) if r.overall_score else None,
        }
        for r in ratings
    ]


# --- GRN ---

@router.post("/grn", response_model=GRNResponse, status_code=201)
async def create_grn(
    data: GRNCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    grn = await svc.create_grn(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    # Re-fetch with items loaded
    grn = await svc.get_grn(grn.id)
    return GRNResponse.model_validate(grn)


@router.get("/grn")
async def list_grns(
    po_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.modules.procurement.models import GoodsReceiptNote, GRNItem
    query = select(GoodsReceiptNote).where(GoodsReceiptNote.org_node_id.in_(org_nodes))
    if po_id:
        query = query.where(GoodsReceiptNote.purchase_order_id == po_id)
    query = query.order_by(GoodsReceiptNote.receipt_date.desc()).options(
        selectinload(GoodsReceiptNote.items)
    )
    result = await db.execute(query)
    grns = result.scalars().all()
    return [GRNResponse.model_validate(g) for g in grns]


# --- Cost Sheet ---


@router.get("/cost-sheets")
async def list_cost_sheets(
    product_name: str | None = None,
    current_only: bool = True,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    """List cost sheets, optionally filtered by product name."""
    from app.modules.procurement.models import CostSheet as CostSheetModel
    query = select(CostSheetModel).where(CostSheetModel.org_node_id.in_(org_nodes))
    if current_only:
        query = query.where(CostSheetModel.is_current == True)  # noqa: E712
    if product_name:
        query = query.where(CostSheetModel.product_name.ilike(f"%{product_name}%"))
    query = query.order_by(CostSheetModel.product_name, CostSheetModel.effective_date.desc())
    result = await db.execute(query)
    sheets = result.scalars().all()
    return [CostSheetResponse.model_validate(s) for s in sheets]


@router.get("/cost-sheets/products/search")
async def search_products_for_costing(
    q: str = Query("", min_length=0),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Search for products across all sources for cost sheet autocomplete.
    Combines: existing cost sheets, production recipes, batch product names, FP codes.
    """
    from sqlalchemy import union_all, literal_column
    search = f"%{q}%" if q else "%"

    # Union of product names from multiple sources
    results = await db.execute(text("""
        SELECT DISTINCT name FROM (
            SELECT product_name AS name FROM proc_cost_sheet WHERE product_name ILIKE :q
            UNION
            SELECT product_name AS name FROM prod_recipe WHERE product_name IS NOT NULL AND product_name ILIKE :q
            UNION
            SELECT product_name AS name FROM prod_batch WHERE product_name IS NOT NULL AND product_name != '' AND product_name ILIKE :q
            UNION
            SELECT item_name AS name FROM inv_stock_item WHERE item_name IS NOT NULL AND item_name ILIKE :q
        ) combined
        WHERE name IS NOT NULL
        ORDER BY name
        LIMIT 20
    """), {"q": search})

    return [{"name": row[0]} for row in results.fetchall()]


@router.post("/cost-sheets", response_model=CostSheetResponse, status_code=201)
async def create_cost_sheet(
    data: CostSheetCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    cs = await svc.create_cost_sheet(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return CostSheetResponse.model_validate(cs)


@router.get("/cost-sheets/{product_id}/calculate")
async def calculate_cost_sheet(
    product_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "view")),
):
    """Compute cost sheet from recipe (Production module) + overhead costs.
    Cross-module call: production.api.get_recipe_items(product_id)
    """
    svc = ProcurementService(db)
    result = await svc.calculate_cost_sheet(product_id, org_node_id=(user.current_company_id or user.org_node_id))
    return result


# --- Quality Inspections ---

@router.post("/quality-inspections", response_model=QCInspectionResponse, status_code=201)
async def create_quality_inspection(
    data: QCInspectionCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    inspection = await svc.create_inspection(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return QCInspectionResponse.model_validate(inspection)


@router.get("/quality-inspections", response_model=list[QCInspectionResponse])
async def list_quality_inspections(
    grn_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    inspections = await svc.list_inspections(org_nodes, grn_id=grn_id)
    return [QCInspectionResponse.model_validate(i) for i in inspections]


# --- Goods Acceptances ---

@router.post("/goods-acceptances", response_model=GoodsAcceptanceResponse, status_code=201)
async def create_goods_acceptance(
    data: GoodsAcceptanceCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    acceptance = await svc.create_acceptance(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return GoodsAcceptanceResponse.model_validate(acceptance)


@router.get("/goods-acceptances", response_model=list[GoodsAcceptanceResponse])
async def list_goods_acceptances(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    acceptances = await svc.list_acceptances(org_nodes)
    return [GoodsAcceptanceResponse.model_validate(a) for a in acceptances]


# --- Rejected Returns ---

@router.post("/rejected-returns", response_model=RejectedReturnResponse, status_code=201)
async def create_rejected_return(
    data: RejectedReturnCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    rejected = await svc.create_rejected_return(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return RejectedReturnResponse.model_validate(rejected)


@router.get("/rejected-returns", response_model=list[RejectedReturnResponse])
async def list_rejected_returns(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    returns = await svc.list_rejected_returns(org_nodes)
    return [RejectedReturnResponse.model_validate(r) for r in returns]


# --- Bill Approvals ---

@router.post("/bill-approvals", response_model=BillApprovalResponse, status_code=201)
async def create_bill_approval(
    data: BillApprovalCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    bill = await svc.create_bill_approval(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return BillApprovalResponse.model_validate(bill)


@router.get("/bill-approvals", response_model=list[BillApprovalResponse])
async def list_bill_approvals(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    bills = await svc.list_bill_approvals(org_nodes)
    return [BillApprovalResponse.model_validate(b) for b in bills]


@router.put("/bill-approvals/{bill_id}/status", response_model=BillApprovalResponse)
async def update_bill_status(
    bill_id: uuid.UUID,
    data: BillApprovalStatusUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    bill = await svc.update_bill_status(bill_id, data, user_id=user.id)
    if not bill:
        raise HTTPException(404, "Bill approval not found")
    await db.commit()
    return BillApprovalResponse.model_validate(bill)


# --- Payment Approvals ---

@router.post("/payment-approvals", response_model=PaymentApprovalResponse, status_code=201)
async def create_payment_approval(
    data: PaymentApprovalCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    payment = await svc.create_payment_approval(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return PaymentApprovalResponse.model_validate(payment)


@router.get("/payment-approvals")
async def list_payment_approvals(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import PaymentApproval
    result = await db.execute(
        select(PaymentApproval)
        .where(PaymentApproval.org_node_id.in_(org_nodes))
        .order_by(PaymentApproval.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "po_number": i.po_number,
            "bill_invoice_no": i.bill_invoice_no,
            "bill_invoice_date": i.bill_invoice_date.isoformat() if i.bill_invoice_date else None,
            "payment_status": i.payment_status,
            "payment_mode": i.payment_mode,
            "cheque_no": i.cheque_no,
            "cheque_date": i.cheque_date.isoformat() if i.cheque_date else None,
            "approve_amount": str(i.approve_amount) if i.approve_amount else None,
            "check_hand_over_to": i.check_hand_over_to,
            "doer_name": i.doer_name,
            "remarks": i.remarks,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.put("/payment-approvals/{payment_id}/status", response_model=PaymentApprovalResponse)
async def update_payment_status(
    payment_id: uuid.UUID,
    data: PaymentApprovalStatusUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    payment = await svc.update_payment_status(payment_id, data, user_id=user.id)
    if not payment:
        raise HTTPException(404, "Payment approval not found")
    await db.commit()
    return PaymentApprovalResponse.model_validate(payment)


# --- MD Cheque Approvals ---

@router.post("/md-cheque-approvals", response_model=MDChequeResponse, status_code=201)
async def create_md_cheque(
    data: MDChequeCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    md_cheque = await svc.create_md_cheque(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return MDChequeResponse.model_validate(md_cheque)


@router.get("/md-cheque-approvals")
async def list_md_cheque_approvals(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import MDChequeApproval
    result = await db.execute(
        select(MDChequeApproval)
        .where(MDChequeApproval.org_node_id.in_(org_nodes))
        .order_by(MDChequeApproval.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "po_number": i.po_number,
            "payment_mode": i.payment_mode,
            "cheque_number": i.cheque_number,
            "cheque_signed_date": i.cheque_signed_date.isoformat() if i.cheque_signed_date else None,
            "signed_by_md": i.signed_by_md,
            "doer_name": i.doer_name,
            "remarks": i.remarks,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/md-cheque-approvals/{cheque_id}/sign", response_model=MDChequeResponse)
async def sign_md_cheque(
    cheque_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    md_cheque = await svc.sign_md_cheque(cheque_id, user_id=user.id)
    if not md_cheque:
        raise HTTPException(404, "MD cheque approval not found")
    await db.commit()
    return MDChequeResponse.model_validate(md_cheque)


# --- Cheque Handovers ---

@router.post("/cheque-handovers", response_model=ChequeHandoverResponse, status_code=201)
async def create_cheque_handover(
    data: ChequeHandoverCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    handover = await svc.create_cheque_handover(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return ChequeHandoverResponse.model_validate(handover)


@router.get("/cheque-handovers")
async def list_cheque_handovers(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import ChequeHandover
    result = await db.execute(
        select(ChequeHandover)
        .where(ChequeHandover.org_node_id.in_(org_nodes))
        .order_by(ChequeHandover.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "po_number": i.po_number,
            "invoice_number": i.invoice_number,
            "invoice_date": i.invoice_date.isoformat() if i.invoice_date else None,
            "cheque_number": i.cheque_number,
            "cheque_date": i.cheque_date.isoformat() if i.cheque_date else None,
            "date_of_handover": i.date_of_handover.isoformat() if i.date_of_handover else None,
            "doer_name": i.doer_name,
            "remarks": i.remarks,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


# --- Entry Releases ---

@router.post("/entry-releases", response_model=EntryReleaseResponse, status_code=201)
async def create_entry_release(
    data: EntryReleaseCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    entry = await svc.create_entry_release(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return EntryReleaseResponse.model_validate(entry)


@router.get("/entry-releases")
async def list_entry_releases(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import EntryReleasePayment
    result = await db.execute(
        select(EntryReleasePayment)
        .where(EntryReleasePayment.org_node_id.in_(org_nodes))
        .order_by(EntryReleasePayment.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "po_number": i.po_number,
            "invoice_number": i.invoice_number,
            "cheque_number": i.cheque_number,
            "cheque_status": i.cheque_status,
            "bank_entry_date": i.bank_entry_date.isoformat() if i.bank_entry_date else None,
            "acknowledgment_file_path": i.acknowledgment_file_path,
            "doer_name": i.doer_name,
            "remarks": i.remarks,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


# --- Freight Approvals ---

@router.post("/freight-approvals", response_model=FreightApprovalResponse, status_code=201)
async def create_freight_approval(
    data: FreightApprovalCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    freight = await svc.create_freight_approval(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return FreightApprovalResponse.model_validate(freight)


@router.post("/freight-approvals/{freight_id}/approve", response_model=FreightApprovalResponse)
async def approve_freight(
    freight_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    freight = await svc.approve_freight(freight_id, user_id=user.id)
    if not freight:
        raise HTTPException(404, "Freight approval not found")
    await db.commit()
    return FreightApprovalResponse.model_validate(freight)


# --- Supplier Follow Ups ---

@router.post("/supplier-follow-ups", response_model=FollowUpResponse, status_code=201)
async def create_supplier_follow_up(
    data: FollowUpCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    follow_up = await svc.create_follow_up(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return FollowUpResponse.model_validate(follow_up)


@router.get("/supplier-follow-ups")
async def list_supplier_follow_ups(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    from sqlalchemy import select
    from app.modules.procurement.models import SupplierFollowUp
    result = await db.execute(
        select(SupplierFollowUp)
        .where(SupplierFollowUp.org_node_id.in_(org_nodes))
        .order_by(SupplierFollowUp.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "purchase_order_id": str(i.purchase_order_id) if i.purchase_order_id else None,
            "po_number": i.po_number,
            "follow_up_done": i.follow_up_done,
            "delivery_info": i.delivery_info,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/supplier-follow-ups/{follow_up_id}/done", response_model=FollowUpResponse)
async def mark_follow_up_done(
    follow_up_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    follow_up = await svc.mark_follow_up_done(follow_up_id, user_id=user.id)
    if not follow_up:
        raise HTTPException(404, "Follow-up not found")
    await db.commit()
    return FollowUpResponse.model_validate(follow_up)


# --- Help Tickets ---

@router.post("/help-tickets", response_model=HelpTicketResponse, status_code=201)
async def create_help_ticket(
    data: HelpTicketCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    ticket = await svc.create_ticket(data, org_node_id=(user.current_company_id or user.org_node_id), user_id=user.id)
    await db.commit()
    return HelpTicketResponse.model_validate(ticket)


@router.get("/help-tickets", response_model=list[HelpTicketResponse])
async def list_help_tickets(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("procurement", "view")),
):
    svc = ProcurementService(db)
    tickets = await svc.list_tickets(org_nodes)
    return [HelpTicketResponse.model_validate(t) for t in tickets]


@router.post("/help-tickets/{ticket_id}/resolve", response_model=HelpTicketResponse)
async def resolve_help_ticket(
    ticket_id: uuid.UUID,
    data: HelpTicketResolveClose,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "create")),
):
    svc = ProcurementService(db)
    ticket = await svc.resolve_ticket(ticket_id, data, user_id=user.id)
    if not ticket:
        raise HTTPException(404, "Help ticket not found")
    await db.commit()
    return HelpTicketResponse.model_validate(ticket)


@router.post("/help-tickets/{ticket_id}/close", response_model=HelpTicketResponse)
async def close_help_ticket(
    ticket_id: uuid.UUID,
    data: HelpTicketResolveClose,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("procurement", "approve")),
):
    svc = ProcurementService(db)
    ticket = await svc.close_ticket(ticket_id, data, user_id=user.id)
    if not ticket:
        raise HTTPException(404, "Help ticket not found")
    await db.commit()
    return HelpTicketResponse.model_validate(ticket)
