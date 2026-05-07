"""Tests for budget creation with monthly lines and variance tracking."""

import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.finance.models import FinBudget, FinBudgetLine, FinExpenseHead


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def expense_head_marketing(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> FinExpenseHead:
    head = FinExpenseHead(
        id=uuid.uuid4(),
        name="Marketing",
        code="MKT",
        is_active=True,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(head)
    await db.commit()
    await db.refresh(head)
    return head


# ---------------------------------------------------------------------------
# Budget creation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_budget_with_12_monthly_lines(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    expense_head_marketing: FinExpenseHead,
):
    """Budget with 12 monthly lines totalling the annual amount."""
    monthly_amount = Decimal("100000")
    total = monthly_amount * 12

    budget = FinBudget(
        id=uuid.uuid4(),
        name="Marketing Budget FY27",
        financial_year="2026-27",
        expense_head_id=expense_head_marketing.id,
        total_amount=total,
        status="draft",
        is_active=True,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(budget)
    await db.flush()

    for month in range(1, 13):
        line = FinBudgetLine(
            id=uuid.uuid4(),
            budget_id=budget.id,
            month=month,
            allocated_amount=monthly_amount,
            spent_amount=Decimal("0"),
            variance=monthly_amount,
        )
        db.add(line)

    await db.commit()
    await db.refresh(budget)

    assert budget.total_amount == Decimal("1200000")

    lines = (await db.scalars(
        select(FinBudgetLine)
        .where(FinBudgetLine.budget_id == budget.id)
        .order_by(FinBudgetLine.month)
    )).all()

    assert len(lines) == 12
    assert all(line.allocated_amount == Decimal("100000") for line in lines)
    assert all(line.spent_amount == Decimal("0") for line in lines)


@pytest.mark.asyncio
async def test_budget_variance_calculation(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Variance = allocated - spent for each budget line."""
    budget = FinBudget(
        id=uuid.uuid4(),
        name="Operations Budget",
        financial_year="2026-27",
        total_amount=Decimal("600000"),
        status="approved",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(budget)
    await db.flush()

    line = FinBudgetLine(
        id=uuid.uuid4(),
        budget_id=budget.id,
        month=4,
        allocated_amount=Decimal("50000"),
        spent_amount=Decimal("35000"),
        variance=Decimal("15000"),
    )
    db.add(line)
    await db.commit()
    await db.refresh(line)

    assert line.variance == line.allocated_amount - line.spent_amount


@pytest.mark.asyncio
async def test_budget_over_spend_negative_variance(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Budget line with overspend has negative variance."""
    budget = FinBudget(
        id=uuid.uuid4(),
        name="Travel Budget",
        financial_year="2026-27",
        total_amount=Decimal("120000"),
        status="approved",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(budget)
    await db.flush()

    line = FinBudgetLine(
        id=uuid.uuid4(),
        budget_id=budget.id,
        month=5,
        allocated_amount=Decimal("10000"),
        spent_amount=Decimal("12500"),
        variance=Decimal("-2500"),
    )
    db.add(line)
    await db.commit()
    await db.refresh(line)

    assert line.variance < 0
    assert line.variance == Decimal("-2500")


@pytest.mark.asyncio
async def test_budget_status_transitions(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Budget moves through draft -> submitted -> approved."""
    budget = FinBudget(
        id=uuid.uuid4(),
        name="IT Budget",
        financial_year="2026-27",
        total_amount=Decimal("500000"),
        status="draft",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(budget)
    await db.commit()

    assert budget.status == "draft"

    budget.status = "submitted"
    await db.commit()
    await db.refresh(budget)
    assert budget.status == "submitted"

    budget.status = "approved"
    budget.authority_id = test_user.id
    await db.commit()
    await db.refresh(budget)
    assert budget.status == "approved"
    assert budget.authority_id == test_user.id


@pytest.mark.asyncio
async def test_budget_lines_ordered_by_month(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Budget lines are returned ordered by month."""
    budget = FinBudget(
        id=uuid.uuid4(),
        name="Ordered Lines Test",
        financial_year="2026-27",
        total_amount=Decimal("120000"),
        status="draft",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(budget)
    await db.flush()

    # Insert in reverse order
    for month in range(12, 0, -1):
        line = FinBudgetLine(
            id=uuid.uuid4(),
            budget_id=budget.id,
            month=month,
            allocated_amount=Decimal("10000"),
            spent_amount=Decimal("0"),
            variance=Decimal("10000"),
        )
        db.add(line)

    await db.commit()

    lines = (await db.scalars(
        select(FinBudgetLine)
        .where(FinBudgetLine.budget_id == budget.id)
        .order_by(FinBudgetLine.month)
    )).all()

    months = [line.month for line in lines]
    assert months == list(range(1, 13))
