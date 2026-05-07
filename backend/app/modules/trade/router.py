# backend/app/modules/trade/router.py
import uuid
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission, get_accessible_org_nodes
from app.modules.trade.schemas import (
    ImportShipmentCreate, ImportShipmentUpdate, ImportShipmentResponse,
    ImportShipmentListResponse, ImportStepAdvanceRequest,
    ExportShipmentCreate, ExportShipmentUpdate, ExportShipmentResponse,
    ExportShipmentListResponse,
    LcCreate, LcUpdate, LcResponse, LcListResponse,
    ForexRateCreate, ForexRateResponse, ForexRateListResponse,
    LandedCostCalculateRequest, LandedCostResponse,
    CustomsDocCreate, CustomsDocResponse, CustomsDocListResponse,
)
from app.modules.trade.services import TradeService, STEP_ROLE_MAP

router = APIRouter(prefix="/api/trade", tags=["trade"])


# --- Import Shipments ---

@router.get("/imports", response_model=ImportShipmentListResponse)
async def list_import_shipments(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_import_shipments(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return ImportShipmentListResponse(
        items=[ImportShipmentResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/imports", response_model=ImportShipmentResponse, status_code=201)
async def create_import_shipment(
    data: ImportShipmentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    org_node_id = user.current_company_id or user.org_node_id
    shipment = await svc.create_import_shipment(
        data.model_dump(exclude_unset=True),
        org_node_id=org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return ImportShipmentResponse.model_validate(shipment)


@router.get("/imports/{shipment_id}", response_model=ImportShipmentResponse)
async def get_import_shipment(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    shipment = await svc.get_import_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Import shipment not found")
    return ImportShipmentResponse.model_validate(shipment)


@router.put("/imports/{shipment_id}", response_model=ImportShipmentResponse)
async def update_import_shipment(
    shipment_id: uuid.UUID,
    data: ImportShipmentUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    svc = TradeService(db)
    shipment = await svc.update_import_shipment(
        shipment_id, data.model_dump(exclude_unset=True), user.id
    )
    if not shipment:
        raise HTTPException(400, "Shipment not found or not in draft status")
    await db.commit()
    return ImportShipmentResponse.model_validate(shipment)


@router.patch("/imports/{shipment_id}/step", response_model=ImportShipmentResponse)
async def advance_import_step(
    shipment_id: uuid.UUID,
    data: ImportStepAdvanceRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    """Advance to the next step in the 16-step import workflow.
    Source: Alpha ERP/Import/AddImportDetails.aspx.vb BackColour() method.
    Each step is gated by designation/role in the Alpha ERP system.
    """
    svc = TradeService(db)
    step_data = data.model_dump(exclude_unset=True, exclude={"step"})
    shipment = await svc.advance_import_step(
        shipment_id, data.step, step_data, user.id
    )
    if not shipment:
        raise HTTPException(
            400,
            f"Cannot advance: shipment not found or current step is not {data.step}. "
            "Steps must be completed sequentially."
        )
    await db.commit()
    return ImportShipmentResponse.model_validate(shipment)


@router.get("/imports/{shipment_id}/pdf")
async def import_shipment_pdf(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    """Generate PDF summary for an import shipment."""
    from app.modules.trade.services import TradeService
    svc = TradeService(db)
    shipment = await svc.get_import_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Import shipment not found")

    pdf_bytes = _build_import_shipment_pdf(shipment)
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="import_{shipment.po_number}.pdf"'},
    )


def _build_import_shipment_pdf(shipment) -> bytes:
    """Build import shipment summary PDF using reportlab.
    Follows the same pattern as coa_service.py PDF generation.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from io import BytesIO as _BytesIO

    buf = _BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title2", parent=styles["Title"], fontSize=16)
    elements = []

    # Header
    elements.append(Paragraph("Import Shipment Summary", title_style))
    elements.append(Spacer(1, 10*mm))

    # Shipment details table
    detail_data = [
        ["PO Number", shipment.po_number],
        ["PO Date", str(shipment.po_date)],
        ["Vendor", shipment.vendor_name],
        ["Product", shipment.product_description],
        ["Quantity", f"{shipment.quantity} {shipment.quantity_unit or ''}"],
        ["Value", f"{shipment.currency} {shipment.value}"],
        ["Incoterm", shipment.incoterm or "N/A"],
        ["Payment Term", shipment.payment_term or "N/A"],
        ["High Seas Sale", "Yes" if shipment.high_seas_sale else "No"],
        ["Status", shipment.status],
        ["Current Step", f"{shipment.current_step} / 16"],
    ]
    detail_table = Table(detail_data, colWidths=[60*mm, 100*mm])
    detail_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.9)),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(detail_table)
    elements.append(Spacer(1, 10*mm))

    # Step progress
    if shipment.details:
        detail = shipment.details[0]
        elements.append(Paragraph("Workflow Progress", styles["Heading2"]))
        step_data = []
        step_data.append(["Step", "Description", "Status"])
        step_labels = {
            1: "Draft LC Application", 2: "Supplier Approved LC",
            3: "Transmitted LC Copy", 4: "Supplier Confirmation",
            5: "Shipment Details", 6: "Document Retired",
            7: "ADC/NOC", 8: "Filed BE",
            9: "Duty Payment Challan", 10: "DO Collection",
            11: "Shipping Bill + Transport", 12: "Container Return",
            13: "Invoicing/Destuffing", 14: "Bond Consignment",
            15: "Pending Bond", 16: "Pending Ex-Bond",
        }
        for s in range(1, 17):
            status_text = "Done" if s < shipment.current_step else (
                "Current" if s == shipment.current_step else "Pending"
            )
            step_data.append([str(s), step_labels.get(s, ""), status_text])

        step_table = Table(step_data, colWidths=[15*mm, 80*mm, 30*mm])
        step_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.5)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        elements.append(step_table)

    doc.build(elements)
    return buf.getvalue()


# --- Export Shipments ---

@router.get("/exports", response_model=ExportShipmentListResponse)
async def list_export_shipments(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_export_shipments(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return ExportShipmentListResponse(
        items=[ExportShipmentResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/exports", response_model=ExportShipmentResponse, status_code=201)
async def create_export_shipment(
    data: ExportShipmentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    org_node_id = user.current_company_id or user.org_node_id
    shipment = await svc.create_export_shipment(
        data.model_dump(exclude_unset=True),
        org_node_id=org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return ExportShipmentResponse.model_validate(shipment)


@router.get("/exports/{shipment_id}", response_model=ExportShipmentResponse)
async def get_export_shipment(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    shipment = await svc.get_export_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Export shipment not found")
    return ExportShipmentResponse.model_validate(shipment)


@router.put("/exports/{shipment_id}", response_model=ExportShipmentResponse)
async def update_export_shipment(
    shipment_id: uuid.UUID,
    data: ExportShipmentUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    svc = TradeService(db)
    shipment = await svc.update_export_shipment(
        shipment_id, data.model_dump(exclude_unset=True), user.id
    )
    if not shipment:
        raise HTTPException(404, "Export shipment not found")
    await db.commit()
    return ExportShipmentResponse.model_validate(shipment)


@router.get("/exports/{shipment_id}/pdf")
async def export_shipment_pdf(
    shipment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    """Generate PDF summary for an export shipment with customs details.
    Follows the same reportlab pattern as _build_import_shipment_pdf.
    """
    svc = TradeService(db)
    shipment = await svc.get_export_shipment(shipment_id)
    if not shipment:
        raise HTTPException(404, "Export shipment not found")

    # Same reportlab pattern as import PDF: header, detail table, customs info
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    elements = []
    elements.append(Paragraph("Export Shipment Summary", styles["Title"]))
    elements.append(Spacer(1, 10*mm))

    detail_data = [
        ["Export Number", shipment.export_number],
        ["Date", str(shipment.export_date)],
        ["Buyer", shipment.buyer_name],
        ["Country", shipment.buyer_country or "N/A"],
        ["Product", shipment.product_description],
        ["Quantity", f"{shipment.quantity} {shipment.quantity_unit or ''}"],
        ["Value", f"{shipment.currency} {shipment.value}"],
        ["Shipping Bill", shipment.shipping_bill_number or "N/A"],
        ["BL Number", shipment.bl_number or "N/A"],
        ["Port of Loading", shipment.port_of_loading or "N/A"],
        ["Port of Discharge", shipment.port_of_discharge or "N/A"],
        ["HTS Code", shipment.hts_code or "N/A"],
        ["HSN Code", shipment.hsn_code or "N/A"],
        ["Drawback Claimed", "Yes" if shipment.duty_drawback_claimed else "No"],
        ["Status", shipment.status],
    ]
    t = Table(detail_data, colWidths=[60*mm, 100*mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.9)),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)
    doc.build(elements)
    pdf_bytes = buf.getvalue()

    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="export_{shipment.export_number}.pdf"'},
    )


# --- LC ---

@router.get("/lc", response_model=LcListResponse)
async def list_lcs(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_lcs(
        org_nodes, status=status, page=page, page_size=page_size
    )
    return LcListResponse(
        items=[LcResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.post("/lc", response_model=LcResponse, status_code=201)
async def create_lc(
    data: LcCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    org_node_id = user.current_company_id or user.org_node_id
    lc = await svc.create_lc(
        data.model_dump(exclude_unset=True),
        org_node_id=org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return LcResponse.model_validate(lc)


@router.get("/lc/{lc_id}", response_model=LcResponse)
async def get_lc(
    lc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    lc = await svc.get_lc(lc_id)
    if not lc:
        raise HTTPException(404, "LC not found")
    return LcResponse.model_validate(lc)


@router.put("/lc/{lc_id}", response_model=LcResponse)
async def update_lc(
    lc_id: uuid.UUID,
    data: LcUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "edit")),
):
    svc = TradeService(db)
    lc = await svc.update_lc(lc_id, data.model_dump(exclude_unset=True), user.id)
    if not lc:
        raise HTTPException(404, "LC not found")
    await db.commit()
    return LcResponse.model_validate(lc)


@router.get("/lc/{lc_id}/pdf")
async def lc_pdf(
    lc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "view")),
):
    """Generate LC summary PDF. Same reportlab pattern as import/export PDFs."""
    svc = TradeService(db)
    lc = await svc.get_lc(lc_id)
    if not lc:
        raise HTTPException(404, "LC not found")

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    elements = []
    elements.append(Paragraph("Letter of Credit Summary", styles["Title"]))
    elements.append(Spacer(1, 10*mm))

    detail_data = [
        ["LC Number", lc.lc_number],
        ["LC Date", str(lc.lc_date)],
        ["Type", lc.lc_type],
        ["Issuing Bank", lc.issuing_bank],
        ["Advising Bank", lc.advising_bank or "N/A"],
        ["Beneficiary", lc.beneficiary],
        ["Amount", f"{lc.currency} {lc.amount}"],
        ["Expiry Date", str(lc.expiry_date)],
        ["Status", lc.status],
        ["Amendments", str(lc.amendment_count)],
    ]
    t = Table(detail_data, colWidths=[60*mm, 100*mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.9, 0.9, 0.9)),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)
    doc.build(elements)

    return StreamingResponse(
        BytesIO(buf.getvalue()),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="lc_{lc.lc_number}.pdf"'},
    )


# --- Customs Documents ---

@router.post("/customs-docs", response_model=CustomsDocResponse, status_code=201)
async def create_customs_doc(
    data: CustomsDocCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    org_node_id = user.current_company_id or user.org_node_id
    doc = await svc.create_customs_doc(
        data.model_dump(exclude_unset=True),
        org_node_id=org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return CustomsDocResponse.model_validate(doc)


@router.get("/customs-docs", response_model=CustomsDocListResponse)
async def list_customs_docs(
    import_shipment_id: uuid.UUID | None = None,
    export_shipment_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_customs_docs(
        org_nodes, import_shipment_id=import_shipment_id,
        export_shipment_id=export_shipment_id, page=page, page_size=page_size,
    )
    return CustomsDocListResponse(
        items=[CustomsDocResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


# --- Forex Rates ---

@router.post("/forex", response_model=ForexRateResponse, status_code=201)
async def create_forex_rate(
    data: ForexRateCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    org_node_id = user.current_company_id or user.org_node_id
    rate = await svc.create_forex_rate(
        data.model_dump(exclude_unset=True),
        org_node_id=org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return ForexRateResponse.model_validate(rate)


@router.get("/forex", response_model=ForexRateListResponse)
async def list_forex_rates(
    currency_from: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    items, total = await svc.list_forex_rates(
        org_nodes, currency_from=currency_from, page=page, page_size=page_size
    )
    return ForexRateListResponse(
        items=[ForexRateResponse.model_validate(i) for i in items],
        total=total, page=page, page_size=page_size,
    )


@router.get("/forex/latest", response_model=list[ForexRateResponse])
async def get_latest_forex_rates(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    rates = await svc.get_latest_forex_rates(org_nodes)
    return [ForexRateResponse.model_validate(r) for r in rates]


# --- Landed Cost ---

@router.post("/landed-cost/calculate", response_model=LandedCostResponse)
async def calculate_landed_cost(
    data: LandedCostCalculateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("trade", "create")),
):
    svc = TradeService(db)
    org_node_id = user.current_company_id or user.org_node_id
    lc = await svc.calculate_landed_cost(
        data.model_dump(exclude_unset=True),
        org_node_id=org_node_id,
        user_id=user.id,
    )
    await db.commit()
    return LandedCostResponse.model_validate(lc)


# --- Dashboard ---

@router.get("/dashboard")
async def trade_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("trade", "view")),
):
    svc = TradeService(db)
    return await svc.get_dashboard_stats(org_nodes)
