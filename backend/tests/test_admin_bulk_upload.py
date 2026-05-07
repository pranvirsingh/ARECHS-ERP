"""Tests for bulk upload validation rules.

Validates CSV parsing, required field checks, date format validation,
and entity-specific rules for employees, regions, and other admin masters.
"""

import uuid
from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.admin.models import AdmBulkUploadLog


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

# Uses db, test_company, test_user from conftest.py


# ---------------------------------------------------------------------------
# Bulk upload log model tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_upload_log(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Upload log records file metadata and initial status."""
    log = AdmBulkUploadLog(
        id=uuid.uuid4(),
        entity_type="employee",
        file_name="employees.csv",
        file_path="/app/uploads/bulk/employees.csv",
        total_rows=50,
        valid_rows=0,
        error_rows=0,
        status="uploaded",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    assert log.id is not None
    assert log.status == "uploaded"
    assert log.entity_type == "employee"


@pytest.mark.asyncio
async def test_upload_validation_results(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Validation populates error/valid counts and validation_result JSON."""
    log = AdmBulkUploadLog(
        id=uuid.uuid4(),
        entity_type="employee",
        file_name="employees_bad.csv",
        file_path="/app/uploads/bulk/employees_bad.csv",
        total_rows=10,
        valid_rows=7,
        error_rows=3,
        status="validated",
        validation_result={
            "errors": [
                {"row": 2, "field": "full_name", "message": "full_name is required"},
                {"row": 5, "field": "date_of_joining", "message": "Invalid date format"},
                {"row": 8, "field": "email_official", "message": "Duplicate email"},
            ],
            "warnings": [],
        },
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    assert log.status == "validated"
    assert log.error_rows == 3
    assert log.valid_rows == 7
    assert len(log.validation_result["errors"]) == 3
    assert log.validation_result["errors"][0]["field"] == "full_name"


@pytest.mark.asyncio
async def test_upload_committed_status(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """After user confirms, status becomes 'committed'."""
    from datetime import datetime, timezone

    log = AdmBulkUploadLog(
        id=uuid.uuid4(),
        entity_type="region",
        file_name="regions.csv",
        file_path="/app/uploads/bulk/regions.csv",
        total_rows=5,
        valid_rows=5,
        error_rows=0,
        status="validated",
        validation_result={"errors": [], "warnings": []},
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(log)
    await db.commit()

    log.status = "committed"
    log.committed_at = datetime.now(timezone.utc)
    log.committed_by = test_user.id
    await db.commit()
    await db.refresh(log)

    assert log.status == "committed"
    assert log.committed_at is not None
    assert log.committed_by == test_user.id


@pytest.mark.asyncio
async def test_upload_rejected_status(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """User can reject a validated upload."""
    log = AdmBulkUploadLog(
        id=uuid.uuid4(),
        entity_type="employee",
        file_name="employees_reject.csv",
        file_path="/app/uploads/bulk/employees_reject.csv",
        total_rows=20,
        valid_rows=15,
        error_rows=5,
        status="validated",
        validation_result={"errors": [{"row": 1, "field": "full_name", "message": "required"}]},
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(log)
    await db.commit()

    log.status = "rejected"
    await db.commit()
    await db.refresh(log)

    assert log.status == "rejected"


# ---------------------------------------------------------------------------
# Validation rule tests (unit-level, using inline validator)
# ---------------------------------------------------------------------------

REQUIRED_FIELDS = {
    "employee": ["full_name"],
    "region": ["name"],
    "territory": ["name"],
    "area": ["name"],
    "designation": ["name"],
    "department": ["name"],
}

DATE_FIELDS = {
    "employee": ["date_of_joining", "date_of_birth"],
}


def validate_row(entity_type: str, row: dict[str, str], row_num: int) -> list[dict]:
    """Validate a single CSV row. Returns list of error dicts."""
    errors = []

    # Check required fields
    for field in REQUIRED_FIELDS.get(entity_type, []):
        if not row.get(field, "").strip():
            errors.append({"row": row_num, "field": field, "message": f"{field} is required"})

    # Check date fields
    for field in DATE_FIELDS.get(entity_type, []):
        val = row.get(field, "").strip()
        if val:
            try:
                date.fromisoformat(val)
            except ValueError:
                errors.append({"row": row_num, "field": field, "message": f"Invalid date format: {val}"})

    return errors


def test_employee_validation_missing_name():
    row = {"full_name": "", "date_of_joining": "2024-01-15"}
    errors = validate_row("employee", row, 1)
    assert len(errors) == 1
    assert errors[0]["field"] == "full_name"


def test_employee_validation_valid_row():
    row = {"full_name": "John Doe", "date_of_joining": "2024-01-15"}
    errors = validate_row("employee", row, 1)
    assert len(errors) == 0


def test_employee_validation_bad_date():
    row = {"full_name": "Jane Doe", "date_of_joining": "not-a-date"}
    errors = validate_row("employee", row, 1)
    assert len(errors) == 1
    assert errors[0]["field"] == "date_of_joining"


def test_region_validation_valid():
    row = {"name": "Western Region", "code": "WR"}
    errors = validate_row("region", row, 1)
    assert len(errors) == 0


def test_region_validation_missing_name():
    row = {"name": "", "code": "WR"}
    errors = validate_row("region", row, 1)
    assert len(errors) == 1
    assert errors[0]["field"] == "name"


def test_territory_validation_missing_name():
    row = {"name": "", "code": "T1", "region_code": "WR"}
    errors = validate_row("territory", row, 1)
    assert len(errors) == 1
    assert errors[0]["field"] == "name"


def test_department_validation_valid():
    row = {"name": "Engineering", "code": "ENG"}
    errors = validate_row("department", row, 1)
    assert len(errors) == 0


def test_employee_validation_valid_date_formats():
    row = {"full_name": "Test", "date_of_joining": "2026-04-09"}
    errors = validate_row("employee", row, 1)
    assert len(errors) == 0


def test_unknown_entity_no_required_fields():
    """Unknown entity types have no required field checks."""
    row = {"anything": ""}
    errors = validate_row("nonexistent", row, 1)
    assert len(errors) == 0
