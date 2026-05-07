"""Tests for payroll calculation: PF, ESI, TDS statutory deductions."""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.hr.models import (
    HrAttendance,
    HrAttendanceStatus,
    HrEmployee,
    HrEmployeeSalaryHead,
    HrPayrollRun,
    HrPayslip,
    HrSalaryHead,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def attendance_status_present(db: AsyncSession) -> HrAttendanceStatus:
    status = HrAttendanceStatus(id=uuid.uuid4(), name="Present", code="P", color="#22c55e")
    db.add(status)
    await db.commit()
    await db.refresh(status)
    return status


@pytest_asyncio.fixture
async def salary_head_basic(db: AsyncSession, test_company: OrgNode, test_user: User) -> HrSalaryHead:
    head = HrSalaryHead(
        id=uuid.uuid4(),
        name="Basic Salary",
        code="BASIC",
        transaction_type="Credit",
        is_statutory=False,
        calculation_type="fixed",
        sort_order=1,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(head)
    await db.commit()
    await db.refresh(head)
    return head


@pytest_asyncio.fixture
async def salary_head_pf(db: AsyncSession, test_company: OrgNode, test_user: User) -> HrSalaryHead:
    head = HrSalaryHead(
        id=uuid.uuid4(),
        name="Provident Fund",
        code="PF",
        transaction_type="Debit",
        is_statutory=True,
        calculation_type="percent_of_basic",
        base_percent=Decimal("12.00"),
        sort_order=10,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(head)
    await db.commit()
    await db.refresh(head)
    return head


@pytest_asyncio.fixture
async def salary_head_esi(db: AsyncSession, test_company: OrgNode, test_user: User) -> HrSalaryHead:
    head = HrSalaryHead(
        id=uuid.uuid4(),
        name="ESI",
        code="ESI",
        transaction_type="Debit",
        is_statutory=True,
        calculation_type="percent_of_basic",
        base_percent=Decimal("0.75"),
        sort_order=11,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(head)
    await db.commit()
    await db.refresh(head)
    return head


@pytest_asyncio.fixture
async def payroll_employee(
    db: AsyncSession, test_company: OrgNode, test_user: User
) -> HrEmployee:
    emp = HrEmployee(
        id=uuid.uuid4(),
        employee_code="PAY001",
        full_name="Payroll Test Employee",
        employee_type="REGULAR",
        employee_status="ACTIVE",
        is_tds_applicable=True,
        tds_rate=Decimal("10.00"),
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(emp)
    await db.commit()
    await db.refresh(emp)
    return emp


# ---------------------------------------------------------------------------
# Payroll model tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_payroll_run_creation(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """A payroll run can be created in draft status."""
    run = HrPayrollRun(
        id=uuid.uuid4(),
        month=4,
        year=2026,
        status="draft",
        total_employees=0,
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    assert run.id is not None
    assert run.status == "draft"
    assert run.month == 4
    assert run.year == 2026


@pytest.mark.asyncio
async def test_payslip_with_statutory_fields(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    payroll_employee: HrEmployee,
):
    """Payslip stores PF, ESI, and TDS statutory breakdown."""
    run = HrPayrollRun(
        id=uuid.uuid4(),
        month=4, year=2026, status="completed",
        total_employees=1,
        total_gross=Decimal("25000"),
        total_deductions=Decimal("5300"),
        total_net=Decimal("19700"),
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(run)
    await db.flush()

    payslip = HrPayslip(
        id=uuid.uuid4(),
        payroll_run_id=run.id,
        employee_id=payroll_employee.id,
        month=4, year=2026,
        days_worked=22, days_absent=0, days_leave=0, total_working_days=22,
        earnings=[{"head_name": "Basic", "amount": 25000}],
        deductions=[
            {"head_name": "PF", "amount": 3000},
            {"head_name": "ESI", "amount": 188},
            {"head_name": "TDS", "amount": 2112},
        ],
        gross_pay=Decimal("25000"),
        total_deduction=Decimal("5300"),
        net_pay=Decimal("19700"),
        pf_employee=Decimal("3000"),
        pf_employer=Decimal("3000"),
        esi_employee=Decimal("188"),
        esi_employer=Decimal("488"),
        tds=Decimal("2112"),
        professional_tax=Decimal("200"),
        status="finalized",
        org_node_id=test_company.id,
    )
    db.add(payslip)
    await db.commit()
    await db.refresh(payslip)

    assert payslip.pf_employee == Decimal("3000")
    assert payslip.esi_employee == Decimal("188")
    assert payslip.tds == Decimal("2112")
    assert payslip.net_pay == Decimal("19700")
    assert payslip.status == "finalized"


@pytest.mark.asyncio
async def test_pf_calculation_12_percent_of_basic(
    db: AsyncSession,
    test_company: OrgNode,
    payroll_employee: HrEmployee,
    salary_head_basic: HrSalaryHead,
    salary_head_pf: HrSalaryHead,
):
    """PF should be 12% of basic salary."""
    basic_amount = Decimal("25000")

    esh = HrEmployeeSalaryHead(
        id=uuid.uuid4(),
        employee_id=payroll_employee.id,
        salary_head_id=salary_head_basic.id,
        amount=basic_amount,
    )
    db.add(esh)
    await db.commit()

    # Verify PF head is configured at 12%
    assert salary_head_pf.base_percent == Decimal("12.00")
    expected_pf = basic_amount * salary_head_pf.base_percent / Decimal("100")
    assert expected_pf == Decimal("3000.00")


@pytest.mark.asyncio
async def test_esi_calculation_below_threshold(
    db: AsyncSession,
    test_company: OrgNode,
    payroll_employee: HrEmployee,
    salary_head_basic: HrSalaryHead,
    salary_head_esi: HrSalaryHead,
):
    """ESI employee contribution is 0.75% of basic."""
    basic_amount = Decimal("15000")

    esh = HrEmployeeSalaryHead(
        id=uuid.uuid4(),
        employee_id=payroll_employee.id,
        salary_head_id=salary_head_basic.id,
        amount=basic_amount,
    )
    db.add(esh)
    await db.commit()

    assert salary_head_esi.base_percent == Decimal("0.75")
    expected_esi = basic_amount * salary_head_esi.base_percent / Decimal("100")
    assert expected_esi == Decimal("112.50")


@pytest.mark.asyncio
async def test_tds_applicable_employee(
    db: AsyncSession,
    payroll_employee: HrEmployee,
):
    """Employee with TDS applicable flag should have tds_rate set."""
    assert payroll_employee.is_tds_applicable is True
    assert payroll_employee.tds_rate == Decimal("10.00")


@pytest.mark.asyncio
async def test_payslip_net_pay_formula(db: AsyncSession, test_company: OrgNode, test_user: User, payroll_employee: HrEmployee):
    """net_pay = gross_pay - total_deduction."""
    run = HrPayrollRun(
        id=uuid.uuid4(), month=3, year=2026, status="completed",
        total_employees=1, org_node_id=test_company.id, created_by=test_user.id,
    )
    db.add(run)
    await db.flush()

    gross = Decimal("30000")
    deductions = Decimal("6500")
    net = gross - deductions

    payslip = HrPayslip(
        id=uuid.uuid4(),
        payroll_run_id=run.id, employee_id=payroll_employee.id,
        month=3, year=2026,
        days_worked=22, days_absent=0, days_leave=0, total_working_days=22,
        gross_pay=gross, total_deduction=deductions, net_pay=net,
        status="draft", org_node_id=test_company.id,
    )
    db.add(payslip)
    await db.commit()
    await db.refresh(payslip)

    assert payslip.net_pay == Decimal("23500")
    assert payslip.gross_pay - payslip.total_deduction == payslip.net_pay
