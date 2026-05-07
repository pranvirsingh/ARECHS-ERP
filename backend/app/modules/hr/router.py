"""HR module HTTP endpoints.

Provides REST API for employees, attendance (with biometric sync),
leave requests (wired to approval engine), payroll runs, and payslip PDF.
"""
from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_accessible_org_nodes, get_current_user, has_permission
from app.modules.hr import schemas, services
from app.modules.hr.models import (
    HrAttendance, HrEmployee, HrLeaveRequest, HrPayrollRun, HrPayslip,
    HrSalaryHead, HrEmployeeSalaryHead, HrHoliday, HrLeaveType, HrLoan,
)

router = APIRouter(prefix="/api/hr", tags=["HR & Payroll"])


async def _get_visible_employee_ids(
    db: AsyncSession, user, scope: str = "team"
) -> list[UUID] | None:
    """Return employee IDs visible to the current user based on scope.

    Scope values:
      - "mine"  — only the logged-in user's own employee record
      - "team"  — own record + full recursive reporting chain below
      - "all"   — everything (superadmin only, returns None to skip filter)

    Managers see the full tree under them (not just direct reports).
    Staff with no reports see only themselves.
    """
    from sqlalchemy import text as _text

    if scope == "all" and user.is_superadmin:
        return None  # No filter = show all

    # Find my employee ID
    my_emp = await db.execute(select(HrEmployee.id).where(HrEmployee.user_id == user.id))
    my_emp_id = my_emp.scalar_one_or_none()
    if not my_emp_id:
        return []  # No linked employee = see nothing

    if scope == "mine":
        return [my_emp_id]

    # scope == "team": walk the reporting chain downward recursively
    result = await db.execute(_text("""
        WITH RECURSIVE chain AS (
            SELECT id FROM hr_employee WHERE id = :root
            UNION ALL
            SELECT e.id FROM hr_employee e JOIN chain c ON e.reporting_manager_id = c.id
        )
        SELECT id FROM chain
    """), {"root": my_emp_id})
    return [row[0] for row in result.fetchall()]


# ---- Employees ----
@router.get("/employees", response_model=list[schemas.EmployeeResponse])
async def list_employees(
    search: Optional[str] = None,
    status: Optional[str] = None,
    department_id: Optional[UUID] = None,
    designation_id: Optional[UUID] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    query = select(HrEmployee).where(HrEmployee.org_node_id == user.current_company_id)

    # Scope filter: mine=just me, team=me+reports (default), all=everyone (admin only)
    scope = "all" if user.is_superadmin else "team"
    visible = await _get_visible_employee_ids(db, user, scope)
    if visible is not None:
        query = query.where(HrEmployee.id.in_(visible))

    if search:
        query = query.where(HrEmployee.full_name.ilike(f"%{search}%"))
    if status:
        query = query.where(HrEmployee.employee_status == status)
    if department_id:
        query = query.where(HrEmployee.department_id == department_id)
    if designation_id:
        query = query.where(HrEmployee.designation_id == designation_id)
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)
    return list(result.all())


@router.post("/employees", response_model=schemas.EmployeeResponse)
async def create_employee(
    data: schemas.EmployeeCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "create")),
):
    emp = HrEmployee(**data.model_dump(), org_node_id=user.current_company_id, created_by=user.id)
    db.add(emp)
    await db.commit()
    await db.refresh(emp)
    return emp


@router.get("/employees/{employee_id}", response_model=schemas.EmployeeResponse)
async def get_employee(
    employee_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    emp = await db.get(HrEmployee, employee_id)
    if not emp or emp.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="Employee not found")
    return emp


@router.put("/employees/{employee_id}", response_model=schemas.EmployeeResponse)
async def update_employee(
    employee_id: UUID,
    data: schemas.EmployeeUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "edit")),
):
    emp = await db.get(HrEmployee, employee_id)
    if not emp or emp.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="Employee not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(emp, field, value)
    emp.updated_by = user.id
    await db.commit()
    await db.refresh(emp)
    return emp


# ---- Attendance ----
@router.post("/attendance/sync")
async def sync_attendance(
    data: schemas.AttendanceSyncRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "create")),
):
    """
    Biometric sync endpoint.  Receives punch records from the biometric device
    middleware.  Mirrors New ERP's api/Tbl_Attendance/SyncToday.
    """
    result = await services.sync_biometric_attendance(
        db, data.records, user.current_company_id, user.id
    )
    await db.commit()
    return result


@router.get("/attendance", response_model=list[schemas.AttendanceResponse])
async def list_attendance(
    employee_id: Optional[UUID] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    query = select(HrAttendance).where(HrAttendance.org_node_id == user.current_company_id)
    if employee_id:
        query = query.where(HrAttendance.employee_id == employee_id)
    if from_date:
        query = query.where(HrAttendance.attendance_date >= from_date)
    if to_date:
        query = query.where(HrAttendance.attendance_date <= to_date)
    query = query.order_by(HrAttendance.attendance_date.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)
    return list(result.all())


# ---- Leave Types + Salary Heads (reference data) ----

@router.get("/leave/types")
async def list_leave_types(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await db.execute(select(HrLeaveType).order_by(HrLeaveType.name))
    return [
        {"id": str(lt.id), "name": lt.name, "code": lt.code, "is_paid": lt.is_paid}
        for lt in result.scalars().all()
    ]


@router.get("/salary-heads")
async def list_salary_heads(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await db.execute(
        select(HrSalaryHead)
        .where(HrSalaryHead.org_node_id == user.current_company_id)
        .order_by(HrSalaryHead.sort_order)
    )
    return [
        {"id": str(sh.id), "name": sh.name, "code": sh.code,
         "transaction_type": sh.transaction_type, "is_active": sh.is_active}
        for sh in result.scalars().all()
    ]


@router.get("/holidays")
async def list_hr_holidays(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await db.execute(
        select(HrHoliday)
        .where(HrHoliday.org_node_id == user.current_company_id)
        .order_by(HrHoliday.holiday_date.desc())
    )
    return [
        {"id": str(h.id), "name": h.name, "holiday_date": h.holiday_date.isoformat() if h.holiday_date else None,
         "is_optional": h.is_optional}
        for h in result.scalars().all()
    ]


# ---- Leave ----
@router.post("/leave/request", response_model=schemas.LeaveRequestResponse)
async def create_leave_request(
    data: schemas.LeaveRequestCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "create")),
):
    """
    Submit leave request.  Triggers Phase 0 approval engine with
    entity_type='leave_request'.  Default approval chain: reports_to manager
    approves (uses the dynamic people hierarchy configured in admin).
    """
    emp = await db.scalar(select(HrEmployee).where(HrEmployee.user_id == user.id))
    if not emp:
        raise HTTPException(status_code=400, detail="No employee record linked to user")
    lr = HrLeaveRequest(
        employee_id=emp.id,
        leave_type_id=data.leave_type_id,
        start_date=data.start_date,
        end_date=data.end_date,
        total_days=data.total_days,
        reason=data.reason,
        status="pending",
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(lr)
    await db.flush()

    # Wire to Phase 0 approval engine
    from app.core.services.approval_service import submit_for_approval
    instance = await submit_for_approval(
        db,
        company_id=user.current_company_id,
        entity_type="leave_request",
        entity_id=lr.id,
        submitted_by=user.id,
    )
    if instance:
        lr.approval_instance_id = instance.id

    await db.commit()
    await db.refresh(lr)
    return lr


@router.post("/leave/requests/{request_id}/approve")
async def approve_leave_request(
    request_id: UUID,
    body: dict = Body(default={}),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "approve")),
):
    """Approve a leave request. If an approval chain exists, advances through
    the chain steps. Only the designated approver for the current step can act.
    On final approval, the leave status becomes 'approved' and the employee is notified."""
    from app.core.services.approval_service import take_action, get_pending_for_user
    from app.core.models.notification import Notification
    from app.core.models.approval import ApprovalInstance, ApprovalStep

    result = await db.execute(select(HrLeaveRequest).where(HrLeaveRequest.id == request_id))
    lr = result.scalar_one_or_none()
    if not lr:
        raise HTTPException(404, "Leave request not found")
    if lr.status not in ("pending", "submitted"):
        raise HTTPException(400, f"Cannot approve a {lr.status} request")

    # If the leave has an approval instance, use the engine
    if lr.approval_instance_id:
        instance = await take_action(db, lr.approval_instance_id, user.id, "approved", body.get("remarks"))
        if instance.status == "approved":
            lr.status = "approved"
        # else: still pending at next step
    else:
        lr.status = "approved"

    # Notify the employee
    emp_result = await db.execute(select(HrEmployee.user_id).where(HrEmployee.id == lr.employee_id))
    emp_user_id = emp_result.scalar_one_or_none()

    if lr.status == "approved" and emp_user_id:
        db.add(Notification(
            user_id=emp_user_id, title="Leave Approved",
            body=f"Your leave request from {lr.start_date} to {lr.end_date} has been approved by {user.full_name}.",
            module="hr", entity_type="leave_request", entity_id=str(lr.id),
        ))
    elif lr.approval_instance_id:
        # Notify the next step approver
        inst_result = await db.execute(
            select(ApprovalInstance).where(ApprovalInstance.id == lr.approval_instance_id)
        )
        inst = inst_result.scalar_one_or_none()
        if inst and inst.status == "pending":
            step_result = await db.execute(
                select(ApprovalStep).where(
                    ApprovalStep.chain_id == inst.chain_id,
                    ApprovalStep.step_order == inst.current_step,
                )
            )
            next_step = step_result.scalar_one_or_none()
            if next_step and next_step.approver_id:
                db.add(Notification(
                    user_id=next_step.approver_id,
                    title="Leave Request Pending Your Approval",
                    body=f"A leave request needs your approval (Step {inst.current_step}).",
                    module="hr", entity_type="leave_request", entity_id=str(lr.id),
                ))

    await db.commit()
    return {"status": lr.status, "id": str(lr.id)}


@router.post("/leave/requests/{request_id}/reject")
async def reject_leave_request(
    request_id: UUID,
    body: dict = Body(default={}),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "approve")),
):
    from app.core.services.approval_service import take_action
    from app.core.models.notification import Notification

    result = await db.execute(select(HrLeaveRequest).where(HrLeaveRequest.id == request_id))
    lr = result.scalar_one_or_none()
    if not lr:
        raise HTTPException(404, "Leave request not found")
    if lr.status not in ("pending", "submitted"):
        raise HTTPException(400, f"Cannot reject a {lr.status} request")

    if lr.approval_instance_id:
        await take_action(db, lr.approval_instance_id, user.id, "rejected", body.get("remarks"))

    lr.status = "rejected"
    emp_result = await db.execute(select(HrEmployee.user_id).where(HrEmployee.id == lr.employee_id))
    emp_user_id = emp_result.scalar_one_or_none()
    if emp_user_id:
        db.add(Notification(
            user_id=emp_user_id, title="Leave Rejected",
            body=f"Your leave request from {lr.start_date} to {lr.end_date} was rejected by {user.full_name}." + (f" Reason: {body.get('remarks','')}" if body.get('remarks') else ""),
            module="hr", entity_type="leave_request", entity_id=str(lr.id),
        ))
    await db.commit()
    return {"status": "rejected", "id": str(lr.id)}


@router.post("/leave/requests/{request_id}/send-back")
async def send_back_leave_request(
    request_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "approve")),
):
    result = await db.execute(select(HrLeaveRequest).where(HrLeaveRequest.id == request_id))
    lr = result.scalar_one_or_none()
    if not lr:
        raise HTTPException(404, "Leave request not found")
    if lr.status != "pending":
        raise HTTPException(400, f"Cannot send back a {lr.status} request")
    lr.status = "returned"
    from app.core.models.notification import Notification
    emp_result = await db.execute(select(HrEmployee.user_id).where(HrEmployee.id == lr.employee_id))
    emp_user_id = emp_result.scalar_one_or_none()
    if emp_user_id:
        db.add(Notification(
            user_id=emp_user_id, title="Leave Request Returned",
            body=f"Your leave request needs changes. Please review and resubmit.",
            module="hr", entity_type="leave_request", entity_id=str(lr.id),
        ))
    await db.commit()
    return {"status": "returned", "id": str(lr.id)}


@router.get("/leave/requests", response_model=list[schemas.LeaveRequestResponse])
async def list_leave_requests(
    employee_id: Optional[UUID] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    query = select(HrLeaveRequest).where(HrLeaveRequest.org_node_id == user.current_company_id)

    # Employee-scope: non-admin see own + full reporting chain
    scope = "all" if user.is_superadmin else "team"
    visible = await _get_visible_employee_ids(db, user, scope)
    if visible is not None:
        query = query.where(HrLeaveRequest.employee_id.in_(visible))

    if employee_id:
        query = query.where(HrLeaveRequest.employee_id == employee_id)
    if status:
        query = query.where(HrLeaveRequest.status == status)
    query = query.order_by(HrLeaveRequest.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)
    return list(result.all())


# ---- Payroll ----
@router.post("/payroll/run")
async def run_payroll(
    data: schemas.PayrollRunCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "approve")),
):
    """Execute monthly payroll for the user's current company."""
    run = await services.calculate_payroll(
        db, data.month, data.year, user.current_company_id, user.id
    )
    await db.commit()
    return run


@router.get("/payroll/runs")
async def list_payroll_runs(
    year: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    query = select(HrPayrollRun).where(HrPayrollRun.org_node_id == user.current_company_id)
    if year:
        query = query.where(HrPayrollRun.year == year)
    query = query.order_by(HrPayrollRun.year.desc(), HrPayrollRun.month.desc())
    result = await db.scalars(query)
    return list(result.all())


@router.get("/payroll/payslip/{payslip_id}", response_model=schemas.PayslipResponse)
async def get_payslip(
    payslip_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    ps = await db.get(HrPayslip, payslip_id)
    if not ps:
        raise HTTPException(status_code=404, detail="Payslip not found")
    return ps


@router.get("/payroll/payslip/{payslip_id}/pdf")
async def download_payslip_pdf(
    payslip_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    """Generate or retrieve cached PDF for a pay slip."""
    ps = await db.get(HrPayslip, payslip_id)
    if not ps:
        raise HTTPException(status_code=404, detail="Payslip not found")

    # Return cached PDF if it exists
    if ps.pdf_path:
        import os
        if os.path.exists(ps.pdf_path):
            from fastapi.responses import FileResponse
            return FileResponse(
                ps.pdf_path,
                media_type="application/pdf",
                filename=f"payslip_{ps.month}_{ps.year}_{payslip_id}.pdf",
            )

    # Generate fresh PDF
    pdf_bytes = await services.generate_payslip_pdf(db, ps)
    if not pdf_bytes:
        raise HTTPException(status_code=500, detail="PDF generation failed")

    await db.commit()

    from fastapi.responses import StreamingResponse
    import io
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="payslip_{ps.month}_{ps.year}_{payslip_id}.pdf"'
        },
    )


# ---- Leave alias ----
@router.get("/leave")
async def list_leave_requests_alias(
    employee_id: Optional[UUID] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    """Alias for /leave/requests, matches frontend URL /api/hr/leave."""
    query = select(HrLeaveRequest).where(HrLeaveRequest.org_node_id == user.current_company_id)
    if employee_id:
        query = query.where(HrLeaveRequest.employee_id == employee_id)
    if status:
        query = query.where(HrLeaveRequest.status == status)
    query = query.order_by(HrLeaveRequest.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)
    items = list(result.all())
    return [
        {
            "id": str(i.id),
            "employee_id": str(i.employee_id) if i.employee_id else None,
            "leave_type_id": str(i.leave_type_id) if i.leave_type_id else None,
            "start_date": i.start_date.isoformat() if i.start_date else None,
            "end_date": i.end_date.isoformat() if i.end_date else None,
            "total_days": i.total_days,
            "reason": i.reason,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


# ---- Payroll alias ----
@router.get("/payroll")
async def list_payroll_alias(
    year: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("hr", "view")),
):
    """Alias for /payroll/runs, matches frontend URL /api/hr/payroll."""
    query = select(HrPayrollRun).where(HrPayrollRun.org_node_id == user.current_company_id)
    if year:
        query = query.where(HrPayrollRun.year == year)
    query = query.order_by(HrPayrollRun.year.desc(), HrPayrollRun.month.desc())
    result = await db.scalars(query)
    items = list(result.all())
    return [
        {
            "id": str(i.id),
            "month": i.month,
            "year": i.year,
            "status": i.status,
            "total_employees": i.total_employees,
            "total_gross": float(i.total_gross) if i.total_gross is not None else None,
            "total_deductions": float(i.total_deductions) if i.total_deductions is not None else None,
            "total_net": float(i.total_net) if i.total_net is not None else None,
            "processed_at": i.processed_at.isoformat() if i.processed_at else None,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


# ---- Hiring Requests ----
@router.get("/hiring-requests")
async def list_hiring_requests(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrHiringRequest
    result = await db.execute(
        select(HrHiringRequest)
        .where(HrHiringRequest.org_node_id.in_(org_nodes))
        .order_by(HrHiringRequest.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "request_number": i.request_number,
            "department_name": i.department_name,
            "department_id": i.department_id,
            "designation_id": i.designation_id,
            "employment_type": i.employment_type,
            "work_location": i.work_location,
            "requirement_priority": i.requirement_priority,
            "salary_range": i.salary_range,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/hiring-requests")
async def create_hiring_request(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("hr", "create")),
):
    from app.modules.hr.models import HrHiringRequest
    item = HrHiringRequest(
        org_node_id=user.current_company_id,
        request_number=data.get("request_number"),
        designation_id=data.get("designation_id"),
        department_id=data.get("department_id"),
        department_name=data.get("department_name"),
        employment_type=data.get("employment_type"),
        work_location=data.get("work_location"),
        probation_period_months=data.get("probation_period_months"),
        requirement_priority=data.get("requirement_priority"),
        salary_range=data.get("salary_range"),
        is_within_budget=data.get("is_within_budget", True),
        job_description=data.get("job_description"),
        kpi=data.get("kpi"),
        kra=data.get("kra"),
        key_responsibilities=data.get("key_responsibilities"),
        key_skills=data.get("key_skills"),
        status=data.get("status", "draft"),
        created_by=user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "request_number": item.request_number, "status": item.status}


@router.get("/hiring-requests/{item_id}")
async def get_hiring_request(
    item_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrHiringRequest
    item = await db.get(HrHiringRequest, item_id)
    if not item or item.org_node_id not in org_nodes:
        raise HTTPException(status_code=404, detail="Hiring request not found")
    return {
        "id": str(item.id),
        "request_number": item.request_number,
        "department_name": item.department_name,
        "department_id": item.department_id,
        "designation_id": item.designation_id,
        "employment_type": item.employment_type,
        "work_location": item.work_location,
        "probation_period_months": item.probation_period_months,
        "requirement_priority": item.requirement_priority,
        "salary_range": item.salary_range,
        "is_within_budget": item.is_within_budget,
        "job_description": item.job_description,
        "kpi": item.kpi,
        "kra": item.kra,
        "key_responsibilities": item.key_responsibilities,
        "key_skills": item.key_skills,
        "status": item.status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


@router.put("/hiring-requests/{item_id}")
async def update_hiring_request(
    item_id: UUID,
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "edit")),
):
    from app.modules.hr.models import HrHiringRequest
    item = await db.get(HrHiringRequest, item_id)
    if not item or item.org_node_id not in org_nodes:
        raise HTTPException(status_code=404, detail="Hiring request not found")
    allowed = {
        "request_number", "designation_id", "department_id", "department_name",
        "employment_type", "work_location", "probation_period_months",
        "requirement_priority", "salary_range", "is_within_budget",
        "job_description", "kpi", "kra", "key_responsibilities", "key_skills",
        "status",
    }
    for k, v in data.items():
        if k in allowed:
            setattr(item, k, v)
    item.updated_by = user.id
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "status": item.status}


# ---- Interviews ----
@router.get("/interviews")
async def list_interviews(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrJobInterview
    result = await db.execute(
        select(HrJobInterview)
        .where(HrJobInterview.org_node_id.in_(org_nodes))
        .order_by(HrJobInterview.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "hiring_request_id": str(i.hiring_request_id) if i.hiring_request_id else None,
            "first_name": i.first_name,
            "last_name": i.last_name,
            "email": i.email,
            "mobile": i.mobile,
            "designation_applied": i.designation_applied,
            "department": i.department,
            "reference_source": i.reference_source,
            "interview_type": i.interview_type,
            "final_status": i.final_status,
            "joining_date": i.joining_date.isoformat() if i.joining_date else None,
            "offered_salary": float(i.offered_salary) if i.offered_salary is not None else None,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/interviews")
async def create_interview(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("hr", "create")),
):
    from app.modules.hr.models import HrJobInterview
    item = HrJobInterview(
        org_node_id=user.current_company_id,
        hiring_request_id=data.get("hiring_request_id"),
        first_name=data.get("first_name"),
        last_name=data.get("last_name"),
        email=data.get("email"),
        mobile=data.get("mobile"),
        gender=data.get("gender"),
        designation_applied=data.get("designation_applied"),
        department=data.get("department"),
        reference_source=data.get("reference_source"),
        interview_type=data.get("interview_type"),
        resume_path=data.get("resume_path"),
        final_status=data.get("final_status", "scheduled"),
        offer_letter_no=data.get("offer_letter_no"),
        appointment_letter_no=data.get("appointment_letter_no"),
        joining_date=data.get("joining_date"),
        offered_salary=data.get("offered_salary"),
        created_by=user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "final_status": item.final_status}


@router.get("/interviews/{item_id}")
async def get_interview(
    item_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrJobInterview
    item = await db.get(HrJobInterview, item_id)
    if not item or item.org_node_id not in org_nodes:
        raise HTTPException(status_code=404, detail="Interview not found")
    return {
        "id": str(item.id),
        "hiring_request_id": str(item.hiring_request_id) if item.hiring_request_id else None,
        "first_name": item.first_name,
        "last_name": item.last_name,
        "email": item.email,
        "mobile": item.mobile,
        "gender": item.gender,
        "designation_applied": item.designation_applied,
        "department": item.department,
        "reference_source": item.reference_source,
        "interview_type": item.interview_type,
        "resume_path": item.resume_path,
        "final_status": item.final_status,
        "offer_letter_no": item.offer_letter_no,
        "appointment_letter_no": item.appointment_letter_no,
        "joining_date": item.joining_date.isoformat() if item.joining_date else None,
        "offered_salary": float(item.offered_salary) if item.offered_salary is not None else None,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


@router.put("/interviews/{item_id}")
async def update_interview(
    item_id: UUID,
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "edit")),
):
    from app.modules.hr.models import HrJobInterview
    item = await db.get(HrJobInterview, item_id)
    if not item or item.org_node_id not in org_nodes:
        raise HTTPException(status_code=404, detail="Interview not found")
    allowed = {
        "hiring_request_id", "first_name", "last_name", "email", "mobile",
        "gender", "designation_applied", "department", "reference_source",
        "interview_type", "resume_path", "final_status", "offer_letter_no",
        "appointment_letter_no", "joining_date", "offered_salary",
    }
    for k, v in data.items():
        if k in allowed:
            setattr(item, k, v)
    item.updated_by = user.id
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "final_status": item.final_status}


# ---- Evaluations ----
@router.get("/evaluations")
async def list_evaluations(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrEvaluation
    result = await db.execute(
        select(HrEvaluation)
        .where(HrEvaluation.org_node_id.in_(org_nodes))
        .order_by(HrEvaluation.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "employee_id": str(i.employee_id) if i.employee_id else None,
            "evaluation_period": i.evaluation_period,
            "strengths": i.strengths,
            "weaknesses": i.weaknesses,
            "next_position": i.next_position,
            "increment_monthly": float(i.increment_monthly) if i.increment_monthly is not None else None,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/evaluations")
async def create_evaluation(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("hr", "create")),
):
    from app.modules.hr.models import HrEvaluation
    # employee_id in hr_evaluation is a FK to user table, not hr_employee.
    # If the request sends an hr_employee.id, resolve it to the user_id.
    emp_id = data.get("employee_id")
    if emp_id:
        emp_user = await db.execute(
            select(HrEmployee.user_id).where(HrEmployee.id == UUID(emp_id))
        )
        resolved_user_id = emp_user.scalar_one_or_none()
        if resolved_user_id:
            emp_id = resolved_user_id
    item = HrEvaluation(
        org_node_id=user.current_company_id,
        employee_id=emp_id,
        evaluation_period=data.get("evaluation_period"),
        strengths=data.get("strengths"),
        weaknesses=data.get("weaknesses"),
        kra=data.get("kra"),
        kpi=data.get("kpi"),
        training_details=data.get("training_details"),
        skill_development=data.get("skill_development"),
        next_position=data.get("next_position"),
        behaviour_aspects=data.get("behaviour_aspects"),
        increment_monthly=data.get("increment_monthly"),
        forward_to=data.get("forward_to"),
        status=data.get("status", "draft"),
        created_by=user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "status": item.status}


# ---- Travel Requests ----
@router.get("/travel-requests")
async def list_travel_requests(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrTravelRequest
    result = await db.execute(
        select(HrTravelRequest)
        .where(HrTravelRequest.org_node_id.in_(org_nodes))
        .order_by(HrTravelRequest.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "request_number": i.request_number,
            "employee_id": str(i.employee_id) if i.employee_id else None,
            "travel_purpose": i.travel_purpose,
            "start_date": i.start_date.isoformat() if i.start_date else None,
            "end_date": i.end_date.isoformat() if i.end_date else None,
            "destination_city": i.destination_city,
            "destination_state": i.destination_state,
            "destination_country": i.destination_country,
            "advance_amount": float(i.advance_amount) if i.advance_amount is not None else None,
            "is_advance_required": i.is_advance_required,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/travel-requests")
async def create_travel_request(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("hr", "create")),
):
    from app.modules.hr.models import HrTravelRequest
    from datetime import date as _date

    # Parse date strings to date objects
    start = data.get("start_date")
    end = data.get("end_date")
    if isinstance(start, str):
        start = _date.fromisoformat(start)
    if isinstance(end, str):
        end = _date.fromisoformat(end)

    # employee_id in hr_travel_request is a FK to USER table, not hr_employee
    emp_id = data.get("employee_id")
    if emp_id:
        # If it's an hr_employee ID, resolve to user_id
        emp_user = await db.execute(select(HrEmployee.user_id).where(HrEmployee.id == UUID(emp_id)))
        resolved = emp_user.scalar_one_or_none()
        if resolved:
            emp_id = resolved
        else:
            emp_id = UUID(emp_id)
    else:
        emp_id = user.id

    item = HrTravelRequest(
        org_node_id=user.current_company_id,
        employee_id=emp_id,
        request_number=data.get("request_number"),
        travel_purpose=data.get("travel_purpose"),
        start_date=start,
        end_date=end,
        destination_city=data.get("destination_city"),
        destination_state=data.get("destination_state"),
        destination_country=data.get("destination_country"),
        advance_amount=data.get("advance_amount"),
        is_advance_required=data.get("is_advance_required", False),
        status=data.get("status", "draft"),
        created_by=user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "request_number": item.request_number, "status": item.status}


@router.get("/travel-requests/{item_id}")
async def get_travel_request(
    item_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrTravelRequest
    item = await db.get(HrTravelRequest, item_id)
    if not item or item.org_node_id not in org_nodes:
        raise HTTPException(status_code=404, detail="Travel request not found")
    return {
        "id": str(item.id),
        "request_number": item.request_number,
        "employee_id": str(item.employee_id) if item.employee_id else None,
        "travel_purpose": item.travel_purpose,
        "start_date": item.start_date.isoformat() if item.start_date else None,
        "end_date": item.end_date.isoformat() if item.end_date else None,
        "destination_city": item.destination_city,
        "destination_state": item.destination_state,
        "destination_country": item.destination_country,
        "advance_amount": float(item.advance_amount) if item.advance_amount is not None else None,
        "is_advance_required": item.is_advance_required,
        "status": item.status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


# ---- Separations (Resignations) ----
@router.get("/separations")
async def list_separations(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrResignation
    result = await db.execute(
        select(HrResignation)
        .where(HrResignation.org_node_id.in_(org_nodes))
        .order_by(HrResignation.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "employee_id": str(i.employee_id) if i.employee_id else None,
            "last_working_day": i.last_working_day.isoformat() if i.last_working_day else None,
            "notice_period_months": i.notice_period_months,
            "notice_bargain_days": i.notice_bargain_days,
            "resignation_type": i.resignation_type,
            "reason_for_leaving": i.reason_for_leaving,
            "manager_approval": i.manager_approval,
            "hr_approval": i.hr_approval,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.get("/separations/{item_id}")
async def get_separation(
    item_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrResignation
    item = await db.get(HrResignation, item_id)
    if not item or item.org_node_id not in org_nodes:
        raise HTTPException(status_code=404, detail="Separation not found")
    return {
        "id": str(item.id),
        "employee_id": str(item.employee_id) if item.employee_id else None,
        "last_working_day": item.last_working_day.isoformat() if item.last_working_day else None,
        "notice_period_months": item.notice_period_months,
        "notice_bargain_days": item.notice_bargain_days,
        "resignation_type": item.resignation_type,
        "reason_for_leaving": item.reason_for_leaving,
        "transition_plan": item.transition_plan,
        "handover_to": str(item.handover_to) if item.handover_to else None,
        "asset_return_confirmed": item.asset_return_confirmed,
        "experience_rating": item.experience_rating,
        "honest_feedback": item.honest_feedback,
        "manager_approval": item.manager_approval,
        "hr_approval": item.hr_approval,
        "status": item.status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


# ---- Complaints ----
@router.get("/complaints")
async def list_complaints(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("hr", "view")),
):
    from app.modules.hr.models import HrComplaint
    result = await db.execute(
        select(HrComplaint)
        .where(HrComplaint.org_node_id.in_(org_nodes))
        .order_by(HrComplaint.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "complaint_number": i.complaint_number,
            "complaint_date": i.complaint_date.isoformat() if i.complaint_date else None,
            "complaint_by": str(i.complaint_by) if i.complaint_by else None,
            "complaint_to": str(i.complaint_to) if i.complaint_to else None,
            "complaint_type": i.complaint_type,
            "title": i.title,
            "priority": i.priority,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/complaints")
async def create_complaint(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("hr", "create")),
):
    from app.modules.hr.models import HrComplaint

    # complaint_by is a FK to user table. If an employee_id is passed, resolve it.
    complaint_by = data.get("complaint_by")
    if complaint_by:
        # Check if it's an employee ID (resolve to user_id) or already a user ID
        emp_user = await db.execute(
            select(HrEmployee.user_id).where(HrEmployee.id == UUID(complaint_by))
        )
        resolved = emp_user.scalar_one_or_none()
        if resolved:
            complaint_by = resolved
        else:
            complaint_by = UUID(complaint_by)  # Assume it's already a user ID
    else:
        complaint_by = user.id

    complaint_date = data.get("complaint_date")
    if isinstance(complaint_date, str) and complaint_date:
        from datetime import date as _date
        complaint_date = _date.fromisoformat(complaint_date)

    item = HrComplaint(
        org_node_id=user.current_company_id,
        complaint_number=data.get("complaint_number"),
        complaint_date=complaint_date,
        complaint_by=complaint_by,
        complaint_to=data.get("complaint_to"),
        complaint_type=data.get("complaint_type"),
        title=data.get("title"),
        description=data.get("description"),
        priority=data.get("priority"),
        document_path=data.get("document_path"),
        status=data.get("status", "open"),
        created_by=user.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"id": str(item.id), "complaint_number": item.complaint_number, "status": item.status}
