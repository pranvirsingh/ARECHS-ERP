"""
Background task that runs scheduled reports on their cron schedule.

Same pattern as Phase 3's outreach background tasks (FastAPI lifespan + asyncio).
Uses `croniter` library for cron expression parsing.

Flow:
1. Every 60 seconds, query rpt_scheduled_report WHERE is_active=True.
2. For each, parse schedule_cron, check if due (compare against last_run_at).
3. If due: execute the saved report's query, generate PDF/XLSX, email to recipients.
4. Update last_run_at and last_run_status.
"""
import asyncio
import io
import logging
from datetime import datetime, timezone

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.modules.reporting.models import RptSavedReport, RptScheduledReport
from app.modules.reporting import text_to_sql

logger = logging.getLogger(__name__)

# Flag for graceful shutdown
_stop_event = asyncio.Event()


def _is_due(schedule: RptScheduledReport, now: datetime) -> bool:
    """Check if a scheduled report is due to run based on its cron expression."""
    cron = croniter(schedule.schedule_cron, schedule.last_run_at or datetime(2000, 1, 1, tzinfo=timezone.utc))
    next_run = cron.get_next(datetime)
    # Ensure next_run is timezone-aware for comparison
    if next_run.tzinfo is None:
        next_run = next_run.replace(tzinfo=timezone.utc)
    return now >= next_run


async def _execute_report(db: AsyncSession, schedule: RptScheduledReport) -> bytes | None:
    """Execute a saved report's query and generate output in the requested format."""
    report = await db.get(RptSavedReport, schedule.saved_report_id)
    if not report:
        logger.warning("Saved report %s not found for schedule %s", schedule.saved_report_id, schedule.id)
        return None

    # Execute the query
    sql = report.sql_query
    if not sql and report.config:
        sql = report.config.get("sql_query")
    if not sql:
        logger.warning("No SQL query found for report %s", report.id)
        return None

    try:
        result = await text_to_sql.execute_query(db, sql, timeout_seconds=60)
    except Exception as exc:
        logger.error("Query execution failed for report %s: %s", report.id, exc)
        return None

    # Generate output based on format
    if schedule.format == "xlsx":
        return _generate_xlsx(result, report.name)
    elif schedule.format == "csv":
        return _generate_csv(result)
    else:
        return _generate_pdf(result, report.name)


def _generate_pdf(result: dict, title: str) -> bytes:
    """Generate a PDF from query results using reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(title, styles["Heading1"]))
    elements.append(Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", styles["Normal"]))
    elements.append(Spacer(1, 5 * mm))

    columns = result.get("columns", [])
    rows = result.get("rows", [])

    if columns and rows:
        table_data = [columns]
        for row in rows[:500]:  # Cap at 500 rows for PDF
            table_data.append([str(row.get(c, "")) for c in columns])

        t = Table(table_data)
        t.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.4, 0.6)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)]),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        elements.append(t)
    else:
        elements.append(Paragraph("No data returned.", styles["Normal"]))

    elements.append(Spacer(1, 5 * mm))
    elements.append(Paragraph(f"Total rows: {result.get('row_count', 0)}", styles["Normal"]))

    doc.build(elements)
    pdf_bytes = buf.getvalue()
    buf.close()
    return pdf_bytes


def _generate_xlsx(result: dict, title: str) -> bytes:
    """Generate an XLSX from query results using openpyxl."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]  # Excel sheet name limit

    columns = result.get("columns", [])
    rows = result.get("rows", [])

    if columns:
        ws.append(columns)
        for row in rows:
            ws.append([row.get(c, "") for c in columns])

    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()
    buf.close()
    return xlsx_bytes


def _generate_csv(result: dict) -> bytes:
    """Generate a CSV from query results."""
    import csv

    buf = io.StringIO()
    columns = result.get("columns", [])
    rows = result.get("rows", [])

    writer = csv.DictWriter(buf, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in columns})

    return buf.getvalue().encode("utf-8")


async def _email_report(recipients: list[str], report_name: str, file_bytes: bytes, fmt: str) -> None:
    """Email the generated report to recipients."""
    from app.core.services.notification_service import send_email

    ext = {"pdf": "pdf", "xlsx": "xlsx", "csv": "csv"}.get(fmt, "pdf")
    filename = f"{report_name}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.{ext}"
    mime = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv"}.get(fmt, "application/pdf")

    for recipient in recipients:
        try:
            await send_email(
                to=recipient,
                subject=f"Scheduled Report: {report_name}",
                body=f"Please find attached the scheduled report '{report_name}' generated on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}.",
                attachment_bytes=file_bytes,
                attachment_filename=filename,
                attachment_mime=mime,
            )
        except Exception:
            logger.exception("Failed to email report to %s", recipient)


async def scheduled_report_runner():
    """
    Background loop: every 60 seconds, check for due scheduled reports and execute them.
    Same pattern as Phase 3's reply_poller / sequence_executor.
    """
    while not _stop_event.is_set():
        try:
            now = datetime.now(timezone.utc)
            async with async_session() as db:
                schedules = (await db.scalars(
                    select(RptScheduledReport).where(RptScheduledReport.is_active.is_(True))
                )).all()

                for schedule in schedules:
                    if not _is_due(schedule, now):
                        continue

                    logger.info("Running scheduled report %s", schedule.id)
                    try:
                        file_bytes = await _execute_report(db, schedule)
                        if file_bytes:
                            # Save to filesystem
                            from pathlib import Path
                            import os
                            output_dir = Path(os.getenv("UPLOAD_DIR", "/app/uploads")) / "reports" / str(schedule.org_node_id)
                            output_dir.mkdir(parents=True, exist_ok=True)
                            ext = {"pdf": "pdf", "xlsx": "xlsx", "csv": "csv"}.get(schedule.format, "pdf")
                            output_path = output_dir / f"report_{schedule.id}_{now.strftime('%Y%m%d_%H%M%S')}.{ext}"
                            output_path.write_bytes(file_bytes)

                            schedule.last_run_at = now
                            schedule.last_run_status = "success"
                            schedule.last_run_pdf_path = str(output_path)

                            # Email to recipients
                            report = await db.get(RptSavedReport, schedule.saved_report_id)
                            report_name = report.name if report else "Report"
                            recipients = schedule.recipients or []
                            if recipients:
                                await _email_report(recipients, report_name, file_bytes, schedule.format)

                            logger.info("Scheduled report %s completed successfully", schedule.id)
                        else:
                            schedule.last_run_at = now
                            schedule.last_run_status = "failed"
                            logger.warning("Scheduled report %s produced no output", schedule.id)

                    except Exception:
                        logger.exception("Scheduled report %s failed", schedule.id)
                        schedule.last_run_at = now
                        schedule.last_run_status = "failed"

                await db.commit()

        except Exception:
            logger.exception("Scheduled report runner error")

        await asyncio.sleep(60)  # Check every 60 seconds


async def start_report_scheduler():
    """Start the report scheduler background task. Called from FastAPI lifespan."""
    asyncio.create_task(scheduled_report_runner())
    logger.info("Report scheduler background task started")


async def stop_report_scheduler():
    """Stop the report scheduler background task. Called from FastAPI lifespan."""
    _stop_event.set()
    logger.info("Report scheduler background task stopped")
