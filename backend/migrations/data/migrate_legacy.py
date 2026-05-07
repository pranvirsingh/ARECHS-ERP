"""
Migrate data from legacy SQL Server databases into ARECHS PostgreSQL.

Usage: PYTHONPATH=. python migrations/data/migrate_legacy.py

Databases:
  rmcpl (localhost:1433) -> Operations (DA, Invoices, Transport, Customers)
  ERP (localhost:1433) -> Production (Batches, Recipes, Reactors, SOPs)
  SmartOfficedb -> HR (Attendance)

Prerequisites:
  - Postgres running with ARECHS schema (alembic upgrade head)
  - SQL Server running on localhost:1433
  - Admin user seeded (seed.py)
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
MSSQL_HOST = "localhost"
MSSQL_PORT = 1433
MSSQL_USER = "sa"
MSSQL_PASS = "Rmcpl@2020"

# Get the default org node (RMCPL)
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


def mssql_conn(db: str):
    return pymssql.connect(server=MSSQL_HOST, port=MSSQL_PORT, user=MSSQL_USER, password=MSSQL_PASS, database=db)


def safe_str(val, max_len=None):
    if val is None:
        return None
    s = str(val).strip()
    if max_len:
        s = s[:max_len]
    return s or None


def safe_decimal(val):
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except:
        return None


def safe_date(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return None


def safe_bool(val):
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, Decimal)):
        return bool(int(val))
    if isinstance(val, str):
        return val.lower() in ("1", "true", "yes", "y")
    return False


async def get_org_and_user(pg_session):
    global RMCPL_ORG_ID, ADMIN_USER_ID
    result = await pg_session.execute(text("SELECT id FROM org_node WHERE code='RMCPL' LIMIT 1"))
    row = result.fetchone()
    RMCPL_ORG_ID = row[0] if row else None

    result = await pg_session.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in' LIMIT 1"))
    row = result.fetchone()
    ADMIN_USER_ID = row[0] if row else None

    if not RMCPL_ORG_ID or not ADMIN_USER_ID:
        print("ERROR: Run seed.py first to create RMCPL org node and admin user")
        return False
    print(f"RMCPL org: {RMCPL_ORG_ID}")
    print(f"Admin user: {ADMIN_USER_ID}")
    return True


async def migrate_dispatch_advice(pg_session):
    """Migrate Dispatch Advice from rmcpl.Rmcpl_Dispatch_Advice -> ops_dispatch_advice + ops_da_line_item"""
    print("\n=== Migrating Dispatch Advice ===")

    # Check if already migrated
    result = await pg_session.execute(text("SELECT COUNT(*) FROM ops_dispatch_advice"))
    existing = result.scalar()
    if existing > 0:
        print(f"  Already have {existing} DAs, skipping")
        return

    conn = mssql_conn("rmcpl")
    cursor = conn.cursor(as_dict=True)

    # Migrate recent DAs (last 2 years for speed)
    cursor.execute("""
        SELECT TOP 5000 * FROM Rmcpl_Dispatch_Advice
        WHERE InsertedDate >= '2024-01-01'
        ORDER BY DispatchId DESC
    """)
    rows = cursor.fetchall()
    print(f"  Fetched {len(rows)} DAs from SQL Server")

    count = 0
    for row in rows:
        da_id = uuid.uuid4()
        da_number = safe_str(row.get("DispatchManualid"), 50) or f"LEGACY-{row['DispatchId']}"

        # Determine status from flags
        status = "draft"
        if row.get("DACancelStatus") and str(row["DACancelStatus"]).strip():
            status = "cancelled"
        elif row.get("FactoryApproved") and safe_bool(row["FactoryApproved"]):
            status = "factory_approved"
        elif row.get("Verified") and safe_bool(row["Verified"]):
            status = "pending_approval"

        await pg_session.execute(text("""
            INSERT INTO ops_dispatch_advice (
                id, org_node_id, da_number, manual_id, year_code, da_type, da_date,
                dispatch_form, invoice_type,
                dispatch_to_customer_code, dispatch_to_name, dispatch_to_address,
                dispatch_to_city, dispatch_to_country, dispatch_to_pincode,
                invoice_to_customer_code, invoice_to_name, invoice_to_address,
                invoice_to_city, invoice_to_country, invoice_to_pincode,
                terms_of_payment, terms_of_delivery, buyers_reference, po_date,
                others_reference, dispatch_through, destination,
                lr_basis, delivery_basis, insurance, transport,
                agent_code, agent_commission, dealer_code, other_commission,
                total_value, due_on, dispatch_by_date, delivery_period,
                status, factory_approved, verified,
                cancel_status, cancel_remark, cancel_date,
                remarks, remark_marketing, remark_account,
                c_form_required, is_schedule_entered,
                prepared_by_code, legacy_dispatch_id,
                created_by, created_at
            ) VALUES (
                :id, :org, :da_num, :manual, :year, :datype, :dadate,
                :dispform, :invtype,
                :dtcode, :dtname, :dtaddr,
                :dtcity, :dtcountry, :dtpin,
                :itcode, :itname, :itaddr,
                :itcity, :itcountry, :itpin,
                :terms_pay, :terms_del, :buyers_ref, :po_date,
                :others_ref, :disp_through, :dest,
                :lr_basis, :del_basis, :insurance, :transport,
                :agent, :agent_comm, :dealer, :other_comm,
                :total, :due_on, :disp_by, :del_period,
                :status, :fact_appr, :verified,
                :cancel_st, :cancel_rem, :cancel_dt,
                :remarks, :rem_mktg, :rem_acc,
                :c_form, :is_sched,
                :prep_by, :legacy_id,
                :created_by, :created_at
            )
        """), {
            "id": str(da_id), "org": str(RMCPL_ORG_ID),
            "da_num": da_number, "manual": safe_str(row.get("DispatchManualid"), 50),
            "year": safe_str(row.get("YearCode"), 20), "datype": safe_str(row.get("DAType"), 50),
            "dadate": safe_date(row.get("InsertedDate")) or date.today(),
            "dispform": safe_str(row.get("DispatchForm"), 50),
            "invtype": safe_str(row.get("InvoiceType"), 50),
            "dtcode": safe_str(row.get("DispatchTo"), 50), "dtname": None,
            "dtaddr": safe_str(row.get("DispatchToadd")),
            "dtcity": safe_str(row.get("DispatchToCity"), 100),
            "dtcountry": safe_str(row.get("DispatchToCountry"), 100),
            "dtpin": safe_str(row.get("DispatchToPinCode"), 20),
            "itcode": safe_str(row.get("InvoiceTo"), 50), "itname": None,
            "itaddr": safe_str(row.get("invoiceToaddress")),
            "itcity": safe_str(row.get("invoiceToCity"), 100),
            "itcountry": safe_str(row.get("InvoiceToCountry"), 100),
            "itpin": safe_str(row.get("InvoiceToPincode"), 20),
            "terms_pay": safe_str(row.get("TermsOfPayment"), 255),
            "terms_del": safe_str(row.get("TermsofDelivery"), 255),
            "buyers_ref": safe_str(row.get("BuyersReference"), 255),
            "po_date": safe_date(row.get("PODate")),
            "others_ref": safe_str(row.get("OthersReference"), 255),
            "disp_through": safe_str(row.get("DispatchThrough"), 255),
            "dest": safe_str(row.get("Destination"), 255),
            "lr_basis": safe_str(row.get("LRBASIS"), 100),
            "del_basis": safe_str(row.get("DELIVERYBASIS"), 100),
            "insurance": safe_str(row.get("INSURANCE"), 100),
            "transport": safe_str(row.get("Transport"), 255),
            "agent": safe_str(row.get("AgentCode"), 50),
            "agent_comm": safe_decimal(row.get("Commission")),
            "dealer": safe_str(row.get("DealerCode"), 50),
            "other_comm": safe_decimal(row.get("OtherCommission")),
            "total": safe_decimal(row.get("TotalValue")),
            "due_on": safe_date(row.get("DueOn")),
            "disp_by": safe_date(row.get("DispatchByDate")),
            "del_period": safe_str(row.get("DeliveryPeriod"), 100),
            "status": status,
            "fact_appr": safe_bool(row.get("FactoryApproved")),
            "verified": safe_bool(row.get("Verified")),
            "cancel_st": safe_str(row.get("DACancelStatus"), 30),
            "cancel_rem": safe_str(row.get("DACancelRemark")),
            "cancel_dt": row.get("DACancelDate"),
            "remarks": safe_str(row.get("Remarks")),
            "rem_mktg": safe_str(row.get("Remark2MKTG")),
            "rem_acc": safe_str(row.get("RemarkAccount")),
            "c_form": safe_bool(row.get("CFormRequired")),
            "is_sched": safe_bool(row.get("IsScheduleEntered")),
            "prep_by": safe_str(row.get("DAPreparedByCD"), 50),
            "legacy_id": int(row["DispatchId"]),
            "created_by": str(ADMIN_USER_ID),
            "created_at": row.get("InsertedDate") or datetime.now(),
        })

        # Also create a line item from the product fields on the DA
        if row.get("productId") or row.get("DescriptionOfGoods"):
            await pg_session.execute(text("""
                INSERT INTO ops_da_line_item (
                    id, org_node_id, dispatch_advice_id, line_number,
                    product_id, description_of_goods, packing,
                    labelled_as, inert, solid,
                    quantity, rate, basic_value,
                    excise_duty, sales_tax, ed_cess,
                    packing_charges, freight_amount, other_adjustment,
                    amount_charged_to_customer, created_by
                ) VALUES (
                    :id, :org, :da_id, 1,
                    :prod, :desc, :pack,
                    :label, :inert, :solid,
                    :qty, :rate, :basic,
                    :excise, :tax, :cess,
                    :pack_chg, :freight, :other_adj,
                    :amount, :created_by
                )
            """), {
                "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID), "da_id": str(da_id),
                "prod": safe_str(row.get("productId"), 50),
                "desc": safe_str(row.get("DescriptionOfGoods")),
                "pack": safe_str(row.get("Packing"), 255),
                "label": safe_str(row.get("LabelledAsCD"), 100),
                "inert": safe_str(row.get("Inert"), 100),
                "solid": safe_str(row.get("Solid"), 100),
                "qty": safe_decimal(row.get("Qty")),
                "rate": safe_decimal(row.get("Rate")),
                "basic": safe_decimal(row.get("BasicValue")),
                "excise": safe_decimal(row.get("ExciseDuty")),
                "tax": safe_decimal(row.get("SalesTax")),
                "cess": safe_decimal(row.get("EdCess")),
                "pack_chg": safe_decimal(row.get("PackingCharges")),
                "freight": safe_decimal(row.get("FreightAmount")),
                "other_adj": safe_decimal(row.get("OtherAdjustment")),
                "amount": safe_decimal(row.get("Amount2BCharged2Customer")),
                "created_by": str(ADMIN_USER_ID),
            })

        count += 1
        if count % 500 == 0:
            await pg_session.commit()
            print(f"  Migrated {count}/{len(rows)} DAs...")

    await pg_session.commit()
    print(f"  Done: {count} DAs migrated")
    conn.close()


async def migrate_production(pg_session):
    """Migrate Production data from ERP database"""
    print("\n=== Migrating Production ===")

    result = await pg_session.execute(text("SELECT COUNT(*) FROM prod_reactor"))
    if result.scalar() > 0:
        print("  Already have reactors, skipping")
        return

    conn = mssql_conn("ERP")
    cursor = conn.cursor(as_dict=True)

    # Reactors
    cursor.execute("SELECT * FROM Mst_Reactors")
    for row in cursor.fetchall():
        await pg_session.execute(text("""
            INSERT INTO prod_reactor (id, org_node_id, reactor_name, description, plant_type, is_active, legacy_reactor_id, created_by)
            VALUES (:id, :org, :name, :desc, 'polymer', true, :legacy, :user)
        """), {"id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID), "name": row["ReactorName"], "desc": row.get("Description"), "legacy": int(row["ReactorID"]), "user": str(ADMIN_USER_ID)})
    print("  Reactors migrated")

    # MS Reactors
    cursor.execute("SELECT * FROM Mst_MSReactors")
    for row in cursor.fetchall():
        await pg_session.execute(text("""
            INSERT INTO prod_reactor (id, org_node_id, reactor_name, description, plant_type, is_active, legacy_reactor_id, created_by)
            VALUES (:id, :org, :name, :desc, 'ms_plant', true, :legacy, :user)
        """), {"id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID), "name": row["MSReactorName"], "desc": row.get("Description"), "legacy": int(row["MSReactorID"]), "user": str(ADMIN_USER_ID)})
    print("  MS Reactors migrated")

    # Recipes
    cursor.execute("SELECT * FROM t_ProductRecipe")
    for row in cursor.fetchall():
        await pg_session.execute(text("""
            INSERT INTO prod_recipe (id, org_node_id, recipe_code, fp_code, is_active, total_finished_good, power_fuel, labor, packing_cost, other_overhead, legacy_recipe_id, created_by)
            VALUES (:id, :org, :rcode, :fp, true, :tfg, :pf, :lab, :pack, :oh, :legacy, :user)
        """), {
            "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
            "rcode": f"R-{row['PRODUCT_RECIPE_ID']}",
            "fp": safe_str(row.get("FP_CODE"), 50),
            "tfg": safe_decimal(row.get("TOTAL_FINISHED_GOOD")),
            "pf": safe_decimal(row.get("POWER_FUEL")),
            "lab": safe_decimal(row.get("LABOR")),
            "pack": safe_decimal(row.get("PACKING")),
            "oh": safe_decimal(row.get("OTHER_OVERHEAD")),
            "legacy": int(row["PRODUCT_RECIPE_ID"]),
            "user": str(ADMIN_USER_ID),
        })
    print("  Recipes migrated")

    # Batches (recent 2000)
    cursor.execute("SELECT TOP 2000 * FROM t_Productions ORDER BY PRODN_ID DESC")
    count = 0
    for row in cursor.fetchall():
        status = "planned"
        if safe_bool(row.get("isBatchCreated")):
            status = "sent_to_qc"
        elif row.get("ACTUAL_PRODUCED") and str(row["ACTUAL_PRODUCED"]).strip():
            status = "produced"

        await pg_session.execute(text("""
            INSERT INTO prod_batch (id, org_node_id, batch_no, product_name, planned_qty, actual_produced,
                status, production_date, is_batch_created_in_qc, qa_approved, legacy_prodn_id, created_by)
            VALUES (:id, :org, :batch, :prod, :qty, :actual, :status, :pdate, :qc, false, :legacy, :user)
        """), {
            "id": str(uuid.uuid4()), "org": str(RMCPL_ORG_ID),
            "batch": safe_str(row.get("BATCH_NO"), 50),
            "prod": safe_str(row.get("PRODUCT_NAME"), 255),
            "qty": safe_decimal(row.get("PRODN_QNTY")),
            "actual": safe_decimal(row.get("ACTUAL_PRODUCED")),
            "status": status,
            "pdate": safe_date(row.get("PRODN_DATE")),
            "qc": safe_bool(row.get("isBatchCreated")),
            "legacy": int(row["PRODN_ID"]),
            "user": str(ADMIN_USER_ID),
        })
        count += 1

    await pg_session.commit()
    print(f"  {count} Batches migrated")
    conn.close()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as session:
        if not await get_org_and_user(session):
            return

        await migrate_dispatch_advice(session)
        await migrate_production(session)

    await engine.dispose()
    print("\n=== Migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
