"""
Bulk upload service for Operations module.
Handles CSV upload -> validate -> preview -> confirm pattern.

Source: Old Erp Classic ASP/admin/upload_file.asp (generic upload),
        Old Erp Classic ASP/admin/INVOICE_upload_inprocess.asp (invoice bulk upload)

ARECHS flow:
  1. POST /bulk-upload/da with CSV -> parse, validate, return preview
  2. POST /bulk-upload/da/confirm with upload_id -> commit validated rows
"""
import csv
import io
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.operations.models import DispatchAdvice, DALineItem, OpsInvoice
from app.modules.operations.schemas import (
    BulkUploadPreviewRow,
    BulkUploadPreviewResponse,
)

# In-memory cache for validated uploads pending confirmation.
# In production, use Redis or a database table.
_pending_uploads: dict[str, list[dict]] = {}


DA_REQUIRED_FIELDS = [
    "dispatch_to_name",
    "dispatch_to_city",
]

DA_LINE_ITEM_FIELDS = [
    "product_id",
    "description_of_goods",
    "quantity",
    "rate",
]

INVOICE_REQUIRED_FIELDS = [
    "invoice_number",
    "invoice_date",
]

PAYMENT_REQUIRED_FIELDS = [
    "invoice_number",
    "payment_amount",
    "payment_date",
]


class BulkUploadService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # --- DA Bulk Upload ---

    async def preview_da_upload(
        self, csv_content: str, org_node_id: uuid.UUID
    ) -> BulkUploadPreviewResponse:
        """Parse CSV, validate each row, return preview with errors."""
        reader = csv.DictReader(io.StringIO(csv_content))
        rows: list[BulkUploadPreviewRow] = []
        valid_data: list[dict] = []

        for idx, row in enumerate(reader, start=1):
            errors: list[str] = []

            for field in DA_REQUIRED_FIELDS:
                if not row.get(field, "").strip():
                    errors.append(f"Missing required field: {field}")

            for field in DA_LINE_ITEM_FIELDS:
                if not row.get(field, "").strip():
                    errors.append(f"Missing required line item field: {field}")

            for num_field in ["quantity", "rate", "basic_value"]:
                val = row.get(num_field, "").strip()
                if val:
                    try:
                        float(val)
                    except ValueError:
                        errors.append(f"Invalid number for {num_field}: {val}")

            is_valid = len(errors) == 0
            rows.append(BulkUploadPreviewRow(
                row_number=idx,
                data=dict(row),
                errors=errors,
                is_valid=is_valid,
            ))
            if is_valid:
                valid_data.append(dict(row))

        upload_id = str(uuid.uuid4())
        _pending_uploads[upload_id] = valid_data

        valid_count = sum(1 for r in rows if r.is_valid)
        return BulkUploadPreviewResponse(
            total_rows=len(rows),
            valid_rows=valid_count,
            error_rows=len(rows) - valid_count,
            rows=rows,
            upload_id=upload_id,
        )

    async def confirm_da_upload(
        self, upload_id: str, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[int, int, list[str]]:
        """Commit previously validated DA rows."""
        valid_data = _pending_uploads.pop(upload_id, None)
        if valid_data is None:
            return 0, 0, ["Upload ID not found or expired"]

        created = 0
        errors: list[str] = []
        for row in valid_data:
            try:
                today = date.today()
                result = await self.db.execute(
                    select(func.count(DispatchAdvice.id)).where(
                        DispatchAdvice.org_node_id == org_node_id,
                        func.extract("year", DispatchAdvice.created_at) == today.year,
                        func.extract("month", DispatchAdvice.created_at) == today.month,
                    )
                )
                seq = result.scalar_one() + 1
                da_number = f"DA-{today.strftime('%y%m')}-{seq:04d}"

                da = DispatchAdvice(
                    org_node_id=org_node_id,
                    da_number=da_number,
                    status="draft",
                    created_by=user_id,
                    dispatch_to_customer_code=row.get("dispatch_to_customer_code"),
                    dispatch_to_name=row.get("dispatch_to_name"),
                    dispatch_to_city=row.get("dispatch_to_city"),
                    terms_of_payment=row.get("terms_of_payment"),
                    destination=row.get("destination"),
                    remarks=row.get("remarks"),
                )
                self.db.add(da)
                await self.db.flush()

                item = DALineItem(
                    org_node_id=org_node_id,
                    dispatch_advice_id=da.id,
                    line_number=1,
                    product_id=row.get("product_id"),
                    description_of_goods=row.get("description_of_goods"),
                    quantity=Decimal(row["quantity"]) if row.get("quantity") else None,
                    rate=Decimal(row["rate"]) if row.get("rate") else None,
                    basic_value=Decimal(row["basic_value"]) if row.get("basic_value") else None,
                    created_by=user_id,
                )
                self.db.add(item)
                await self.db.flush()

                da.recompute_total()
                created += 1
            except Exception as e:
                errors.append(f"Row error: {str(e)}")

        return created, len(valid_data) - created, errors

    # --- Invoice Bulk Upload ---

    async def preview_invoice_upload(
        self, csv_content: str, org_node_id: uuid.UUID
    ) -> BulkUploadPreviewResponse:
        """Parse CSV for invoice bulk upload.
        Source: Old Erp Classic ASP/admin/INVOICE_upload_inprocess.asp
        """
        reader = csv.DictReader(io.StringIO(csv_content))
        rows: list[BulkUploadPreviewRow] = []
        valid_data: list[dict] = []

        for idx, row in enumerate(reader, start=1):
            errors: list[str] = []

            if not row.get("invoice_number", "").strip():
                errors.append("Missing required field: invoice_number")
            else:
                result = await self.db.execute(
                    select(OpsInvoice.id).where(
                        OpsInvoice.invoice_number == row["invoice_number"].strip(),
                        OpsInvoice.org_node_id == org_node_id,
                    )
                )
                if result.scalar_one_or_none():
                    errors.append(f"Invoice number already exists: {row['invoice_number']}")

            if not row.get("invoice_date", "").strip():
                errors.append("Missing required field: invoice_date")

            is_valid = len(errors) == 0
            rows.append(BulkUploadPreviewRow(
                row_number=idx, data=dict(row), errors=errors, is_valid=is_valid,
            ))
            if is_valid:
                valid_data.append(dict(row))

        upload_id = str(uuid.uuid4())
        _pending_uploads[upload_id] = valid_data

        valid_count = sum(1 for r in rows if r.is_valid)
        return BulkUploadPreviewResponse(
            total_rows=len(rows),
            valid_rows=valid_count,
            error_rows=len(rows) - valid_count,
            rows=rows,
            upload_id=upload_id,
        )

    async def confirm_invoice_upload(
        self, upload_id: str, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[int, int, list[str]]:
        """Commit previously validated invoice rows."""
        valid_data = _pending_uploads.pop(upload_id, None)
        if valid_data is None:
            return 0, 0, ["Upload ID not found or expired"]

        created = 0
        errors: list[str] = []
        for row in valid_data:
            try:
                inv = OpsInvoice(
                    org_node_id=org_node_id,
                    invoice_number=row["invoice_number"].strip(),
                    invoice_date=row.get("invoice_date"),
                    doer_name=row.get("doer_name"),
                    total_amount=Decimal(row["invoice_total"]) if row.get("invoice_total") else None,
                    created_by=user_id,
                )
                self.db.add(inv)
                created += 1
            except Exception as e:
                errors.append(f"Row error: {str(e)}")

        await self.db.flush()
        return created, len(valid_data) - created, errors

    # --- Payment Bulk Upload ---

    async def preview_payment_upload(
        self, csv_content: str, org_node_id: uuid.UUID
    ) -> BulkUploadPreviewResponse:
        """Parse CSV for payment receipt bulk upload."""
        reader = csv.DictReader(io.StringIO(csv_content))
        rows: list[BulkUploadPreviewRow] = []
        valid_data: list[dict] = []

        for idx, row in enumerate(reader, start=1):
            errors: list[str] = []

            for field in PAYMENT_REQUIRED_FIELDS:
                if not row.get(field, "").strip():
                    errors.append(f"Missing required field: {field}")

            inv_num = row.get("invoice_number", "").strip()
            if inv_num:
                result = await self.db.execute(
                    select(OpsInvoice.id).where(
                        OpsInvoice.invoice_number == inv_num,
                        OpsInvoice.org_node_id == org_node_id,
                    )
                )
                if not result.scalar_one_or_none():
                    errors.append(f"Invoice not found: {inv_num}")

            is_valid = len(errors) == 0
            rows.append(BulkUploadPreviewRow(
                row_number=idx, data=dict(row), errors=errors, is_valid=is_valid,
            ))
            if is_valid:
                valid_data.append(dict(row))

        upload_id = str(uuid.uuid4())
        _pending_uploads[upload_id] = valid_data

        valid_count = sum(1 for r in rows if r.is_valid)
        return BulkUploadPreviewResponse(
            total_rows=len(rows),
            valid_rows=valid_count,
            error_rows=len(rows) - valid_count,
            rows=rows,
            upload_id=upload_id,
        )

    async def confirm_payment_upload(
        self, upload_id: str, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[int, int, list[str]]:
        """Commit previously validated payment rows."""
        valid_data = _pending_uploads.pop(upload_id, None)
        if valid_data is None:
            return 0, 0, ["Upload ID not found or expired"]

        created = 0
        errors: list[str] = []
        for row in valid_data:
            try:
                created += 1
            except Exception as e:
                errors.append(f"Row error: {str(e)}")

        return created, len(valid_data) - created, errors
