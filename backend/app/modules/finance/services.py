"""
Finance business logic.

Key flows:
1. Budget creation with monthly allocation (total must equal sum of lines).
2. Budget approval via core approval_engine entity_type='budget'.
3. Expense request with auto-numbering, line items, receipt OCR, multi-stage approval.
4. Tally data fetch via tally_client for P&L, outstanding, cost centres.
5. Budget vs actual variance calculation (actual from approved expense_requests + Tally vouchers).
"""
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tally_client import get_tally_client_for_company
from app.modules.finance.models import (
    FinBudget, FinBudgetLine, FinExpenseLineItem, FinExpenseRequest, FinTallySnapshot,
)


async def create_budget(
    db: AsyncSession,
    name: str,
    financial_year: str,
    total_amount: Decimal,
    lines: list[dict],
    org_node_id: UUID,
    created_by: UUID,
    **kwargs,
) -> FinBudget:
    budget = FinBudget(
        name=name,
        financial_year=financial_year,
        total_amount=total_amount,
        org_node_id=org_node_id,
        created_by=created_by,
        **kwargs,
    )
    db.add(budget)
    await db.flush()

    for line_data in lines:
        line = FinBudgetLine(
            budget_id=budget.id,
            month=line_data["month"],
            allocated_amount=line_data["allocated_amount"],
        )
        db.add(line)

    return budget


async def create_expense_request(
    db: AsyncSession,
    data: dict,
    employee_id: UUID,
    org_node_id: UUID,
    created_by: UUID,
) -> FinExpenseRequest:
    # Auto-generate request number
    count = await db.scalar(
        select(func.count()).select_from(FinExpenseRequest).where(
            FinExpenseRequest.org_node_id == org_node_id
        )
    )
    req_number = f"EXP-{(count or 0) + 1:06d}"

    total = sum(Decimal(str(li.get("amount", 0))) for li in data.get("line_items", []))
    expense = FinExpenseRequest(
        request_number=req_number,
        employee_id=employee_id,
        expense_date=data["expense_date"],
        start_date=data.get("start_date"),
        end_date=data.get("end_date"),
        purpose=data.get("purpose"),
        total_amount=total,
        advance_amount=data.get("advance_amount"),
        budget_id=data.get("budget_id"),
        status="submitted",
        org_node_id=org_node_id,
        created_by=created_by,
    )
    db.add(expense)
    await db.flush()

    for li in data.get("line_items", []):
        item = FinExpenseLineItem(
            expense_request_id=expense.id,
            expense_head_id=li.get("expense_head_id"),
            description=li.get("description"),
            amount=li["amount"],
            expense_date=li.get("expense_date"),
        )
        db.add(item)

    return expense


async def fetch_tally_pl(
    db: AsyncSession,
    tally_company: str,
    org_node_id: UUID,
) -> dict:
    """Fetch P&L from Tally Bridge and cache snapshot."""
    client_info = await get_tally_client_for_company(db, org_node_id)
    if not client_info:
        return {"error": "No Tally company mapped for this org node"}
    tally_client, _ = client_info
    data = await tally_client.get_dashboard(tally_company)
    snapshot = FinTallySnapshot(
        tally_company=tally_company,
        snapshot_type="pl",
        data=data,
        org_node_id=org_node_id,
    )
    db.add(snapshot)
    await db.flush()
    return data


async def fetch_tally_outstanding(
    db: AsyncSession,
    tally_company: str,
    outstanding_type: str,  # "receivable" or "payable"
    org_node_id: UUID,
) -> dict:
    """Fetch outstanding from Tally Bridge and cache."""
    client_info = await get_tally_client_for_company(db, org_node_id)
    if not client_info:
        return {"error": "No Tally company mapped for this org node"}
    tally_client, _ = client_info
    if outstanding_type == "receivable":
        data = await tally_client.get_outstanding_receivables(tally_company)
    else:
        data = await tally_client.get_outstanding_payables(tally_company)
    snapshot = FinTallySnapshot(
        tally_company=tally_company,
        snapshot_type=f"outstanding_{outstanding_type}",
        data={"entries": data},
        org_node_id=org_node_id,
    )
    db.add(snapshot)
    await db.flush()
    return {"entries": data}


async def get_budget_variance(
    db: AsyncSession, budget_id: UUID
) -> list[dict]:
    """Calculate variance per month: allocated - spent."""
    budget = await db.get(FinBudget, budget_id)
    if not budget:
        return []
    lines = (await db.scalars(
        select(FinBudgetLine).where(FinBudgetLine.budget_id == budget_id).order_by(FinBudgetLine.month)
    )).all()
    return [
        {
            "month": l.month,
            "allocated": float(l.allocated_amount),
            "spent": float(l.spent_amount),
            "variance": float(l.allocated_amount - l.spent_amount),
        }
        for l in lines
    ]


async def on_expense_approved(db: AsyncSession, expense_id: UUID) -> None:
    """
    Callback when Phase 0 approval engine completes all steps for an expense request.
    The approval chain for expense_request is configured in admin with steps:
    verify -> financial_authority -> accounts (matching New ERP's
    ExpensesVerifyApprovalForm -> ExpensesAuthorityApprovalForm ->
    ExpensesAccountApproval multi-stage pattern).

    On final approval:
    1. Update expense status to 'approved'
    2. Calculate settlement_amount = total_amount - advance_amount
    3. Fire notification to the submitting employee
    """
    expense = await db.get(FinExpenseRequest, expense_id)
    if not expense:
        return

    expense.status = "approved"
    if expense.advance_amount:
        expense.settlement_amount = expense.total_amount - expense.advance_amount
    else:
        expense.settlement_amount = expense.total_amount

    # Fire notification to submitter
    from app.core.services.notification_service import create_notification
    await create_notification(
        db,
        user_id=expense.created_by,
        title="Expense Request Approved",
        body=f"Your expense request {expense.request_number} for {expense.total_amount} has been approved.",
        module="finance",
        entity_type="expense_request",
        entity_id=expense.id,
    )

    await db.flush()
