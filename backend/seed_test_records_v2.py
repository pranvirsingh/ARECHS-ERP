"""
v2: Fill remaining gaps using CORRECT column names discovered from schema introspection.
Only creates records that don't already exist (idempotent).
"""
import asyncio
import os
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://arechs:arechs_dev_2026@127.0.0.1:55432/arechs",
)
RMCPL = None; USERS = {}; EMPS = {}

async def setup(pg):
    global RMCPL
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL = r.fetchone()[0]
    r = await pg.execute(text('SELECT email, id FROM "user"'))
    for row in r.fetchall(): USERS[row[0]] = row[1]
    r = await pg.execute(text('SELECT u.email, e.id FROM hr_employee e JOIN "user" u ON u.id = e.user_id WHERE e.user_id IS NOT NULL'))
    for row in r.fetchall(): EMPS[row[0]] = row[1]

def uid(): return str(uuid.uuid4())
def u(e): return str(USERS.get(e, USERS.get("admin@rmc.in")))
def emp(e): return str(EMPS.get(e, ""))
def org(): return str(RMCPL)

async def run(pg):
    print("=== HR: Travel Requests ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_travel_request"));
    if r.scalar() == 0:
        for email, dest, purpose in [
            ("priya@rmc.in", "Mumbai", "Customer visit - Megha Chemicals quarterly review"),
            ("amit@rmc.in", "Chennai", "CPHI South trade show attendance"),
            ("varun@rmc.in", "Silvassa", "SCPL plant inspection and capacity audit"),
        ]:
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO hr_travel_request (id, org_node_id, employee_id, travel_purpose,
                            destination_city, start_date, end_date, is_advance_required, status, created_by)
                        VALUES (:id, :o, :e, :p, :d, :sd, :ed, false, 'pending', :u)
                    """), {"id": uid(), "o": org(), "e": emp(email), "p": purpose, "d": dest,
                           "sd": date.today() + timedelta(days=7), "ed": date.today() + timedelta(days=9), "u": u(email)})
            except Exception as e: print(f"  {email}: {str(e)[:60]}")
        await pg.commit()
        print("  3 travel requests created")
    else: print("  exists")

    print("\n=== HR: Evaluations ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_evaluation"));
    if r.scalar() == 0:
        for email, period, strengths in [
            ("amit@rmc.in", "Q4 FY25-26", "Strong customer relationships, consistent follow-up"),
            ("raj@rmc.in", "Q4 FY25-26", "Excellent batch quality control, zero safety incidents"),
            ("neha@rmc.in", "Q4 FY25-26", "Vendor negotiations saved 8% on raw material costs"),
        ]:
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO hr_evaluation (id, org_node_id, employee_id, evaluation_period,
                            strengths, status, created_by)
                        VALUES (:id, :o, :e, :ep, :s, 'submitted', :u)
                    """), {"id": uid(), "o": org(), "e": emp(email), "ep": period, "s": strengths, "u": u(email)})
            except Exception as e: print(f"  {email}: {str(e)[:60]}")
        await pg.commit()
        print("  3 evaluations created")
    else: print("  exists")

    print("\n=== HR: Hiring Requests ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM hr_hiring_request"));
    if r.scalar() < 2:
        for dept, priority in [
            ("Production", "high"), ("Sales", "medium"),
        ]:
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO hr_hiring_request (id, org_node_id, department_name,
                            requirement_priority, is_within_budget, job_description, status, created_by)
                        VALUES (:id, :o, :d, :p, true, :jd, 'pending', :u)
                    """), {"id": uid(), "o": org(), "d": dept, "p": priority,
                           "jd": f"New {dept} team member for expansion",
                           "u": u("deepak@rmc.in")})
            except Exception as e: print(f"  {dept}: {str(e)[:60]}")
        await pg.commit()
        print("  hiring requests created")
    else: print("  exists")

    print("\n=== Operations: DAs with factory approval (correct schema) ===")
    # Fix factory approvals that failed before
    r = await pg.execute(text("SELECT id FROM ops_dispatch_advice WHERE da_number LIKE 'RM-TEST%' LIMIT 3"))
    test_das = [row[0] for row in r.fetchall()]
    for da_id in test_das:
        r2 = await pg.execute(text("SELECT COUNT(*) FROM ops_da_factory_approval WHERE dispatch_advice_id = :d"), {"d": str(da_id)})
        if r2.scalar() == 0:
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO ops_da_factory_approval (id, org_node_id, dispatch_advice_id,
                            is_fg_in_stock, is_schedule_dispatch, pm_sufficient)
                        VALUES (:id, :o, :da, true, true, true)
                    """), {"id": uid(), "o": org(), "da": str(da_id)})
            except Exception as e: print(f"  fa: {str(e)[:60]}")
    await pg.commit()
    print(f"  factory approvals for {len(test_das)} test DAs")

    print("\n=== Procurement: Indents with items (correct schema) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM proc_indent WHERE indent_no LIKE 'IND-V2%'"))
    if r.scalar() == 0:
        for i, (desc, dept, priority) in enumerate([
            ("Acrylic Acid for Q2 production run", "Production", "high"),
            ("200L HDPE drums for dispatch", "Stores", "medium"),
            ("Lab reagents quarterly replenishment", "Quality", "low"),
        ]):
            ind_id = uid()
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO proc_indent (id, org_node_id, indent_no, indent_type,
                            item_description, status, priority, department_name, created_by)
                        VALUES (:id, :o, :no, 'raw_material', :desc, :st, :pr, :dept, :u)
                    """), {"id": ind_id, "o": org(), "no": f"IND-V2-{i+1:03d}",
                           "desc": desc, "st": ["draft", "pending_approval", "approved"][i],
                           "pr": priority, "dept": dept, "u": u("neha@rmc.in")})
                    # Items
                    for item, qty in [("Acrylic Acid 99%", 5000), ("NaOH 48%", 2000)]:
                        await pg.execute(text("""
                            INSERT INTO proc_indent_item (id, org_node_id, indent_id,
                                item_name, required_qty, unit, created_by)
                            VALUES (:id, :o, :ind, :n, :q, 'KG', :u)
                        """), {"id": uid(), "o": org(), "ind": ind_id, "n": item, "q": qty, "u": u("neha@rmc.in")})
            except Exception as e: print(f"  indent {i}: {str(e)[:60]}")
        await pg.commit()
        print("  3 indents with items created")
    else: print("  exists")

    print("\n=== Procurement: POs with items (correct schema) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM proc_purchase_order WHERE po_number LIKE 'PO-V2%'"))
    if r.scalar() == 0:
        r2 = await pg.execute(text("SELECT id FROM proc_vendor WHERE org_node_id = :o LIMIT 2"), {"o": org()})
        vendors = [row[0] for row in r2.fetchall()]
        for i, (vendor_id, amount) in enumerate([(vendors[0], Decimal("425000")), (vendors[1] if len(vendors) > 1 else vendors[0], Decimal("85000"))]):
            po_id = uid()
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO proc_purchase_order (id, org_node_id, vendor_id, po_number, po_date,
                            total_amount, status, created_by)
                        VALUES (:id, :o, :v, :pn, :pd, :amt, 'approved', :u)
                    """), {"id": po_id, "o": org(), "v": str(vendor_id), "pn": f"PO-V2-{i+1:03d}",
                           "pd": date.today(), "amt": amount, "u": u("neha@rmc.in")})
                    await pg.execute(text("""
                        INSERT INTO proc_po_item (id, org_node_id, purchase_order_id, quantity, is_received)
                        VALUES (:id, :o, :po, :q, false)
                    """), {"id": uid(), "o": org(), "po": po_id, "q": 5000})
            except Exception as e: print(f"  PO {i}: {str(e)[:60]}")
        await pg.commit()
        print("  2 POs with items created")
    else: print("  exists")

    print("\n=== Quality: Specifications ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM qc_specification WHERE org_node_id = :o"), {"o": org()})
    if r.scalar() == 0:
        for product, spec_type in [("Rishlyte 9231", "finished_product"), ("Rishlyte 8440", "finished_product")]:
            try:
                async with pg.begin_nested():
                    sid = uid()
                    await pg.execute(text("""
                        INSERT INTO qc_specification (id, org_node_id, product_id, fp_code,
                            spec_type, is_active, created_by)
                        VALUES (:id, :o, :p, :fp, :st, true, :u)
                    """), {"id": sid, "o": org(), "p": product, "fp": product[:10], "st": spec_type, "u": u("raj@rmc.in")})
            except Exception as e: print(f"  spec: {str(e)[:60]}")
        await pg.commit()
        print("  2 specifications created")
    else: print("  exists")

    print("\n=== Inventory: Stock Alerts ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM inv_stock_alert"))
    if r.scalar() == 0:
        r2 = await pg.execute(text("SELECT id FROM inv_stock_item WHERE org_node_id = :o LIMIT 3"), {"o": org()})
        items = [row[0] for row in r2.fetchall()]
        for i, (item_id, level, threshold) in enumerate(zip(items, [1200, 500, 45], [2000, 1000, 100])):
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO inv_stock_alert (id, org_node_id, stock_item_id, alert_type,
                            current_level, threshold_level, is_acknowledged, created_by)
                        VALUES (:id, :o, :si, 'low_stock', :cl, :tl, false, :u)
                    """), {"id": uid(), "o": org(), "si": str(item_id), "cl": level, "tl": threshold, "u": u("varun@rmc.in")})
            except Exception as e: print(f"  alert: {str(e)[:60]}")
        await pg.commit()
        print(f"  {len(items)} stock alerts created")
    else: print("  exists")

    print("\n=== Trade: Export Shipments ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM trade_export_shipment WHERE export_number LIKE 'EXP-V2%'"))
    if r.scalar() == 0:
        for buyer, product, qty, val in [
            ("Bangladesh Paper Mills", "Rishlyte 9231", 20000, Decimal("1440000")),
            ("Colombo Chemicals Ltd", "Rishlyte 8440", 10000, Decimal("850000")),
        ]:
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO trade_export_shipment (id, org_node_id, export_number, export_date,
                            buyer_name, product_description, quantity, value, currency,
                            duty_drawback_claimed, status, created_by)
                        VALUES (:id, :o, :en, :ed, :bn, :pd, :q, :v, 'USD', false, 'in_transit', :u)
                    """), {"id": uid(), "o": org(), "en": f"EXP-V2-{buyer[:2].upper()}",
                           "ed": date.today(), "bn": buyer, "pd": product,
                           "q": qty, "v": val, "u": u("priya@rmc.in")})
            except Exception as e: print(f"  export: {str(e)[:60]}")
        await pg.commit()
        print("  2 export shipments created")
    else: print("  exists")

    print("\n=== Admin: Notices ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM adm_notice"))
    if r.scalar() == 0:
        for title, body in [
            ("Plant shutdown April 15-16", "Annual maintenance shutdown. Complete pending batches by April 14."),
            ("Safety protocol update May 1", "Updated PPE requirements for reactor floor."),
        ]:
            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO adm_notice (id, org_node_id, title, body, is_pinned,
                            publish_date, is_active, created_by)
                        VALUES (:id, :o, :t, :b, false, :pd, true, :u)
                    """), {"id": uid(), "o": org(), "t": title, "b": body, "pd": date.today(), "u": u("varun@rmc.in")})
            except Exception as e: print(f"  notice: {str(e)[:60]}")
        await pg.commit()
        print("  2 notices created")
    else: print("  exists")

    # Summary
    print("\n=== FINAL COUNTS ===")
    for t in ["hr_travel_request", "hr_evaluation", "hr_hiring_request", "hr_leave_request",
              "ops_da_factory_approval", "proc_indent", "proc_indent_item", "proc_purchase_order", "proc_po_item",
              "qc_specification", "qc_customer_complaint", "inv_stock_alert",
              "trade_export_shipment", "adm_notice", "adm_task", "sales_lead", "fin_expense_request",
              "sample_requisition", "doc_file"]:
        r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
        c = r.scalar()
        if c > 0: print(f"  {t:30s}: {c}")

async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        await run(pg)
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
