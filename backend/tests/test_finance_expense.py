"""Tests for expense approval workflow."""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.finance.models import (
    FinExpenseHead,
    FinExpenseLineItem,
    FinExpenseRequest,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def expense_head_travel(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> FinExpenseHead:
    head = FinExpenseHead(
        id=uuid.uuid4(),
        name="Travel",
        code="TRAVEL",
        is_active=True,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(head)
    await db.commit()
    await db.refresh(head)
    return head


@pytest_asyncio.fixture
async def expense_head_meals(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> FinExpenseHead:
    head = FinExpenseHead(
        id=uuid.uuid4(),
        name="Meals",
        code="MEALS",
        is_active=True,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(head)
    await db.commit()
    await db.refresh(head)
    return head


# ---------------------------------------------------------------------------
# Expense request creation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_expense_request_with_line_items(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    expense_head_travel: FinExpenseHead,
    expense_head_meals: FinExpenseHead,
):
    """Create an expense request with multiple line items."""
    req = FinExpenseRequest(
        id=uuid.uuid4(),
        request_number="EXP-2026-001",
        employee_id=test_user.id,
        expense_date=date(2026, 4, 8),
        start_date=date(2026, 4, 5),
        end_date=date(2026, 4, 8),
        purpose="Client visit to Mumbai",
        total_amount=Decimal("15000"),
        status="draft",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.flush()

    line1 = FinExpenseLineItem(
        id=uuid.uuid4(),
        expense_request_id=req.id,
        expense_head_id=expense_head_travel.id,
        description="Train tickets Mumbai round trip",
        amount=Decimal("12000"),
        expense_date=date(2026, 4, 5),
    )
    line2 = FinExpenseLineItem(
        id=uuid.uuid4(),
        expense_request_id=req.id,
        expense_head_id=expense_head_meals.id,
        description="Meals during travel",
        amount=Decimal("3000"),
        expense_date=date(2026, 4, 6),
    )
    db.add_all([line1, line2])
    await db.commit()
    await db.refresh(req)

    assert req.id is not None
    assert req.total_amount == Decimal("15000")
    assert req.status == "draft"


# ---------------------------------------------------------------------------
# Expense approval workflow
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_expense_status_draft_to_submitted(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Expense moves from draft to submitted."""
    req = FinExpenseRequest(
        id=uuid.uuid4(),
        employee_id=test_user.id,
        expense_date=date(2026, 4, 9),
        total_amount=Decimal("5000"),
        status="draft",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()

    req.status = "submitted"
    await db.commit()
    await db.refresh(req)
    assert req.status == "submitted"


@pytest.mark.asyncio
async def test_expense_verification_step(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Expense goes through verification before approval."""
    req = FinExpenseRequest(
        id=uuid.uuid4(),
        employee_id=test_user.id,
        expense_date=date(2026, 4, 9),
        total_amount=Decimal("8000"),
        status="submitted",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()

    # Verifier checks and marks verified
    req.status = "verified"
    await db.commit()
    await db.refresh(req)
    assert req.status == "verified"


@pytest.mark.asyncio
async def test_expense_full_approval_flow(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Full flow: draft -> submitted -> verified -> approved -> paid."""
    req = FinExpenseRequest(
        id=uuid.uuid4(),
        employee_id=test_user.id,
        expense_date=date(2026, 4, 10),
        total_amount=Decimal("20000"),
        status="draft",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()

    for status in ["submitted", "verified", "approved", "paid"]:
        req.status = status
        await db.commit()
        await db.refresh(req)
        assert req.status == status


@pytest.mark.asyncio
async def test_expense_rejection(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Expense can be rejected at any approval stage."""
    req = FinExpenseRequest(
        id=uuid.uuid4(),
        employee_id=test_user.id,
        expense_date=date(2026, 4, 10),
        total_amount=Decimal("50000"),
        status="submitted",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()

    req.status = "rejected"
    await db.commit()
    await db.refresh(req)
    assert req.status == "rejected"


@pytest.mark.asyncio
async def test_expense_with_advance_and_settlement(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
):
    """Expense tracks advance given and settlement amount."""
    req = FinExpenseRequest(
        id=uuid.uuid4(),
        employee_id=test_user.id,
        expense_date=date(2026, 4, 11),
        total_amount=Decimal("25000"),
        advance_amount=Decimal("20000"),
        settlement_amount=Decimal("5000"),
        status="approved",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)

    assert req.advance_amount == Decimal("20000")
    assert req.settlement_amount == Decimal("5000")
    assert req.total_amount - req.advance_amount == req.settlement_amount


@pytest.mark.asyncio
async def test_expense_line_item_receipt_ocr(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    expense_head_travel: FinExpenseHead,
):
    """Line item can store OCR extracted data from receipt."""
    req = FinExpenseRequest(
        id=uuid.uuid4(),
        employee_id=test_user.id,
        expense_date=date(2026, 4, 12),
        total_amount=Decimal("1500"),
        status="draft",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.flush()

    line = FinExpenseLineItem(
        id=uuid.uuid4(),
        expense_request_id=req.id,
        expense_head_id=expense_head_travel.id,
        description="Taxi receipt",
        amount=Decimal("1500"),
        receipt_path="/app/uploads/receipts/taxi_001.jpg",
        receipt_ocr_data={
            "vendor": "Uber",
            "amount": "1500",
            "date": "2026-04-12",
            "confidence": 0.95,
        },
    )
    db.add(line)
    await db.commit()
    await db.refresh(line)

    assert line.receipt_ocr_data is not None
    assert line.receipt_ocr_data["vendor"] == "Uber"
    assert line.receipt_path is not None
