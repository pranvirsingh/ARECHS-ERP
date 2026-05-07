"""
Phase 2 Quality data migration.

Migrates:
  rmcpl.MST_Parameter     -> qc_parameter
  t_CustComplaints        -> qc_customer_complaint

Usage: PYTHONPATH=. python migrations/data/migrate_phase2_quality.py
"""
import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from migrations.data._resolver import resolve

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None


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


async def migrate_parameters(pg):
    print("\n=== Migrating MST_Parameter -> qc_parameter ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM qc_parameter"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    conn = mssql_conn("rmcpl")
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT * FROM MST_Parameter")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from rmcpl.MST_Parameter")

    count = 0
    errors = 0
    for row in rows:
        name = ss(
            row.get("PARAMETER_NAME") or row.get("ParameterName"),
            255,
        )
        if not name:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_parameter (
                        id, org_node_id, parameter_name, parameter_unit,
                        test_method, is_text_value, is_active,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :name, :unit,
                        :method, :is_text, :active,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "name": name,
                    "unit": ss(row.get("PARAMETER_UNIT") or row.get("ParameterUnit"), 50),
                    "method": ss(
                        row.get("PARAMTER_TEXT_METHOD") or row.get("PARAMETER_TEST_METHOD")
                        or row.get("ParameterTestMethod"),
                        255,
                    ),
                    "is_text": sbool(
                        row.get("PARAMTER_VALUE_CONTAINING")
                        or row.get("PARAMETER_VALUE_CONTAINING")
                    ),
                    "active": True,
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
    print(f"  Done: {count} parameters ({errors} errors)")


async def migrate_complaints(pg):
    print("\n=== Migrating t_CustComplaints -> qc_customer_complaint ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM qc_customer_complaint"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    db = resolve("t_CustComplaints", "rmcpl")
    conn = mssql_conn(db)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 1000 * FROM t_CustComplaints")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {db}.t_CustComplaints")

    count = 0
    errors = 0
    seen_numbers = set()
    for row in rows:
        comp_num = ss(
            row.get("ComplaintNumber") or row.get("COMPLAINT_NUMBER") or row.get("ComplaintNo"),
            20,
        ) or f"LRC-{uuid.uuid4().hex[:10].upper()}"
        if comp_num in seen_numbers:
            comp_num = f"{comp_num}-{uuid.uuid4().hex[:4]}"
        seen_numbers.add(comp_num)

        comp_from = ss(
            row.get("ComplaintFrom") or row.get("COMPLAINT_FROM") or row.get("CustomerName"),
            255,
        ) or "Unknown"

        def gi(val):
            if val is None or val == "":
                return None
            try:
                return int(val)
            except (ValueError, TypeError):
                try:
                    return int(Decimal(str(val)))
                except Exception:
                    return None

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_customer_complaint (
                        id, org_node_id, complaint_number,
                        complaint_from, complaint_from_email,
                        complaint_category, complaint_to_dept, complaint_type,
                        product_name, customer_name, received_on,
                        batch_number, batch_qty, complaint_qty,
                        mfg_date, expiry_date,
                        investigation_start_date, investigation_end_date,
                        complaint_details, remarks_stores, remarks_qc, remarks_production,
                        identification_cause, corrective_actions, preventive_actions,
                        conclusion, is_closed,
                        invoice_no, sample_supplied, nature_of_complaints,
                        complaint_importance, cust_representative,
                        region_id, division_id,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :num,
                        :cfrom, :cemail,
                        :cat, :dept, :ctype,
                        :pname, :cname, :rcvd,
                        :bno, :bqty, :cqty,
                        :mfg, :exp,
                        :istart, :iend,
                        :details, :rstores, :rqc, :rprod,
                        :cause, :corr, :prev,
                        :concl, :closed,
                        :invno, :samp, :nature,
                        :imp, :crep,
                        :region, :division,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "num": comp_num,
                    "cfrom": comp_from,
                    "cemail": ss(row.get("ComplaintFromEmail") or row.get("Email"), 255),
                    "cat": ss(row.get("ComplaintCategory") or row.get("Category"), 50),
                    "dept": ss(row.get("ComplaintToDept"), 500),
                    "ctype": ss(row.get("ComplaintType"), 500),
                    "pname": ss(row.get("ProductName") or row.get("PRODUCT_NAME"), 255),
                    "cname": ss(row.get("CustomerName") or row.get("CUSTOMER_NAME"), 255),
                    "rcvd": sdate(row.get("ReceivedOn") or row.get("ComplaintDate")),
                    "bno": ss(row.get("BatchNumber") or row.get("BATCH_NO"), 50),
                    "bqty": gi(row.get("BatchQty")),
                    "cqty": gi(row.get("ComplaintQty")),
                    "mfg": sdate(row.get("MfgDate")),
                    "exp": sdate(row.get("ExpiryDate")),
                    "istart": sdate(row.get("InvestigationStartDate")),
                    "iend": sdate(row.get("InvestigationEndDate")),
                    "details": ss(row.get("ComplaintDetails") or row.get("Details")),
                    "rstores": ss(row.get("RemarksStores")),
                    "rqc": ss(row.get("RemarksQC")),
                    "rprod": ss(row.get("RemarksProduction")),
                    "cause": ss(row.get("IdentificationCause")),
                    "corr": ss(row.get("CorrectiveActions")),
                    "prev": ss(row.get("PreventiveActions")),
                    "concl": ss(row.get("Conclusion")),
                    "closed": sbool(row.get("IsClosed")),
                    "invno": ss(row.get("InvoiceNo"), 100),
                    "samp": ss(row.get("SampleSupplied"), 255),
                    "nature": ss(row.get("NatureOfComplaints"), 255),
                    "imp": ss(row.get("ComplaintImportance"), 50),
                    "crep": ss(row.get("CustRepresentative"), 255),
                    "region": ss(row.get("RegionId") or row.get("REGION_ID"), 50),
                    "division": ss(row.get("DivisionId") or row.get("DIVISION_ID"), 50),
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
    print(f"  Done: {count} complaints ({errors} errors)")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_parameters(pg)
        await migrate_complaints(pg)
    await engine.dispose()
    print("\n=== phase2 quality migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
