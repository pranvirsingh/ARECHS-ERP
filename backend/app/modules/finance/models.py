import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


# ---------------------------------------------------------------------------
# Account Group Head (mirrors New ERP Tbl_Account_Group_Head)
# ---------------------------------------------------------------------------
class FinAccountGroupHead(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "fin_account_group_head"

    name: Mapped[str] = mapped_column(String(255))
    code: Mapped[str | None] = mapped_column(String(50))
    category: Mapped[str | None] = mapped_column(String(50))  # Asset, Liability, Income, Expense
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


# ---------------------------------------------------------------------------
# Expense Head (mirrors New ERP Panel/ExpensesHead, ExpensesHeadSetup)
# ---------------------------------------------------------------------------
class FinExpenseHead(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "fin_expense_head"

    name: Mapped[str] = mapped_column(String(255))
    code: Mapped[str | None] = mapped_column(String(50))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fin_expense_head.id")
    )
    tally_ledger_name: Mapped[str | None] = mapped_column(String(255))  # maps to Tally cost centre or ledger
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


# ---------------------------------------------------------------------------
# Budget
# ---------------------------------------------------------------------------
class FinBudget(Base, UUIDMixin, TimestampMixin):
    """
    Annual budget header.  Replaces New ERP sp_budget_detail.
    Budget lines provide monthly allocation.
    """
    __tablename__ = "fin_budget"

    name: Mapped[str] = mapped_column(String(255))
    financial_year: Mapped[str] = mapped_column(String(10))  # "2026-27"
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    division_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    expense_head_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fin_expense_head.id")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft, submitted, approved, rejected
    authority_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    lines = relationship("FinBudgetLine", back_populates="budget", order_by="FinBudgetLine.month")


class FinBudgetLine(Base, UUIDMixin):
    """Monthly budget allocation (mirrors sp_budget_detail_month_wise)."""
    __tablename__ = "fin_budget_line"

    budget_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fin_budget.id"), index=True
    )
    month: Mapped[int] = mapped_column(Integer)  # 1-12
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    spent_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    variance: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # allocated - spent

    budget = relationship("FinBudget", back_populates="lines")


# ---------------------------------------------------------------------------
# Expense Request
# ---------------------------------------------------------------------------
class FinExpenseRequest(Base, UUIDMixin, TimestampMixin):
    """
    Expense claim with multi-line items and multi-stage approval.
    Replaces New ERP ExpensesRequestForm -> verification -> authority -> accounts.
    Uses core approval_engine with entity_type='expense_request'.
    """
    __tablename__ = "fin_expense_request"

    request_number: Mapped[str | None] = mapped_column(String(50), unique=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    expense_date: Mapped[date] = mapped_column(Date)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    purpose: Mapped[str | None] = mapped_column(Text)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft, submitted, verified, approved, rejected, paid
    advance_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    settlement_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    budget_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fin_budget.id")
    )
    approval_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_instance.id")
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    line_items = relationship("FinExpenseLineItem", back_populates="expense_request")


class FinExpenseLineItem(Base, UUIDMixin):
    """Individual line item on an expense claim."""
    __tablename__ = "fin_expense_line_item"

    expense_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fin_expense_request.id"), index=True
    )
    expense_head_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fin_expense_head.id")
    )
    description: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    receipt_path: Mapped[str | None] = mapped_column(String(500))  # uploaded receipt image/PDF
    receipt_ocr_data: Mapped[dict | None] = mapped_column(JSONB)  # OCR extracted data (vendor, amount, date)
    expense_date: Mapped[date | None] = mapped_column(Date)

    expense_request = relationship("FinExpenseRequest", back_populates="line_items")


# ---------------------------------------------------------------------------
# Tally Sync Cache (for dashboard display)
# ---------------------------------------------------------------------------
class FinTallySnapshot(Base, UUIDMixin, TimestampMixin):
    """
    Cached snapshot of Tally data pulled via Bridge API.
    Used for dashboards so we don't call Tally on every page load.
    Refreshed on schedule (e.g. every 15 minutes during business hours).
    """
    __tablename__ = "fin_tally_snapshot"

    tally_company: Mapped[str] = mapped_column(String(255))
    snapshot_type: Mapped[str] = mapped_column(String(50))  # pl, balance_sheet, outstanding_recv, outstanding_pay, trial_balance, cost_centres
    data: Mapped[dict] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )


# ---------------------------------------------------------------------------
# Vouchers / Journal Entries
# ---------------------------------------------------------------------------

class FinVoucher(Base, UUIDMixin, TimestampMixin):
    """Journal entry / voucher. Source: New ERP Tbl_Voucher"""
    __tablename__ = "fin_voucher"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    voucher_type: Mapped[str | None] = mapped_column(String(50))  # journal, payment, receipt, contra
    voucher_number: Mapped[str | None] = mapped_column(String(50), index=True)
    voucher_date: Mapped[date | None] = mapped_column(Date)
    financial_year_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    narration: Mapped[str | None] = mapped_column(Text)
    total_debit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total_credit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="draft")

    lines = relationship("FinVoucherLine", back_populates="voucher", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class FinVoucherLine(Base, UUIDMixin, TimestampMixin):
    """Voucher line item (debit or credit). Source: New ERP Tbl_Voucher_Detail"""
    __tablename__ = "fin_voucher_line"

    voucher_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("fin_voucher.id"), index=True)
    account_head: Mapped[str | None] = mapped_column(String(255))
    dr_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    cr_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    narration: Mapped[str | None] = mapped_column(Text)

    voucher = relationship("FinVoucher", back_populates="lines")


# ---------------------------------------------------------------------------
# Financial Year
# ---------------------------------------------------------------------------

class FinFinancialYear(Base, UUIDMixin, TimestampMixin):
    """Financial year definition. Source: New ERP Tbl_Financial_Year"""
    __tablename__ = "fin_financial_year"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(50))  # FY 2025-26
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_date: Mapped[date | None] = mapped_column(Date)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# ---------------------------------------------------------------------------
# Revenue Forecast
# ---------------------------------------------------------------------------

class FinRevenueForecast(Base, UUIDMixin, TimestampMixin):
    """Revenue forecast/target. Source: New ERP Tbl_Revnue"""
    __tablename__ = "fin_revenue_forecast"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    division_id: Mapped[str | None] = mapped_column(String(50))
    customer_id: Mapped[str | None] = mapped_column(String(50))
    product_id: Mapped[str | None] = mapped_column(String(50))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    start_date: Mapped[date | None] = mapped_column(Date)
    revenue_type: Mapped[str | None] = mapped_column(String(50))  # target, forecast, actual

    details = relationship("FinRevenueForecastLine", back_populates="forecast", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class FinRevenueForecastLine(Base, UUIDMixin, TimestampMixin):
    """Monthly revenue detail. Source: New ERP Tbl_Revnue_Detail"""
    __tablename__ = "fin_revenue_forecast_line"

    forecast_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("fin_revenue_forecast.id"), index=True)
    expected_date: Mapped[date | None] = mapped_column(Date)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    forecast = relationship("FinRevenueForecast", back_populates="details")
