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


# ---------------------------------------------------------------------------
# Hiring / Recruitment
# ---------------------------------------------------------------------------

class HrHiringRequest(Base, UUIDMixin, TimestampMixin):
    """Hiring/recruitment request. Source: New ERP Tbl_Hiring_Request"""
    __tablename__ = "hr_hiring_request"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    request_number: Mapped[str | None] = mapped_column(String(50), index=True)
    designation_id: Mapped[str | None] = mapped_column(String(50))
    department_id: Mapped[str | None] = mapped_column(String(50))
    department_name: Mapped[str | None] = mapped_column(String(255))
    employment_type: Mapped[str | None] = mapped_column(String(50))  # full_time, contract, intern
    work_location: Mapped[str | None] = mapped_column(String(255))
    probation_period_months: Mapped[int | None] = mapped_column(Integer)
    requirement_priority: Mapped[str | None] = mapped_column(String(30))  # low, medium, high, critical
    salary_range: Mapped[str | None] = mapped_column(String(100))
    is_within_budget: Mapped[bool] = mapped_column(Boolean, default=True)
    job_description: Mapped[str | None] = mapped_column(Text)
    kpi: Mapped[str | None] = mapped_column(Text)
    kra: Mapped[str | None] = mapped_column(Text)
    key_responsibilities: Mapped[str | None] = mapped_column(Text)
    key_skills: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    # draft, pending_manager, pending_hr, approved, rejected, filled, cancelled

    history = relationship("HrHiringRequestHistory", back_populates="request", cascade="all, delete-orphan")
    interviews = relationship("HrJobInterview", back_populates="hiring_request")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class HrHiringRequestHistory(Base, UUIDMixin, TimestampMixin):
    """Approval history for hiring request. Source: New ERP Tbl_Hiring_Request_History"""
    __tablename__ = "hr_hiring_request_history"

    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("hr_hiring_request.id"), index=True)
    action_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    action_role: Mapped[str | None] = mapped_column(String(50))
    action_type: Mapped[str | None] = mapped_column(String(30))  # approve, reject, escalate
    previous_status: Mapped[str | None] = mapped_column(String(30))
    new_status: Mapped[str | None] = mapped_column(String(30))
    remarks: Mapped[str | None] = mapped_column(Text)

    request = relationship("HrHiringRequest", back_populates="history")


# ---------------------------------------------------------------------------
# Interviews
# ---------------------------------------------------------------------------

class HrJobInterview(Base, UUIDMixin, TimestampMixin):
    """Job interview candidate. Source: New ERP Tbl_Job_Interview"""
    __tablename__ = "hr_job_interview"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    hiring_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("hr_hiring_request.id"))
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(255))
    mobile: Mapped[str | None] = mapped_column(String(50))
    gender: Mapped[str | None] = mapped_column(String(20))
    designation_applied: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    reference_source: Mapped[str | None] = mapped_column(String(100))
    interview_type: Mapped[str | None] = mapped_column(String(50))  # walk_in, scheduled, referral
    resume_path: Mapped[str | None] = mapped_column(String(500))
    final_status: Mapped[str] = mapped_column(String(30), default="scheduled")
    # scheduled, in_progress, selected, rejected, on_hold
    offer_letter_no: Mapped[str | None] = mapped_column(String(100))
    appointment_letter_no: Mapped[str | None] = mapped_column(String(100))
    joining_date: Mapped[date | None] = mapped_column(Date)
    offered_salary: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    rounds = relationship("HrInterviewRound", back_populates="interview", cascade="all, delete-orphan")
    hiring_request = relationship("HrHiringRequest", back_populates="interviews")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class HrInterviewRound(Base, UUIDMixin, TimestampMixin):
    """Interview round details. Source: New ERP Tbl_Job_Interview_Round"""
    __tablename__ = "hr_interview_round"

    interview_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("hr_job_interview.id"), index=True)
    interviewer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    round_number: Mapped[int | None] = mapped_column(Integer)
    round_date: Mapped[date | None] = mapped_column(Date)
    round_status: Mapped[str | None] = mapped_column(String(30))  # passed, failed, pending
    remarks: Mapped[str | None] = mapped_column(Text)

    interview = relationship("HrJobInterview", back_populates="rounds")


# ---------------------------------------------------------------------------
# Performance Evaluation
# ---------------------------------------------------------------------------

class HrEvaluation(Base, UUIDMixin, TimestampMixin):
    """Employee performance evaluation/appraisal. Source: New ERP Tbl_Employee_Evaluation"""
    __tablename__ = "hr_evaluation"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"), index=True)
    evaluation_period: Mapped[str | None] = mapped_column(String(50))  # Q1-2026, FY2025-26
    strengths: Mapped[str | None] = mapped_column(Text)
    weaknesses: Mapped[str | None] = mapped_column(Text)
    kra: Mapped[str | None] = mapped_column(Text)
    kpi: Mapped[str | None] = mapped_column(Text)
    training_details: Mapped[str | None] = mapped_column(Text)
    skill_development: Mapped[str | None] = mapped_column(Text)
    next_position: Mapped[str | None] = mapped_column(String(100))
    behaviour_aspects: Mapped[str | None] = mapped_column(Text)
    increment_monthly: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    forward_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    status: Mapped[str] = mapped_column(String(30), default="draft")

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# ---------------------------------------------------------------------------
# Resignation / Offboarding
# ---------------------------------------------------------------------------

class HrResignation(Base, UUIDMixin, TimestampMixin):
    """Employee resignation. Source: New ERP Tbl_Resignation"""
    __tablename__ = "hr_resignation"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"), index=True)
    last_working_day: Mapped[date | None] = mapped_column(Date)
    notice_period_months: Mapped[int | None] = mapped_column(Integer)
    notice_bargain_days: Mapped[int | None] = mapped_column(Integer)
    resignation_type: Mapped[str | None] = mapped_column(String(50))  # voluntary, termination, retirement
    reason_for_leaving: Mapped[str | None] = mapped_column(Text)
    transition_plan: Mapped[str | None] = mapped_column(Text)
    handover_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    asset_return_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    experience_rating: Mapped[int | None] = mapped_column(Integer)  # 1-5
    honest_feedback: Mapped[str | None] = mapped_column(Text)
    manager_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    hr_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="submitted")

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


# ---------------------------------------------------------------------------
# Travel Requests & Expenses
# ---------------------------------------------------------------------------

class HrTravelRequest(Base, UUIDMixin, TimestampMixin):
    """Travel request with plan and expenses. Source: New ERP Tbl_Travel_Request"""
    __tablename__ = "hr_travel_request"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"), index=True)
    request_number: Mapped[str | None] = mapped_column(String(50), index=True)
    travel_purpose: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    destination_city: Mapped[str | None] = mapped_column(String(100))
    destination_state: Mapped[str | None] = mapped_column(String(100))
    destination_country: Mapped[str | None] = mapped_column(String(100))
    advance_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    is_advance_required: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="draft")

    plans = relationship("HrTravelPlan", back_populates="request", cascade="all, delete-orphan")
    expenses = relationship("HrTravelExpense", back_populates="request", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class HrTravelPlan(Base, UUIDMixin, TimestampMixin):
    """Daily travel plan. Source: New ERP Tbl_Travel_Request_Plan"""
    __tablename__ = "hr_travel_plan"

    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("hr_travel_request.id"), index=True)
    travel_date: Mapped[date | None] = mapped_column(Date)
    party_name: Mapped[str | None] = mapped_column(String(255))
    product: Mapped[str | None] = mapped_column(String(255))
    expected_output: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)

    request = relationship("HrTravelRequest", back_populates="plans")


class HrTravelExpense(Base, UUIDMixin, TimestampMixin):
    """Travel expense line. Source: New ERP Tbl_Travel_Request_Expenses"""
    __tablename__ = "hr_travel_expense"

    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("hr_travel_request.id"), index=True)
    expense_head: Mapped[str | None] = mapped_column(String(255))
    applied_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    receipt_path: Mapped[str | None] = mapped_column(String(500))

    request = relationship("HrTravelRequest", back_populates="expenses")


# ---------------------------------------------------------------------------
# Complaints (Internal HR)
# ---------------------------------------------------------------------------

class HrComplaint(Base, UUIDMixin, TimestampMixin):
    """Internal employee complaint. Source: New ERP Tbl_Complaint.
    Separate from QC product complaints and Sales service complaints."""
    __tablename__ = "hr_complaint"

    org_node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True)
    complaint_number: Mapped[str | None] = mapped_column(String(50), index=True)
    complaint_date: Mapped[date | None] = mapped_column(Date)
    complaint_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    complaint_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    complaint_type: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str | None] = mapped_column(String(20))
    document_path: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(30), default="open")

    actions = relationship("HrComplaintAction", back_populates="complaint", cascade="all, delete-orphan")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class HrComplaintAction(Base, UUIDMixin, TimestampMixin):
    """Action taken on complaint. Source: New ERP Tbl_Complaint_status"""
    __tablename__ = "hr_complaint_action"

    complaint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("hr_complaint.id"), index=True)
    action_taken: Mapped[str | None] = mapped_column(Text)
    action_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    document_path: Mapped[str | None] = mapped_column(String(500))
    new_status: Mapped[str | None] = mapped_column(String(30))

    complaint = relationship("HrComplaint", back_populates="actions")


# ---------------------------------------------------------------------------
# Employee Checklist
# ---------------------------------------------------------------------------

class HrEmployeeChecklist(Base, UUIDMixin, TimestampMixin):
    """Employee checklist items. Source: New ERP Tbl_Employee_Check_List"""
    __tablename__ = "hr_employee_checklist"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"), index=True)
    frequency: Mapped[str | None] = mapped_column(String(50))  # daily, weekly, monthly
    task: Mapped[str | None] = mapped_column(Text)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    remarks: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
