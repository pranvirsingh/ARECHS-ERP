"""Finance module HTTP endpoints.

Provides REST API for budgets, expense requests (wired to approval engine),
and Tally P&L / outstanding integration.
"""
import uuid
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user, get_accessible_org_nodes, has_permission
from app.modules.finance import schemas, services
from app.modules.finance.models import (
    FinBudget,
    FinExpenseRequest,
    FinRevenueForecast,
    FinRevenueForecastLine,
    FinTallySnapshot,
    FinVoucher,
    FinVoucherLine,
)

router = APIRouter(prefix="/api/finance", tags=["Finance & Budgets"])


# ---- Budgets ----
@router.post("/budgets", response_model=schemas.BudgetResponse)
async def create_budget(
    data: schemas.BudgetCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "create")),
):
    budget = await services.create_budget(
        db,
        name=data.name,
        financial_year=data.financial_year,
        total_amount=data.total_amount,
        lines=[l.model_dump() for l in data.lines],
        org_node_id=user.current_company_id,
        created_by=user.id,
        department_id=data.department_id,
        division_id=data.division_id,
        expense_head_id=data.expense_head_id,
    )
    await db.commit()
    await db.refresh(budget)
    return budget


@router.get("/budgets", response_model=list[schemas.BudgetResponse])
async def list_budgets(
    financial_year: Optional[str] = None,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
    org_nodes=Depends(get_accessible_org_nodes),
):
    query = select(FinBudget).where(FinBudget.org_node_id.in_(org_nodes))
    if financial_year:
        query = query.where(FinBudget.financial_year == financial_year)
    if status:
        query = query.where(FinBudget.status == status)
    result = await db.scalars(query.options(selectinload(FinBudget.lines)))
    return list(result.all())


@router.get("/budgets/{budget_id}/variance")
async def budget_variance(
    budget_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
):
    return await services.get_budget_variance(db, budget_id)


# ---- Expenses ----
@router.post("/expenses", response_model=schemas.ExpenseRequestResponse)
async def create_expense_request(
    data: schemas.ExpenseRequestCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "create")),
):
    """
    Submit expense request.  Triggers Phase 0 approval engine with
    entity_type='expense_request'.  Approval chain configured in admin:
    verify -> financial_authority -> accounts (matching New ERP's
    ExpensesVerifyApprovalForm -> ExpensesAuthorityApprovalForm ->
    ExpensesAccountApproval multi-stage pattern).
    On final approval, expense status updates to 'approved' and
    notification fires to the submitter.
    """
    # Resolve employee record via HR public API
    from app.modules.hr import api as hr_api
    emp = await hr_api.get_employee_by_user_id(db, user.id)
    employee_id = emp.id if emp else user.id

    expense = await services.create_expense_request(
        db,
        data=data.model_dump(),
        employee_id=employee_id,
        org_node_id=user.current_company_id,
        created_by=user.id,
    )

    # Wire to Phase 0 approval engine
    from app.core.services.approval_service import submit_for_approval
    instance = await submit_for_approval(
        db,
        company_id=user.current_company_id,
        entity_type="expense_request",
        entity_id=expense.id,
        submitted_by=user.id,
    )
    if instance:
        expense.approval_instance_id = instance.id

    await db.commit()
    await db.refresh(expense)
    return expense


@router.get("/expenses", response_model=list[schemas.ExpenseRequestResponse])
async def list_expense_requests(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
    org_nodes=Depends(get_accessible_org_nodes),
):
    from app.modules.hr.models import HrEmployee
    from app.modules.hr.router import _get_visible_employee_ids

    query = select(FinExpenseRequest).where(FinExpenseRequest.org_node_id.in_(org_nodes))

    # Employee-scope: non-admin see own + full reporting chain
    scope = "all" if user.is_superadmin else "team"
    visible = await _get_visible_employee_ids(db, user, scope)
    if visible is not None:
        query = query.where(FinExpenseRequest.employee_id.in_(visible))

    if status:
        query = query.where(FinExpenseRequest.status == status)
    query = query.order_by(FinExpenseRequest.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)
    return list(result.all())


@router.get("/expenses/{expense_id}", response_model=schemas.ExpenseRequestResponse)
async def get_expense_request(
    expense_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
):
    result = await db.execute(
        select(FinExpenseRequest).where(FinExpenseRequest.id == expense_id)
    )
    expense = result.scalar_one_or_none()
    if not expense:
        raise HTTPException(404, "Expense request not found")
    return expense


@router.get("/budgets/{budget_id}", response_model=schemas.BudgetResponse)
async def get_budget(
    budget_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
):
    result = await db.execute(
        select(FinBudget).where(FinBudget.id == budget_id)
    )
    budget = result.scalar_one_or_none()
    if not budget:
        raise HTTPException(404, "Budget not found")
    return budget


# ---- Tally Integration ----
@router.get("/tally/pl")
async def get_tally_pl(
    tally_company: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
):
    data = await services.fetch_tally_pl(db, tally_company, user.current_company_id)
    await db.commit()
    return data


@router.get("/tally/outstanding")
async def get_tally_outstanding(
    tally_company: str,
    outstanding_type: str = "receivable",
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
):
    data = await services.fetch_tally_outstanding(
        db, tally_company, outstanding_type, user.current_company_id
    )
    await db.commit()
    return data


# ---- Vouchers ----
@router.get("/vouchers")
async def list_vouchers(
    voucher_type: Optional[str] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
    org_nodes=Depends(get_accessible_org_nodes),
):
    query = select(FinVoucher).where(FinVoucher.org_node_id.in_(org_nodes))
    if voucher_type:
        query = query.where(FinVoucher.voucher_type == voucher_type)
    if status:
        query = query.where(FinVoucher.status == status)
    query = query.order_by(FinVoucher.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(v.id),
            "voucher_type": v.voucher_type,
            "voucher_number": v.voucher_number,
            "voucher_date": v.voucher_date.isoformat() if v.voucher_date else None,
            "narration": v.narration,
            "total_debit": str(v.total_debit) if v.total_debit is not None else None,
            "total_credit": str(v.total_credit) if v.total_credit is not None else None,
            "status": v.status,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in items
    ]


@router.post("/vouchers", status_code=201)
async def create_voucher(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "create")),
):
    from datetime import date as _date
    voucher_date_str = data.get("voucher_date")
    voucher_date_val = _date.fromisoformat(voucher_date_str) if voucher_date_str else _date.today()
    v = FinVoucher(
        id=uuid.uuid4(),
        org_node_id=user.current_company_id,
        voucher_type=data.get("voucher_type"),
        voucher_number=data.get("voucher_number") or f"VCH-{uuid.uuid4().hex[:8]}",
        voucher_date=voucher_date_val,
        narration=data.get("narration"),
        total_debit=data.get("total_debit"),
        total_credit=data.get("total_credit"),
        status=data.get("status") or "draft",
        created_by=user.id,
    )
    db.add(v)
    await db.flush()

    for line in data.get("lines") or []:
        db.add(FinVoucherLine(
            id=uuid.uuid4(),
            voucher_id=v.id,
            account_head=line.get("account_head"),
            dr_amount=line.get("dr_amount"),
            cr_amount=line.get("cr_amount"),
            narration=line.get("narration"),
        ))

    await db.commit()
    return {"id": str(v.id), "voucher_number": v.voucher_number}


@router.get("/vouchers/{voucher_id}")
async def get_voucher(
    voucher_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
):
    result = await db.execute(
        select(FinVoucher).where(
            FinVoucher.id == voucher_id,
            FinVoucher.org_node_id == user.current_company_id,
        )
    )
    v = result.scalar_one_or_none()
    if not v:
        raise HTTPException(status_code=404, detail="Voucher not found")

    line_result = await db.execute(
        select(FinVoucherLine).where(FinVoucherLine.voucher_id == v.id)
    )
    lines = line_result.scalars().all()

    return {
        "id": str(v.id),
        "voucher_type": v.voucher_type,
        "voucher_number": v.voucher_number,
        "voucher_date": v.voucher_date.isoformat() if v.voucher_date else None,
        "financial_year_id": str(v.financial_year_id) if v.financial_year_id else None,
        "narration": v.narration,
        "total_debit": str(v.total_debit) if v.total_debit is not None else None,
        "total_credit": str(v.total_credit) if v.total_credit is not None else None,
        "status": v.status,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "lines": [
            {
                "id": str(l.id),
                "account_head": l.account_head,
                "dr_amount": str(l.dr_amount) if l.dr_amount is not None else None,
                "cr_amount": str(l.cr_amount) if l.cr_amount is not None else None,
                "narration": l.narration,
            }
            for l in lines
        ],
    }


# ---- Revenue Forecasts ----
@router.get("/revenue-forecasts")
async def list_revenue_forecasts(
    revenue_type: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "view")),
    org_nodes=Depends(get_accessible_org_nodes),
):
    query = select(FinRevenueForecast).where(
        FinRevenueForecast.org_node_id.in_(org_nodes)
    )
    if revenue_type:
        query = query.where(FinRevenueForecast.revenue_type == revenue_type)
    query = query.order_by(FinRevenueForecast.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(f.id),
            "division_id": f.division_id,
            "customer_id": f.customer_id,
            "product_id": f.product_id,
            "quantity": str(f.quantity) if f.quantity is not None else None,
            "price": str(f.price) if f.price is not None else None,
            "total": str(f.total) if f.total is not None else None,
            "start_date": f.start_date.isoformat() if f.start_date else None,
            "revenue_type": f.revenue_type,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        }
        for f in items
    ]


@router.post("/revenue-forecasts", status_code=201)
async def create_revenue_forecast(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("finance", "create")),
):
    from datetime import date as _date
    start_date_str = data.get("start_date")
    start_date_val = _date.fromisoformat(start_date_str) if start_date_str else None
    f = FinRevenueForecast(
        id=uuid.uuid4(),
        org_node_id=user.current_company_id,
        division_id=data.get("division_id"),
        customer_id=data.get("customer_id"),
        product_id=data.get("product_id"),
        quantity=data.get("quantity"),
        price=data.get("price"),
        total=data.get("total"),
        start_date=start_date_val,
        revenue_type=data.get("revenue_type"),
        created_by=user.id,
    )
    db.add(f)
    await db.flush()

    for line in data.get("lines") or []:
        exp_str = line.get("expected_date")
        exp_val = _date.fromisoformat(exp_str) if exp_str else None
        db.add(FinRevenueForecastLine(
            id=uuid.uuid4(),
            forecast_id=f.id,
            expected_date=exp_val,
            amount=line.get("amount"),
        ))

    await db.commit()
    return {"id": str(f.id)}
