"""
Phase 1 Operations data migration.

Migrates:
  t_DAFactoryApproval   -> ops_da_factory_approval
  t_DADispatchDetails   -> ops_da_dispatch_detail
  t_DispatchInvoice     -> ops_invoice

All three tables link back to ops_dispatch_advice via da_map
(legacy_dispatch_id -> new id). Assumes migrate_legacy.py has already
imported the parent DAs.

Usage: PYTHONPATH=. python migrations/data/migrate_phase1_operations.py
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


async def load_da_map(pg):
    """Return {legacy_dispatch_id(int): da_id(str)}.
    The legacy t_DAFactoryApproval/t_DADispatchDetails.DispatchManualID
    column stores the *integer* PK from Rmcpl_Dispatch_Advice.DispatchId,
    NOT the manual_id string.
    """
    result = await pg.execute(text(
        "SELECT legacy_dispatch_id, id FROM ops_dispatch_advice "
        "WHERE legacy_dispatch_id IS NOT NULL"
    ))
    da_map = {}
    for row in result.fetchall():
        da_map[int(row[0])] = str(row[1])
    print(f"  Loaded {len(da_map)} DAs from da_map")
    return da_map


async def migrate_factory_approval(pg, da_map):
    print("\n=== Migrating t_DAFactoryApproval -> ops_da_factory_approval ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM ops_da_factory_approval"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    db = resolve("t_DAFactoryApproval", "rmcpl")
    conn = mssql_conn(db)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 5000 * FROM t_DAFactoryApproval ORDER BY DAFactoryApprovalID DESC")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {db}.t_DAFactoryApproval")

    count = 0
    errors = 0
    for row in rows:
        legacy_da = row.get("DispatchManualID")
        if legacy_da is None:
            continue
        da_id = da_map.get(int(legacy_da)) if legacy_da is not None else None
        if not da_id:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO ops_da_factory_approval (
                        id, org_node_id, dispatch_advice_id,
                        is_fg_in_stock, part_qty, approved_qty,
                        is_schedule_dispatch, pm_sufficient, if_no_then_action,
                        estimated_dispatch_date, remarks,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :da,
                        :fg, :part, :appr,
                        :sched, :pm, :action,
                        :est, :rem,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "da": da_id,
                    "fg": sbool(row.get("FGInStock")),
                    "part": sd(row.get("PartQty")),
                    "appr": sd(row.get("ApprovedQty")),
                    "sched": sbool(row.get("ScheduleDispatch")),
                    "pm": sbool(row.get("PMSufficient")) if row.get("PMSufficient") is not None else True,
                    "action": ss(row.get("IfNoThenAction")),
                    "est": sdate(row.get("EstimatedDispatchDate")),
                    "rem": ss(row.get("Remarks")),
                    "cb": str(ADMIN_USER_ID),
                    "ca": row.get("InsertedDate") or datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)}...")
        except Exception:
            errors += 1
    await pg.commit()
    conn.close()
    print(f"  Done: {count} factory approvals ({errors} errors)")


async def migrate_dispatch_details(pg, da_map):
    print("\n=== Migrating t_DADispatchDetails -> ops_da_dispatch_detail ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM ops_da_dispatch_detail"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    db = resolve("t_DADispatchDetails", "rmcpl")
    conn = mssql_conn(db)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 5000 * FROM t_DADispatchDetails ORDER BY DADispatchDetailID DESC")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {db}.t_DADispatchDetails")

    count = 0
    errors = 0
    for row in rows:
        legacy_da = row.get("DispatchManualID")
        if legacy_da is None:
            continue
        da_id = da_map.get(int(legacy_da)) if legacy_da is not None else None
        if not da_id:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO ops_da_dispatch_detail (
                        id, org_node_id, dispatch_advice_id,
                        mode_of_dispatch, foc, distance,
                        lr_copy, transshipment,
                        invoice_number, invoice_date,
                        delay_remark, remarks,
                        second_lr_transporter, second_lr_copy, second_lr_number,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :da,
                        :mode, :foc, :dist,
                        :lr, :tship,
                        :inv, :invdate,
                        :delay, :rem,
                        :s_trans, :s_copy, :s_num,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "da": da_id,
                    "mode": ss(row.get("ModeOfDispatch"), 100),
                    "foc": ss(row.get("FOC"), 50),
                    "dist": ss(row.get("Distance"), 50),
                    "lr": ss(row.get("LRCopy"), 255),
                    "tship": ss(row.get("Transshipment"), 255),
                    "inv": ss(row.get("InvoiceNumber"), 100),
                    "invdate": sdate(row.get("InvoiceDate")),
                    "delay": ss(row.get("DelayRemark")),
                    "rem": ss(row.get("Remarks")),
                    "s_trans": ss(row.get("SecondLRTransporter"), 255),
                    "s_copy": ss(row.get("SecondLRCopy"), 255),
                    "s_num": ss(row.get("SecondLRNumber"), 100),
                    "cb": str(ADMIN_USER_ID),
                    "ca": row.get("InsertedDate") or datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)}...")
        except Exception:
            errors += 1
    await pg.commit()
    conn.close()
    print(f"  Done: {count} dispatch details ({errors} errors)")


async def migrate_invoices(pg, da_map):
    print("\n=== Migrating t_DispatchInvoice -> ops_invoice ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM ops_invoice"))
    if r.scalar() > 0:
        print("  Already populated, skipping")
        return

    db = resolve("t_DispatchInvoice", "rmcpl")
    conn = mssql_conn(db)
    cur = conn.cursor(as_dict=True)
    cur.execute("SELECT TOP 5000 * FROM t_DispatchInvoice ORDER BY InvoiceDate DESC")
    rows = cur.fetchall()
    print(f"  Fetched {len(rows)} rows from {db}.t_DispatchInvoice")

    count = 0
    errors = 0
    for row in rows:
        legacy_da = row.get("DispatchManualID")
        da_id = da_map.get(int(legacy_da)) if legacy_da is not None else None

        inv_num = ss(row.get("InvoiceNumber"), 100)
        if not inv_num:
            inv_num = f"LEGACY-INV-{uuid.uuid4().hex[:12]}"

        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO ops_invoice (
                        id, org_node_id, dispatch_advice_id,
                        invoice_number, invoice_date,
                        doer_name, file_path, total_amount, status,
                        created_by, created_at
                    ) VALUES (
                        :id, :org, :da,
                        :num, :dt,
                        :doer, :fp, :amt, :st,
                        :cb, :ca
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": str(RMCPL_ORG_ID),
                    "da": da_id,
                    "num": inv_num,
                    "dt": sdate(row.get("InvoiceDate")) or date.today(),
                    "doer": ss(row.get("DoerName"), 255),
                    "fp": ss(row.get("FilePath"), 500),
                    "amt": sd(row.get("TotalAmount")),
                    "st": "active",
                    "cb": str(ADMIN_USER_ID),
                    "ca": row.get("InsertedDate") or datetime.now(),
                })
            count += 1
            if count % 200 == 0:
                await pg.commit()
                print(f"  Migrated {count}/{len(rows)}...")
        except Exception:
            errors += 1
    await pg.commit()
    conn.close()
    print(f"  Done: {count} invoices ({errors} errors)")


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        da_map = await load_da_map(pg)
        await migrate_factory_approval(pg, da_map)
        await migrate_dispatch_details(pg, da_map)
        await migrate_invoices(pg, da_map)
    await engine.dispose()
    print("\n=== phase1 operations migration complete ===")


if __name__ == "__main__":
    asyncio.run(main())
