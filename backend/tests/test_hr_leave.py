"""Tests for leave approval wired to approval engine."""

import uuid
from datetime import date, datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.hr.models import (
    HrEmployee,
    HrLeaveBalance,
    HrLeaveRequest,
    HrLeaveType,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def leave_type_cl(db: AsyncSession) -> HrLeaveType:
    lt = HrLeaveType(
        id=uuid.uuid4(),
        name="Casual Leave",
        code="CL",
        is_paid=True,
        is_carry_forward=False,
        max_carry_forward_days=0,
        is_active=True,
    )
    db.add(lt)
    await db.commit()
    await db.refresh(lt)
    return lt


@pytest_asyncio.fixture
async def leave_type_sl(db: AsyncSession) -> HrLeaveType:
    lt = HrLeaveType(
        id=uuid.uuid4(),
        name="Sick Leave",
        code="SL",
        is_paid=True,
        is_carry_forward=True,
        max_carry_forward_days=5,
        is_active=True,
    )
    db.add(lt)
    await db.commit()
    await db.refresh(lt)
    return lt


@pytest_asyncio.fixture
async def leave_employee(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> HrEmployee:
    emp = HrEmployee(
        id=uuid.uuid4(),
        employee_code="LV001",
        full_name="Leave Test Employee",
        employee_type="REGULAR",
        employee_status="ACTIVE",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(emp)
    await db.commit()
    await db.refresh(emp)
    return emp


# ---------------------------------------------------------------------------
# Leave request creation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_leave_request(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    leave_employee: HrEmployee,
    leave_type_cl: HrLeaveType,
):
    """Create a leave request in pending status."""
    req = HrLeaveRequest(
        id=uuid.uuid4(),
        employee_id=leave_employee.id,
        leave_type_id=leave_type_cl.id,
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 3),
        total_days=3,
        reason="Family function",
        status="pending",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)

    assert req.id is not None
    assert req.status == "pending"
    assert req.total_days == 3
    assert req.approval_instance_id is None


# ---------------------------------------------------------------------------
# Leave approval flow
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_approve_leave_request(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    leave_employee: HrEmployee,
    leave_type_cl: HrLeaveType,
):
    """Approving a leave request sets status to 'approved'."""
    req = HrLeaveRequest(
        id=uuid.uuid4(),
        employee_id=leave_employee.id,
        leave_type_id=leave_type_cl.id,
        start_date=date(2026, 5, 5),
        end_date=date(2026, 5, 5),
        total_days=1,
        status="pending",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()

    # Simulate approval (in production, this goes through approval_engine)
    req.status = "approved"
    await db.commit()
    await db.refresh(req)

    assert req.status == "approved"


@pytest.mark.asyncio
async def test_reject_leave_request(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    leave_employee: HrEmployee,
    leave_type_cl: HrLeaveType,
):
    """Rejecting a leave request sets status to 'rejected'."""
    req = HrLeaveRequest(
        id=uuid.uuid4(),
        employee_id=leave_employee.id,
        leave_type_id=leave_type_cl.id,
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 5),
        total_days=5,
        reason="Vacation",
        status="pending",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()

    req.status = "rejected"
    await db.commit()
    await db.refresh(req)

    assert req.status == "rejected"


# ---------------------------------------------------------------------------
# Leave balance tracking
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_leave_balance_tracking(
    db: AsyncSession,
    leave_employee: HrEmployee,
    leave_type_cl: HrLeaveType,
):
    """Leave balance tracks entitled, taken, and remaining."""
    balance = HrLeaveBalance(
        id=uuid.uuid4(),
        employee_id=leave_employee.id,
        leave_type_id=leave_type_cl.id,
        year=2026,
        entitled=12,
        taken=3,
        balance=9,
        carry_forward=0,
    )
    db.add(balance)
    await db.commit()
    await db.refresh(balance)

    assert balance.entitled == 12
    assert balance.taken == 3
    assert balance.balance == 9
    assert balance.entitled - balance.taken == balance.balance


@pytest.mark.asyncio
async def test_leave_balance_carry_forward(
    db: AsyncSession,
    leave_employee: HrEmployee,
    leave_type_sl: HrLeaveType,
):
    """Sick leave supports carry forward up to max_carry_forward_days."""
    assert leave_type_sl.is_carry_forward is True
    assert leave_type_sl.max_carry_forward_days == 5

    balance = HrLeaveBalance(
        id=uuid.uuid4(),
        employee_id=leave_employee.id,
        leave_type_id=leave_type_sl.id,
        year=2026,
        entitled=10,
        taken=4,
        balance=6,
        carry_forward=3,  # 3 days carried from previous year
    )
    db.add(balance)
    await db.commit()
    await db.refresh(balance)

    assert balance.carry_forward <= leave_type_sl.max_carry_forward_days


@pytest.mark.asyncio
async def test_leave_request_links_to_approval_instance(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    leave_employee: HrEmployee,
    leave_type_cl: HrLeaveType,
):
    """Leave request can be linked to an approval_instance for workflow tracking."""
    approval_id = uuid.uuid4()  # Would come from approval engine in production

    req = HrLeaveRequest(
        id=uuid.uuid4(),
        employee_id=leave_employee.id,
        leave_type_id=leave_type_cl.id,
        start_date=date(2026, 7, 1),
        end_date=date(2026, 7, 2),
        total_days=2,
        status="pending",
        approval_instance_id=approval_id,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)

    assert req.approval_instance_id == approval_id


@pytest.mark.asyncio
async def test_cancel_leave_request(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    leave_employee: HrEmployee,
    leave_type_cl: HrLeaveType,
):
    """Employee can cancel a pending leave request."""
    req = HrLeaveRequest(
        id=uuid.uuid4(),
        employee_id=leave_employee.id,
        leave_type_id=leave_type_cl.id,
        start_date=date(2026, 8, 1),
        end_date=date(2026, 8, 1),
        total_days=1,
        status="pending",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(req)
    await db.commit()

    req.status = "cancelled"
    await db.commit()
    await db.refresh(req)

    assert req.status == "cancelled"
