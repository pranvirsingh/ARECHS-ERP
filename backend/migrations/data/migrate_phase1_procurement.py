"""
Phase 1 Procurement data migration.

Migrates from the ProcurementFMS database (fixed source):
  t_OLdGRNFMS           -> proc_grn
  t_OLdBillApprovalFMS  -> proc_bill_approval
  t_OLdChequeHandoverFMS -> proc_cheque_handover

All three link back to proc_purchase_order via po_number (po_map).

Usage: PYTHONPATH=. python migrations/data/migrate_phase1_procurement.py
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from migrations.data._resolver import resolve  # noqa: F401 (kept per template)

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None
FMS_DB = "ProcurementFMS"


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


def sbool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, Decimal)):
        return bool(int(v))
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes", "y")
    return False


async def setup(pg):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL_ORG_ID = r.fetchone()[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


async def load_po_map(pg):
    """Return {po_number(str): po_id(str)}."""
    result = await pg.execute(text(
        "SELECT po_number, id FROM proc_purchase_order WHERE po_number IS NOT NULL"
    ))
    m = {}
    for row in result.fetchall():
        key = str(row[0]).strip()
        if key:
            m[key] = str(row[1])
    print(f"  Loaded {len(m)} POs from po_map")
    return m


async def migrate_grn(pg, po_map):
    print("\n=== Migrating ProcurementFMS.t_OLdGRNFMS -> proc_grn ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM proc_grn"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    conn = mssql_conn(FMS_DB)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 2000 * FROM t_OLdGRNFMS")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {FMS_DB}.t_OLdGRNFMS")

    count = 0
    errors = 0
    for row in rows:
        po_num = ss(row.get("PONumber") or row.get("PO_NUMBER") or row.get("PoNumber"))
        po_id = po_map.get(po_num) if po_num else None
        if not po_id:
            continue

        grn_num = ss(row.get("GRNNumber") or row.get("GRN_NO") or row.get("MI_NO"), 50) \
            or f"LEGACY-GRN-{uuid.uuid4().hex[:10]}"

        qty = sd(row.get("Quantity") or row.get("QUANTITY")) or Decimal("0")

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_grn (
                        id, org_node_id, grn_number,
                        purchase_order_id, raw_material_id,
                        quantity, receipt_date, inspection_status,
                        remarks, manufacture_lot_no, transporter_name,
                        lr_no, lr_date, supplier_manufacturer_name,
                        vehicle_no, amount_rs,
                        invoice_number, invoice_date,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :num,
                        :po, :rm,
                        :qty, :rdate, :inspst,
                        :rem, :lot, :trans,
                        :lrn, :lrd, :sup,
                        :veh, :amt,
                        :inv, :invd,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "num": grn_num,
                    "po": po_id,
                    "rm": ss(row.get("RawMaterialID") or row.get("RAW_MATERIAL_ID"), 50),
                    "qty": qty,
                    "rdate": sdate(row.get("ReceiptDate") or row.get("GRNDate") or row.get("PO_DATE")) or date.today(),
                    "inspst": "pending",
                    "rem": ss(row.get("Remarks") or row.get("REMARKS")),
                    "lot": ss(row.get("ManufactureLotNo") or row.get("LotNo"), 100),
                    "trans": ss(row.get("TransporterName"), 255),
                    "lrn": ss(row.get("LRNo") or row.get("LR_NO"), 100),
                    "lrd": sdate(row.get("LRDate")),
                    "sup": ss(row.get("SupplierName") or row.get("ManufacturerName"), 255),
                    "veh": ss(row.get("VehicleNo"), 50),
                    "amt": sd(row.get("AmountRs") or row.get("Amount")),
                    "inv": ss(row.get("InvoiceNumber"), 100),
                    "invd": sdate(row.get("InvoiceDate")),
                    "cb": str(ADMIN_USER_ID),
                    "ca": datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)}...")
        except Exception:
            errors += 1
    await pg.commit()
    conn.close()
    print(f"  Done: {count} GRNs ({errors} errors)")


async def migrate_bill_approval(pg, po_map):
    print("\n=== Migrating ProcurementFMS.t_OLdBillApprovalFMS -> proc_bill_approval ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM proc_bill_approval"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    conn = mssql_conn(FMS_DB)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 2000 * FROM t_OLdBillApprovalFMS")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {FMS_DB}.t_OLdBillApprovalFMS")

    count = 0
    errors = 0
    for row in rows:
        po_num = ss(row.get("PONumber") or row.get("PO_NUMBER"))
        po_id = po_map.get(po_num) if po_num else None

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_bill_approval (
                        id, org_node_id, purchase_order_id, po_number,
                        vendor_name, tally_entry_date,
                        invoice_number, invoice_date, bill_status,
                        uploaded_file_path, final_payable_amount,
                        basic_amount, gst_amount, other_charges, amount_deductions,
                        bill_approval_by, doer_name, remark,
                        imi_number, payment_mode, cheque_option,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :po, :po_num,
                        :vendor, :tally,
                        :inv, :invd, :status,
                        :fp, :fpa,
                        :basic, :gst, :oc, :dedn,
                        :appby, :doer, :rem,
                        :imi, :pm, :chq,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "po": po_id,
                    "po_num": po_num,
                    "vendor": ss(row.get("VendorName"), 255),
                    "tally": row.get("TallyEntryDate"),
                    "inv": ss(row.get("InvoiceNumber"), 100),
                    "invd": sdate(row.get("InvoiceDate")),
                    "status": ss(row.get("BillStatus"), 50) or "pending",
                    "fp": ss(row.get("UploadedFilePath"), 500),
                    "fpa": sd(row.get("FinalPayableAmount")),
                    "basic": sd(row.get("BasicAmount")),
                    "gst": sd(row.get("GSTAmount")),
                    "oc": sd(row.get("OtherCharges")),
                    "dedn": sd(row.get("AmountDeductions")),
                    "appby": ss(row.get("BillApprovalBy"), 255),
                    "doer": ss(row.get("DoerName"), 255),
                    "rem": ss(row.get("Remark")),
                    "imi": ss(row.get("IMINumber"), 100),
                    "pm": ss(row.get("PaymentMode"), 50),
                    "chq": ss(row.get("ChequeOption"), 50),
                    "cb": str(ADMIN_USER_ID),
                    "ca": datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)}...")
        except Exception:
            errors += 1
    await pg.commit()
    conn.close()
    print(f"  Done: {count} bill approvals ({errors} errors)")


async def migrate_cheque_handover(pg, po_map):
    print("\n=== Migrating ProcurementFMS.t_OLdChequeHandoverFMS -> proc_cheque_handover ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM proc_cheque_handover"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    conn = mssql_conn(FMS_DB)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 2000 * FROM t_OLdChequeHandoverFMS")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {FMS_DB}.t_OLdChequeHandoverFMS")

    count = 0
    errors = 0
    for row in rows:
        po_num = ss(row.get("PONumber") or row.get("PO_NUMBER"))
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_cheque_handover (
                        id, org_node_id, po_number,
                        invoice_number, invoice_date,
                        cheque_number, cheque_date, date_of_handover,
                        doer_name, remarks,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :po_num,
                        :inv, :invd,
                        :cq, :cqd, :hod,
                        :doer, :rem,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "po_num": po_num,
                    "inv": ss(row.get("InvoiceNumber"), 100),
                    "invd": sdate(row.get("InvoiceDate")),
                    "cq": ss(row.get("ChequeNumber"), 100),
                    "cqd": sdate(row.get("ChequeDate")),
                    "hod": sdate(row.get("DateOfHandover")),
                    "doer": ss(row.get("DoerName"), 255),
                    "rem": ss(row.get("Remarks")),
                    "cb": str(ADMIN_USER_ID),
                    "ca": datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)}...")
        except Exception:
            errors += 1
    await pg.commit()
    conn.close()
    print(f"  Done: {count} cheque handovers ({errors} errors)")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        po_map = await load_po_map(pg)
        await migrate_grn(pg, po_map)
        await migrate_bill_approval(pg, po_map)
        await migrate_cheque_handover(pg, po_map)
    await engine.dispose()
    print("\n=== phase1 procurement migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
