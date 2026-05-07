# backend/app/modules/quality/coa_service.py
"""
Certificate of Analysis PDF generation using reportlab.
Source: Alpha ERP/RawMaterials/COA_RawMaterial.aspx.vb + EXPORTS/COAQcMarketing.aspx
"""
import os
from datetime import date
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.quality.models import (
    QcBatchTest, QcBatchTestResult, QcCoa, QcSpecification,
    QcSpecificationParameter, QcParameter,
)


UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "uploads"))


async def generate_coa_pdf(
    db: AsyncSession, coa: QcCoa, batch_test: QcBatchTest
) -> str:
    """Generate COA PDF, save to disk, return file path."""
    # Fetch test results with parameter details
    results = await db.execute(
        select(QcBatchTestResult)
        .where(QcBatchTestResult.batch_test_id == batch_test.id)
        .options(selectinload(QcBatchTestResult.parameter))
    )
    test_results = list(results.scalars().all())

    # Fetch specification parameters if available
    spec_params: dict = {}
    if batch_test.specification_id:
        spec_result = await db.execute(
            select(QcSpecification)
            .where(QcSpecification.id == batch_test.specification_id)
            .options(selectinload(QcSpecification.parameters))
        )
        spec = spec_result.scalar_one_or_none()
        if spec:
            for sp in spec.parameters:
                spec_params[sp.parameter_id] = sp

    pdf_bytes = _build_coa_pdf(coa, batch_test, test_results, spec_params)

    # Save to disk
    coa_dir = os.path.join(UPLOAD_DIR, "coa")
    os.makedirs(coa_dir, exist_ok=True)
    file_name = f"{coa.coa_number}.pdf"
    file_path = os.path.join(coa_dir, file_name)
    with open(file_path, "wb") as f:
        f.write(pdf_bytes)

    return f"/uploads/coa/{file_name}"


def _build_coa_pdf(
    coa: QcCoa,
    batch_test: QcBatchTest,
    test_results: list[QcBatchTestResult],
    spec_params: dict,
) -> bytes:
    """Build the actual COA PDF using reportlab."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "COATitle", parent=styles["Title"], fontSize=18, spaceAfter=6 * mm
    )
    heading_style = ParagraphStyle(
        "COAHeading", parent=styles["Heading2"], fontSize=12, spaceAfter=4 * mm
    )
    normal_style = styles["Normal"]

    elements = []

    # --- Company Header ---
    elements.append(Paragraph("CERTIFICATE OF ANALYSIS", title_style))
    elements.append(Spacer(1, 4 * mm))

    # --- COA Info ---
    info_data = [
        ["COA Number:", coa.coa_number, "Date:", str(coa.generation_date)],
    ]
    info_table = Table(info_data, colWidths=[35 * mm, 55 * mm, 25 * mm, 55 * mm])
    info_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 4 * mm))

    # --- Batch Details ---
    elements.append(Paragraph("Product / Batch Details", heading_style))
    batch_data = [
        ["Batch Number:", batch_test.batch_number],
        ["Test Date:", str(batch_test.test_date)],
        ["Location:", batch_test.location or "N/A"],
    ]
    if coa.customer_name:
        batch_data.append(["Customer:", coa.customer_name])

    batch_table = Table(batch_data, colWidths=[45 * mm, 125 * mm])
    batch_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(batch_table)
    elements.append(Spacer(1, 6 * mm))

    # --- Parameter Comparison Table ---
    elements.append(Paragraph("Test Results", heading_style))

    header_row = ["Parameter", "Unit", "Specification", "Observed", "Result"]
    table_data = [header_row]

    for tr in test_results:
        param_name = tr.parameter.parameter_name if tr.parameter else "Unknown"
        param_unit = tr.parameter.parameter_unit if tr.parameter else ""

        # Build spec string from specification parameters
        spec_str = "N/A"
        sp = spec_params.get(tr.parameter_id)
        if sp:
            if sp.text_value:
                spec_str = sp.text_value
            elif sp.range_from and sp.range_to:
                spec_str = f"{sp.range_from} - {sp.range_to}"
            elif sp.range_from:
                spec_str = f"Min: {sp.range_from}"
            elif sp.range_to:
                spec_str = f"Max: {sp.range_to}"

        observed = tr.observed_value or (str(tr.numeric_value) if tr.numeric_value is not None else "N/A")

        result_str = ""
        if tr.is_within_spec is True:
            result_str = "PASS"
        elif tr.is_within_spec is False:
            result_str = "FAIL"
        else:
            result_str = "-"

        table_data.append([param_name, param_unit or "", spec_str, observed, result_str])

    col_widths = [50 * mm, 20 * mm, 40 * mm, 35 * mm, 25 * mm]
    param_table = Table(table_data, colWidths=col_widths)
    param_table.setStyle(TableStyle([
        # Header row
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.5)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        # Data rows
        ("FONTSIZE", (0, 1), (-1, -1), 8),
        ("ALIGN", (1, 1), (1, -1), "CENTER"),
        ("ALIGN", (3, 1), (4, -1), "CENTER"),
        # Grid
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)]),
        # Padding
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))

    # Highlight FAIL cells in red
    for row_idx in range(1, len(table_data)):
        if table_data[row_idx][4] == "FAIL":
            param_table.setStyle(TableStyle([
                ("TEXTCOLOR", (4, row_idx), (4, row_idx), colors.red),
                ("FONTNAME", (4, row_idx), (4, row_idx), "Helvetica-Bold"),
            ]))

    elements.append(param_table)
    elements.append(Spacer(1, 10 * mm))

    # --- Approval Signatures ---
    elements.append(Paragraph("Approvals", heading_style))
    sig_data = [
        ["QC Approved By:", str(batch_test.approved_by or ""), "Date:", str(batch_test.approval_date or "")],
        ["QA Approved By:", str(batch_test.qa_approved_by or ""), "Date:", str(batch_test.qa_approval_date or "")],
    ]
    sig_table = Table(sig_data, colWidths=[40 * mm, 50 * mm, 20 * mm, 60 * mm])
    sig_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(sig_table)

    doc.build(elements)
    return buf.getvalue()


def get_coa_pdf_bytes(coa: QcCoa) -> bytes | None:
    """Read a previously generated COA PDF from disk."""
    if not coa.pdf_path:
        return None
    # pdf_path is stored as /uploads/coa/COA-XXXX.pdf
    full_path = os.path.join(UPLOAD_DIR, coa.pdf_path.lstrip("/uploads/"))
    if not os.path.exists(full_path):
        return None
    with open(full_path, "rb") as f:
        return f.read()
