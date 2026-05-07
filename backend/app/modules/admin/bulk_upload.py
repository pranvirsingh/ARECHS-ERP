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
