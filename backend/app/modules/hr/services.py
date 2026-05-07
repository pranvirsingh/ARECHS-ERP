"""
HR business logic.

Key flows:
1. Biometric sync: POST /api/hr/attendance/sync - receives punch records from
   biometric device API, matches by biometric_machine_id, creates/updates
   hr_attendance records.  Modelled after New ERP's SyncToday endpoint
   (api/Tbl_Attendance/SyncToday).

2. Leave approval: uses core approval_engine with entity_type='leave_request'.

3. Payroll calculation:
   - For each active employee, read hr_employee_salary_head rows.
   - Compute attendance-based proration (days_worked / total_working_days).
   - Apply statutory: PF (12% of basic, capped at 1800), ESI (0.75% employee
     if gross <= 21000), TDS per section, Professional Tax per state slab.
   - Store line items in hr_payslip.earnings / deductions JSONB.
   - Generate PDF pay slip via reportlab.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.approval import ApprovalChainConfig
from app.modules.hr.models import (
    HrAttendance,
    HrAttendanceStatus,
    HrEmployee,
    HrEmployeeSalaryHead,
    HrHoliday,
    HrLeaveBalance,
    HrLeaveRequest,
    HrLoan,
    HrLoanRepayment,
    HrPayrollRun,
    HrPayslip,
    HrSalaryHead,
    HrWeeklyOff,
)


async def sync_biometric_attendance(
    db: AsyncSession,
    records: list[dict],
    org_node_id: UUID,
    synced_by: UUID,
) -> dict:
    """
    Process biometric punch records.  Each record has:
      machine_id, punch_time (ISO datetime), direction (IN/OUT)

    Logic mirrors New ERP SyncToday:
    1. Find employee by biometric_machine_id.
    2. For each date, create or update hr_attendance:
       - First IN punch -> punch_in
       - Last OUT punch -> punch_out
    3. Derive status: if both punches exist -> Present; only punch_in -> Half Day.
    """
    synced = 0
    errors = []

    present_status = await db.scalar(
        select(HrAttendanceStatus).where(HrAttendanceStatus.code == "P")
    )
    halfday_status = await db.scalar(
        select(HrAttendanceStatus).where(HrAttendanceStatus.code == "HD")
    )

    for rec in records:
        machine_id = rec.get("machine_id")
        punch_time_str = rec.get("punch_time")
        direction = rec.get("direction", "IN").upper()

        if not machine_id or not punch_time_str:
            errors.append({"record": rec, "error": "missing machine_id or punch_time"})
            continue

        employee = await db.scalar(
            select(HrEmployee).where(
                HrEmployee.biometric_machine_id == str(machine_id),
                HrEmployee.org_node_id == org_node_id,
            )
        )
        if not employee:
            errors.append({"record": rec, "error": f"no employee for machine_id={machine_id}"})
            continue

        punch_time = datetime.fromisoformat(punch_time_str)
        att_date = punch_time.date()

        existing = await db.scalar(
            select(HrAttendance).where(
                HrAttendance.employee_id == employee.id,
                HrAttendance.attendance_date == att_date,
            )
        )

        if existing:
            if direction == "IN" and (existing.punch_in is None or punch_time < existing.punch_in):
                existing.punch_in = punch_time
            elif direction == "OUT" and (existing.punch_out is None or punch_time > existing.punch_out):
                existing.punch_out = punch_time
            if existing.punch_in and existing.punch_out and present_status:
                existing.status_id = present_status.id
            elif existing.punch_in and halfday_status:
                existing.status_id = halfday_status.id
        else:
            att = HrAttendance(
                employee_id=employee.id,
                attendance_date=att_date,
                punch_in=punch_time if direction == "IN" else None,
                punch_out=punch_time if direction == "OUT" else None,
                status_id=(halfday_status.id if halfday_status else None),
                source="biometric",
                org_node_id=org_node_id,
                created_by=synced_by,
            )
            db.add(att)
        synced += 1

    await db.flush()
    return {"synced": synced, "errors": errors}


async def calculate_payroll(
    db: AsyncSession,
    month: int,
    year: int,
    org_node_id: UUID,
    processed_by: UUID,
) -> HrPayrollRun:
    """
    Run monthly payroll:
    1. Get all active employees for org_node.
    2. Count working days for month (total calendar days - holidays - weekly offs).
    3. Count attendance days per employee.
    4. For each employee: prorate salary heads, compute statutory, build payslip.
    """
    run = HrPayrollRun(
        month=month,
        year=year,
        status="processing",
        org_node_id=org_node_id,
        created_by=processed_by,
    )
    db.add(run)
    await db.flush()

    employees = (await db.scalars(
        select(HrEmployee).where(
            HrEmployee.org_node_id == org_node_id,
            HrEmployee.employee_status == "ACTIVE",
        )
    )).all()

    first_day = date(year, month, 1)
    if month == 12:
        last_day = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        last_day = date(year, month + 1, 1) - timedelta(days=1)
    calendar_days = (last_day - first_day).days + 1

    holidays = (await db.scalars(
        select(HrHoliday).where(
            HrHoliday.org_node_id == org_node_id,
            HrHoliday.holiday_date >= first_day,
            HrHoliday.holiday_date <= last_day,
        )
    )).all()
    holiday_dates = {h.holiday_date for h in holidays}

    total_gross = Decimal(0)
    total_deductions = Decimal(0)
    total_net = Decimal(0)

    for emp in employees:
        total_working = calendar_days - len(holiday_dates)
        # Subtract weekly offs
        weekly_offs = (await db.scalars(
            select(HrWeeklyOff).where(HrWeeklyOff.employee_id == emp.id)
        )).all()
        wo_count = 0
        for d in range(calendar_days):
            current = first_day + timedelta(days=d)
            if current in holiday_dates:
                continue
            for wo in weekly_offs:
                if current.weekday() == wo.day_of_week:
                    if wo.pattern == "every" or wo.is_alternate is False:
                        wo_count += 1
                    break
        total_working -= wo_count

        present_count_result = await db.scalar(
            select(func.count()).where(
                HrAttendance.employee_id == emp.id,
                HrAttendance.attendance_date >= first_day,
                HrAttendance.attendance_date <= last_day,
                HrAttendance.punch_in.is_not(None),
            )
        )
        days_worked = present_count_result or 0
        days_absent = max(0, total_working - days_worked)

        heads = (await db.scalars(
            select(HrEmployeeSalaryHead).where(HrEmployeeSalaryHead.employee_id == emp.id)
        )).all()

        earning_lines = []
        deduction_lines = []
        gross = Decimal(0)
        total_ded = Decimal(0)

        for esh in heads:
            head = await db.get(HrSalaryHead, esh.salary_head_id)
            if not head:
                continue
            prorated = (esh.amount * days_worked / total_working) if total_working > 0 else Decimal(0)
            prorated = round(prorated, 2)
            line = {"head_id": str(head.id), "head_name": head.name, "amount": float(prorated)}
            if head.transaction_type == "Credit":
                earning_lines.append(line)
                gross += prorated
            else:
                deduction_lines.append(line)
                total_ded += prorated

        # Statutory deductions
        basic = next((Decimal(str(l["amount"])) for l in earning_lines if "basic" in l["head_name"].lower()), Decimal(0))
        pf_emp = min(basic * Decimal("0.12"), Decimal("1800"))
        pf_employer = pf_emp
        esi_emp = Decimal(0)
        esi_employer = Decimal(0)
        if gross <= 21000:
            esi_emp = round(gross * Decimal("0.0075"), 2)
            esi_employer = round(gross * Decimal("0.0325"), 2)
        tds_amount = Decimal(0)
        if emp.is_tds_applicable and emp.tds_rate:
            tds_amount = round(gross * emp.tds_rate / 100, 2)

        total_ded += pf_emp + esi_emp + tds_amount
        net = gross - total_ded

        payslip = HrPayslip(
            payroll_run_id=run.id,
            employee_id=emp.id,
            month=month,
            year=year,
            days_worked=days_worked,
            days_absent=days_absent,
            days_leave=0,
            total_working_days=total_working,
            earnings=earning_lines,
            deductions=deduction_lines,
            gross_pay=gross,
            total_deduction=total_ded,
            net_pay=net,
            pf_employee=pf_emp,
            pf_employer=pf_employer,
            esi_employee=esi_emp,
            esi_employer=esi_employer,
            tds=tds_amount,
            status="draft",
            org_node_id=org_node_id,
        )
        db.add(payslip)
        total_gross += gross
        total_deductions += total_ded
        total_net += net

    run.total_employees = len(employees)
    run.total_gross = total_gross
    run.total_deductions = total_deductions
    run.total_net = total_net
    run.status = "completed"
    run.processed_at = datetime.utcnow()
    run.processed_by = processed_by
    await db.flush()
    return run


async def get_leave_balance(
    db: AsyncSession, employee_id: UUID, year: int
) -> list[HrLeaveBalance]:
    result = await db.scalars(
        select(HrLeaveBalance).where(
            HrLeaveBalance.employee_id == employee_id,
            HrLeaveBalance.year == year,
        )
    )
    return list(result.all())


async def on_leave_approved(db: AsyncSession, leave_request_id: UUID) -> None:
    """
    Callback when Phase 0 approval engine completes approval for a leave request.
    Deducts from the employee's leave balance and updates leave request status.

    This is called from the approval engine's post-approval hook. The approval
    chain for leave_request is configured in admin with the default chain:
    reports_to manager approves (uses the dynamic people hierarchy).
    """
    lr = await db.get(HrLeaveRequest, leave_request_id)
    if not lr:
        return

    lr.status = "approved"

    # Deduct from leave balance
    balance = await db.scalar(
        select(HrLeaveBalance).where(
            HrLeaveBalance.employee_id == lr.employee_id,
            HrLeaveBalance.leave_type_id == lr.leave_type_id,
            HrLeaveBalance.year == lr.start_date.year,
        )
    )
    if balance:
        balance.taken += lr.total_days
        balance.balance = balance.entitled - balance.taken

    # Fire notification to employee
    from app.core.services.notification_service import create_notification
    employee = await db.get(HrEmployee, lr.employee_id)
    if employee and employee.user_id:
        await create_notification(
            db,
            user_id=employee.user_id,
            title="Leave Request Approved",
            body=f"Your leave request for {lr.total_days} days ({lr.start_date} to {lr.end_date}) has been approved.",
            module="hr",
            entity_type="leave_request",
            entity_id=lr.id,
        )

    await db.flush()


async def generate_payslip_pdf(db: AsyncSession, payslip: "HrPayslip") -> bytes | None:
    """
    Generate a PDF pay slip using reportlab.

    Layout matches standard Indian payslip format:
    - Company header (from org_node)
    - Employee details (name, code, designation, department, PAN, bank account)
    - Month/Year
    - Earnings table (all credit salary heads with amounts)
    - Deductions table (all debit salary heads: PF, ESI, TDS, etc.)
    - Net pay = total earnings - total deductions
    - Authorized signatory line
    """
    import io
    import os
    from pathlib import Path

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

    from app.core.models.org import OrgNode

    employee = await db.get(HrEmployee, payslip.employee_id)
    if not employee:
        return None
    org = await db.get(OrgNode, payslip.org_node_id)
    company_name = org.name if org else "Company"

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Heading1"], alignment=1, fontSize=14)
    subtitle_style = ParagraphStyle("Subtitle", parent=styles["Heading2"], alignment=1, fontSize=10)
    normal_style = styles["Normal"]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm)
    elements = []

    # ---- Company Header ----
    elements.append(Paragraph(company_name, title_style))
    elements.append(Paragraph(f"Pay Slip for {_month_name(payslip.month)} {payslip.year}", subtitle_style))
    elements.append(Spacer(1, 8 * mm))

    # ---- Employee Details ----
    emp_data = [
        ["Employee Name", employee.full_name or "", "Employee Code", employee.employee_code or ""],
        ["Designation", str(employee.designation_id or ""), "Department", str(employee.department_id or "")],
        ["PAN", employee.pan or "", "Bank A/C", employee.bank_account_number or ""],
        ["Bank Name", employee.bank_name or "", "IFSC", employee.bank_ifsc or ""],
        ["Days Worked", str(payslip.days_worked), "Days Absent", str(payslip.days_absent)],
        ["Working Days", str(payslip.total_working_days), "Leave Days", str(payslip.days_leave)],
    ]
    emp_table = Table(emp_data, colWidths=[35 * mm, 55 * mm, 35 * mm, 55 * mm])
    emp_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.95, 0.95, 0.95)),
        ("BACKGROUND", (2, 0), (2, -1), colors.Color(0.95, 0.95, 0.95)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(emp_table)
    elements.append(Spacer(1, 6 * mm))

    # ---- Earnings & Deductions side by side ----
    earnings = payslip.earnings or []
    deductions = payslip.deductions or []
    max_rows = max(len(earnings), len(deductions))

    table_data = [["Earnings", "Amount (INR)", "Deductions", "Amount (INR)"]]
    for i in range(max_rows):
        e_name = earnings[i]["head_name"] if i < len(earnings) else ""
        e_amt = f'{earnings[i]["amount"]:,.2f}' if i < len(earnings) else ""
        d_name = deductions[i]["head_name"] if i < len(deductions) else ""
        d_amt = f'{deductions[i]["amount"]:,.2f}' if i < len(deductions) else ""
        table_data.append([e_name, e_amt, d_name, d_amt])

    # Statutory deductions as separate lines
    statutory_lines = []
    if payslip.pf_employee:
        statutory_lines.append(("PF (Employee)", payslip.pf_employee))
    if payslip.esi_employee:
        statutory_lines.append(("ESI (Employee)", payslip.esi_employee))
    if payslip.tds:
        statutory_lines.append(("TDS", payslip.tds))
    if payslip.professional_tax:
        statutory_lines.append(("Professional Tax", payslip.professional_tax))
    for name, amt in statutory_lines:
        table_data.append(["", "", name, f"{amt:,.2f}"])

    # Totals row
    table_data.append([
        "Total Earnings", f"{payslip.gross_pay:,.2f}",
        "Total Deductions", f"{payslip.total_deduction:,.2f}",
    ])

    pay_table = Table(table_data, colWidths=[45 * mm, 30 * mm, 45 * mm, 30 * mm])
    pay_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.4, 0.6)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, -1), (-1, -1), colors.Color(0.9, 0.9, 0.9)),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (3, 0), (3, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(pay_table)
    elements.append(Spacer(1, 6 * mm))

    # ---- Net Pay ----
    net_data = [["Net Pay (INR)", f"{payslip.net_pay:,.2f}"]]
    net_table = Table(net_data, colWidths=[90 * mm, 60 * mm])
    net_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 11),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.Color(0.85, 0.95, 0.85)),
        ("GRID", (0, 0), (-1, -1), 1, colors.black),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(net_table)
    elements.append(Spacer(1, 15 * mm))

    # ---- Authorized Signatory ----
    elements.append(Paragraph("_" * 40, normal_style))
    elements.append(Paragraph("Authorized Signatory", normal_style))
    elements.append(Spacer(1, 5 * mm))
    elements.append(Paragraph(
        "This is a computer-generated pay slip and does not require a physical signature.",
        ParagraphStyle("Disclaimer", parent=normal_style, fontSize=7, textColor=colors.grey),
    ))

    doc.build(elements)

    pdf_bytes = buf.getvalue()
    buf.close()

    # Cache the PDF to filesystem
    upload_dir = Path(os.getenv("UPLOAD_DIR", "/app/uploads")) / "payslips" / str(payslip.org_node_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = upload_dir / f"payslip_{payslip.id}.pdf"
    pdf_path.write_bytes(pdf_bytes)
    payslip.pdf_path = str(pdf_path)

    return pdf_bytes


def _month_name(month: int) -> str:
    """Convert month number to name."""
    months = [
        "", "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ]
    return months[month] if 1 <= month <= 12 else str(month)
