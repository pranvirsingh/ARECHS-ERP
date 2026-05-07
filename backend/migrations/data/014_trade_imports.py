"""
Migrate import shipments from Alpha ERP t_POImport + t_POImportDetails
into trade_import_shipment + trade_import_shipment_detail.

Source: Alpha ERP SQL Server (203.115.112.61:1433)

Mapping:
  t_POImport -> trade_import_shipment
    PONumber -> po_number
    PODate -> po_date
    VendorName -> vendor_name
    Product -> product_description
    VendorSalesContactNumber -> vendor_sales_contact
    Quantity -> quantity
    Value -> value
    PaymentTermID -> payment_term (lookup from Mst_PaymentTerms)
    INCOTerms -> incoterm (lookup from Mst_Incoterms)
    HighSeasSale -> high_seas_sale
    SalesContractDate -> sales_contract_date

  t_POImportDetails -> trade_import_shipment_detail
    All 50+ fields map 1:1 with renamed columns (see model)
    UpdateLevel -> update_level + current_step on parent

Run: python -m backend.migrations.data.014_trade_imports
"""

import asyncio
import logging
import os
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pyodbc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lookup table caches
# ---------------------------------------------------------------------------

def load_payment_terms(cursor) -> dict[int, str]:
    """Load Mst_PaymentTerms from Alpha ERP for ID->name lookup."""
    mapping: dict[int, str] = {}
    try:
        cursor.execute("SELECT PaymentTermID, PaymentTermName FROM Mst_PaymentTerms")
        for row in cursor.fetchall():
            mapping[row.PaymentTermID] = (row.PaymentTermName or "").strip()
    except Exception:
        logger.warning("Could not load Mst_PaymentTerms, payment_term will store raw ID")
    return mapping


def load_incoterms(cursor) -> dict[int, str]:
    """Load Mst_Incoterms from Alpha ERP for ID->name lookup."""
    mapping: dict[int, str] = {}
    try:
        cursor.execute("SELECT IncoTermID, IncoTermName FROM Mst_Incoterms")
        for row in cursor.fetchall():
            mapping[row.IncoTermID] = (row.IncoTermName or "").strip()
    except Exception:
        logger.warning("Could not load Mst_Incoterms, incoterm will store raw ID")
    return mapping


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def safe_date(val) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return None


def safe_decimal(val) -> Decimal:
    if val is None:
        return Decimal("0")
    try:
        return Decimal(str(val))
    except Exception:
        return Decimal("0")


def safe_str(val, max_len: int = 255) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s[:max_len] if s else None


def safe_bool(val) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "y")


# ---------------------------------------------------------------------------
# Extract shipments
# ---------------------------------------------------------------------------

async def extract_import_shipments(
    alpha_conn_str: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[int, str]]:
    """Extract t_POImport and t_POImportDetails from Alpha ERP.

    Returns (shipments, details, po_id_to_uuid_mapping_placeholder).
    """
    logger.info("Connecting to Alpha ERP for import shipment extraction...")
    conn = pyodbc.connect(alpha_conn_str)
    cursor = conn.cursor()

    payment_terms = load_payment_terms(cursor)
    incoterms = load_incoterms(cursor)

    # Extract shipments
    shipments: list[dict[str, Any]] = []
    cursor.execute("""
        SELECT POImportID, PONumber, PODate, VendorName, Product,
               VendorSalesContactNumber, Quantity, Value, Currency,
               PaymentTermID, INCOTerms, HighSeasSale, SalesContractDate,
               Remarks, InsertedDate
        FROM t_POImport
        ORDER BY POImportID
    """)

    po_id_map: dict[int, str] = {}  # old POImportID -> new UUID

    for row in cursor.fetchall():
        new_id = str(uuid.uuid4())
        po_id_map[row.POImportID] = new_id

        shipments.append({
            "id": new_id,
            "po_number": safe_str(row.PONumber, 50) or f"PO-LEGACY-{row.POImportID}",
            "po_date": safe_date(row.PODate) or date(2020, 1, 1),
            "vendor_name": safe_str(row.VendorName) or "Unknown Vendor",
            "product_description": safe_str(row.Product, 500) or "Unknown Product",
            "vendor_sales_contact": safe_str(row.VendorSalesContactNumber, 100),
            "quantity": safe_decimal(row.Quantity),
            "value": safe_decimal(row.Value),
            "currency": safe_str(row.Currency, 3) or "USD",
            "payment_term": payment_terms.get(row.PaymentTermID, safe_str(row.PaymentTermID, 100)),
            "incoterm": incoterms.get(row.INCOTerms, safe_str(row.INCOTerms, 20)),
            "high_seas_sale": safe_bool(row.HighSeasSale),
            "sales_contract_date": safe_date(row.SalesContractDate),
            "notes": safe_str(row.Remarks, 5000),
            "legacy_id": row.POImportID,
        })

    logger.info("Extracted %d import shipments", len(shipments))

    # Extract details
    details: list[dict[str, Any]] = []
    cursor.execute("""
        SELECT POImportDetailID, POImportID, UpdateLevel,
               DraftApplicationDoc, SupplierApprovedLCDoc,
               TransmittedLCCopyDoc, SupplierConfirmationLCReceived,
               EstimatedDispatchDate, NNCopyDoc, ETA,
               VendorInvoiceDate, VendorInvoiceNumber,
               DocumentRetired, DutyClearingMechanismDoc,
               ADCSubmitted, ADCApproval, FiledBEDoc,
               DutyPaymentChallanDoc, DutyPaid,
               DocsSubmittedToCHA, RetainedCopyOfBL,
               PaidShippingCoBill, GivenBond, PaidSD, DOReceived,
               ShippingBillDoc, EwayBillDoc, TransporterName,
               TransportDate, EmptyLetterDate,
               FactoryDistributionDate, ContainerReturnConfirmation,
               DestuffingDate, InvoicingQty, Damage,
               HighSeas, SpaceAvailabilityReceived,
               RewarehousingCertificate, TripleBondSubmitted,
               RewarehousingCertificateReceived, TripleBondReceived,
               BondingInterestFreeDate, CustomDutyClearingMechanism,
               BondingIFDate, BondingDate
        FROM t_POImportDetails
        ORDER BY POImportDetailID
    """)

    for row in cursor.fetchall():
        parent_uuid = po_id_map.get(row.POImportID)
        if not parent_uuid:
            logger.warning(
                "Detail %d references unknown POImportID %d, skipping",
                row.POImportDetailID, row.POImportID,
            )
            continue

        details.append({
            "id": str(uuid.uuid4()),
            "import_shipment_id": parent_uuid,
            "update_level": int(row.UpdateLevel or 1),
            "draft_application_doc": safe_str(row.DraftApplicationDoc, 500),
            "supplier_approved_lc_doc": safe_str(row.SupplierApprovedLCDoc, 500),
            "transmitted_lc_copy_doc": safe_str(row.TransmittedLCCopyDoc, 500),
            "supplier_confirmation_lc_received": safe_bool(row.SupplierConfirmationLCReceived),
            "estimated_dispatch_date": safe_date(row.EstimatedDispatchDate),
            "nn_copy_doc": safe_str(row.NNCopyDoc, 500),
            "eta": safe_date(row.ETA),
            "vendor_invoice_date": safe_date(row.VendorInvoiceDate),
            "vendor_invoice_number": safe_str(row.VendorInvoiceNumber, 100),
            "document_retired": safe_bool(row.DocumentRetired),
            "duty_clearing_mechanism_doc": safe_str(row.DutyClearingMechanismDoc, 500),
            "adc_submitted": safe_bool(row.ADCSubmitted),
            "adc_approval": safe_bool(row.ADCApproval),
            "filed_be_doc": safe_str(row.FiledBEDoc, 500),
            "duty_payment_challan_doc": safe_str(row.DutyPaymentChallanDoc, 500),
            "duty_paid": safe_bool(row.DutyPaid),
            "docs_submitted_to_cha": safe_bool(row.DocsSubmittedToCHA),
            "retained_copy_of_bl": safe_bool(row.RetainedCopyOfBL),
            "paid_shipping_co_bill": safe_bool(row.PaidShippingCoBill),
            "given_bond": safe_bool(row.GivenBond),
            "paid_sd": safe_bool(row.PaidSD),
            "do_received": safe_bool(row.DOReceived),
            "shipping_bill_doc": safe_str(row.ShippingBillDoc, 500),
            "eway_bill_doc": safe_str(row.EwayBillDoc, 500),
            "transporter_name": safe_str(row.TransporterName),
            "transport_date": safe_date(row.TransportDate),
            "empty_letter_date": safe_date(row.EmptyLetterDate),
            "factory_distribution_date": safe_date(row.FactoryDistributionDate),
            "container_return_confirmation": safe_bool(row.ContainerReturnConfirmation),
            "destuffing_date": safe_date(row.DestuffingDate),
            "invoicing_qty": safe_decimal(row.InvoicingQty) if row.InvoicingQty else None,
            "damage": safe_bool(row.Damage),
            "high_seas": safe_bool(row.HighSeas),
            "space_availability_received": safe_str(row.SpaceAvailabilityReceived),
            "rewarehousing_certificate": safe_str(row.RewarehousingCertificate),
            "triple_bond_submitted": safe_bool(row.TripleBondSubmitted),
            "rewarehousing_certificate_received": safe_bool(row.RewarehousingCertificateReceived),
            "triple_bond_received": safe_bool(row.TripleBondReceived),
            "bonding_interest_free_date": safe_date(row.BondingInterestFreeDate),
            "custom_duty_clearing_mechanism": safe_str(row.CustomDutyClearingMechanism, 100),
            "bonding_if_date": safe_date(row.BondingIFDate),
            "bonding_date": safe_date(row.BondingDate),
        })

    logger.info("Extracted %d import shipment details", len(details))

    cursor.close()
    conn.close()
    return shipments, details, po_id_map


# ---------------------------------------------------------------------------
# Determine current_step from detail update_level
# ---------------------------------------------------------------------------

def determine_current_step(details_for_shipment: list[dict[str, Any]]) -> int:
    """Return the maximum update_level across all detail rows for a shipment."""
    if not details_for_shipment:
        return 1
    return max(d["update_level"] for d in details_for_shipment)


def determine_status(current_step: int) -> str:
    """Map current step to a human-readable status."""
    if current_step <= 1:
        return "draft"
    if current_step <= 6:
        return "in_progress"
    if current_step <= 13:
        return "customs_clearing"
    if current_step <= 15:
        return "delivered"
    return "closed"


# ---------------------------------------------------------------------------
# Load into target
# ---------------------------------------------------------------------------

async def load_trade_imports(
    target_db_url: str,
    shipments: list[dict[str, Any]],
    details: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    """Insert shipments and details into the target database."""
    engine = create_async_engine(target_db_url)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    stats = {"shipments_inserted": 0, "details_inserted": 0, "errors": 0}

    # Group details by parent for step calculation
    details_by_parent: dict[str, list[dict[str, Any]]] = {}
    for d in details:
        details_by_parent.setdefault(d["import_shipment_id"], []).append(d)

    async with async_session() as session:
        for shipment in shipments:
            parent_details = details_by_parent.get(shipment["id"], [])
            current_step = determine_current_step(parent_details)
            status = determine_status(current_step)

            try:
                await session.execute(
                    text("""
                        INSERT INTO trade_import_shipment (
                            id, org_node_id, po_number, po_date,
                            vendor_name, product_description,
                            vendor_sales_contact, quantity, value,
                            currency, payment_term, incoterm,
                            high_seas_sale, sales_contract_date,
                            status, current_step, notes,
                            created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :po_number, :po_date,
                            :vendor_name, :product_description,
                            :vendor_sales_contact, :quantity, :value,
                            :currency, :payment_term, :incoterm,
                            :high_seas_sale, :sales_contract_date,
                            :status, :current_step, :notes,
                            :created_by, NOW(), NOW()
                        )
                        ON CONFLICT (po_number) DO NOTHING
                    """),
                    {
                        "id": shipment["id"],
                        "org_node_id": str(org_node_id),
                        "po_number": shipment["po_number"],
                        "po_date": shipment["po_date"],
                        "vendor_name": shipment["vendor_name"],
                        "product_description": shipment["product_description"],
                        "vendor_sales_contact": shipment["vendor_sales_contact"],
                        "quantity": shipment["quantity"],
                        "value": shipment["value"],
                        "currency": shipment["currency"],
                        "payment_term": shipment["payment_term"],
                        "incoterm": shipment["incoterm"],
                        "high_seas_sale": shipment["high_seas_sale"],
                        "sales_contract_date": shipment["sales_contract_date"],
                        "status": status,
                        "current_step": current_step,
                        "notes": shipment["notes"],
                        "created_by": str(system_user_id),
                    },
                )
                stats["shipments_inserted"] += 1
            except Exception:
                logger.exception("Failed to insert shipment %s", shipment["po_number"])
                stats["errors"] += 1

        for detail in details:
            try:
                await session.execute(
                    text("""
                        INSERT INTO trade_import_shipment_detail (
                            id, import_shipment_id, org_node_id,
                            draft_application_doc, supplier_approved_lc_doc,
                            transmitted_lc_copy_doc, supplier_confirmation_lc_received,
                            estimated_dispatch_date, nn_copy_doc, eta,
                            vendor_invoice_date, vendor_invoice_number,
                            document_retired, duty_clearing_mechanism_doc,
                            adc_submitted, adc_approval, filed_be_doc,
                            duty_payment_challan_doc, duty_paid,
                            docs_submitted_to_cha, retained_copy_of_bl,
                            paid_shipping_co_bill, given_bond, paid_sd, do_received,
                            shipping_bill_doc, eway_bill_doc, transporter_name,
                            transport_date, empty_letter_date,
                            factory_distribution_date, container_return_confirmation,
                            destuffing_date, invoicing_qty, damage,
                            high_seas, space_availability_received,
                            rewarehousing_certificate, triple_bond_submitted,
                            rewarehousing_certificate_received, triple_bond_received,
                            bonding_interest_free_date, custom_duty_clearing_mechanism,
                            bonding_if_date, bonding_date,
                            update_level, created_by, created_at, updated_at
                        ) VALUES (
                            :id, :import_shipment_id, :org_node_id,
                            :draft_application_doc, :supplier_approved_lc_doc,
                            :transmitted_lc_copy_doc, :supplier_confirmation_lc_received,
                            :estimated_dispatch_date, :nn_copy_doc, :eta,
                            :vendor_invoice_date, :vendor_invoice_number,
                            :document_retired, :duty_clearing_mechanism_doc,
                            :adc_submitted, :adc_approval, :filed_be_doc,
                            :duty_payment_challan_doc, :duty_paid,
                            :docs_submitted_to_cha, :retained_copy_of_bl,
                            :paid_shipping_co_bill, :given_bond, :paid_sd, :do_received,
                            :shipping_bill_doc, :eway_bill_doc, :transporter_name,
                            :transport_date, :empty_letter_date,
                            :factory_distribution_date, :container_return_confirmation,
                            :destuffing_date, :invoicing_qty, :damage,
                            :high_seas, :space_availability_received,
                            :rewarehousing_certificate, :triple_bond_submitted,
                            :rewarehousing_certificate_received, :triple_bond_received,
                            :bonding_interest_free_date, :custom_duty_clearing_mechanism,
                            :bonding_if_date, :bonding_date,
                            :update_level, :created_by, NOW(), NOW()
                        )
                    """),
                    {
                        **detail,
                        "org_node_id": str(org_node_id),
                        "created_by": str(system_user_id),
                    },
                )
                stats["details_inserted"] += 1
            except Exception:
                logger.exception("Failed to insert detail for shipment %s", detail["import_shipment_id"])
                stats["errors"] += 1

        await session.commit()

    await engine.dispose()
    return stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    alpha_conn_str = os.environ.get("ALPHA_ERP_CONN_STR", "")
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(
        os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001")
    )
    system_user_id = uuid.UUID(
        os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001")
    )

    logger.info("=== Trade Import Shipment Migration ===")

    if not alpha_conn_str:
        logger.error("ALPHA_ERP_CONN_STR not set. Cannot proceed.")
        return

    if not target_db_url:
        logger.error("DATABASE_URL not set. Cannot proceed.")
        return

    shipments, details, po_id_map = await extract_import_shipments(alpha_conn_str)
    logger.info("Extracted %d shipments, %d details", len(shipments), len(details))

    if not shipments:
        logger.warning("No shipments to migrate. Exiting.")
        return

    stats = await load_trade_imports(target_db_url, shipments, details, org_node_id, system_user_id)

    logger.info("=== Migration Complete ===")
    logger.info("  Shipments inserted: %d", stats["shipments_inserted"])
    logger.info("  Details inserted:   %d", stats["details_inserted"])
    logger.info("  Errors:             %d", stats["errors"])


if __name__ == "__main__":
    asyncio.run(main())
