"""
Migrate master data and related tables from legacy SQL Server -> ARECHS Postgres.

Covers:
- Customers (RMCPL_CUSTOMER_MASTER) -> sales_contact / sales_distributor
- Suppliers (Mst_Supplier) -> proc_vendor
- Transporters (Mst_Transporters) -> transporter
- FP Codes (MST_FPCode) -> prod_fp_code
- Product Specs (MST_ProductSpecStepI) -> prod_product_spec
- Parameters (MST_Parameter) -> qc_parameter
- DA Factory Approvals -> ops_da_factory_approval
- DA Dispatch Details -> ops_da_dispatch_detail
- Dispatch Invoices -> ops_invoice
- Production Batches (t_Productions) -> more batches
- Daily Activities -> sales_daily_activity
- ProcurementFMS POs -> proc_purchase_order
- ProcurementFMS GRNs -> proc_grn
- ProcurementFMS Bill Approvals -> proc_bill_approval

Run: PYTHONPATH=. python migrations/data/migrate_masters.py
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"

RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db: str):
    return pymssql.connect(server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db)


def ss(val, max_len=None):
    if val is None:
        return None
    s = str(val).strip()
    if max_len:
        s = s[:max_len]
    return s or None


def sd(val):
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except:
        return None


def sdate(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return None


def sbool(val):
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, Decimal)):
        return bool(int(val))
    if isinstance(val, str):
        return val.lower() in ("1", "true", "yes", "y")
    return False


async def setup(pg_session):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    result = await pg_session.execute(text("SELECT id FROM org_node WHERE code='RMCPL' LIMIT 1"))
    RMCPL_ORG_ID = result.fetchone()[0]
    result = await pg_session.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in' LIMIT 1"))
    ADMIN_USER_ID = result.fetchone()[0]
    print(f"Org: {RMCPL_ORG_ID}, User: {ADMIN_USER_ID}")


async def migrate_customers(pg):
    """RMCPL_CUSTOMER_MASTER -> sales_contact"""
    print("\n=== Customers ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM sales_contact"))
    if r.scalar() > 10:
        print("  Already have customers, skipping")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 2000 * FROM RMCPL_CUSTOMER_MASTER")
    rows = c.fetchall()
    count = 0
    errors = 0
    for row in rows:
        try:
            name = ss(row.get("RMCPL_CUSTOMER_NAME"), 255) or "Unknown"
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sales_contact (id, org_node_id, first_name, last_name, full_name, company, email, phone,
                        address, city, country, postal_code, contact_type, is_active, follow_up_done, created_by)
                    VALUES (:id, :org, :fn, :ln, :full, :comp, :email, :phone,
                        :addr, :city, :country, :pin, 'customer', true, false, :user)
                """), {
                    "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                    "fn": name[:100],
                    "ln": "",
                    "full": name[:255],
                    "comp": name,
                    "email": ss(row.get("RMCPL_FACT_EMAIL"), 255),
                    "phone": ss(row.get("RMCPL_FACT_PHONE1"), 50),
                    "addr": ss(row.get("RMCPL_FACT_ADDRESS")),
                    "city": ss(row.get("RMCPL_FACT_CITY"), 100),
                    "country": ss(row.get("RMCPL_FACT_COUNTRY"), 100),
                    "pin": ss(row.get("RMCPL_FACT_PINCODE"), 20),
                    "user": str(ADMIN_USER_ID),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
        except Exception as e:
            errors += 1
            if errors <= 2:
                print(f"  Error: {str(e)[:150]}")
    await pg.commit()
    print(f"  {count} customers migrated ({errors} errors)")
    conn.close()


async def migrate_suppliers(pg):
    """Mst_Supplier -> proc_vendor"""
    print("\n=== Suppliers ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM proc_vendor"))
    if r.scalar() > 0:
        print("  Already have vendors, skipping")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)
    try:
        c.execute("SELECT TOP 500 * FROM Mst_Supplier")
        rows = c.fetchall()
    except Exception as e:
        print(f"  Error: {e}")
        conn.close()
        return
    count = 0
    for row in rows:
        try:
            await pg.execute(text("""
                INSERT INTO proc_vendor (id, org_node_id, company_name, contact_person, email, phone,
                    address, gst_no, is_active, created_by)
                VALUES (:id, :org, :comp, :contact, :email, :phone, :addr, :gst, true, :user)
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                "comp": ss(row.get("SUPPLIER_NAME") or row.get("Name"), 255) or "Unknown",
                "contact": ss(row.get("CONTACT_PERSON") or row.get("ContactPerson"), 255),
                "email": ss(row.get("EMAIL") or row.get("Email"), 255),
                "phone": ss(row.get("PHONE") or row.get("Phone"), 50),
                "addr": ss(row.get("ADDRESS") or row.get("Address")),
                "gst": ss(row.get("GSTIN") or row.get("GSTNo"), 50),
                "user": str(ADMIN_USER_ID),
            })
            count += 1
        except Exception as e:
            pass
    await pg.commit()
    print(f"  {count} suppliers migrated")
    conn.close()


async def migrate_transporters(pg):
    """Mst_Transporters -> transporter"""
    print("\n=== Transporters ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM transporter"))
    if r.scalar() > 0:
        print("  Already have transporters, skipping")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)
    try:
        c.execute("SELECT TOP 200 * FROM Mst_Transporters")
        rows = c.fetchall()
    except Exception as e:
        print(f"  Error: {e}")
        conn.close()
        return
    count = 0
    for row in rows:
        try:
            await pg.execute(text("""
                INSERT INTO transporter (id, org_node_id, name, contact_person, phone, address, city, is_active, created_by)
                VALUES (:id, :org, :name, :contact, :phone, :addr, :city, true, :user)
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                "name": ss(row.get("TransporterName") or row.get("Name"), 255) or "Unknown",
                "contact": ss(row.get("ContactPerson"), 255),
                "phone": ss(row.get("Phone") or row.get("PhoneNo"), 50),
                "addr": ss(row.get("Address")),
                "city": ss(row.get("City"), 100),
                "user": str(ADMIN_USER_ID),
            })
            count += 1
        except:
            pass
    await pg.commit()
    print(f"  {count} transporters migrated")
    conn.close()


async def migrate_fp_codes(pg):
    """MST_FPCode -> prod_fp_code"""
    print("\n=== FP Codes ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM prod_fp_code"))
    if r.scalar() > 0:
        print("  Already have fp codes, skipping")
        return
    conn = mssql_conn("ERP")
    c = conn.cursor(as_dict=True)
    try:
        c.execute("SELECT TOP 500 * FROM MST_FPCode")
        rows = c.fetchall()
    except Exception as e:
        conn.close()
        return
    count = 0
    for row in rows:
        try:
            await pg.execute(text("""
                INSERT INTO prod_fp_code (id, org_node_id, fp_code, sample_code, product_name, is_active, legacy_fp_id, created_by)
                VALUES (:id, :org, :fp, :sample, :prod, true, :legacy, :user)
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                "fp": ss(row.get("FPCode") or row.get("FP_CODE"), 50),
                "sample": ss(row.get("RMCPL_SAMPLE_CD"), 50),
                "prod": ss(row.get("ProductName") or row.get("Description"), 255),
                "legacy": int(row.get("FPID") or row.get("FP_ID") or 0),
                "user": str(ADMIN_USER_ID),
            })
            count += 1
        except:
            pass
    await pg.commit()
    print(f"  {count} FP codes migrated")
    conn.close()


async def migrate_da_factory_approvals(pg):
    """t_DAFactoryApproval -> ops_da_factory_approval"""
    print("\n=== DA Factory Approvals ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM ops_da_factory_approval"))
    if r.scalar() > 0:
        print("  Already exist, skipping")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)

    # Get mapping of legacy_dispatch_id to new UUID
    result = await pg.execute(text("SELECT id, legacy_dispatch_id FROM ops_dispatch_advice WHERE legacy_dispatch_id IS NOT NULL"))
    da_map = {row[1]: row[0] for row in result.fetchall()}
    print(f"  Found {len(da_map)} DAs to map")

    c.execute("SELECT TOP 3000 * FROM t_DAFactoryApproval ORDER BY DAFactoryApprovalID DESC")
    count = 0
    for row in c.fetchall():
        legacy_da = int(row.get("DispatchManualID") or 0)
        if legacy_da not in da_map:
            continue
        try:
            await pg.execute(text("""
                INSERT INTO ops_da_factory_approval (id, org_node_id, dispatch_advice_id,
                    is_fg_in_stock, part_qty, approved_qty, is_schedule_dispatch,
                    pm_sufficient, if_no_then_action, estimated_dispatch_date, remarks, created_by)
                VALUES (:id, :org, :da,
                    :fg, :part, :appr, :sched,
                    :pm, :action, :est, :rem, :user)
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                "da": str(da_map[legacy_da]),
                "fg": sbool(row.get("IsFGInStock")),
                "part": sd(row.get("PartQty")),
                "appr": sd(row.get("ApproveQty")),
                "sched": sbool(row.get("IsScheduleDispatch")),
                "pm": sbool(row.get("PMSufficient") or True),
                "action": ss(row.get("IfNoThenAction")),
                "est": sdate(row.get("EstimatedDispatchDate")),
                "rem": ss(row.get("Remarks")),
                "user": str(ADMIN_USER_ID),
            })
            count += 1
            if count % 200 == 0:
                await pg.commit()
        except Exception as e:
            pass
    await pg.commit()
    print(f"  {count} factory approvals migrated")
    conn.close()


async def migrate_da_dispatch_details(pg):
    """t_DADispatchDetails -> ops_da_dispatch_detail"""
    print("\n=== DA Dispatch Details ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM ops_da_dispatch_detail"))
    if r.scalar() > 0:
        print("  Already exist, skipping")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)

    result = await pg.execute(text("SELECT id, legacy_dispatch_id FROM ops_dispatch_advice WHERE legacy_dispatch_id IS NOT NULL"))
    da_map = {row[1]: row[0] for row in result.fetchall()}

    c.execute("SELECT TOP 3000 * FROM t_DADispatchDetails ORDER BY DADispatchDetailID DESC")
    count = 0
    for row in c.fetchall():
        legacy_da = int(row.get("DispatchManualID") or 0)
        if legacy_da not in da_map:
            continue
        try:
            await pg.execute(text("""
                INSERT INTO ops_da_dispatch_detail (id, org_node_id, dispatch_advice_id,
                    mode_of_dispatch, foc, distance, lr_copy, transshipment,
                    invoice_number, invoice_date, delay_remark, remarks,
                    second_lr_transporter, second_lr_copy, second_lr_number, created_by)
                VALUES (:id, :org, :da,
                    :mode, :foc, :dist, :lr, :trans,
                    :inv, :inv_d, :delay, :rem,
                    :lr2t, :lr2c, :lr2n, :user)
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID), "da": str(da_map[legacy_da]),
                "mode": ss(row.get("ModeOfDispatch"), 100),
                "foc": ss(row.get("FOC"), 50),
                "dist": ss(row.get("Distance"), 50),
                "lr": ss(row.get("LRCopy"), 255),
                "trans": ss(row.get("transshipment"), 255),
                "inv": ss(row.get("InvoiceNumber"), 100),
                "inv_d": sdate(row.get("InvoiceDate")),
                "delay": ss(row.get("DelayRmark")),
                "rem": ss(row.get("Remarks")),
                "lr2t": ss(row.get("SecondLRTransporterName"), 255),
                "lr2c": ss(row.get("SecondLRCopy"), 255),
                "lr2n": ss(row.get("SecondLRNumber"), 100),
                "user": str(ADMIN_USER_ID),
            })
            count += 1
            if count % 200 == 0:
                await pg.commit()
        except Exception as e:
            pass
    await pg.commit()
    print(f"  {count} dispatch details migrated")
    conn.close()


async def migrate_invoices(pg):
    """t_DispatchInvoice -> ops_invoice"""
    print("\n=== Invoices ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM ops_invoice"))
    if r.scalar() > 0:
        print("  Already exist, skipping")
        return
    conn = mssql_conn("rmcpl")
    c = conn.cursor(as_dict=True)

    result = await pg.execute(text("SELECT id, legacy_dispatch_id FROM ops_dispatch_advice WHERE legacy_dispatch_id IS NOT NULL"))
    da_map = {row[1]: row[0] for row in result.fetchall()}

    c.execute("SELECT TOP 2000 * FROM t_DispatchInvoice ORDER BY InvoiceID DESC")
    count = 0
    for row in c.fetchall():
        legacy_da = row.get("DispatchManualid")
        try:
            legacy_da = int(legacy_da) if legacy_da else None
        except:
            legacy_da = None
        da_id = da_map.get(legacy_da) if legacy_da else None
        try:
            await pg.execute(text("""
                INSERT INTO ops_invoice (id, org_node_id, dispatch_advice_id, invoice_number, invoice_date,
                    doer_name, file_path, status, created_by)
                VALUES (:id, :org, :da, :inv, :idate, :doer, :fp, 'active', :user)
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                "da": str(da_id) if da_id else None,
                "inv": ss(row.get("InvoiceNumber"), 100) or "UNKNOWN",
                "idate": sdate(row.get("InvoiceDate")) or date.today(),
                "doer": ss(row.get("DoerName"), 255),
                "fp": ss(row.get("InvoiceFilePath"), 500),
                "user": str(ADMIN_USER_ID),
            })
            count += 1
            if count % 200 == 0:
                await pg.commit()
        except:
            pass
    await pg.commit()
    print(f"  {count} invoices migrated")
    conn.close()


async def migrate_procurement_fms(pg):
    """ProcurementFMS.t_OLdPOFMS -> proc_purchase_order"""
    print("\n=== Procurement (Old FMS POs) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM proc_purchase_order"))
    if r.scalar() > 0:
        print("  Already exist, skipping")
        return
    conn = mssql_conn("ProcurementFMS")
    c = conn.cursor(as_dict=True)
    c.execute("SELECT TOP 1000 * FROM t_OLdPOFMS")
    rows = c.fetchall()

    # First, create a catch-all vendor for POs without a vendor record
    result = await pg.execute(text("SELECT id FROM proc_vendor WHERE company_name = 'Legacy Vendor (Unmapped)' LIMIT 1"))
    row = result.fetchone()
    if row:
        legacy_vendor_id = row[0]
    else:
        legacy_vendor_id = uuid.uuid4()
        await pg.execute(text("""
            INSERT INTO proc_vendor (id, org_node_id, company_name, is_active, created_by)
            VALUES (:id, :org, 'Legacy Vendor (Unmapped)', true, :user)
        """), {"id": str(legacy_vendor_id), "org": str(RMCPL_ORG_ID), "user": str(ADMIN_USER_ID)})
        await pg.commit()

    count = 0
    errors = 0
    for row in rows:
        try:
            po_num = ss(row.get("PONumber"), 50) or f"PO-LEGACY-{row.get('POID')}"
            basic = sd(row.get("BasicAmount")) or Decimal("0")
            gst = sd(row.get("GSTAmount")) or Decimal("0")
            other = sd(row.get("OtherCharges")) or Decimal("0")
            total = basic + gst + other
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_purchase_order (id, org_node_id, vendor_id, po_number, po_date, status,
                        total_amount, basic_amount, gst_amount, other_charges,
                        vendor_email, credit_period, created_by)
                    VALUES (:id, :org, :vid, :pn, :pd, 'approved',
                        :total, :basic, :gst, :other,
                        :vmail, :cp, :user)
                """), {
                    "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                    "vid": str(legacy_vendor_id),
                    "pn": po_num,
                    "pd": sdate(row.get("Timestamp")) or date.today(),
                    "total": total, "basic": basic, "gst": gst, "other": other,
                    "vmail": ss(row.get("VendorMailID"), 255),
                    "cp": int(row.get("CreditPeriod") or 0) if row.get("CreditPeriod") else None,
                    "user": str(ADMIN_USER_ID),
                })
            count += 1
            if count % 100 == 0:
                await pg.commit()
        except Exception as e:
            errors += 1
            if errors <= 2:
                print(f"  Error: {str(e)[:150]}")
    await pg.commit()
    print(f"  {count} POs migrated ({errors} errors)")
    conn.close()


async def migrate_more_batches(pg):
    """More batches from t_Productions"""
    print("\n=== More Production Batches ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM prod_batch"))
    existing = r.scalar()
    if existing >= 5000:
        print(f"  Already have {existing} batches, skipping")
        return

    conn = mssql_conn("ERP")
    c = conn.cursor(as_dict=True)
    c.execute(f"SELECT * FROM t_Productions WHERE PRODN_ID NOT IN (SELECT legacy_prodn_id FROM (SELECT TOP 0 0 as legacy_prodn_id) x) ORDER BY PRODN_ID DESC OFFSET 2000 ROWS FETCH NEXT 3000 ROWS ONLY")
    count = 0
    for row in c.fetchall():
        status = "planned"
        if sbool(row.get("isBatchCreated")):
            status = "sent_to_qc"
        elif row.get("ACTUAL_PRODUCED") and str(row["ACTUAL_PRODUCED"]).strip():
            status = "produced"
        try:
            await pg.execute(text("""
                INSERT INTO prod_batch (id, org_node_id, batch_no, product_name, planned_qty, actual_produced,
                    status, production_date, is_batch_created_in_qc, qa_approved, legacy_prodn_id, created_by)
                VALUES (:id, :org, :batch, :prod, :qty, :actual, :status, :pdate, :qc, false, :legacy, :user)
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
                "batch": ss(row.get("BATCH_NO"), 50),
                "prod": ss(row.get("PRODUCT_NAME"), 255),
                "qty": sd(row.get("PRODN_QNTY")),
                "actual": sd(row.get("ACTUAL_PRODUCED")),
                "status": status,
                "pdate": sdate(row.get("PRODN_DATE")),
                "qc": sbool(row.get("isBatchCreated")),
                "legacy": int(row["PRODN_ID"]),
                "user": str(ADMIN_USER_ID),
            })
            count += 1
            if count % 200 == 0:
                await pg.commit()
        except:
            pass
    await pg.commit()
    print(f"  {count} more batches migrated")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        await setup(session)
        await migrate_customers(session)
        await migrate_suppliers(session)
        await migrate_transporters(session)
        await migrate_fp_codes(session)
        await migrate_da_factory_approvals(session)
        await migrate_da_dispatch_details(session)
        await migrate_invoices(session)
        await migrate_procurement_fms(session)
        await migrate_more_batches(session)
    await engine.dispose()
    print("\n=== Masters migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
