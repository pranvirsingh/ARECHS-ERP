import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class BudgetLineCreate(BaseModel):
    month: int = Field(..., ge=1, le=12)
    allocated_amount: Decimal


class BudgetCreate(BaseModel):
    name: str = Field(..., max_length=255)
    financial_year: str  # "2026-27"
    department_id: Optional[uuid.UUID] = None
    division_id: Optional[uuid.UUID] = None
    expense_head_id: Optional[uuid.UUID] = None
    total_amount: Decimal
    lines: list[BudgetLineCreate] = []


class BudgetResponse(BaseModel):
    id: uuid.UUID
    name: str
    financial_year: str
    total_amount: Decimal
    status: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ExpenseLineItemCreate(BaseModel):
    expense_head_id: Optional[uuid.UUID] = None
    description: Optional[str] = None
    amount: Decimal
    expense_date: Optional[date] = None


class ExpenseRequestCreate(BaseModel):
    expense_date: date
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    purpose: Optional[str] = None
    advance_amount: Optional[Decimal] = None
    budget_id: Optional[uuid.UUID] = None
    line_items: list[ExpenseLineItemCreate] = []


class ExpenseRequestResponse(BaseModel):
    id: uuid.UUID
    request_number: Optional[str] = None
    expense_date: date
    total_amount: Decimal
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class TallyPLResponse(BaseModel):
    """P&L data from Tally Bridge."""
    tally_company: str
    income: dict
    expenses: dict
    net_profit: Decimal
    fetched_at: datetime


class TallyOutstandingResponse(BaseModel):
    """Outstanding receivables or payables from Tally."""
    tally_company: str
    outstanding_type: str  # receivable or payable
    entries: list[dict]
    total: Decimal
    fetched_at: datetime
