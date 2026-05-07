# ARECHS Phase 4: Internal Operations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build internal operations modules: HR, finance, reporting, full admin, and document store. Completes all 13 active ARECHS modules.

**Architecture:** Five modules, mostly self-contained. Finance reads heavily from Tally. Reporting builds on all other modules' data. Admin extends Phase 0's foundation with full master data management and bulk uploads. Doc Store is a standalone module ported from TandemX Store.

**Tech Stack:** Same as Phase 0, plus: `reportlab` (payslip + report PDF generation), `croniter` (cron expression parsing for scheduled reports), `openpyxl` (XLSX report export). Add to `backend/requirements.txt`: `reportlab>=4.0`, `croniter>=2.0`, `openpyxl>=3.1`. Can be developed in parallel with Plans 1-3 since most modules are independent. Reporting module should be built last as it queries across all other modules.

**Spec:** `docs/superpowers/specs/2026-04-08-arechs-unified-erp-design.md` (Modules 9-13)

---

## File Map

### Module 9: HR & Payroll

```
backend/app/modules/hr/
├── __init__.py
├── api.py              # Public interface for other modules
├── router.py           # /api/hr/* endpoints
├── models.py           # SQLAlchemy models (hr_ prefixed)
├── schemas.py          # Pydantic request/response schemas
└── services.py         # Business logic: attendance sync, payroll calc, pay slip PDF

backend/migrations/data/
├── 020_hr_employees.py          # Migrate employees from New ERP Tbl_Account_Head
├── 021_hr_attendance.py         # Migrate attendance records
├── 022_hr_salary_heads.py       # Migrate salary head config
└── 023_hr_leave_types.py        # Migrate leave types + designation-wise leave quotas
```

### Module 10: Finance & Budgets

```
backend/app/modules/finance/
├── __init__.py
├── api.py
├── router.py           # /api/finance/* endpoints
├── models.py           # SQLAlchemy models (fin_ prefixed)
├── schemas.py
└── services.py         # Budget calc, Tally P&L fetch, expense workflow

backend/migrations/data/
├── 024_fin_expense_heads.py     # Migrate expense heads from New ERP
├── 025_fin_budgets.py           # Migrate budgets from New ERP sp_budget_detail
└── 026_fin_account_groups.py    # Migrate account group heads
```

### Module 11: Reporting & BI

```
backend/app/modules/reporting/
├── __init__.py
├── api.py
├── router.py           # /api/reporting/* endpoints
├── models.py           # SQLAlchemy models (rpt_ prefixed)
├── schemas.py
├── services.py         # Report generation, scheduling, PDF export, dashboard data
├── scheduler.py        # Background job: runs scheduled reports on cron
└── text_to_sql.py      # AI-powered Text-to-SQL engine (ported from New ERP Claude/)
```

### Module 12: Admin & Platform (Full)

```
backend/app/modules/admin/
├── __init__.py
├── api.py
├── router.py           # /api/admin/* endpoints (extends Phase 0)
├── models.py           # SQLAlchemy models (adm_ prefixed)
├── schemas.py
├── services.py         # Master CRUD, task management
└── bulk_upload.py      # Entity-specific bulk upload validation rules

backend/migrations/data/
├── 027_adm_masters_regions.py   # Migrate regions/territories/areas from Old ERP
├── 028_adm_masters_dealers.py   # Migrate dealers from Old ERP
├── 029_adm_masters_agents.py    # Migrate agents from Old ERP
├── 030_adm_holidays.py          # Migrate holidays from Alpha ERP
└── 031_adm_bulletins.py         # Migrate bulletin board from Old ERP
```

### Module 13: Document Store

```
backend/app/modules/docstore/
├── __init__.py
├── api.py
├── router.py           # /api/documents/* endpoints
├── models.py           # SQLAlchemy models (doc_ prefixed)
├── schemas.py
└── services.py         # File storage on local filesystem, tag management
```

### Frontend

```
frontend/app/(app)/
├── hr/
│   ├── employees/page.tsx          # Employee list + search
│   ├── employees/[id]/page.tsx     # Employee detail/edit form
│   ├── attendance/page.tsx         # Attendance records + sync button
│   ├── leave/page.tsx              # Leave requests list
│   ├── leave/request/page.tsx      # Leave request form
│   ├── payroll/page.tsx            # Payroll run dashboard
│   └── payroll/payslip/[id]/page.tsx  # Pay slip view + PDF
├── finance/
│   ├── budgets/page.tsx            # Budget list with month-wise breakdown
│   ├── budgets/new/page.tsx        # Budget creation form
│   ├── expenses/page.tsx           # Expense requests list
│   ├── expenses/new/page.tsx       # Expense request form
│   ├── tally/pl/page.tsx           # Real-time P&L from Tally
│   └── tally/outstanding/page.tsx  # Receivables/payables dashboard
├── reporting/
│   ├── dashboard/page.tsx          # Unified dashboard (ERP + Tally)
│   ├── text-to-sql/page.tsx        # AI natural language query
│   ├── builder/page.tsx            # Custom report builder
│   └── scheduled/page.tsx          # Scheduled report management
├── admin/
│   ├── masters/page.tsx            # Master data landing (all entity types)
│   ├── masters/[entity]/page.tsx   # DataTable for any master entity
│   ├── bulk-upload/page.tsx        # Bulk upload wizard
│   ├── tasks/page.tsx              # Task management
│   ├── notices/page.tsx            # Notice board
│   └── holidays/page.tsx           # Holiday management
└── documents/
    ├── page.tsx                    # File list with tags + search
    └── upload/page.tsx             # File upload form
```

### Tests

```
backend/tests/
├── test_hr_models.py
├── test_hr_attendance.py
├── test_hr_payroll.py
├── test_hr_leave.py
├── test_finance_budget.py
├── test_finance_expense.py
├── test_finance_tally.py
├── test_reporting_text_to_sql.py        # Includes multi-company isolation test
├── test_reporting_scheduled.py
├── test_admin_masters.py
├── test_admin_bulk_upload.py
├── test_admin_tasks.py
├── test_docstore.py
└── test_docstore_tags.py
```

---

## Task 1: Module 9 - HR & Payroll Models

**Source systems studied:**
- New ERP `Panel/Employee.aspx.cs`: Employee form with personal, job, statutory, bank, reporting manager fields. Data from `Tbl_Account_Head` (employees are a type of account head) with EF context.
- New ERP `ApiCollection.cs`: `EmployeeRoot` class shows fields: partyName, gender, salary, pan, tan, aadharNo, employeeMachineID, locationId, departmentId, designationId, divisionId, doj, doc, mobileNumberOfficial, emailIdOfficial, dob, userId, userPassword, reportingLowerManager, reportingUpperManager, leaveRequestUpperManager, tdsSection, tdsRate.
- New ERP `ApiCollection.cs`: `Tbl_Employee_Wise_Salary_HeadAdd` shows per-employee salary head configuration with amount + finalAmount. `Tbl_Salary_HeadAdd` has salaryHeadName, transactionType (Credit/Debit), baseAmount.
- New ERP `ApiCollection.cs`: `Tbl_Leave_RequestAdd` shows leave request fields: employeeId, leaveTypeId, startDate, endDate, totalDays, reason, 3-tier approval (managerLower, managerUpper, HR) each with status/remarks/actionDate.
- New ERP `ApiCollection.cs`: `Tbl_Designation_Wise_LeaveAdd` shows leave quota allocation per designation per leave type.
- New ERP `Panel/Attendance.aspx.cs`: Attendance grid filtered by department, designation, division. Uses `SyncAttendance` API (`api/Tbl_Attendance/SyncToday`).
- New ERP `ApiCollection.cs`: `AttendanceData` has EmployeeId, EmployeeName, PunchIn, PunchOut, StatusName, AttendanceDate.
- New ERP `Panel/AttendanceSyncRecords.aspx.cs`: Uses stored proc `spf_employee_list_for_attendance` to list employees for a given attendance date.
- Alpha ERP `HR/MstInterface/`: AddEmployee, AddHolidays, AddLeaveConfig, AddLeaveDetails, Allowance, Departments, Designations, Divisions, Grades.

**Files:**
- Create: `backend/app/modules/hr/__init__.py`
- Create: `backend/app/modules/hr/models.py`

- [ ] **Step 1: Create HR models**

```python
# backend/app/modules/hr/__init__.py
```

```python
# backend/app/modules/hr/models.py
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
# Employee
# ---------------------------------------------------------------------------
class HrEmployee(Base, UUIDMixin, TimestampMixin):
    """
    Consolidated employee record.  Replaces New ERP Tbl_Account_Head (employee
    subset) + Alpha ERP HR/MstInterface/AddEmployee.
    """
    __tablename__ = "hr_employee"

    # ---- identity ----
    employee_code: Mapped[str | None] = mapped_column(String(50), unique=True)
    full_name: Mapped[str] = mapped_column(String(255), index=True)
    gender: Mapped[str | None] = mapped_column(String(20))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    profile_photo_path: Mapped[str | None] = mapped_column(String(500))

    # ---- contact ----
    mobile_official: Mapped[str | None] = mapped_column(String(20))
    mobile_personal: Mapped[str | None] = mapped_column(String(20))
    phone: Mapped[str | None] = mapped_column(String(20))
    email_official: Mapped[str | None] = mapped_column(String(255), unique=True)
    email_personal: Mapped[str | None] = mapped_column(String(255))

    # ---- address ----
    address_line1: Mapped[str | None] = mapped_column(String(500))
    address_line2: Mapped[str | None] = mapped_column(String(500))
    city_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("city.id"))
    state_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("state.id"))
    country_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("country.id"))
    pincode: Mapped[str | None] = mapped_column(String(10))

    # ---- job ----
    date_of_joining: Mapped[date | None] = mapped_column(Date)
    date_of_confirmation: Mapped[date | None] = mapped_column(Date)
    date_of_leaving: Mapped[date | None] = mapped_column(Date)
    employee_type: Mapped[str] = mapped_column(String(30), default="REGULAR")  # REGULAR, CONTRACT, DAILY_WAGE, INTERN
    employee_status: Mapped[str] = mapped_column(String(30), default="ACTIVE")  # ACTIVE, INACTIVE, TERMINATED, RESIGNED
    designation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    division_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    location_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    grade_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    # ---- statutory ----
    pan: Mapped[str | None] = mapped_column(String(20))
    tan: Mapped[str | None] = mapped_column(String(20))
    aadhar_no: Mapped[str | None] = mapped_column(String(20))
    uan: Mapped[str | None] = mapped_column(String(30))  # PF UAN
    esi_number: Mapped[str | None] = mapped_column(String(30))
    is_tds_applicable: Mapped[bool] = mapped_column(Boolean, default=False)
    tds_section: Mapped[str | None] = mapped_column(String(20))
    tds_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    # ---- bank ----
    bank_name: Mapped[str | None] = mapped_column(String(255))
    bank_account_number: Mapped[str | None] = mapped_column(String(50))
    bank_ifsc: Mapped[str | None] = mapped_column(String(20))
    bank_branch: Mapped[str | None] = mapped_column(String(255))

    # ---- biometric ----
    biometric_machine_id: Mapped[str | None] = mapped_column(String(50), index=True)

    # ---- hierarchy ----
    reporting_manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id")
    )
    reporting_manager_upper_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id")
    )
    leave_approver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id")
    )

    # ---- linked user account ----
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), unique=True
    )

    # ---- multi-company ----
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    # ---- aggregates (denormalised from payroll for quick display) ----
    ctc: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    net_pay: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    # ---- extra ----
    extra: Mapped[dict | None] = mapped_column(JSONB)  # catch-all for per-company custom fields

    # relationships
    salary_heads = relationship("HrEmployeeSalaryHead", back_populates="employee")
    attendance_records = relationship("HrAttendance", back_populates="employee")
    leave_requests = relationship("HrLeaveRequest", back_populates="employee")
    loans = relationship("HrLoan", back_populates="employee")


# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------
class HrAttendanceStatus(Base, UUIDMixin):
    """Lookup: Present, Absent, Half Day, Leave, Holiday, Weekly Off, etc."""
    __tablename__ = "hr_attendance_status"

    name: Mapped[str] = mapped_column(String(50), unique=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    color: Mapped[str | None] = mapped_column(String(7))  # hex for UI badge


class HrAttendance(Base, UUIDMixin, TimestampMixin):
    """
    Daily attendance record.  Replaces New ERP Tbl_Attendance.
    Biometric sync populates punch_in/punch_out; status derived or overridden.
    """
    __tablename__ = "hr_attendance"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id"), index=True
    )
    attendance_date: Mapped[date] = mapped_column(Date, index=True)
    punch_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    punch_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_attendance_status.id")
    )
    source: Mapped[str] = mapped_column(String(30), default="biometric")  # biometric, manual, sync
    remarks: Mapped[str | None] = mapped_column(Text)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    employee = relationship("HrEmployee", back_populates="attendance_records")
    status = relationship("HrAttendanceStatus")

    __table_args__ = (
        # One record per employee per day
        {"schema": None},
    )


# ---------------------------------------------------------------------------
# Leave management
# ---------------------------------------------------------------------------
class HrLeaveType(Base, UUIDMixin):
    """CL, SL, PL, EL, LWP, Comp Off, Maternity, Paternity, etc."""
    __tablename__ = "hr_leave_type"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=True)
    is_carry_forward: Mapped[bool] = mapped_column(Boolean, default=False)
    max_carry_forward_days: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class HrDesignationLeaveQuota(Base, UUIDMixin):
    """
    Leave entitlement per designation per leave type per year.
    Replaces New ERP Tbl_Designation_Wise_Leave.
    """
    __tablename__ = "hr_designation_leave_quota"

    designation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    leave_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_leave_type.id")
    )
    year: Mapped[int] = mapped_column(Integer)
    entitled_days: Mapped[int] = mapped_column(Integer)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id")
    )


class HrLeaveRequest(Base, UUIDMixin, TimestampMixin):
    """
    Leave request with 3-tier approval.
    Replaces New ERP Tbl_Leave_Request.  Approval handled by core approval engine.
    """
    __tablename__ = "hr_leave_request"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id"), index=True
    )
    leave_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_leave_type.id")
    )
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    total_days: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    document_path: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(30), default="pending")  # pending, approved, rejected, cancelled
    approval_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("approval_instance.id")
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    employee = relationship("HrEmployee", back_populates="leave_requests")
    leave_type = relationship("HrLeaveType")


class HrLeaveBalance(Base, UUIDMixin):
    """Running leave balance per employee per leave type per year."""
    __tablename__ = "hr_leave_balance"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id"), index=True
    )
    leave_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_leave_type.id")
    )
    year: Mapped[int] = mapped_column(Integer)
    entitled: Mapped[int] = mapped_column(Integer, default=0)
    taken: Mapped[int] = mapped_column(Integer, default=0)
    balance: Mapped[int] = mapped_column(Integer, default=0)
    carry_forward: Mapped[int] = mapped_column(Integer, default=0)


# ---------------------------------------------------------------------------
# Holiday
# ---------------------------------------------------------------------------
class HrHoliday(Base, UUIDMixin, TimestampMixin):
    """
    Company holidays.  Replaces Alpha ERP HR/MstInterface/AddHolidays +
    New ERP Panel/Holiday.
    """
    __tablename__ = "hr_holiday"

    name: Mapped[str] = mapped_column(String(255))
    holiday_date: Mapped[date] = mapped_column(Date, index=True)
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class HrWeeklyOff(Base, UUIDMixin):
    """Weekly off configuration per employee (e.g. Sunday, Alt Saturday)."""
    __tablename__ = "hr_weekly_off"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id"), index=True
    )
    day_of_week: Mapped[int] = mapped_column(Integer)  # 0=Monday ... 6=Sunday
    is_alternate: Mapped[bool] = mapped_column(Boolean, default=False)
    pattern: Mapped[str | None] = mapped_column(String(20))  # 'every', 'alternate_odd', 'alternate_even'


# ---------------------------------------------------------------------------
# Salary / Payroll
# ---------------------------------------------------------------------------
class HrSalaryHead(Base, UUIDMixin, TimestampMixin):
    """
    Salary component definition.  Replaces New ERP Tbl_Salary_Head.
    """
    __tablename__ = "hr_salary_head"

    name: Mapped[str] = mapped_column(String(255))
    code: Mapped[str | None] = mapped_column(String(30))
    transaction_type: Mapped[str] = mapped_column(String(10))  # Credit (earning) or Debit (deduction)
    is_statutory: Mapped[bool] = mapped_column(Boolean, default=False)  # PF, ESI, TDS, PT
    calculation_type: Mapped[str] = mapped_column(String(30), default="fixed")  # fixed, percent_of_basic, formula
    base_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    formula: Mapped[str | None] = mapped_column(Text)  # optional formula expression
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class HrEmployeeSalaryHead(Base, UUIDMixin, TimestampMixin):
    """
    Per-employee salary head amount (CTC breakdown).
    Replaces New ERP Tbl_Employee_Wise_Salary_Head.
    """
    __tablename__ = "hr_employee_salary_head"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id"), index=True
    )
    salary_head_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_salary_head.id")
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    final_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)

    employee = relationship("HrEmployee", back_populates="salary_heads")
    salary_head = relationship("HrSalaryHead")


class HrPayrollRun(Base, UUIDMixin, TimestampMixin):
    """Monthly payroll processing run header."""
    __tablename__ = "hr_payroll_run"

    month: Mapped[int] = mapped_column(Integer)  # 1-12
    year: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft, processing, completed, cancelled
    total_employees: Mapped[int] = mapped_column(Integer, default=0)
    total_gross: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    total_deductions: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    total_net: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    payslips = relationship("HrPayslip", back_populates="payroll_run")


class HrPayslip(Base, UUIDMixin, TimestampMixin):
    """
    Individual pay slip per employee per month.
    Line items stored as JSONB for flexibility (earnings[], deductions[]).
    """
    __tablename__ = "hr_payslip"

    payroll_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_payroll_run.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id"), index=True
    )
    month: Mapped[int] = mapped_column(Integer)
    year: Mapped[int] = mapped_column(Integer)
    days_worked: Mapped[int] = mapped_column(Integer, default=0)
    days_absent: Mapped[int] = mapped_column(Integer, default=0)
    days_leave: Mapped[int] = mapped_column(Integer, default=0)
    total_working_days: Mapped[int] = mapped_column(Integer, default=0)

    # line items as JSONB arrays
    # earnings: [{"head_id": "...", "head_name": "Basic", "amount": 25000}, ...]
    # deductions: [{"head_id": "...", "head_name": "PF", "amount": 1800}, ...]
    earnings: Mapped[list | None] = mapped_column(JSONB)
    deductions: Mapped[list | None] = mapped_column(JSONB)

    gross_pay: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total_deduction: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    net_pay: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    # statutory breakdown
    pf_employee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    pf_employer: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    esi_employee: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    esi_employer: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    tds: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    professional_tax: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    pdf_path: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft, finalized
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )

    payroll_run = relationship("HrPayrollRun", back_populates="payslips")
    employee = relationship("HrEmployee")


# ---------------------------------------------------------------------------
# Loan
# ---------------------------------------------------------------------------
class HrLoan(Base, UUIDMixin, TimestampMixin):
    """Employee loan with monthly EMI deduction from payroll."""
    __tablename__ = "hr_loan"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_employee.id"), index=True
    )
    loan_type: Mapped[str] = mapped_column(String(50))  # salary_advance, personal, housing
    principal_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    interest_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    tenure_months: Mapped[int] = mapped_column(Integer)
    emi_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    disbursed_date: Mapped[date | None] = mapped_column(Date)
    start_deduction_date: Mapped[date | None] = mapped_column(Date)
    total_repaid: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    outstanding: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="pending")  # pending, active, completed, cancelled
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    employee = relationship("HrEmployee", back_populates="loans")


class HrLoanRepayment(Base, UUIDMixin, TimestampMixin):
    """Monthly loan repayment record, linked to payslip."""
    __tablename__ = "hr_loan_repayment"

    loan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_loan.id"), index=True
    )
    payslip_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hr_payslip.id")
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    repayment_date: Mapped[date] = mapped_column(Date)
    month: Mapped[int] = mapped_column(Integer)
    year: Mapped[int] = mapped_column(Integer)
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/hr/__init__.py backend/app/modules/hr/models.py
git commit -m "feat(hr): add HR & Payroll SQLAlchemy models (Module 9)"
```

---

## Task 2: Module 9 - HR Schemas + Routes + Services

**Files:**
- Create: `backend/app/modules/hr/schemas.py`
- Create: `backend/app/modules/hr/router.py`
- Create: `backend/app/modules/hr/services.py`
- Create: `backend/app/modules/hr/api.py`

- [ ] **Step 1: Create HR Pydantic schemas**

```python
# backend/app/modules/hr/schemas.py
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


# --- Employee ---
class EmployeeCreate(BaseModel):
    employee_code: Optional[str] = None
    full_name: str = Field(..., max_length=255)
    gender: Optional[str] = None
    date_of_birth: Optional[date] = None
    mobile_official: Optional[str] = None
    mobile_personal: Optional[str] = None
    email_official: Optional[str] = None
    email_personal: Optional[str] = None
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    city_id: Optional[uuid.UUID] = None
    state_id: Optional[uuid.UUID] = None
    country_id: Optional[uuid.UUID] = None
    pincode: Optional[str] = None
    date_of_joining: Optional[date] = None
    date_of_confirmation: Optional[date] = None
    employee_type: str = "REGULAR"
    employee_status: str = "ACTIVE"
    designation_id: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    division_id: Optional[uuid.UUID] = None
    location_id: Optional[uuid.UUID] = None
    pan: Optional[str] = None
    aadhar_no: Optional[str] = None
    uan: Optional[str] = None
    esi_number: Optional[str] = None
    is_tds_applicable: bool = False
    tds_section: Optional[str] = None
    tds_rate: Optional[Decimal] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_ifsc: Optional[str] = None
    biometric_machine_id: Optional[str] = None
    reporting_manager_id: Optional[uuid.UUID] = None
    reporting_manager_upper_id: Optional[uuid.UUID] = None
    leave_approver_id: Optional[uuid.UUID] = None


class EmployeeUpdate(EmployeeCreate):
    full_name: Optional[str] = None  # type: ignore[assignment]


class EmployeeResponse(BaseModel):
    id: uuid.UUID
    employee_code: Optional[str]
    full_name: str
    gender: Optional[str]
    date_of_birth: Optional[date]
    email_official: Optional[str]
    mobile_official: Optional[str]
    employee_type: str
    employee_status: str
    date_of_joining: Optional[date]
    biometric_machine_id: Optional[str]
    ctc: Optional[Decimal]
    net_pay: Optional[Decimal]
    org_node_id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


# --- Attendance ---
class AttendanceSyncRequest(BaseModel):
    """Biometric sync payload: array of punch records."""
    records: list[dict]  # [{"machine_id": "123", "punch_time": "2026-04-08T09:00:00", "direction": "IN"}, ...]


class AttendanceResponse(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    attendance_date: date
    punch_in: Optional[datetime]
    punch_out: Optional[datetime]
    status_id: Optional[uuid.UUID]
    source: str
    remarks: Optional[str]

    class Config:
        from_attributes = True


# --- Leave ---
class LeaveRequestCreate(BaseModel):
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    total_days: int
    reason: Optional[str] = None


class LeaveRequestResponse(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    leave_type_id: uuid.UUID
    start_date: date
    end_date: date
    total_days: int
    reason: Optional[str]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


# --- Payroll ---
class PayrollRunCreate(BaseModel):
    month: int = Field(..., ge=1, le=12)
    year: int = Field(..., ge=2020)


class PayslipResponse(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    month: int
    year: int
    days_worked: int
    gross_pay: Decimal
    total_deduction: Decimal
    net_pay: Decimal
    status: str

    class Config:
        from_attributes = True


# --- Salary Head ---
class SalaryHeadCreate(BaseModel):
    name: str = Field(..., max_length=255)
    code: Optional[str] = None
    transaction_type: str  # Credit or Debit
    is_statutory: bool = False
    calculation_type: str = "fixed"
    base_percent: Optional[Decimal] = None


class EmployeeSalaryHeadAssign(BaseModel):
    salary_head_id: uuid.UUID
    amount: Decimal
    effective_from: Optional[date] = None
```

- [ ] **Step 2: Create HR services**

```python
# backend/app/modules/hr/services.py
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
   - Apply statutory: PF (12% of basic, capped at 15000), ESI (0.75% employee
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
```

- [ ] **Step 3: Create HR router**

```python
# backend/app/modules/hr/router.py
from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.modules.hr import schemas, services
from app.modules.hr.models import (
    HrAttendance, HrEmployee, HrLeaveRequest, HrPayrollRun, HrPayslip,
    HrSalaryHead, HrEmployeeSalaryHead, HrHoliday, HrLoan,
)

router = APIRouter(prefix="/api/hr", tags=["HR & Payroll"])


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
    if employee_id:
        query = query.where(HrLeaveRequest.employee_id == employee_id)
    if status:
        query = query.where(HrLeaveRequest.status == status)
    query = query.order_by(HrLeaveRequest.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)
    return list(result.all())


# ---- Payroll ----
@router.post("/payroll/run", response_model=schemas.PayslipResponse)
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
```

- [ ] **Step 4: Create HR public API**

```python
# backend/app/modules/hr/api.py
"""Public interface for other modules to import HR data."""
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.hr.models import HrEmployee


async def get_employee_by_user_id(db: AsyncSession, user_id: UUID) -> HrEmployee | None:
    return await db.scalar(select(HrEmployee).where(HrEmployee.user_id == user_id))


async def get_employee(db: AsyncSession, employee_id: UUID) -> HrEmployee | None:
    return await db.get(HrEmployee, employee_id)


async def get_employees_by_org(db: AsyncSession, org_node_id: UUID) -> list[HrEmployee]:
    result = await db.scalars(
        select(HrEmployee).where(
            HrEmployee.org_node_id == org_node_id,
            HrEmployee.employee_status == "ACTIVE",
        )
    )
    return list(result.all())
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/hr/
git commit -m "feat(hr): add HR schemas, router, services, and public API"
```

---

## Task 3: Module 10 - Finance & Budgets Models

**Source systems studied:**
- New ERP `Panel/BudgetRecords.aspx.cs`: Budget data from stored procs `sp_budget_detail` (admin) and `sp_budget_detail_user_wise` (non-admin, filtered by user GUID). Month-wise detail via `sp_budget_detail_month_wise`. Nested GridView pattern shows budget header + monthly breakdown.
- New ERP `Panel/BudgetAuthoritySet.aspx.cs`: Budget authority assignment per division/department.
- New ERP `Panel/ExpensesRequestForm.aspx.cs`: Expense request with OCR for receipts (uses Mistral API), PDF generation via DinkToPdf, multi-line item ViewState table, date fields for start/end, leave type link.
- New ERP `Panel/ExpensesAccountApproval.aspx.cs`, `ExpensesVerifyApprovalForm.aspx.cs`, `ExpensesAuthorityApprovalForm.aspx.cs`: Multi-stage expense approval chain (request -> verification -> authority approval -> account approval).
- New ERP `ApiCollection.cs`: `AccountGroupHead`, `AccountHead` with party details, credit limit, credit days, TDS fields.
- Tally Bridge: P&L, trial balance, cost centre analysis, outstanding receivables/payables via read endpoints.

**Files:**
- Create: `backend/app/modules/finance/__init__.py`
- Create: `backend/app/modules/finance/models.py`

- [ ] **Step 1: Create Finance models**

```python
# backend/app/modules/finance/__init__.py
```

```python
# backend/app/modules/finance/models.py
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
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/modules/finance/
git commit -m "feat(finance): add Finance & Budget SQLAlchemy models (Module 10)"
```

---

## Task 4: Module 10 - Finance Schemas + Routes + Services

**Files:**
- Create: `backend/app/modules/finance/schemas.py`
- Create: `backend/app/modules/finance/router.py`
- Create: `backend/app/modules/finance/services.py`
- Create: `backend/app/modules/finance/api.py`

- [ ] **Step 1: Create Finance schemas**

```python
# backend/app/modules/finance/schemas.py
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
    request_number: Optional[str]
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
```

- [ ] **Step 2: Create Finance services**

```python
# backend/app/modules/finance/services.py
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

from app.core.tally_client import tally_client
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
    data = await tally_client.get_profit_and_loss(tally_company)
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
    if outstanding_type == "receivable":
        data = await tally_client.get_outstanding_receivables(tally_company)
    else:
        data = await tally_client.get_outstanding_payables(tally_company)
    snapshot = FinTallySnapshot(
        tally_company=tally_company,
        snapshot_type=f"outstanding_{outstanding_type}",
        data=data,
        org_node_id=org_node_id,
    )
    db.add(snapshot)
    await db.flush()
    return data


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
```

- [ ] **Step 3: Create Finance router**

```python
# backend/app/modules/finance/router.py
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.modules.finance import schemas, services
from app.modules.finance.models import FinBudget, FinExpenseRequest, FinTallySnapshot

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
):
    query = select(FinBudget).where(FinBudget.org_node_id == user.current_company_id)
    if financial_year:
        query = query.where(FinBudget.financial_year == financial_year)
    if status:
        query = query.where(FinBudget.status == status)
    result = await db.scalars(query)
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
):
    query = select(FinExpenseRequest).where(FinExpenseRequest.org_node_id == user.current_company_id)
    if status:
        query = query.where(FinExpenseRequest.status == status)
    query = query.order_by(FinExpenseRequest.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)
    return list(result.all())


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
```

- [ ] **Step 4: Create Finance public API**

```python
# backend/app/modules/finance/api.py
"""Public interface for Finance module."""
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.finance.models import FinBudget, FinTallySnapshot


async def get_budget(db: AsyncSession, budget_id: UUID) -> FinBudget | None:
    return await db.get(FinBudget, budget_id)


async def get_latest_tally_snapshot(
    db: AsyncSession, org_node_id: UUID, snapshot_type: str
) -> FinTallySnapshot | None:
    return await db.scalar(
        select(FinTallySnapshot)
        .where(
            FinTallySnapshot.org_node_id == org_node_id,
            FinTallySnapshot.snapshot_type == snapshot_type,
        )
        .order_by(FinTallySnapshot.fetched_at.desc())
        .limit(1)
    )
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/finance/
git commit -m "feat(finance): add Finance schemas, router, services, Tally integration"
```

---

## Task 5: Module 11 - Reporting & BI Models + Text-to-SQL

**Source systems studied:**
- New ERP `Claude/TextToQuery.aspx.cs`: Working Text-to-SQL prototype.  Flow: connect to any SQL Server DB -> load tables/views -> select table -> load columns (including PK info) -> user types natural language query -> sends to Claude API with schema + system prompt restricting to SELECT-only T-SQL -> strips markdown fences -> user can edit generated SQL -> execute with 30s timeout + destructive keyword blocking (INSERT/UPDATE/DELETE/DROP/TRUNCATE/ALTER/CREATE/EXEC).  System prompt enforces: square-bracket quoting, TOP N (not LIMIT), LIKE for text search, IS NULL checks, no DDL/DML.  Uses claude-haiku-4-5 model.
- For ARECHS port: PostgreSQL instead of SQL Server, so prompt adapts to PG syntax ($-quoting, LIMIT/OFFSET, double-quote identifiers).  Schema introspection uses SQLAlchemy metadata reflection.  Safety: read-only DB user or explicit allowlisting of tables.

**Files:**
- Create: `backend/app/modules/reporting/__init__.py`
- Create: `backend/app/modules/reporting/models.py`
- Create: `backend/app/modules/reporting/text_to_sql.py`

- [ ] **Step 1: Create Reporting models**

```python
# backend/app/modules/reporting/__init__.py
```

```python
# backend/app/modules/reporting/models.py
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class RptSavedReport(Base, UUIDMixin, TimestampMixin):
    """User-saved report definition (custom queries, filters, columns)."""
    __tablename__ = "rpt_saved_report"

    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    report_type: Mapped[str] = mapped_column(String(50))  # table, chart, summary, text_to_sql
    module: Mapped[str | None] = mapped_column(String(50))  # which module data comes from
    config: Mapped[dict] = mapped_column(JSONB)  # columns, filters, sort, group_by, chart_type
    sql_query: Mapped[str | None] = mapped_column(Text)  # for text_to_sql type
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)  # shared with all users
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class RptScheduledReport(Base, UUIDMixin, TimestampMixin):
    """Scheduled report: runs on cron, generates PDF, emails to recipients."""
    __tablename__ = "rpt_scheduled_report"

    saved_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rpt_saved_report.id"), index=True
    )
    schedule_cron: Mapped[str] = mapped_column(String(100))  # cron expression: "0 8 * * 1" (Mon 8am)
    recipients: Mapped[list] = mapped_column(JSONB)  # ["email1@rmc.in", "email2@rmc.in"]
    format: Mapped[str] = mapped_column(String(10), default="pdf")  # pdf, xlsx, csv
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_status: Mapped[str | None] = mapped_column(String(30))  # success, failed
    last_run_pdf_path: Mapped[str | None] = mapped_column(String(500))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class RptDashboardConfig(Base, UUIDMixin, TimestampMixin):
    """Per-user dashboard widget layout configuration."""
    __tablename__ = "rpt_dashboard_config"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), unique=True
    )
    widgets: Mapped[list] = mapped_column(JSONB)
    # widgets: [{"type": "kpi", "module": "sales", "metric": "revenue_mtd", "position": {"x": 0, "y": 0, "w": 3, "h": 2}}, ...]
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )


class RptTextToSqlLog(Base, UUIDMixin, TimestampMixin):
    """Audit log for Text-to-SQL queries."""
    __tablename__ = "rpt_text_to_sql_log"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    natural_language_query: Mapped[str] = mapped_column(Text)
    generated_sql: Mapped[str | None] = mapped_column(Text)
    was_executed: Mapped[bool] = mapped_column(Boolean, default=False)
    row_count: Mapped[int | None] = mapped_column(Integer)
    execution_time_ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
```

- [ ] **Step 2: Create Text-to-SQL engine**

```python
# backend/app/modules/reporting/text_to_sql.py
"""
Text-to-SQL engine.  Ported from New ERP Claude/TextToQuery.aspx.cs.

Original C# implementation:
- Connects to SQL Server, loads INFORMATION_SCHEMA for tables + columns + PKs.
- Sends schema + user question to Claude API with system prompt restricting to SELECT-only.
- Strips markdown fences, blocks destructive keywords.
- Executes on user confirmation.

Python port differences:
- PostgreSQL (not SQL Server), so prompt uses PG syntax (LIMIT/OFFSET, double-quote identifiers).
- Schema introspection via SQLAlchemy inspect() instead of INFORMATION_SCHEMA.
- Supports both Claude API (Anthropic) and OpenAI API (configurable).
- Safety: read-only connection or explicit table allowlist.
- Added: query result caching, audit logging.
"""
import re
import time
from typing import Optional

import httpx
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings


# Blocked keywords (matches original C# implementation)
BLOCKED_KEYWORDS = {
    "INSERT ", "UPDATE ", "DELETE ", "DROP ", "TRUNCATE ",
    "ALTER ", "CREATE ", "EXEC ", "EXECUTE ", "GRANT ", "REVOKE ",
}

# Tables exposed to Text-to-SQL (allowlist for safety)
# Add more as modules are built.  Never include user/auth tables.
ALLOWED_TABLE_PREFIXES = [
    "hr_", "fin_", "ops_", "prod_", "proc_", "trade_",
    "qc_", "inv_", "sales_", "out_", "adm_", "doc_",
]

SYSTEM_PROMPT = """You are a precise PostgreSQL query generator.

Rules:
1. Generate ONLY valid PostgreSQL SELECT statements. No DDL, no DML (no INSERT/UPDATE/DELETE/DROP/TRUNCATE).
2. Return ONLY the SQL query. No explanation, no markdown fences, no commentary.
3. Use double-quote quoting for table and column names: "table_name"."column_name".
4. Use LIMIT N for row limiting.
5. Use ILIKE '%value%' for case-insensitive partial text matches.
6. For NULL checks use IS NULL / IS NOT NULL.
7. Format numbers with appropriate comparison operators (>, <, >=, <=, =).
8. If the request is ambiguous, generate the most reasonable query.
9. Never generate queries that modify data.
10. Always include an ORDER BY clause for deterministic results.
11. Default to LIMIT 100 if no row limit is specified."""


async def get_table_schema(db: AsyncSession, table_name: str) -> str:
    """Build schema description for AI prompt, matching the C# implementation's format."""
    # Verify table is in allowlist
    if not any(table_name.startswith(prefix) for prefix in ALLOWED_TABLE_PREFIXES):
        raise ValueError(f"Table '{table_name}' is not in the allowed list")

    insp = inspect(db.get_bind())
    columns = await db.run_sync(lambda sync_session: inspect(sync_session.get_bind()).get_columns(table_name))
    pk_cols = await db.run_sync(lambda sync_session: inspect(sync_session.get_bind()).get_pk_constraint(table_name))

    pk_names = set(pk_cols.get("constrained_columns", []))

    lines = [f"Table: {table_name}", "Columns:"]
    for col in columns:
        pk_marker = " [PRIMARY KEY]" if col["name"] in pk_names else ""
        lines.append(f"  - {col['name']} ({col['type']}){pk_marker}")

    return "\n".join(lines)


async def get_available_tables(db: AsyncSession) -> list[str]:
    """Return list of tables the Text-to-SQL engine can query."""
    all_tables = await db.run_sync(lambda sync_session: inspect(sync_session.get_bind()).get_table_names())
    return [t for t in all_tables if any(t.startswith(p) for p in ALLOWED_TABLE_PREFIXES)]


async def generate_sql(
    natural_language_query: str,
    schema_info: str,
    table_name: str,
    api_key: Optional[str] = None,
) -> str:
    """
    Call Claude API to generate SQL from natural language.
    Mirrors the C# CallClaudeAPI method.
    """
    key = api_key or getattr(settings, "ANTHROPIC_API_KEY", "")
    if not key:
        raise ValueError("ANTHROPIC_API_KEY not configured")

    user_message = f"""Schema:
{schema_info}

Request: {natural_language_query}

Generate the PostgreSQL SELECT query for table "{table_name}"."""

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-haiku-4-5-20251001",
                "max_tokens": 1024,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_message}],
            },
        )
        response.raise_for_status()
        data = response.json()
        raw_sql = data["content"][0]["text"]

    return clean_sql(raw_sql)


def clean_sql(raw: str) -> str:
    """Strip markdown fences if the model adds them.  Mirrors C# CleanSQL."""
    raw = raw.strip()
    if raw.startswith("```"):
        first_newline = raw.index("\n") if "\n" in raw else len(raw)
        last_fence = raw.rfind("```")
        if last_fence > first_newline:
            raw = raw[first_newline + 1:last_fence].strip()
    return raw


def validate_sql_safety(sql: str) -> Optional[str]:
    """Check for destructive keywords.  Returns error message or None if safe."""
    sql_upper = sql.upper()
    for keyword in BLOCKED_KEYWORDS:
        if keyword in sql_upper:
            return f"Blocked: '{keyword.strip()}' statements are not permitted. Only SELECT queries are allowed."
    return None


async def execute_query(
    db: AsyncSession, sql: str, timeout_seconds: int = 30
) -> dict:
    """Execute validated SQL and return results as list of dicts."""
    error = validate_sql_safety(sql)
    if error:
        raise ValueError(error)

    start = time.monotonic()
    result = await db.execute(text(sql))
    elapsed_ms = int((time.monotonic() - start) * 1000)

    rows = result.fetchall()
    columns = list(result.keys())

    return {
        "columns": columns,
        "rows": [dict(zip(columns, row)) for row in rows],
        "row_count": len(rows),
        "execution_time_ms": elapsed_ms,
    }
```

- [ ] **Step 3: Create Reporting router + services + api**

```python
# backend/app/modules/reporting/services.py
"""
Reporting business logic.

Combines ERP metrics (from direct queries across all modules) with
Tally metrics (from finance.api cached snapshots) into a unified
dashboard payload for frontend widgets.
"""
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.reporting.models import RptSavedReport, RptScheduledReport, RptDashboardConfig


async def get_user_dashboard(db: AsyncSession, user_id: UUID) -> RptDashboardConfig | None:
    return await db.scalar(
        select(RptDashboardConfig).where(RptDashboardConfig.user_id == user_id)
    )


async def get_public_reports(db: AsyncSession, org_node_id: UUID) -> list[RptSavedReport]:
    result = await db.scalars(
        select(RptSavedReport).where(
            RptSavedReport.org_node_id == org_node_id,
            RptSavedReport.is_public.is_(True),
        )
    )
    return list(result.all())


async def get_dashboard_data(db: AsyncSession, org_node_id: UUID) -> dict:
    """
    Build the unified dashboard payload combining:
    1. ERP metrics (total DAs this month, batches produced, open indents, etc.) via direct queries
    2. Tally metrics (revenue, outstanding, stock value) via finance.api
    Returns a combined dict for frontend dashboard widgets.

    Cross-module call: Reporting -> finance.api.get_latest_tally_snapshot()
    """
    now = datetime.utcnow()
    first_of_month = date(now.year, now.month, 1)

    # ---- 1. ERP Metrics ----
    erp_metrics = {}

    # HR: active employee count
    from app.modules.hr.models import HrEmployee
    emp_count = await db.scalar(
        select(func.count()).where(
            HrEmployee.org_node_id == org_node_id,
            HrEmployee.employee_status == "ACTIVE",
        )
    )
    erp_metrics["active_employees"] = emp_count or 0

    # HR: pending leave requests this month
    from app.modules.hr.models import HrLeaveRequest
    pending_leaves = await db.scalar(
        select(func.count()).where(
            HrLeaveRequest.org_node_id == org_node_id,
            HrLeaveRequest.status == "pending",
            HrLeaveRequest.created_at >= first_of_month,
        )
    )
    erp_metrics["pending_leave_requests"] = pending_leaves or 0

    # Finance: expense requests this month
    from app.modules.finance.models import FinExpenseRequest
    expense_count = await db.scalar(
        select(func.count()).where(
            FinExpenseRequest.org_node_id == org_node_id,
            FinExpenseRequest.created_at >= first_of_month,
        )
    )
    erp_metrics["expense_requests_this_month"] = expense_count or 0

    # Finance: total expense amount this month
    expense_total = await db.scalar(
        select(func.sum(FinExpenseRequest.total_amount)).where(
            FinExpenseRequest.org_node_id == org_node_id,
            FinExpenseRequest.created_at >= first_of_month,
            FinExpenseRequest.status == "approved",
        )
    )
    erp_metrics["approved_expenses_amount"] = float(expense_total or 0)

    # Admin: open tasks
    from app.modules.admin.models import AdmTask
    open_tasks = await db.scalar(
        select(func.count()).where(
            AdmTask.org_node_id == org_node_id,
            AdmTask.status.in_(["open", "in_progress"]),
        )
    )
    erp_metrics["open_tasks"] = open_tasks or 0

    # Documents: total files
    from app.modules.docstore.models import DocFile
    doc_count = await db.scalar(
        select(func.count()).where(
            DocFile.org_node_id == org_node_id,
            DocFile.is_deleted.is_(False),
        )
    )
    erp_metrics["total_documents"] = doc_count or 0

    # ---- 2. Tally Metrics (via finance.api cross-module call) ----
    tally_metrics = {}
    from app.modules.finance import api as finance_api

    pl_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "pl")
    if pl_snapshot and pl_snapshot.data:
        tally_metrics["revenue"] = pl_snapshot.data.get("total_income", 0)
        tally_metrics["net_profit"] = pl_snapshot.data.get("net_profit", 0)
        tally_metrics["pl_fetched_at"] = pl_snapshot.fetched_at.isoformat() if pl_snapshot.fetched_at else None

    recv_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "outstanding_receivable")
    if recv_snapshot and recv_snapshot.data:
        tally_metrics["outstanding_receivables"] = recv_snapshot.data.get("total", 0)

    pay_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "outstanding_payable")
    if pay_snapshot and pay_snapshot.data:
        tally_metrics["outstanding_payables"] = pay_snapshot.data.get("total", 0)

    stock_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "stock_summary")
    if stock_snapshot and stock_snapshot.data:
        tally_metrics["stock_value"] = stock_snapshot.data.get("total_value", 0)

    # ---- 3. Combined payload ----
    return {
        "erp": erp_metrics,
        "tally": tally_metrics,
        "generated_at": datetime.utcnow().isoformat(),
        "org_node_id": str(org_node_id),
    }
```

```python
# backend/app/modules/reporting/router.py
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.modules.reporting.models import RptSavedReport, RptTextToSqlLog
from app.modules.reporting import text_to_sql, services

router = APIRouter(prefix="/api/reporting", tags=["Reporting & BI"])


@router.get("/tables")
async def list_queryable_tables(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    tables = await text_to_sql.get_available_tables(db)
    return {"tables": tables}


@router.get("/tables/{table_name}/schema")
async def get_table_schema(
    table_name: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    schema = await text_to_sql.get_table_schema(db, table_name)
    return {"schema": schema}


@router.post("/text-to-sql/generate")
async def generate_sql_from_text(
    table_name: str,
    query: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "create")),
):
    schema = await text_to_sql.get_table_schema(db, table_name)
    sql = await text_to_sql.generate_sql(query, schema, table_name)

    log = RptTextToSqlLog(
        user_id=user.id,
        natural_language_query=query,
        generated_sql=sql,
        org_node_id=user.current_company_id,
    )
    db.add(log)
    await db.commit()
    return {"sql": sql, "log_id": str(log.id)}


@router.post("/text-to-sql/execute")
async def execute_text_to_sql(
    sql: str,
    log_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "create")),
):
    result = await text_to_sql.execute_query(db, sql)

    if log_id:
        log = await db.get(RptTextToSqlLog, log_id)
        if log:
            log.was_executed = True
            log.row_count = result["row_count"]
            log.execution_time_ms = result["execution_time_ms"]

    await db.commit()
    return result


@router.get("/reports")
async def list_saved_reports(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    own = await db.scalars(
        select(RptSavedReport).where(RptSavedReport.owner_id == user.id)
    )
    public = await services.get_public_reports(db, user.current_company_id)
    return {"own": list(own.all()), "public": public}


@router.get("/dashboard/data")
async def get_dashboard_data(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    """
    Unified dashboard combining ERP metrics + Tally metrics.
    Cross-module call: Reporting -> finance.api.get_latest_tally_snapshot()
    """
    return await services.get_dashboard_data(db, user.current_company_id)


@router.get("/dashboard/config")
async def get_dashboard_config(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    config = await services.get_user_dashboard(db, user.id)
    if not config:
        return {"widgets": []}
    return {"widgets": config.widgets}
```

```python
# backend/app/modules/reporting/api.py
"""Public interface for Reporting module."""
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.reporting.models import RptSavedReport


async def get_report(db: AsyncSession, report_id: UUID) -> RptSavedReport | None:
    return await db.get(RptSavedReport, report_id)
```

- [ ] **Step 4: Create scheduled report background job**

```python
# backend/app/modules/reporting/scheduler.py
"""
Background task that runs scheduled reports on their cron schedule.

Same pattern as Phase 3's outreach background tasks (FastAPI lifespan + asyncio).
Uses `croniter` library for cron expression parsing.

Flow:
1. Every 60 seconds, query rpt_scheduled_report WHERE is_active=True.
2. For each, parse schedule_cron, check if due (compare against last_run_at).
3. If due: execute the saved report's query, generate PDF/XLSX, email to recipients.
4. Update last_run_at and last_run_status.
"""
import asyncio
import io
import logging
from datetime import datetime, timezone

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import async_session
from app.modules.reporting.models import RptSavedReport, RptScheduledReport
from app.modules.reporting import text_to_sql

logger = logging.getLogger(__name__)

# Flag for graceful shutdown
_stop_event = asyncio.Event()


def _is_due(schedule: RptScheduledReport, now: datetime) -> bool:
    """Check if a scheduled report is due to run based on its cron expression."""
    cron = croniter(schedule.schedule_cron, schedule.last_run_at or datetime(2000, 1, 1, tzinfo=timezone.utc))
    next_run = cron.get_next(datetime)
    # Ensure next_run is timezone-aware for comparison
    if next_run.tzinfo is None:
        next_run = next_run.replace(tzinfo=timezone.utc)
    return now >= next_run


async def _execute_report(db: AsyncSession, schedule: RptScheduledReport) -> bytes | None:
    """Execute a saved report's query and generate output in the requested format."""
    report = await db.get(RptSavedReport, schedule.saved_report_id)
    if not report:
        logger.warning("Saved report %s not found for schedule %s", schedule.saved_report_id, schedule.id)
        return None

    # Execute the query
    sql = report.sql_query
    if not sql and report.config:
        sql = report.config.get("sql_query")
    if not sql:
        logger.warning("No SQL query found for report %s", report.id)
        return None

    try:
        result = await text_to_sql.execute_query(db, sql, timeout_seconds=60)
    except Exception as exc:
        logger.error("Query execution failed for report %s: %s", report.id, exc)
        return None

    # Generate output based on format
    if schedule.format == "xlsx":
        return _generate_xlsx(result, report.name)
    elif schedule.format == "csv":
        return _generate_csv(result)
    else:
        return _generate_pdf(result, report.name)


def _generate_pdf(result: dict, title: str) -> bytes:
    """Generate a PDF from query results using reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(title, styles["Heading1"]))
    elements.append(Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", styles["Normal"]))
    elements.append(Spacer(1, 5 * mm))

    columns = result.get("columns", [])
    rows = result.get("rows", [])

    if columns and rows:
        table_data = [columns]
        for row in rows[:500]:  # Cap at 500 rows for PDF
            table_data.append([str(row.get(c, "")) for c in columns])

        t = Table(table_data)
        t.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.4, 0.6)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)]),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        elements.append(t)
    else:
        elements.append(Paragraph("No data returned.", styles["Normal"]))

    elements.append(Spacer(1, 5 * mm))
    elements.append(Paragraph(f"Total rows: {result.get('row_count', 0)}", styles["Normal"]))

    doc.build(elements)
    pdf_bytes = buf.getvalue()
    buf.close()
    return pdf_bytes


def _generate_xlsx(result: dict, title: str) -> bytes:
    """Generate an XLSX from query results using openpyxl."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]  # Excel sheet name limit

    columns = result.get("columns", [])
    rows = result.get("rows", [])

    if columns:
        ws.append(columns)
        for row in rows:
            ws.append([row.get(c, "") for c in columns])

    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()
    buf.close()
    return xlsx_bytes


def _generate_csv(result: dict) -> bytes:
    """Generate a CSV from query results."""
    import csv

    buf = io.StringIO()
    columns = result.get("columns", [])
    rows = result.get("rows", [])

    writer = csv.DictWriter(buf, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in columns})

    return buf.getvalue().encode("utf-8")


async def _email_report(recipients: list[str], report_name: str, file_bytes: bytes, fmt: str) -> None:
    """Email the generated report to recipients."""
    from app.core.services.notification_service import send_email

    ext = {"pdf": "pdf", "xlsx": "xlsx", "csv": "csv"}.get(fmt, "pdf")
    filename = f"{report_name}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.{ext}"
    mime = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv"}.get(fmt, "application/pdf")

    for recipient in recipients:
        try:
            await send_email(
                to=recipient,
                subject=f"Scheduled Report: {report_name}",
                body=f"Please find attached the scheduled report '{report_name}' generated on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}.",
                attachment_bytes=file_bytes,
                attachment_filename=filename,
                attachment_mime=mime,
            )
        except Exception:
            logger.exception("Failed to email report to %s", recipient)


async def scheduled_report_runner():
    """
    Background loop: every 60 seconds, check for due scheduled reports and execute them.
    Same pattern as Phase 3's reply_poller / sequence_executor.
    """
    while not _stop_event.is_set():
        try:
            now = datetime.now(timezone.utc)
            async with async_session() as db:
                schedules = (await db.scalars(
                    select(RptScheduledReport).where(RptScheduledReport.is_active.is_(True))
                )).all()

                for schedule in schedules:
                    if not _is_due(schedule, now):
                        continue

                    logger.info("Running scheduled report %s", schedule.id)
                    try:
                        file_bytes = await _execute_report(db, schedule)
                        if file_bytes:
                            # Save to filesystem
                            from pathlib import Path
                            import os
                            output_dir = Path(os.getenv("UPLOAD_DIR", "/app/uploads")) / "reports" / str(schedule.org_node_id)
                            output_dir.mkdir(parents=True, exist_ok=True)
                            ext = {"pdf": "pdf", "xlsx": "xlsx", "csv": "csv"}.get(schedule.format, "pdf")
                            output_path = output_dir / f"report_{schedule.id}_{now.strftime('%Y%m%d_%H%M%S')}.{ext}"
                            output_path.write_bytes(file_bytes)

                            schedule.last_run_at = now
                            schedule.last_run_status = "success"
                            schedule.last_run_pdf_path = str(output_path)

                            # Email to recipients
                            report = await db.get(RptSavedReport, schedule.saved_report_id)
                            report_name = report.name if report else "Report"
                            recipients = schedule.recipients or []
                            if recipients:
                                await _email_report(recipients, report_name, file_bytes, schedule.format)

                            logger.info("Scheduled report %s completed successfully", schedule.id)
                        else:
                            schedule.last_run_at = now
                            schedule.last_run_status = "failed"
                            logger.warning("Scheduled report %s produced no output", schedule.id)

                    except Exception:
                        logger.exception("Scheduled report %s failed", schedule.id)
                        schedule.last_run_at = now
                        schedule.last_run_status = "failed"

                await db.commit()

        except Exception:
            logger.exception("Scheduled report runner error")

        await asyncio.sleep(60)  # Check every 60 seconds


async def start_report_scheduler():
    """Start the report scheduler background task. Called from FastAPI lifespan."""
    asyncio.create_task(scheduled_report_runner())
    logger.info("Report scheduler background task started")


async def stop_report_scheduler():
    """Stop the report scheduler background task. Called from FastAPI lifespan."""
    _stop_event.set()
    logger.info("Report scheduler background task stopped")
```

- [ ] **Step 5: Wire report scheduler into FastAPI lifespan**

Update `backend/app/main.py` lifespan to include the report scheduler alongside Phase 3's outreach background tasks:

```python
# In backend/app/main.py, update the lifespan:
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    # Phase 3: outreach background tasks
    from app.modules.outreach.background import start_background_tasks, stop_background_tasks
    await start_background_tasks()

    # Phase 4: scheduled report runner
    from app.modules.reporting.scheduler import start_report_scheduler, stop_report_scheduler
    await start_report_scheduler()

    yield

    await stop_report_scheduler()
    await stop_background_tasks()

app = FastAPI(title="ARECHS", version="0.1.0", lifespan=lifespan)
```

- [ ] **Step 6: Commit**

```bash
git add backend/app/modules/reporting/
git commit -m "feat(reporting): add Reporting & BI models, Text-to-SQL engine, routes, scheduled report background job"
```

---

## Task 6: Module 12 - Admin & Platform (Full) Models

**Source systems studied:**
- Old ERP `admin/` directory: 13+ master entity types with bulk upload support.  Entities and their upload files:
  - **Customer**: `cust_addnew.asp`, `cust_upload_inprocess.asp` - validates CUSTOMER_NAME (required), REGION (must exist in RMCPL_REGION_MASTER), DISTRICT, and inserts into RMCPL_CUSTOMER_MASTER + RMCPL_CUSTOMER_DIV.
  - **Employee**: `employee_upload_inprocess.asp` - validates emp_name, add1, city, country (all required), doj (must be valid date), and inserts into RMCPL_EMP_MASTER + RMCPL_EMP_AREA.
  - **Agent**: `agent_addnew.asp`, `agent_list.asp` - agent CRUD.
  - **Dealer**: `dealer_addnew.asp`, `dealer_list.asp` - dealer CRUD.
  - **Region**: `region_addnew.asp`, `region_upload_inprocess.asp` - region master.
  - **Area**: `area_addnew.asp`, `area_upload_inprocess.asp` - area master.
  - **Designation**: `desg_addnew.asp`, `desg_upload_inprocess.asp` - designation master.
  - **Division**: `division_list.asp`, `division_upload_inprocess.asp` - division master.
  - **Industry**: `Industry_addnew.asp`, `industry_list.asp` - industry master.
  - **Invoice**: `invoice_addnew.asp`, `INVOICE_upload_inprocess.asp` - invoice bulk upload.
  - **Payment**: `Payment_list.asp` - payment records.
  - **Bulletin**: `bulletin_addnew.asp`, `bulletin_list.asp`, `AddBulletin.asp` - notice board.
  - **District**: `district_addnew.asp`, `district_upload_inprocess.asp`.
  - **Tally Inputs**: `tally.asp`.
- Old ERP bulk upload pattern: reads Excel (*.xls) via ODBC driver, iterates rows, validates each field with Select Case, logs errors to RMCPL_ERRLOG, inserts valid rows.
- New ERP `ApiCollection.cs`: `TaskAddDto`, `TaskUpdateDto`, `MyTaskRow`, `TimeLogDto` - task management with title, description, category, taskStatus, assignedBy, estimatedHours, start/endDate, manager remarks, time logs.
- New ERP `Panel/Tasks.aspx.cs`, `TasksRecords.aspx.cs`, `TaskDetail.aspx.cs` - task list/detail pages.
- New ERP `Panel/Notice.aspx.cs`, `NoticeRecords.aspx.cs` - notice board.
- New ERP `Panel/Holiday.aspx.cs` - holiday management.

**Files:**
- Create: `backend/app/modules/admin/__init__.py` (may already exist from Phase 0 - extend)
- Create: `backend/app/modules/admin/models.py`
- Create: `backend/app/modules/admin/bulk_upload.py`

- [ ] **Step 1: Create Admin models**

```python
# backend/app/modules/admin/models.py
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
# Master entities (from Old ERP admin/)
# These complement core models (OrgNode, User, Role).
# Phase 0 provides org_node for company/BU. These are the operational masters.
# ---------------------------------------------------------------------------

class AdmRegion(Base, UUIDMixin, TimestampMixin):
    """Region master.  From Old ERP RMCPL_REGION_MASTER."""
    __tablename__ = "adm_region"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmTerritory(Base, UUIDMixin, TimestampMixin):
    """Territory under a region."""
    __tablename__ = "adm_territory"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    region_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_region.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmArea(Base, UUIDMixin, TimestampMixin):
    """Area under a territory.  From Old ERP area_addnew."""
    __tablename__ = "adm_area"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    territory_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_territory.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmDesignation(Base, UUIDMixin, TimestampMixin):
    """Designation master.  From Old ERP desg_addnew + New ERP Tbl_Masters(Designation)."""
    __tablename__ = "adm_designation"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    grade_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmDepartment(Base, UUIDMixin, TimestampMixin):
    """Department master."""
    __tablename__ = "adm_department"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmDivision(Base, UUIDMixin, TimestampMixin):
    """Division master.  From Old ERP division_list."""
    __tablename__ = "adm_division"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmIndustry(Base, UUIDMixin, TimestampMixin):
    """Industry master.  From Old ERP Industry_addnew."""
    __tablename__ = "adm_industry"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmLocation(Base, UUIDMixin, TimestampMixin):
    """Work location master (factory, office, warehouse)."""
    __tablename__ = "adm_location"

    name: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(Text)
    city_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("city.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class AdmGrade(Base, UUIDMixin, TimestampMixin):
    """Employee grade master.  From Alpha ERP HR/MstInterface/Grades."""
    __tablename__ = "adm_grade"

    name: Mapped[str] = mapped_column(String(100))
    level: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


# ---------------------------------------------------------------------------
# Bulk Upload Log
# ---------------------------------------------------------------------------
class AdmBulkUploadLog(Base, UUIDMixin, TimestampMixin):
    """
    Tracks every bulk upload attempt.  Flow:
    1. User uploads CSV -> status='uploaded', file_path set
    2. System validates -> status='validated', validation_result JSONB filled
    3. User confirms -> status='committed', committed rows written
    4. Or user rejects -> status='rejected'
    """
    __tablename__ = "adm_bulk_upload_log"

    entity_type: Mapped[str] = mapped_column(String(50), index=True)  # employee, customer, agent, dealer, region, etc.
    file_name: Mapped[str] = mapped_column(String(500))
    file_path: Mapped[str] = mapped_column(String(500))
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, default=0)
    validation_result: Mapped[dict | None] = mapped_column(JSONB)
    # validation_result: {"errors": [{"row": 3, "field": "REGION", "message": "REGION not found"}], "warnings": [...]}
    status: Mapped[str] = mapped_column(String(30), default="uploaded")  # uploaded, validating, validated, committed, rejected, failed
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    committed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


# ---------------------------------------------------------------------------
# Task Management (from New ERP Tasks)
# ---------------------------------------------------------------------------
class AdmTask(Base, UUIDMixin, TimestampMixin):
    """
    Task management with assignment, status tracking, and time logging.
    Replaces New ERP Panel/Tasks with TaskAddDto/TaskUpdateDto/MyTaskRow data models.
    """
    __tablename__ = "adm_task"

    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="open")  # open, in_progress, review, completed, cancelled
    priority: Mapped[str] = mapped_column(String(20), default="medium")  # low, medium, high, urgent
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"), index=True)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    estimated_hours: Mapped[int | None] = mapped_column(Integer)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    manager_remark: Mapped[str | None] = mapped_column(Text)
    remark_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    remark_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))

    checklist_items = relationship("AdmTaskChecklist", back_populates="task")
    time_logs = relationship("AdmTaskTimeLog", back_populates="task")


class AdmTaskChecklist(Base, UUIDMixin):
    """Sub-task checklist item."""
    __tablename__ = "adm_task_checklist"

    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_task.id"), index=True)
    text: Mapped[str] = mapped_column(String(500))
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    task = relationship("AdmTask", back_populates="checklist_items")


class AdmTaskTimeLog(Base, UUIDMixin, TimestampMixin):
    """Time log entry for a task.  Replaces New ERP TimeLogDto."""
    __tablename__ = "adm_task_time_log"

    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("adm_task.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    hours: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    description: Mapped[str | None] = mapped_column(Text)
    log_date: Mapped[date] = mapped_column(Date)

    task = relationship("AdmTask", back_populates="time_logs")


# ---------------------------------------------------------------------------
# Notice Board (from Old ERP bulletin + New ERP Notice)
# ---------------------------------------------------------------------------
class AdmNotice(Base, UUIDMixin, TimestampMixin):
    """
    Notice / bulletin board.
    Replaces Old ERP bulletin_addnew + New ERP Panel/Notice.
    """
    __tablename__ = "adm_notice"

    title: Mapped[str] = mapped_column(String(500))
    body: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(50))  # general, urgent, hr, finance
    attachment_path: Mapped[str | None] = mapped_column(String(500))
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    publish_date: Mapped[date] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
```

- [ ] **Step 2: Create bulk upload engine**

```python
# backend/app/modules/admin/bulk_upload.py
"""
Bulk upload validation engine.

Replicates the Old ERP's bulk upload validation pattern observed in:
- cust_upload_inprocess.asp: validates CUSTOMER_NAME (required), REGION (must exist
  in RMCPL_REGION_MASTER), DISTRICT, writes errors to RMCPL_ERRLOG.
- employee_upload_inprocess.asp: validates emp_name, add1, city, country (required),
  doj (must be valid date).

ARECHS pattern:
1. Upload CSV -> parse with csv.DictReader
2. For each row, run entity-specific validation rules
3. Return structured result: {valid_rows: [...], errors: [{row, field, message}]}
4. User reviews in UI preview
5. On confirm, commit valid rows to the target table

Each entity type registers a validator function in ENTITY_VALIDATORS.
"""
import csv
import io
from datetime import datetime
from typing import Callable, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


# Type for a validator function
ValidatorFn = Callable[[dict, int, AsyncSession, UUID], list[dict]]


async def _validate_required(row: dict, row_num: int, field: str, label: str) -> list[dict]:
    """Check a field is present and non-empty."""
    val = (row.get(field) or "").strip()
    if not val:
        return [{"row": row_num, "field": field, "message": f"{label} is required"}]
    return []


async def _validate_date(row: dict, row_num: int, field: str, label: str) -> list[dict]:
    """Check a field is a valid date."""
    val = (row.get(field) or "").strip()
    if not val:
        return []
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            datetime.strptime(val, fmt)
            return []
        except ValueError:
            continue
    return [{"row": row_num, "field": field, "message": f"{label} is not a valid date"}]


async def _validate_fk_exists(
    db: AsyncSession, row: dict, row_num: int, field: str, label: str,
    model, name_column: str, org_node_id: UUID,
) -> list[dict]:
    """Check a foreign key value exists in a reference table."""
    val = (row.get(field) or "").strip()
    if not val:
        return []
    col = getattr(model, name_column)
    result = await db.scalar(
        select(model).where(col == val, model.org_node_id == org_node_id).limit(1)
    )
    if not result:
        return [{"row": row_num, "field": field, "message": f"{label} '{val}' not found"}]
    return []


# ---- Entity-specific validators ----

async def validate_employee(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    """Mirrors Old ERP employee_upload_inprocess.asp validation."""
    errors = []
    errors += await _validate_required(row, row_num, "full_name", "Employee Name")
    errors += await _validate_required(row, row_num, "address_line1", "Address")
    errors += await _validate_required(row, row_num, "city", "City")
    errors += await _validate_required(row, row_num, "country", "Country")
    errors += await _validate_date(row, row_num, "date_of_joining", "Date of Joining")
    return errors


async def validate_customer(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    """Mirrors Old ERP cust_upload_inprocess.asp validation."""
    from app.modules.admin.models import AdmRegion
    errors = []
    errors += await _validate_required(row, row_num, "customer_name", "Customer Name")
    errors += await _validate_fk_exists(db, row, row_num, "region", "Region", AdmRegion, "name", org_node_id)
    return errors


async def validate_agent(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "agent_name", "Agent Name")
    errors += await _validate_required(row, row_num, "city", "City")
    return errors


async def validate_dealer(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "dealer_name", "Dealer Name")
    errors += await _validate_required(row, row_num, "city", "City")
    return errors


async def validate_region(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "name", "Region Name")
    return errors


async def validate_territory(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    from app.modules.admin.models import AdmRegion
    errors = []
    errors += await _validate_required(row, row_num, "name", "Territory Name")
    errors += await _validate_fk_exists(db, row, row_num, "region", "Region", AdmRegion, "name", org_node_id)
    return errors


async def validate_area(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "name", "Area Name")
    return errors


async def validate_designation(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "name", "Designation Name")
    return errors


async def validate_division(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "name", "Division Name")
    return errors


async def validate_industry(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "name", "Industry Name")
    return errors


async def validate_product(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "product_name", "Product Name")
    errors += await _validate_required(row, row_num, "product_code", "Product Code")
    return errors


async def validate_bulletin(row: dict, row_num: int, db: AsyncSession, org_node_id: UUID) -> list[dict]:
    errors = []
    errors += await _validate_required(row, row_num, "title", "Title")
    errors += await _validate_required(row, row_num, "body", "Body")
    return errors


# ---- Registry ----
ENTITY_VALIDATORS: dict[str, ValidatorFn] = {
    "employee": validate_employee,
    "customer": validate_customer,
    "agent": validate_agent,
    "dealer": validate_dealer,
    "region": validate_region,
    "territory": validate_territory,
    "area": validate_area,
    "designation": validate_designation,
    "division": validate_division,
    "industry": validate_industry,
    "product": validate_product,
    "bulletin": validate_bulletin,
}

# CSV templates per entity type (column headers)
CSV_TEMPLATES: dict[str, list[str]] = {
    "employee": ["full_name", "employee_code", "gender", "date_of_birth", "date_of_joining", "mobile_official", "email_official", "address_line1", "city", "state", "country", "pincode", "designation", "department", "division", "pan", "aadhar_no", "biometric_machine_id"],
    "customer": ["customer_name", "contact_person", "mobile", "email", "address", "city", "state", "country", "region", "district", "gstin", "pan"],
    "agent": ["agent_name", "contact_person", "mobile", "email", "city", "state", "region"],
    "dealer": ["dealer_name", "contact_person", "mobile", "email", "city", "state", "region"],
    "region": ["name", "code"],
    "territory": ["name", "code", "region"],
    "area": ["name", "code", "territory"],
    "designation": ["name", "code"],
    "division": ["name", "code"],
    "industry": ["name", "code"],
    "product": ["product_name", "product_code", "sku_code", "hsn_code", "category", "uom", "gst_percent"],
    "bulletin": ["title", "body", "category", "publish_date", "expiry_date"],
}


async def parse_and_validate(
    csv_content: str,
    entity_type: str,
    db: AsyncSession,
    org_node_id: UUID,
) -> dict:
    """Parse CSV content and validate each row.  Returns structured result."""
    if entity_type not in ENTITY_VALIDATORS:
        raise ValueError(f"Unknown entity type: {entity_type}")

    validator = ENTITY_VALIDATORS[entity_type]
    reader = csv.DictReader(io.StringIO(csv_content))
    rows = list(reader)

    all_errors = []
    valid_rows = []
    for i, row in enumerate(rows, start=1):
        row_errors = await validator(row, i, db, org_node_id)
        if row_errors:
            all_errors.extend(row_errors)
        else:
            valid_rows.append(row)

    return {
        "total_rows": len(rows),
        "valid_rows": len(valid_rows),
        "error_rows": len(rows) - len(valid_rows),
        "errors": all_errors,
        "valid_data": valid_rows,
    }


def get_csv_template(entity_type: str) -> str:
    """Return CSV template header for an entity type."""
    if entity_type not in CSV_TEMPLATES:
        raise ValueError(f"Unknown entity type: {entity_type}")
    return ",".join(CSV_TEMPLATES[entity_type]) + "\n"
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/modules/admin/
git commit -m "feat(admin): add Admin master models, bulk upload engine with 13 entity validators"
```

---

## Task 6b: Module 12 - Admin Schemas, Services & Router Extension

Phase 0 already creates `backend/app/modules/admin/router.py` with endpoints for org-nodes, users, notifications, and tally-mappings. Plan 4 extends the SAME router file with new endpoints for master CRUD, bulk upload, tasks, notices, and holidays. Do NOT create a new router.py.

**Files:**
- Create: `backend/app/modules/admin/schemas.py` (extend Phase 0's schemas file with new types)
- Create: `backend/app/modules/admin/services.py`
- Create: `backend/app/modules/admin/api.py`
- Modify: `backend/app/modules/admin/router.py` (extend with master CRUD, bulk upload, tasks, notices, holidays)

- [ ] **Step 1: Create Admin schemas for Phase 4 entities**

```python
# backend/app/modules/admin/schemas.py
# NOTE: Phase 0 already defines OrgNodeCreate, OrgNodeResponse, UserCreate,
# UserResponse, NotificationResponse, TallyMappingCreate in this file.
# Add the following schemas AFTER the Phase 0 schemas.

from datetime import date, datetime
from decimal import Decimal
from typing import Optional
import uuid

from pydantic import BaseModel, Field


# --- Master Entity (generic for all admin masters) ---
class MasterEntityCreate(BaseModel):
    name: str = Field(..., max_length=255)
    code: Optional[str] = None
    is_active: bool = True
    extra: Optional[dict] = None  # entity-specific additional fields


class MasterEntityUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    is_active: Optional[bool] = None
    extra: Optional[dict] = None


class MasterEntityResponse(BaseModel):
    id: uuid.UUID
    name: str
    code: Optional[str]
    is_active: bool
    org_node_id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


# --- Task ---
class TaskCreate(BaseModel):
    title: str = Field(..., max_length=500)
    description: Optional[str] = None
    category: Optional[str] = None
    priority: str = "medium"
    assigned_to: Optional[uuid.UUID] = None
    estimated_hours: Optional[int] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_to: Optional[uuid.UUID] = None
    manager_remark: Optional[str] = None


class TaskResponse(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    priority: str
    assigned_to: Optional[uuid.UUID]
    assigned_by: Optional[uuid.UUID]
    start_date: Optional[date]
    end_date: Optional[date]
    created_at: datetime

    class Config:
        from_attributes = True


# --- Notice ---
class NoticeCreate(BaseModel):
    title: str = Field(..., max_length=500)
    body: Optional[str] = None
    category: Optional[str] = None
    is_pinned: bool = False
    publish_date: date
    expiry_date: Optional[date] = None


class NoticeResponse(BaseModel):
    id: uuid.UUID
    title: str
    body: Optional[str]
    category: Optional[str]
    is_pinned: bool
    publish_date: date
    expiry_date: Optional[date]
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


# --- Holiday ---
class HolidayCreate(BaseModel):
    name: str = Field(..., max_length=255)
    holiday_date: date
    is_optional: bool = False


class HolidayResponse(BaseModel):
    id: uuid.UUID
    name: str
    holiday_date: date
    is_optional: bool
    org_node_id: uuid.UUID

    class Config:
        from_attributes = True


# --- Bulk Upload ---
class BulkUploadValidateResponse(BaseModel):
    upload_id: uuid.UUID
    entity_type: str
    total_rows: int
    valid_rows: int
    error_rows: int
    errors: list[dict]
```

- [ ] **Step 2: Create Admin services**

```python
# backend/app/modules/admin/services.py
"""Admin business logic: master CRUD, task management."""
from datetime import datetime
from typing import Type
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.models import (
    AdmArea, AdmDepartment, AdmDesignation, AdmDivision, AdmGrade,
    AdmIndustry, AdmLocation, AdmNotice, AdmRegion, AdmTask,
    AdmTaskTimeLog, AdmTerritory,
)
from app.modules.hr.models import HrHoliday


# Master entity model registry
MASTER_MODELS: dict[str, Type] = {
    "region": AdmRegion,
    "territory": AdmTerritory,
    "area": AdmArea,
    "designation": AdmDesignation,
    "department": AdmDepartment,
    "division": AdmDivision,
    "industry": AdmIndustry,
    "location": AdmLocation,
    "grade": AdmGrade,
}


async def list_master_entities(
    db: AsyncSession, entity_type: str, org_node_id: UUID, active_only: bool = True
) -> list:
    model = MASTER_MODELS.get(entity_type)
    if not model:
        raise ValueError(f"Unknown master entity type: {entity_type}")
    query = select(model).where(model.org_node_id == org_node_id)
    if active_only:
        query = query.where(model.is_active.is_(True))
    query = query.order_by(model.name)
    result = await db.scalars(query)
    return list(result.all())


async def create_master_entity(
    db: AsyncSession, entity_type: str, name: str, code: str | None,
    org_node_id: UUID, created_by: UUID, **kwargs
):
    model = MASTER_MODELS.get(entity_type)
    if not model:
        raise ValueError(f"Unknown master entity type: {entity_type}")
    entity = model(name=name, code=code, org_node_id=org_node_id, created_by=created_by, **kwargs)
    db.add(entity)
    await db.flush()
    return entity


async def list_tasks(
    db: AsyncSession, org_node_id: UUID, assigned_to: UUID | None = None,
    status: str | None = None,
) -> list[AdmTask]:
    query = select(AdmTask).where(AdmTask.org_node_id == org_node_id)
    if assigned_to:
        query = query.where(AdmTask.assigned_to == assigned_to)
    if status:
        query = query.where(AdmTask.status == status)
    query = query.order_by(AdmTask.created_at.desc())
    result = await db.scalars(query)
    return list(result.all())


async def list_notices(db: AsyncSession, org_node_id: UUID) -> list[AdmNotice]:
    result = await db.scalars(
        select(AdmNotice).where(
            AdmNotice.org_node_id == org_node_id,
            AdmNotice.is_active.is_(True),
        ).order_by(AdmNotice.is_pinned.desc(), AdmNotice.publish_date.desc())
    )
    return list(result.all())


async def list_holidays(db: AsyncSession, org_node_id: UUID, year: int | None = None) -> list[HrHoliday]:
    query = select(HrHoliday).where(HrHoliday.org_node_id == org_node_id)
    if year:
        from sqlalchemy import extract
        query = query.where(extract("year", HrHoliday.holiday_date) == year)
    query = query.order_by(HrHoliday.holiday_date)
    result = await db.scalars(query)
    return list(result.all())
```

- [ ] **Step 3: Extend Phase 0 admin router with Phase 4 endpoints**

Add the following endpoints to the EXISTING `backend/app/modules/admin/router.py` AFTER the Phase 0 endpoints (org-nodes, users, notifications, tally-mappings):

```python
# backend/app/modules/admin/router.py
# ====================================================================
# Phase 4 additions below.  Appended after Phase 0's endpoints.
# Phase 0 endpoints above: /org-nodes, /users, /notifications, /tally-mappings
# ====================================================================

from app.modules.admin import services as admin_services
from app.modules.admin.bulk_upload import parse_and_validate, get_csv_template
from app.modules.admin.models import (
    AdmBulkUploadLog, AdmNotice, AdmTask, AdmTaskChecklist, AdmTaskTimeLog,
)
from app.modules.admin.schemas import (
    BulkUploadValidateResponse, HolidayCreate, HolidayResponse,
    MasterEntityCreate, MasterEntityResponse, NoticeCreate, NoticeResponse,
    TaskCreate, TaskResponse, TaskUpdate,
)
from app.modules.hr.models import HrHoliday


# ---- Master Entity CRUD (generic for all 9+ master types) ----

@router.get("/masters/{entity_type}", response_model=list[MasterEntityResponse])
async def list_masters(
    entity_type: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await admin_services.list_master_entities(db, entity_type, user.current_company_id)


@router.post("/masters/{entity_type}", response_model=MasterEntityResponse, status_code=status.HTTP_201_CREATED)
async def create_master(
    entity_type: str,
    data: MasterEntityCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    entity = await admin_services.create_master_entity(
        db, entity_type, data.name, data.code, user.current_company_id, user.id,
    )
    await db.commit()
    await db.refresh(entity)
    return entity


# ---- Bulk Upload ----

@router.get("/bulk-upload/template/{entity_type}")
async def download_template(entity_type: str, user: User = Depends(get_current_user)):
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(get_csv_template(entity_type), media_type="text/csv")


@router.post("/bulk-upload/validate", response_model=BulkUploadValidateResponse)
async def validate_upload(
    entity_type: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    content = (await file.read()).decode("utf-8")
    result = await parse_and_validate(content, entity_type, db, user.current_company_id)

    log = AdmBulkUploadLog(
        entity_type=entity_type,
        file_name=file.filename,
        file_path=f"/uploads/bulk/{file.filename}",
        total_rows=result["total_rows"],
        valid_rows=result["valid_rows"],
        error_rows=result["error_rows"],
        validation_result={"errors": result["errors"]},
        status="validated",
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    return BulkUploadValidateResponse(
        upload_id=log.id,
        entity_type=entity_type,
        total_rows=result["total_rows"],
        valid_rows=result["valid_rows"],
        error_rows=result["error_rows"],
        errors=result["errors"],
    )


# ---- Task Management ----

@router.get("/tasks", response_model=list[TaskResponse])
async def list_tasks(
    assigned_to: Optional[UUID] = None,
    task_status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await admin_services.list_tasks(db, user.current_company_id, assigned_to, task_status)


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    data: TaskCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = AdmTask(
        title=data.title,
        description=data.description,
        category=data.category,
        priority=data.priority,
        assigned_to=data.assigned_to,
        assigned_by=user.id,
        estimated_hours=data.estimated_hours,
        start_date=data.start_date,
        end_date=data.end_date,
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return task


@router.put("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    data: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await db.get(AdmTask, task_id)
    if not task or task.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="Task not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "manager_remark":
            task.manager_remark = value
            task.remark_by = user.id
            task.remark_date = datetime.utcnow()
        else:
            setattr(task, field, value)
    task.updated_by = user.id
    if data.status == "completed":
        task.completed_at = datetime.utcnow()
    await db.commit()
    await db.refresh(task)
    return task


# ---- Notice Board ----

@router.get("/notices", response_model=list[NoticeResponse])
async def list_notices(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await admin_services.list_notices(db, user.current_company_id)


@router.post("/notices", response_model=NoticeResponse, status_code=status.HTTP_201_CREATED)
async def create_notice(
    data: NoticeCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    notice = AdmNotice(
        title=data.title,
        body=data.body,
        category=data.category,
        is_pinned=data.is_pinned,
        publish_date=data.publish_date,
        expiry_date=data.expiry_date,
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(notice)
    await db.commit()
    await db.refresh(notice)
    return notice


# ---- Holiday Management ----

@router.get("/holidays", response_model=list[HolidayResponse])
async def list_holidays(
    year: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await admin_services.list_holidays(db, user.current_company_id, year)


@router.post("/holidays", response_model=HolidayResponse, status_code=status.HTTP_201_CREATED)
async def create_holiday(
    data: HolidayCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    holiday = HrHoliday(
        name=data.name,
        holiday_date=data.holiday_date,
        is_optional=data.is_optional,
        org_node_id=user.current_company_id,
        created_by=user.id,
    )
    db.add(holiday)
    await db.commit()
    await db.refresh(holiday)
    return holiday
```

> **NOTE:** The imports for `File`, `UploadFile`, `Optional`, `UUID`, `datetime`, `status` are already present from Phase 0's router. The `from app.modules.admin.schemas import ...` line extends Phase 0's existing schema imports with the new types.

- [ ] **Step 4: Create Admin public API**

```python
# backend/app/modules/admin/api.py
"""Public interface for Admin module."""
from typing import Type
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.admin.services import MASTER_MODELS


async def get_master_entity(db: AsyncSession, entity_type: str, entity_id: UUID):
    model = MASTER_MODELS.get(entity_type)
    if not model:
        return None
    return await db.get(model, entity_id)


async def get_master_by_name(db: AsyncSession, entity_type: str, name: str, org_node_id: UUID):
    model = MASTER_MODELS.get(entity_type)
    if not model:
        return None
    return await db.scalar(
        select(model).where(model.name == name, model.org_node_id == org_node_id).limit(1)
    )
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/admin/
git commit -m "feat(admin): extend Phase 0 router with master CRUD, bulk upload, tasks, notices, holidays"
```

---

## Task 7: Module 13 - Document Store Models + Routes

**Source systems studied:**
- TandemX Store `backend/models.py`: File model with name, original_name, file_type (enum), mime_type, size_bytes, drive_file_id, drive_web_link, note, uploaded_by_email/name, timestamps.  Tag model with name, color.  Many-to-many file_tags association table.  AuditLog with file_id, action, user_email, details, ip_address.
- TandemX Store `backend/main.py`: FastAPI endpoints for upload (single + bulk), list (paginated with search + file_type + tag filter), download, view, update metadata, soft delete.  Tags CRUD.  Audit trail endpoint.
- TandemX Store `backend/schemas.py`: FileResponse, FileListResponse, FileUploadMetadata, FileUpdateRequest, TagCreate, TagResponse, BulkUploadResult, AuditLogResponse.
- Port changes: replace Google Drive with local filesystem storage, replace String(36) UUIDs with PostgreSQL native UUID, integrate with ARECHS auth (no separate JWT), add org_node_id for multi-company isolation.

**Files:**
- Create: `backend/app/modules/docstore/__init__.py`
- Create: `backend/app/modules/docstore/models.py`
- Create: `backend/app/modules/docstore/schemas.py`
- Create: `backend/app/modules/docstore/router.py`
- Create: `backend/app/modules/docstore/services.py`
- Create: `backend/app/modules/docstore/api.py`

- [ ] **Step 1: Create Document Store models**

```python
# backend/app/modules/docstore/__init__.py
```

```python
# backend/app/modules/docstore/models.py
"""
Document Store models.  Ported from TandemX Store.
Key changes from original:
- PostgreSQL UUID instead of String(36)
- Local filesystem instead of Google Drive
- org_node_id for multi-company isolation
- Integrated with ARECHS auth (user_id FK instead of email string)
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Integer, String, Table, Text, func,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class DocFileType(str, enum.Enum):
    NDA = "nda"
    CONTRACT = "contract"
    INVOICE = "invoice"
    PROPOSAL = "proposal"
    REPORT = "report"
    SPECIFICATION = "specification"
    CERTIFICATE = "certificate"
    AGREEMENT = "agreement"
    FINANCE_ACCOUNTING = "finance_accounting"
    LEGAL = "legal"
    HR_DOCUMENT = "hr_document"
    QUALITY_DOCUMENT = "quality_document"
    OTHER = "other"


# Many-to-many association
doc_file_tags = Table(
    "doc_file_tag",
    Base.metadata,
    Column("file_id", UUID(as_uuid=True), ForeignKey("doc_file.id"), primary_key=True),
    Column("tag_id", UUID(as_uuid=True), ForeignKey("doc_tag.id"), primary_key=True),
)


class DocTag(Base, UUIDMixin, TimestampMixin):
    """Tags for organizing files.  Ported from TandemX Store Tag model."""
    __tablename__ = "doc_tag"

    name: Mapped[str] = mapped_column(String(100), index=True)
    color: Mapped[str] = mapped_column(String(7), default="#6366f1")
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )

    files = relationship("DocFile", secondary=doc_file_tags, back_populates="tags")


class DocFile(Base, UUIDMixin, TimestampMixin):
    """
    File metadata.  Ported from TandemX Store File model.
    Actual file stored on local filesystem at: /app/uploads/documents/{org_node_id}/{id}/{original_name}
    """
    __tablename__ = "doc_file"

    name: Mapped[str] = mapped_column(String(500), index=True)
    original_name: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[DocFileType] = mapped_column(SQLEnum(DocFileType), index=True)
    mime_type: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(1000))  # local filesystem path
    note: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)  # soft delete
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), index=True
    )

    tags = relationship("DocTag", secondary=doc_file_tags, back_populates="files")


class DocAuditLog(Base, UUIDMixin):
    """Audit trail for document operations.  Ported from TandemX Store AuditLog."""
    __tablename__ = "doc_audit_log"

    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("doc_file.id")
    )
    action: Mapped[str] = mapped_column(String(50))  # upload, download, delete, update, view
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user.id"), index=True
    )
    details: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(50))
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
```

- [ ] **Step 2: Create Document Store schemas**

```python
# backend/app/modules/docstore/schemas.py
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.modules.docstore.models import DocFileType


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = Field(default="#6366f1", pattern="^#[0-9a-fA-F]{6}$")


class TagResponse(BaseModel):
    id: uuid.UUID
    name: str
    color: str
    created_at: datetime

    class Config:
        from_attributes = True


class FileResponse(BaseModel):
    id: uuid.UUID
    name: str
    original_name: str
    file_type: DocFileType
    mime_type: Optional[str]
    size_bytes: Optional[int]
    note: Optional[str]
    uploaded_by: uuid.UUID
    created_at: datetime
    updated_at: Optional[datetime]
    tags: list[TagResponse] = []

    class Config:
        from_attributes = True


class FileListResponse(BaseModel):
    files: list[FileResponse]
    total: int
    page: int
    page_size: int


class FileUpdateRequest(BaseModel):
    name: Optional[str] = None
    file_type: Optional[DocFileType] = None
    note: Optional[str] = None
    tags: Optional[list[str]] = None  # tag names


class BulkUploadResult(BaseModel):
    success: list[FileResponse]
    failed: list[dict]
```

- [ ] **Step 3: Create Document Store services**

```python
# backend/app/modules/docstore/services.py
"""
Document Store business logic.
Ported from TandemX Store.  Key change: local filesystem instead of Google Drive.
"""
import os
import shutil
from pathlib import Path
from uuid import UUID

from app.core.config import settings


UPLOAD_BASE = Path(getattr(settings, "UPLOAD_DIR", "/app/uploads")) / "documents"


def get_storage_path(org_node_id: UUID, file_id: UUID, filename: str) -> str:
    """Build local filesystem path for a file."""
    dir_path = UPLOAD_BASE / str(org_node_id) / str(file_id)
    dir_path.mkdir(parents=True, exist_ok=True)
    return str(dir_path / filename)


async def save_file(content: bytes, storage_path: str) -> None:
    """Write file content to local filesystem."""
    path = Path(storage_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


async def read_file(storage_path: str) -> bytes:
    """Read file content from local filesystem."""
    return Path(storage_path).read_bytes()


async def delete_file(storage_path: str) -> None:
    """Remove file from local filesystem."""
    path = Path(storage_path)
    if path.exists():
        path.unlink()
```

- [ ] **Step 4: Create Document Store router**

```python
# backend/app/modules/docstore/router.py
"""
Document Store endpoints.  Ported from TandemX Store main.py.
"""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import io

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.modules.docstore import schemas, services
from app.modules.docstore.models import DocAuditLog, DocFile, DocFileType, DocTag

router = APIRouter(prefix="/api/documents", tags=["Document Store"])

MAX_FILE_SIZE_MB = 100


@router.post("/upload", response_model=schemas.FileResponse)
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    file_type: DocFileType = Form(...),
    note: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "create")),
):
    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(status_code=400, detail=f"File size exceeds {MAX_FILE_SIZE_MB}MB limit")

    import uuid as uuid_mod
    file_id = uuid_mod.uuid4()
    storage_path = services.get_storage_path(user.current_company_id, file_id, file.filename)
    await services.save_file(contents, storage_path)

    db_file = DocFile(
        id=file_id,
        name=file.filename,
        original_name=file.filename,
        file_type=file_type,
        mime_type=file.content_type,
        size_bytes=len(contents),
        storage_path=storage_path,
        note=note,
        uploaded_by=user.id,
        org_node_id=user.current_company_id,
    )

    if tags:
        tag_names = [t.strip() for t in tags.split(",") if t.strip()]
        for tag_name in tag_names:
            tag = await db.scalar(
                select(DocTag).where(
                    DocTag.name == tag_name,
                    DocTag.org_node_id == user.current_company_id,
                )
            )
            if not tag:
                tag = DocTag(name=tag_name, org_node_id=user.current_company_id)
                db.add(tag)
                await db.flush()
            db_file.tags.append(tag)

    db.add(db_file)

    audit = DocAuditLog(
        file_id=file_id,
        action="upload",
        user_id=user.id,
        details=f"Uploaded: {file.filename}",
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(db_file)
    return db_file


@router.get("/", response_model=schemas.FileListResponse)
async def list_files(
    search: Optional[str] = None,
    file_type: Optional[DocFileType] = None,
    tag: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    query = select(DocFile).where(
        DocFile.org_node_id == user.current_company_id,
        DocFile.is_deleted.is_(False),
    )
    if search:
        query = query.where(DocFile.name.ilike(f"%{search}%"))
    if file_type:
        query = query.where(DocFile.file_type == file_type)
    if tag:
        query = query.join(DocFile.tags).where(DocTag.name == tag)

    total = await db.scalar(
        select(func.count()).select_from(query.subquery())
    )

    query = query.order_by(DocFile.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.scalars(query)

    return schemas.FileListResponse(
        files=list(result.all()),
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.get("/{file_id}", response_model=schemas.FileResponse)
async def get_file(
    file_id: UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")
    return f


@router.get("/{file_id}/download")
async def download_file(
    file_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")

    content = await services.read_file(f.storage_path)

    audit = DocAuditLog(
        file_id=file_id, action="download", user_id=user.id,
        details=f"Downloaded: {f.name}",
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()

    return StreamingResponse(
        io.BytesIO(content),
        media_type=f.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{f.original_name}"'},
    )


@router.put("/{file_id}", response_model=schemas.FileResponse)
async def update_file(
    file_id: UUID,
    data: schemas.FileUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "edit")),
):
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")

    if data.name is not None:
        f.name = data.name
    if data.file_type is not None:
        f.file_type = data.file_type
    if data.note is not None:
        f.note = data.note
    if data.tags is not None:
        f.tags.clear()
        for tag_name in data.tags:
            tag = await db.scalar(
                select(DocTag).where(DocTag.name == tag_name, DocTag.org_node_id == user.current_company_id)
            )
            if not tag:
                tag = DocTag(name=tag_name, org_node_id=user.current_company_id)
                db.add(tag)
                await db.flush()
            f.tags.append(tag)

    await db.commit()
    await db.refresh(f)
    return f


@router.delete("/{file_id}")
async def delete_file(
    file_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "delete")),
):
    from datetime import datetime
    f = await db.get(DocFile, file_id)
    if not f or f.is_deleted or f.org_node_id != user.current_company_id:
        raise HTTPException(status_code=404, detail="File not found")

    f.is_deleted = True
    f.deleted_at = datetime.utcnow()
    f.deleted_by = user.id

    audit = DocAuditLog(
        file_id=file_id, action="delete", user_id=user.id,
        details=f"Soft deleted: {f.name}",
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    await db.commit()
    return {"message": "File deleted"}


# ---- Tags ----
@router.get("/tags/", response_model=list[schemas.TagResponse])
async def list_tags(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "view")),
):
    result = await db.scalars(
        select(DocTag).where(DocTag.org_node_id == user.current_company_id).order_by(DocTag.name)
    )
    return list(result.all())


@router.post("/tags/", response_model=schemas.TagResponse)
async def create_tag(
    data: schemas.TagCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("docstore", "create")),
):
    existing = await db.scalar(
        select(DocTag).where(DocTag.name == data.name, DocTag.org_node_id == user.current_company_id)
    )
    if existing:
        raise HTTPException(status_code=400, detail="Tag already exists")
    tag = DocTag(name=data.name, color=data.color, org_node_id=user.current_company_id)
    db.add(tag)
    await db.commit()
    await db.refresh(tag)
    return tag
```

```python
# backend/app/modules/docstore/api.py
"""Public interface for Document Store module."""
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.docstore.models import DocFile


async def get_file(db: AsyncSession, file_id: UUID) -> DocFile | None:
    return await db.get(DocFile, file_id)


async def get_files_by_org(db: AsyncSession, org_node_id: UUID) -> list[DocFile]:
    result = await db.scalars(
        select(DocFile).where(
            DocFile.org_node_id == org_node_id,
            DocFile.is_deleted.is_(False),
        )
    )
    return list(result.all())
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/modules/docstore/
git commit -m "feat(docstore): add Document Store models, routes, services (ported from TandemX Store)"
```

---

## Task 8: Data Migration Scripts

**Files:**
- Create: `backend/migrations/data/020_hr_employees.py`
- Create: `backend/migrations/data/027_adm_masters_regions.py`

- [ ] **Step 1: Create HR employee migration script**

```python
# backend/migrations/data/020_hr_employees.py
"""
Migrate employees from New ERP SQL Server (Tbl_Account_Head where UserId IS NOT NULL)
to ARECHS PostgreSQL hr_employee table.

Source: New ERP on 27.107.115.66, database 'scpl', table Tbl_Account_Head
Fields mapped from ApiCollection.cs EmployeeRoot + Tbl_Account_Head columns.
"""
import asyncio
import uuid
from datetime import datetime

import pyodbc
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session


def get_legacy_connection():
    conn_str = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={settings.NEW_ERP_HOST};"
        f"DATABASE={settings.NEW_ERP_DB};"
        f"UID={settings.OLD_ERP_USER};"
        f"PWD={settings.OLD_ERP_PASSWORD};"
        f"TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str)


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run employee migration."""
    from app.modules.hr.models import HrEmployee

    conn = get_legacy_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            Id, PartyName, Gender, DOB, DOJ, DOC,
            MobileNo1, MobileNo2, PhoneNo, EmailIdofficial, EmailIdPersonal,
            AddressLine1, AddressLine2, Pincode,
            Pan, Tan, AadharNo, EmployeeMachineID,
            Salary, NetPay, CTC,
            UserId, DivisionId, DepartmentId, DesignationId, LocationId,
            IsTDSApplicable, TDSSection, TDSRate,
            IsActive
        FROM Tbl_Account_Head
        WHERE UserId IS NOT NULL AND IsDeleted = 0
        ORDER BY Tbl_Id
    """)

    rows = cursor.fetchall()
    migrated = 0

    async with async_session() as db:
        for row in rows:
            emp = HrEmployee(
                employee_code=str(row.UserId) if row.UserId else None,
                full_name=row.PartyName or "Unknown",
                gender=row.Gender,
                date_of_birth=row.DOB,
                date_of_joining=row.DOJ,
                date_of_confirmation=row.DOC,
                mobile_official=row.MobileNo1,
                mobile_personal=row.MobileNo2,
                phone=row.PhoneNo,
                email_official=row.EmailIdofficial,
                email_personal=row.EmailIdPersonal,
                address_line1=row.AddressLine1,
                address_line2=row.AddressLine2,
                pincode=row.Pincode,
                pan=row.Pan,
                tan=row.Tan,
                aadhar_no=row.AadharNo,
                biometric_machine_id=row.EmployeeMachineID,
                is_tds_applicable=bool(row.IsTDSApplicable),
                tds_section=row.TDSSection,
                tds_rate=row.TDSRate,
                ctc=row.CTC,
                net_pay=row.NetPay,
                employee_status="ACTIVE" if row.IsActive else "INACTIVE",
                org_node_id=org_node_id,
                created_by=created_by,
                extra={"legacy_id": str(row.Id), "legacy_system": "new_erp"},
            )
            db.add(emp)
            migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    return {"migrated": migrated, "source": "new_erp.Tbl_Account_Head"}
```

- [ ] **Step 2: Create admin region migration script**

```python
# backend/migrations/data/027_adm_masters_regions.py
"""
Migrate regions from Old ERP SQL Server (RMCPL_REGION_MASTER)
to ARECHS PostgreSQL adm_region table.
"""
import asyncio
import uuid

import pyodbc

from app.core.config import settings
from app.core.database import async_session
from app.modules.admin.models import AdmRegion


def get_legacy_connection():
    conn_str = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={settings.OLD_ERP_HOST};"
        f"DATABASE={settings.OLD_ERP_DB};"
        f"UID={settings.OLD_ERP_USER};"
        f"PWD={settings.OLD_ERP_PASSWORD};"
        f"TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str)


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    conn = get_legacy_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT RMCPL_REGION_CD, RMCPL_REGION_NAME FROM RMCPL_REGION_MASTER ORDER BY RMCPL_REGION_NAME")

    rows = cursor.fetchall()
    migrated = 0

    async with async_session() as db:
        for row in rows:
            region = AdmRegion(
                name=row.RMCPL_REGION_NAME,
                code=str(row.RMCPL_REGION_CD),
                org_node_id=org_node_id,
                created_by=created_by,
            )
            db.add(region)
            migrated += 1
        await db.commit()

    cursor.close()
    conn.close()
    return {"migrated": migrated, "source": "old_erp.RMCPL_REGION_MASTER"}
```

- [ ] **Step 3: Commit**

```bash
git add backend/migrations/data/
git commit -m "feat(migration): add data migration scripts for employees and regions"
```

---

## Task 9: Register All Module Routers in main.py

**Files:**
- Modify: `backend/app/main.py`

- [ ] **Step 1: Mount Phase 4 routers**

Add to `backend/app/main.py`:

```python
# Phase 4 module routers
from app.modules.hr.router import router as hr_router
from app.modules.finance.router import router as finance_router
from app.modules.reporting.router import router as reporting_router
# Admin router already mounted from Phase 0 - extend it
from app.modules.docstore.router import router as docstore_router

app.include_router(hr_router)
app.include_router(finance_router)
app.include_router(reporting_router)
app.include_router(docstore_router)
```

- [ ] **Step 2: Commit**

```bash
git add backend/app/main.py
git commit -m "feat: register Phase 4 module routers (hr, finance, reporting, docstore)"
```

---

## Task 10: Tests

**Files:**
- Create: `backend/tests/test_hr_models.py`
- Create: `backend/tests/test_hr_payroll.py`
- Create: `backend/tests/test_finance_budget.py`
- Create: `backend/tests/test_reporting_text_to_sql.py`
- Create: `backend/tests/test_admin_bulk_upload.py`
- Create: `backend/tests/test_docstore.py`

- [ ] **Step 1: Create HR model tests**

```python
# backend/tests/test_hr_models.py
"""Tests for HR module models and basic CRUD."""
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from app.modules.hr.models import (
    HrAttendanceStatus, HrEmployee, HrLeaveType, HrSalaryHead,
)


@pytest.mark.asyncio
async def test_create_employee(db_session, test_org_node):
    emp = HrEmployee(
        full_name="Test Employee",
        employee_code="EMP001",
        email_official="test@rmc.in",
        date_of_joining=date(2024, 1, 15),
        employee_type="REGULAR",
        employee_status="ACTIVE",
        org_node_id=test_org_node.id,
    )
    db_session.add(emp)
    await db_session.commit()

    result = await db_session.get(HrEmployee, emp.id)
    assert result is not None
    assert result.full_name == "Test Employee"
    assert result.employee_code == "EMP001"


@pytest.mark.asyncio
async def test_create_salary_head(db_session, test_org_node):
    head = HrSalaryHead(
        name="Basic Salary",
        code="BASIC",
        transaction_type="Credit",
        calculation_type="fixed",
        is_statutory=False,
        org_node_id=test_org_node.id,
    )
    db_session.add(head)
    await db_session.commit()

    result = await db_session.get(HrSalaryHead, head.id)
    assert result is not None
    assert result.transaction_type == "Credit"


@pytest.mark.asyncio
async def test_create_leave_type(db_session):
    lt = HrLeaveType(
        name="Casual Leave",
        code="CL",
        is_paid=True,
        is_carry_forward=False,
    )
    db_session.add(lt)
    await db_session.commit()
    assert lt.id is not None


@pytest.mark.asyncio
async def test_create_attendance_status(db_session):
    status = HrAttendanceStatus(name="Present", code="P", color="#22c55e")
    db_session.add(status)
    await db_session.commit()
    assert status.id is not None
```

- [ ] **Step 2: Create payroll test**

```python
# backend/tests/test_hr_payroll.py
"""Tests for payroll calculation service."""
import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.modules.hr.models import (
    HrAttendance, HrAttendanceStatus, HrEmployee, HrEmployeeSalaryHead,
    HrHoliday, HrSalaryHead,
)
from app.modules.hr.services import calculate_payroll


@pytest.mark.asyncio
async def test_payroll_basic_calculation(db_session, test_org_node, test_user):
    # Setup attendance status
    status = HrAttendanceStatus(name="Present", code="P")
    db_session.add(status)

    # Setup employee
    emp = HrEmployee(
        full_name="Payroll Test", employee_code="PAY001",
        employee_status="ACTIVE", org_node_id=test_org_node.id,
    )
    db_session.add(emp)
    await db_session.flush()

    # Setup salary heads
    basic = HrSalaryHead(
        name="Basic Salary", code="BASIC", transaction_type="Credit",
        org_node_id=test_org_node.id,
    )
    db_session.add(basic)
    await db_session.flush()

    esh = HrEmployeeSalaryHead(
        employee_id=emp.id, salary_head_id=basic.id,
        amount=Decimal("25000"),
    )
    db_session.add(esh)

    # Add attendance for full month (April 2026 = 30 days)
    for day in range(1, 31):
        d = date(2026, 4, day)
        if d.weekday() < 5:  # weekdays only
            att = HrAttendance(
                employee_id=emp.id, attendance_date=d,
                punch_in=None, status_id=status.id,
                source="manual", org_node_id=test_org_node.id,
            )
            att.punch_in = d  # simplified
            db_session.add(att)

    await db_session.flush()

    run = await calculate_payroll(db_session, 4, 2026, test_org_node.id, test_user.id)
    assert run.status == "completed"
    assert run.total_employees == 1
    assert run.total_gross > 0
```

- [ ] **Step 3: Create finance budget test**

```python
# backend/tests/test_finance_budget.py
"""Tests for budget creation and variance."""
from decimal import Decimal

import pytest

from app.modules.finance.services import create_budget, get_budget_variance


@pytest.mark.asyncio
async def test_create_budget_with_lines(db_session, test_org_node, test_user):
    lines = [
        {"month": m, "allocated_amount": Decimal("100000")}
        for m in range(1, 13)
    ]
    budget = await create_budget(
        db_session,
        name="Marketing Budget FY27",
        financial_year="2026-27",
        total_amount=Decimal("1200000"),
        lines=lines,
        org_node_id=test_org_node.id,
        created_by=test_user.id,
    )
    await db_session.commit()

    assert budget.id is not None
    assert budget.total_amount == Decimal("1200000")

    variance = await get_budget_variance(db_session, budget.id)
    assert len(variance) == 12
    assert variance[0]["allocated"] == 100000.0
    assert variance[0]["variance"] == 100000.0  # nothing spent yet
```

- [ ] **Step 4: Create Text-to-SQL test**

```python
# backend/tests/test_reporting_text_to_sql.py
"""Tests for Text-to-SQL safety validation."""
import pytest

from app.modules.reporting.text_to_sql import clean_sql, validate_sql_safety


def test_clean_sql_removes_markdown_fences():
    raw = "```sql\nSELECT * FROM hr_employee;\n```"
    assert clean_sql(raw) == "SELECT * FROM hr_employee;"


def test_clean_sql_passthrough():
    raw = "SELECT * FROM hr_employee LIMIT 10"
    assert clean_sql(raw) == raw


def test_validate_blocks_insert():
    error = validate_sql_safety("INSERT INTO hr_employee (full_name) VALUES ('test')")
    assert error is not None
    assert "INSERT" in error


def test_validate_blocks_drop():
    error = validate_sql_safety("DROP TABLE hr_employee")
    assert error is not None


def test_validate_blocks_delete():
    error = validate_sql_safety("DELETE FROM hr_employee WHERE id = 1")
    assert error is not None


def test_validate_allows_select():
    error = validate_sql_safety('SELECT "full_name", "email_official" FROM "hr_employee" LIMIT 100')
    assert error is None


def test_validate_blocks_truncate():
    error = validate_sql_safety("TRUNCATE TABLE hr_employee")
    assert error is not None


# --- Multi-company isolation ---

@pytest.mark.asyncio
async def test_saved_report_company_isolation(db_session, rmcpl_org_node, scpl_org_node, rmcpl_user, scpl_user, superadmin_user):
    """
    Verify that saved reports are isolated by company:
    - RMCPL user creates a saved report
    - SCPL user should NOT see it in their list
    - Superadmin should see all
    """
    from app.modules.reporting.models import RptSavedReport

    # RMCPL user creates a report
    report = RptSavedReport(
        name="RMCPL Monthly Sales",
        report_type="table",
        module="sales",
        config={"columns": ["month", "amount"]},
        is_public=False,
        owner_id=rmcpl_user.id,
        org_node_id=rmcpl_org_node.id,
        created_by=rmcpl_user.id,
    )
    db_session.add(report)
    await db_session.commit()

    # SCPL user queries their reports - should not see RMCPL's report
    scpl_reports = (await db_session.scalars(
        select(RptSavedReport).where(
            RptSavedReport.org_node_id == scpl_org_node.id,
        )
    )).all()
    assert len(scpl_reports) == 0

    # RMCPL user queries their reports - should see it
    rmcpl_reports = (await db_session.scalars(
        select(RptSavedReport).where(
            RptSavedReport.org_node_id == rmcpl_org_node.id,
        )
    )).all()
    assert len(rmcpl_reports) == 1
    assert rmcpl_reports[0].name == "RMCPL Monthly Sales"

    # Superadmin queries all reports (no org_node filter) - should see all
    all_reports = (await db_session.scalars(select(RptSavedReport))).all()
    assert len(all_reports) >= 1
```

- [ ] **Step 5: Create bulk upload test**

```python
# backend/tests/test_admin_bulk_upload.py
"""Tests for the bulk upload validation engine."""
import pytest

from app.modules.admin.bulk_upload import get_csv_template, parse_and_validate


@pytest.mark.asyncio
async def test_employee_validation_missing_name(db_session, test_org_node):
    csv_content = "full_name,address_line1,city,country,date_of_joining\n,123 Main St,Mumbai,India,2024-01-15\n"
    result = await parse_and_validate(csv_content, "employee", db_session, test_org_node.id)
    assert result["error_rows"] == 1
    assert result["errors"][0]["field"] == "full_name"


@pytest.mark.asyncio
async def test_employee_validation_valid_row(db_session, test_org_node):
    csv_content = "full_name,address_line1,city,country,date_of_joining\nJohn Doe,123 Main St,Mumbai,India,2024-01-15\n"
    result = await parse_and_validate(csv_content, "employee", db_session, test_org_node.id)
    assert result["valid_rows"] == 1
    assert result["error_rows"] == 0


@pytest.mark.asyncio
async def test_employee_validation_bad_date(db_session, test_org_node):
    csv_content = "full_name,address_line1,city,country,date_of_joining\nJane Doe,456 Oak Ave,Delhi,India,not-a-date\n"
    result = await parse_and_validate(csv_content, "employee", db_session, test_org_node.id)
    assert result["error_rows"] == 1
    assert any(e["field"] == "date_of_joining" for e in result["errors"])


def test_csv_template_employee():
    template = get_csv_template("employee")
    assert "full_name" in template
    assert "biometric_machine_id" in template


def test_csv_template_unknown_entity():
    with pytest.raises(ValueError):
        get_csv_template("nonexistent_entity")


@pytest.mark.asyncio
async def test_region_validation(db_session, test_org_node):
    csv_content = "name,code\nWestern Region,WR\n"
    result = await parse_and_validate(csv_content, "region", db_session, test_org_node.id)
    assert result["valid_rows"] == 1


@pytest.mark.asyncio
async def test_region_validation_missing_name(db_session, test_org_node):
    csv_content = "name,code\n,WR\n"
    result = await parse_and_validate(csv_content, "region", db_session, test_org_node.id)
    assert result["error_rows"] == 1
```

- [ ] **Step 6: Create Document Store test**

```python
# backend/tests/test_docstore.py
"""Tests for Document Store module."""
import uuid

import pytest

from app.modules.docstore.models import DocFile, DocFileType, DocTag


@pytest.mark.asyncio
async def test_create_file_record(db_session, test_org_node, test_user):
    f = DocFile(
        name="test-contract.pdf",
        original_name="test-contract.pdf",
        file_type=DocFileType.CONTRACT,
        mime_type="application/pdf",
        size_bytes=1024,
        storage_path="/app/uploads/documents/test/test.pdf",
        uploaded_by=test_user.id,
        org_node_id=test_org_node.id,
    )
    db_session.add(f)
    await db_session.commit()

    result = await db_session.get(DocFile, f.id)
    assert result is not None
    assert result.file_type == DocFileType.CONTRACT
    assert result.is_deleted is False


@pytest.mark.asyncio
async def test_create_tag(db_session, test_org_node):
    tag = DocTag(name="Legal", color="#ef4444", org_node_id=test_org_node.id)
    db_session.add(tag)
    await db_session.commit()
    assert tag.id is not None


@pytest.mark.asyncio
async def test_file_tag_association(db_session, test_org_node, test_user):
    tag = DocTag(name="Urgent", color="#f59e0b", org_node_id=test_org_node.id)
    db_session.add(tag)
    await db_session.flush()

    f = DocFile(
        name="nda.pdf", original_name="nda.pdf",
        file_type=DocFileType.NDA, storage_path="/tmp/nda.pdf",
        uploaded_by=test_user.id, org_node_id=test_org_node.id,
    )
    f.tags.append(tag)
    db_session.add(f)
    await db_session.commit()
    await db_session.refresh(f)

    assert len(f.tags) == 1
    assert f.tags[0].name == "Urgent"


@pytest.mark.asyncio
async def test_soft_delete(db_session, test_org_node, test_user):
    from datetime import datetime
    f = DocFile(
        name="delete-me.pdf", original_name="delete-me.pdf",
        file_type=DocFileType.OTHER, storage_path="/tmp/del.pdf",
        uploaded_by=test_user.id, org_node_id=test_org_node.id,
    )
    db_session.add(f)
    await db_session.flush()

    f.is_deleted = True
    f.deleted_at = datetime.utcnow()
    f.deleted_by = test_user.id
    await db_session.commit()
    await db_session.refresh(f)

    assert f.is_deleted is True
    assert f.deleted_at is not None
```

- [ ] **Step 7: Commit**

```bash
git add backend/tests/
git commit -m "test: add tests for HR, Finance, Reporting, Admin bulk upload, Document Store"
```

---

## Task 11: Frontend Pages (Stubs)

Frontend pages follow the same pattern established in Phase 0: Next.js App Router pages using shared DataTable, EntityForm, and ApprovalTimeline components. Each page is a stub that connects to the corresponding backend API.

- [ ] **Step 1: Create HR frontend pages**

Create page stubs for:
- `frontend/app/(app)/hr/employees/page.tsx` - DataTable listing employees with search/filter
- `frontend/app/(app)/hr/employees/[id]/page.tsx` - EntityForm for employee detail/edit
- `frontend/app/(app)/hr/attendance/page.tsx` - DataTable with date picker + sync button. Include the following comment in the page component:

```tsx
// Integration status: biometric_devices = pending
// Red banner will show: "Attendance: Biometric device integration pending"
// (Uses Phase 0's IntegrationBanner component which reads ModuleIntegrationStatus)
// The /api/hr/attendance/sync endpoint accepts push data from biometric devices
// Device protocol and format to be determined during on-site configuration
```

> **NOTE (biometric sync):** The biometric sync endpoint (`POST /api/hr/attendance/sync`) stays abstract. The integration status for "biometric_devices" remains "pending" in the `module_integration_status` table (Phase 0). Phase 0's `IntegrationBanner` component (red exclamation icon) will automatically display on the HR attendance page: "Attendance: Biometric device integration pending". The actual device protocol, push format, and middleware configuration will be determined during on-site deployment.
- `frontend/app/(app)/hr/leave/page.tsx` - DataTable for leave requests + new request button
- `frontend/app/(app)/hr/payroll/page.tsx` - Payroll run dashboard with month/year selector

- [ ] **Step 2: Create Finance frontend pages**

Create page stubs for:
- `frontend/app/(app)/finance/budgets/page.tsx` - Budget list with nested month breakdown
- `frontend/app/(app)/finance/budgets/new/page.tsx` - Budget creation with 12 month allocation inputs
- `frontend/app/(app)/finance/expenses/page.tsx` - Expense request list with status filters
- `frontend/app/(app)/finance/expenses/new/page.tsx` - Expense form with line items + receipt upload
- `frontend/app/(app)/finance/tally/pl/page.tsx` - Real-time P&L display from Tally
- `frontend/app/(app)/finance/tally/outstanding/page.tsx` - Receivables/payables cards

- [ ] **Step 3: Create Reporting frontend pages**

Create page stubs for:
- `frontend/app/(app)/reporting/dashboard/page.tsx` - Unified dashboard with widget grid
- `frontend/app/(app)/reporting/text-to-sql/page.tsx` - Table selector, natural language input, SQL preview, results grid (mirrors New ERP TextToQuery.aspx UI)
- `frontend/app/(app)/reporting/builder/page.tsx` - Custom report builder
- `frontend/app/(app)/reporting/scheduled/page.tsx` - Scheduled report management

- [ ] **Step 4: Create Admin frontend pages**

Create page stubs for:
- `frontend/app/(app)/admin/masters/page.tsx` - Grid of all master entity types
- `frontend/app/(app)/admin/masters/[entity]/page.tsx` - Dynamic DataTable for any master
- `frontend/app/(app)/admin/bulk-upload/page.tsx` - Upload wizard: select entity -> upload CSV -> preview validation -> confirm/reject
- `frontend/app/(app)/admin/tasks/page.tsx` - Task list with Kanban/table toggle
- `frontend/app/(app)/admin/notices/page.tsx` - Notice board with pinned items
- `frontend/app/(app)/admin/holidays/page.tsx` - Holiday calendar

- [ ] **Step 5: Create Document Store frontend pages**

Create page stubs for:
- `frontend/app/(app)/documents/page.tsx` - File grid/list with tag filter + search
- `frontend/app/(app)/documents/upload/page.tsx` - Upload form with file type + tags

- [ ] **Step 6: Commit**

```bash
git add frontend/app/
git commit -m "feat(frontend): add Phase 4 page stubs for HR, Finance, Reporting, Admin, Documents"
```

---

## Summary

| Module | Tables | Routes | Key Business Logic |
|---|---|---|---|
| **9: HR & Payroll** | hr_employee, hr_attendance, hr_attendance_status, hr_leave_type, hr_designation_leave_quota, hr_leave_request, hr_leave_balance, hr_holiday, hr_weekly_off, hr_salary_head, hr_employee_salary_head, hr_payroll_run, hr_payslip, hr_loan, hr_loan_repayment | 11 endpoints | Biometric sync, leave approval via Phase 0 engine, payroll calculation (PF/ESI/TDS), pay slip PDF (reportlab) |
| **10: Finance & Budgets** | fin_account_group_head, fin_expense_head, fin_budget, fin_budget_line, fin_expense_request, fin_expense_line_item, fin_tally_snapshot | 7 endpoints | Budget monthly allocation, expense multi-stage approval via Phase 0 engine (verify->authority->accounts), Tally P&L/outstanding cache |
| **11: Reporting & BI** | rpt_saved_report, rpt_scheduled_report, rpt_dashboard_config, rpt_text_to_sql_log | 8 endpoints | Text-to-SQL (ported from New ERP Claude/), unified dashboard (ERP + Tally via finance.api), scheduled report cron runner, PDF/XLSX/CSV generation |
| **12: Admin & Platform** | adm_region, adm_territory, adm_area, adm_designation, adm_department, adm_division, adm_industry, adm_location, adm_grade, adm_bulk_upload_log, adm_task, adm_task_checklist, adm_task_time_log, adm_notice | Dynamic CRUD + bulk upload | 13-entity bulk upload with validation, task management with time logs, notice board. Router extends Phase 0's existing admin router (same file). |
| **13: Document Store** | doc_file, doc_tag, doc_file_tag, doc_audit_log | 10 endpoints | File upload/download (local FS), tagging, soft delete, audit trail |

**Total new tables:** 41
**Total new API endpoints:** ~55 (including admin master CRUD, bulk upload, tasks, notices, holidays, dashboard data)
**Tests:** 14 test files covering models, services, validation, and multi-company isolation

**Cross-module interactions:**

| From | To | Call | Purpose |
|---|---|---|---|
| HR (leave request) | Phase 0 approval engine | `approval_service.submit_for_approval(entity_type="leave_request", ...)` | Route leave request through configured approval chain |
| Finance (expense request) | Phase 0 approval engine | `approval_service.submit_for_approval(entity_type="expense_request", ...)` | Route expense through verify -> authority -> accounts chain |
| Finance (expense request) | HR public API | `hr.api.get_employee_by_user_id()` | Resolve employee record for expense submitter |
| Reporting (dashboard) | Finance public API | `finance.api.get_latest_tally_snapshot(company_id)` | Read cached P&L, outstanding receivables/payables, stock values |
| Reporting (scheduler) | Reporting text_to_sql | `text_to_sql.execute_query()` | Execute saved report queries on cron schedule |
| Admin (holidays) | HR models | `HrHoliday` | Holiday CRUD lives in HR models, managed via admin router |

**Dependencies on other phases:**
- Phase 0: core models (User, OrgNode, Role), approval engine (`submit_for_approval`, `take_action`), notification service, auth dependencies, admin router (extended, not recreated)
- Tally Bridge (Phase 0): Finance module reads P&L, outstanding, cost centres; Reporting reads cached snapshots
- Phase 3: FastAPI lifespan pattern (report scheduler runs alongside outreach background tasks)
- No dependencies on Phase 1 or Phase 2 (can be built in parallel)

**Build order within Phase 4:**
1. Admin models (other modules reference designation, department, division, location, grade)
2. HR & Payroll (references admin master IDs)
3. Finance & Budgets (references HR employee for expense requests)
4. Document Store (standalone)
5. Reporting & BI (queries across all other modules, reads finance.api for Tally data -- must be built last)
