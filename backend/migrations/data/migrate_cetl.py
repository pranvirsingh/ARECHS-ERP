"""
Migrate CETL-specific data from all legacy sources.

Strategy:
  1. Scan RMCPL_CUSTOMER_MASTER for customers whose name contains CETL
  2. Scan Rmcpl_Dispatch_Advice for DAs with DispatchForm or DispatchManualid
     containing CETL or CT-
  3. Use the tally_xml_export rows for CETL for trial_balance / stock_summary
     (already present from migrate_tally_xml.py)

Any rows found get inserted under the CETL org_node.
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
CETL_ORG_ID = None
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


async def setup(pg):
    global CETL_ORG_ID, ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='CETL'"))
    row = r.fetchone()
    if not row:
        raise RuntimeError("CETL org_node missing")
    CETL_ORG_ID = row[0]
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]
    print(f"CETL org: {CETL_ORG_ID}")


async def migrate_customers(pg):
    print("\n=== CETL Customers ===")
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM sales_contact WHERE org_node_id = :org"
    ), {"org": str(CETL_ORG_ID)})
    if r.scalar() > 0:
        print("  already have CETL customers")
        return

    total = 0
    for db_name in ["rmcpl", "rmcpl_new2", "RMCPLNew", "RMCPLNew_new2"]:
        try:
            conn = mssql_conn(db_name)
            c = conn.cursor(as_dict=True)
            c.execute("""
                SELECT TOP 500 * FROM RMCPL_CUSTOMER_MASTER
                WHERE RMCPL_CUSTOMER_NAME LIKE '%CETL%'
                   OR RMCPL_CUSTOMER_NAME LIKE '%Chemical Export%'
            """)
            rows = c.fetchall()
            for row in rows:
                try:
                    name = ss(row.get("RMCPL_CUSTOMER_NAME"), 255) or "CETL Customer"
                    async with pg.begin_nested():
                        await pg.execute(text("""
                            INSERT INTO sales_contact (
                                id, org_node_id, first_name, last_name, full_name, company,
                                email, phone, address, city, country, postal_code,
                                contact_type, is_active, follow_up_done, priority,
                                email_engagement_score, created_by
                            ) VALUES (
                                :id, :org, :fn, '', :full, :comp,
                                :email, :phone, :addr, :city, :country, :pin,
                                'customer', true, false, 'medium', 0, :user
                            )
                        """), {
                            "id": str(uuid.uuid4()),
                            "org": str(CETL_ORG_ID),
                            "fn": name[:100],
                            "full": name,
                            "comp": name,
                            "email": ss(row.get("RMCPL_FACT_EMAIL"), 255),
                            "phone": ss(row.get("RMCPL_FACT_PHONE1"), 50),
                            "addr": ss(row.get("RMCPL_FACT_ADDRESS")),
                            "city": ss(row.get("RMCPL_FACT_CITY"), 100),
                            "country": ss(row.get("RMCPL_FACT_COUNTRY"), 100),
                            "pin": ss(row.get("RMCPL_FACT_PINCODE"), 20),
                            "user": str(ADMIN_USER_ID),
                        })
                    total += 1
                except Exception:
                    pass
            conn.close()
        except Exception as e:
            print(f"  {db_name}: SKIP ({str(e)[:80]})")
    await pg.commit()
    print(f"  Total: {total}")


async def migrate_dispatch_advice(pg):
    print("\n=== CETL Dispatch Advice ===")
    r = await pg.execute(text(
        "SELECT COUNT(*) FROM ops_dispatch_advice WHERE org_node_id = :org"
    ), {"org": str(CETL_ORG_ID)})
    if r.scalar() > 0:
        print("  already have CETL DAs")
        return

    total = 0
    for db_name in ["rmcpl", "rmcpl_new2"]:
        try:
            conn = mssql_conn(db_name)
            c = conn.cursor(as_dict=True)
            c.execute("""
                SELECT TOP 500 * FROM Rmcpl_Dispatch_Advice
                WHERE DispatchForm LIKE '%CETL%'
                   OR DispatchManualid LIKE 'CT-%'
                   OR DispatchManualid LIKE 'CETL-%'
                ORDER BY DispatchId DESC
            """)
            rows = c.fetchall()
            for row in rows:
                try:
                    da_num = ss(row.get("DispatchManualid"), 50) or f"CETL-{row['DispatchId']}"
                    async with pg.begin_nested():
                        await pg.execute(text("""
                            INSERT INTO ops_dispatch_advice (
                                id, org_node_id, da_number, manual_id, year_code, da_type, da_date,
                                dispatch_form, invoice_type,
                                dispatch_to_customer_code, dispatch_to_address, dispatch_to_city,
                                dispatch_to_country, dispatch_to_pincode, total_value,
                                legacy_dispatch_id, created_by, created_at
                            ) VALUES (
                                :id, :org, :da, :manual, :yc, :dt, :dd,
                                :df, :it,
                                :dtc, :dta, :dtci,
                                :dco, :dpin, :tv,
                                :lid, :user, :ca
                            )
                        """), {
                            "id": str(uuid.uuid4()),
                            "org": str(CETL_ORG_ID),
                            "da": da_num,
                            "manual": ss(row.get("DispatchManualid"), 50),
                            "yc": ss(row.get("YearCode"), 20),
                            "dt": ss(row.get("DAType"), 50),
                            "dd": sdate(row.get("InsertedDate")) or date.today(),
                            "df": ss(row.get("DispatchForm"), 50),
                            "it": ss(row.get("InvoiceType"), 50),
                            "dtc": ss(row.get("DispatchTo"), 50),
                            "dta": ss(row.get("DispatchToadd")),
                            "dtci": ss(row.get("DispatchToCity"), 100),
                            "dco": ss(row.get("DispatchToCountry"), 100),
                            "dpin": ss(row.get("DispatchToPinCode"), 20),
                            "tv": sd(row.get("TotalValue")),
                            "lid": int(row["DispatchId"]),
                            "user": str(ADMIN_USER_ID),
                            "ca": row.get("InsertedDate") or datetime.now(),
                        })
                    total += 1
                except Exception:
                    pass
            conn.close()
        except Exception as e:
            print(f"  {db_name}: SKIP ({str(e)[:80]})")
    await pg.commit()
    print(f"  Total: {total}")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await migrate_customers(pg)
        await migrate_dispatch_advice(pg)
    await engine.dispose()
    print("\n=== CETL migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
