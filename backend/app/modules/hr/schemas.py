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
    employee_code: Optional[str] = None
    full_name: str
    gender: Optional[str] = None
    date_of_birth: Optional[date] = None
    email_official: Optional[str] = None
    mobile_official: Optional[str] = None
    employee_type: str
    employee_status: str
    date_of_joining: Optional[date] = None
    biometric_machine_id: Optional[str] = None
    ctc: Optional[Decimal] = None
    net_pay: Optional[Decimal] = None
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
    punch_in: Optional[datetime] = None
    punch_out: Optional[datetime] = None
    status_id: Optional[uuid.UUID] = None
    source: str
    remarks: Optional[str] = None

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
    reason: Optional[str] = None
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
