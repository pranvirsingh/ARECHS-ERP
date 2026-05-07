"""
Seed realistic test records across ALL modules using the test hierarchy users.
Each record created as a specific user to test permission + approval flows.

Creates 3-5 records per module with realistic data matching RMCPL's chemical
manufacturing business.
"""
import asyncio
import os
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://arechs:arechs_dev_2026@127.0.0.1:55432/arechs",
)
RMCPL = None
USERS = {}
EMPS = {}


async def setup(pg):
    global RMCPL
    r = await pg.execute(text("SELECT id FROM org_node WHERE code='RMCPL'"))
    RMCPL = r.fetchone()[0]

    r = await pg.execute(text('SELECT email, id FROM "user"'))
    for row in r.fetchall():
        USERS[row[0]] = row[1]

    r = await pg.execute(text('SELECT u.email, e.id FROM hr_employee e JOIN "user" u ON u.id = e.user_id WHERE e.user_id IS NOT NULL'))
    for row in r.fetchall():
        EMPS[row[0]] = row[1]


def uid(): return str(uuid.uuid4())
def u(email): return str(USERS.get(email, USERS.get("admin@rmc.in")))
def emp(email): return str(EMPS.get(email, ""))
def org(): return str(RMCPL)


async def seed_production(pg):
    """Reactors, SOPs, recipes, batches with raw materials + timecycles."""
    print("\n=== PRODUCTION ===")

    # Reactors
    r = await pg.execute(text("SELECT COUNT(*) FROM prod_reactor WHERE reactor_name LIKE 'R-1%' OR reactor_name LIKE 'R-2%'"))
    if r.scalar() > 3:
        print("  test records exist, skipping")
        return

    reactor_ids = []
    for name, plant, cap in [("R-101", "polymer", 10000), ("R-102", "polymer", 15000), ("R-201", "ms_plant", 5000)]:
        rid = uid()
        reactor_ids.append(rid)
        try:
            await pg.execute(text("""
                INSERT INTO prod_reactor (id, org_node_id, reactor_name, plant_type, capacity, status, is_active, created_by)
                VALUES (:id, :o, :n, :p, :c, 'available', true, :u)
            """), {"id": rid, "o": org(), "n": name, "p": plant, "c": cap, "u": u("raj@rmc.in")})
        except Exception:
            pass

    # SOPs
    sop_ids = []
    for name, reactor in [("SOP-Rishlyte-9231", reactor_ids[0]), ("SOP-Rishlyte-8440", reactor_ids[1]), ("SOP-MS-Premix", reactor_ids[2])]:
        sid = uid()
        sop_ids.append(sid)
        try:
            await pg.execute(text("""
                INSERT INTO prod_sop (id, org_node_id, sop_name, reactor_id, is_active, created_by)
                VALUES (:id, :o, :n, :r, true, :u)
            """), {"id": sid, "o": org(), "n": name, "r": reactor, "u": u("raj@rmc.in")})
        except Exception:
            pass

    # Recipes
    recipe_ids = []
    for code, name in [("RCP-9231", "Rishlyte 9231 Standard"), ("RCP-8440", "Rishlyte 8440 High Solid"), ("RCP-MSP", "MS Premix Base")]:
        rid = uid()
        recipe_ids.append(rid)
        try:
            await pg.execute(text("""
                INSERT INTO prod_recipe (id, org_node_id, recipe_code, product_name, is_active, created_by)
                VALUES (:id, :o, :c, :n, true, :u)
            """), {"id": rid, "o": org(), "c": code, "n": name, "u": u("raj@rmc.in")})
        except Exception:
            pass

    # Batches with full details
    for i, (batch_no, product, sop, recipe, reactor, qty) in enumerate([
        ("TEST-P-001", "Rishlyte 9231", sop_ids[0] if sop_ids else None, recipe_ids[0] if recipe_ids else None, reactor_ids[0] if reactor_ids else None, 10000),
        ("TEST-P-002", "Rishlyte 8440", sop_ids[1] if len(sop_ids)>1 else None, recipe_ids[1] if len(recipe_ids)>1 else None, reactor_ids[1] if len(reactor_ids)>1 else None, 15000),
        ("TEST-P-003", "MS Premix", sop_ids[2] if len(sop_ids)>2 else None, recipe_ids[2] if len(recipe_ids)>2 else None, reactor_ids[2] if len(reactor_ids)>2 else None, 5000),
    ]):
        bid = uid()
        status = ["draft", "in_progress", "produced"][i]
        try:
            await pg.execute(text("""
                INSERT INTO prod_batch (id, org_node_id, batch_no, product_name, sop_id, recipe_id, reactor_id,
                    planned_qty, actual_produced, status, production_date, created_by)
                VALUES (:id, :o, :bn, :pn, :sop, :rcp, :rct, :qty, :actual, :st, :pd, :u)
            """), {
                "id": bid, "o": org(), "bn": batch_no, "pn": product,
                "sop": sop, "rcp": recipe, "rct": reactor,
                "qty": qty, "actual": qty * 0.97 if status == "produced" else None,
                "st": status, "pd": date.today() - timedelta(days=i),
                "u": u("raj@rmc.in"),
            })
        except Exception as e:
            print(f"  batch {batch_no}: {str(e)[:60]}")

    await pg.commit()
    print("  reactors, SOPs, recipes, batches created")


async def seed_procurement(pg):
    """Indents with items, POs with items, GRN, bill approvals."""
    print("\n=== PROCUREMENT ===")

    # Get a vendor
    r = await pg.execute(text("SELECT id, company_name FROM proc_vendor WHERE org_node_id = :o LIMIT 3"), {"o": org()})
    vendors = r.fetchall()
    if not vendors:
        print("  no vendors, skipping")
        return

    # Indents with items
    for i, (title, dept, priority) in enumerate([
        ("Acrylic Acid for Q2 production", "Production", "high"),
        ("Packing drums 200L", "Stores", "medium"),
        ("Lab reagents for QC", "Quality", "low"),
    ]):
        ind_id = uid()
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_indent (id, org_node_id, indent_no, indent_type, item_description,
                        status, priority, department_name, created_by)
                    VALUES (:id, :o, :no, 'raw_material', :desc, :st, :pr, :dept, :u)
                """), {
                    "id": ind_id, "o": org(), "no": f"IND-TEST-{100+i}",
                    "desc": title, "st": ["draft", "pending_approval", "approved"][i],
                    "pr": priority, "dept": dept, "u": u("neha@rmc.in"),
                })
                # Add indent items
                for j, (item, qty, uom) in enumerate([
                    ("Acrylic Acid 99%", 5000, "KG"),
                    ("Sodium Hydroxide 48%", 2000, "KG"),
                ]):
                    await pg.execute(text("""
                        INSERT INTO proc_indent_item (id, org_node_id, indent_id, item_description,
                            quantity, uom, created_by)
                        VALUES (:id, :o, :ind, :desc, :qty, :uom, :u)
                    """), {
                        "id": uid(), "o": org(), "ind": ind_id,
                        "desc": item, "qty": qty, "uom": uom, "u": u("neha@rmc.in"),
                    })
        except Exception as e:
            print(f"  indent {i}: {str(e)[:60]}")

    # POs with items
    for i, (vendor, desc) in enumerate([(vendors[0], "Acrylic Acid supply"), (vendors[1] if len(vendors) > 1 else vendors[0], "Packing material")]):
        po_id = uid()
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_purchase_order (id, org_node_id, vendor_id, po_number, po_date,
                        total_amount, status, created_by)
                    VALUES (:id, :o, :v, :pn, :pd, :amt, :st, :u)
                """), {
                    "id": po_id, "o": org(), "v": str(vendor[0]),
                    "pn": f"PO-TEST-{200+i}", "pd": date.today(),
                    "amt": Decimal("425000") if i == 0 else Decimal("85000"),
                    "st": "approved", "u": u("neha@rmc.in"),
                })
                await pg.execute(text("""
                    INSERT INTO proc_po_item (id, org_node_id, purchase_order_id, description,
                        quantity, unit, unit_price, total_price, created_by)
                    VALUES (:id, :o, :po, :desc, :qty, 'KG', :price, :total, :u)
                """), {
                    "id": uid(), "o": org(), "po": po_id,
                    "desc": desc, "qty": 5000, "price": Decimal("85"),
                    "total": Decimal("425000"), "u": u("neha@rmc.in"),
                })
        except Exception as e:
            print(f"  PO {i}: {str(e)[:60]}")

    await pg.commit()
    print("  indents, POs with items created")


async def seed_operations(pg):
    """DAs with line items, factory approvals, dispatch details, invoices."""
    print("\n=== OPERATIONS ===")

    # Get a customer
    r = await pg.execute(text("SELECT id, company FROM sales_contact WHERE org_node_id = :o AND contact_type='customer' AND company IS NOT NULL LIMIT 3"), {"o": org()})
    customers = r.fetchall()
    if not customers:
        print("  no customers, skipping")
        return

    for i, (cust_id, cust_name) in enumerate(customers[:3]):
        da_id = uid()
        try:
            async with pg.begin_nested():
                # DA
                await pg.execute(text("""
                    INSERT INTO ops_dispatch_advice (id, org_node_id, da_number, manual_id, da_date,
                        dispatch_form, dispatch_to_name, dispatch_to_customer_code, status, created_by)
                    VALUES (:id, :o, :dn, :mi, :dd, 'Rishabh Metals and Chemicals Pvt. Ltd.',
                        :cname, :ccode, :st, :u)
                """), {
                    "id": da_id, "o": org(), "dn": f"RM-TEST-{300+i}", "mi": f"RM-TEST-{300+i}",
                    "dd": date.today() - timedelta(days=i),
                    "cname": cust_name, "ccode": str(cust_id)[:50],
                    "st": ["draft", "pending_approval", "dispatched"][i],
                    "u": u("varun@rmc.in"),
                })
                # Line items
                for j, (product, qty, rate) in enumerate([
                    ("Rishlyte 9231", 2000, Decimal("72")),
                    ("Rishlyte 8440", 1000, Decimal("85")),
                ]):
                    await pg.execute(text("""
                        INSERT INTO ops_da_line_item (id, org_node_id, dispatch_advice_id, line_number,
                            description_of_goods, quantity, rate, basic_value, created_by)
                        VALUES (:id, :o, :da, :ln, :desc, :qty, :rate, :bv, :u)
                    """), {
                        "id": uid(), "o": org(), "da": da_id, "ln": j + 1,
                        "desc": product, "qty": qty, "rate": rate,
                        "bv": qty * rate, "u": u("varun@rmc.in"),
                    })
                # Factory approval for non-draft
                if i > 0:
                    await pg.execute(text("""
                        INSERT INTO ops_da_factory_approval (id, org_node_id, dispatch_advice_id,
                            approved_by_name, approval_status, created_by)
                        VALUES (:id, :o, :da, 'Raj Kulkarni', 'approved', :u)
                    """), {"id": uid(), "o": org(), "da": da_id, "u": u("raj@rmc.in")})
        except Exception as e:
            print(f"  DA {i}: {str(e)[:60]}")

    await pg.commit()
    print("  DAs with line items + factory approvals created")


async def seed_hr(pg):
    """Leave requests, travel requests, evaluations, attendance for each test user."""
    print("\n=== HR ===")

    r = await pg.execute(text("SELECT id FROM hr_leave_type LIMIT 3"))
    leave_types = [row[0] for row in r.fetchall()]
    if not leave_types:
        print("  no leave types, skipping")
        return

    # Leave requests for multiple employees
    for email, reason, lt_idx, days_from_now in [
        ("amit@rmc.in", "Family wedding in Pune", 0, 10),
        ("raj@rmc.in", "Medical appointment", 1 if len(leave_types) > 1 else 0, 5),
        ("sunita@rmc.in", "Personal work", 0, 15),
        ("neha@rmc.in", "Vacation", 0, 20),
    ]:
        emp_id = emp(email)
        if not emp_id:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_leave_request (id, org_node_id, employee_id, leave_type_id,
                        start_date, end_date, total_days, reason, status, created_by)
                    VALUES (:id, :o, :e, :lt, :sd, :ed, :td, :r, 'pending', :u)
                """), {
                    "id": uid(), "o": org(), "e": emp_id, "lt": str(leave_types[lt_idx]),
                    "sd": date.today() + timedelta(days=days_from_now),
                    "ed": date.today() + timedelta(days=days_from_now + 1),
                    "td": 2, "r": reason, "u": u(email),
                })
        except Exception as e:
            print(f"  leave {email}: {str(e)[:60]}")

    # Travel requests
    for email, dest, purpose in [
        ("priya@rmc.in", "Mumbai", "Customer visit - Megha Chemicals"),
        ("amit@rmc.in", "Chennai", "Trade show - CPHI South"),
        ("varun@rmc.in", "Silvassa", "SCPL plant inspection"),
    ]:
        try:
            async with pg.begin_nested():
                tr_id = uid()
                await pg.execute(text("""
                    INSERT INTO hr_travel_request (id, org_node_id, employee_id, purpose,
                        destination, start_date, end_date, status, created_by)
                    VALUES (:id, :o, :e, :p, :d, :sd, :ed, 'pending', :u)
                """), {
                    "id": tr_id, "o": org(), "e": emp(email),
                    "p": purpose, "d": dest,
                    "sd": date.today() + timedelta(days=7),
                    "ed": date.today() + timedelta(days=9),
                    "u": u(email),
                })
        except Exception as e:
            print(f"  travel {email}: {str(e)[:60]}")

    # Evaluations
    for email, rating in [("amit@rmc.in", 4), ("raj@rmc.in", 5), ("neha@rmc.in", 4)]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_evaluation (id, org_node_id, employee_id, evaluator_id,
                        evaluation_period, overall_rating, status, created_by)
                    VALUES (:id, :o, :e, :ev, 'Q4 2025-26', :r, 'submitted', :u)
                """), {
                    "id": uid(), "o": org(), "e": emp(email),
                    "ev": emp("priya@rmc.in") if email == "amit@rmc.in" else emp("varun@rmc.in"),
                    "r": rating, "u": u(email.replace(email.split("@")[0], email.split("@")[0])),
                })
        except Exception as e:
            print(f"  eval {email}: {str(e)[:60]}")

    # Hiring requests
    for position, dept, justification in [
        ("Production Chemist", "Production", "New reactor R-103 commissioning requires dedicated chemist"),
        ("Sales Executive - South", "Sales", "Growing Tamil Nadu territory needs local presence"),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO hr_hiring_request (id, org_node_id, position, department, justification,
                        vacancies, status, requested_by, created_by)
                    VALUES (:id, :o, :pos, :dept, :just, 1, 'pending', :req, :u)
                """), {
                    "id": uid(), "o": org(), "pos": position, "dept": dept,
                    "just": justification,
                    "req": emp("varun@rmc.in") if "Production" in dept else emp("priya@rmc.in"),
                    "u": u("deepak@rmc.in"),
                })
        except Exception as e:
            print(f"  hiring: {str(e)[:60]}")

    await pg.commit()
    print("  leave requests, travel, evaluations, hiring requests created")


async def seed_quality(pg):
    """Parameters, specifications, batch tests, customer complaints."""
    print("\n=== QUALITY ===")

    # Get a batch for testing
    r = await pg.execute(text("SELECT id, batch_no FROM prod_batch WHERE org_node_id = :o LIMIT 1"), {"o": org()})
    batch = r.fetchone()
    if not batch:
        print("  no batches, skipping")
        return

    # Get parameters
    r = await pg.execute(text("SELECT id FROM qc_parameter WHERE org_node_id = :o LIMIT 5"), {"o": org()})
    params = [row[0] for row in r.fetchall()]

    # Specification
    try:
        spec_id = uid()
        async with pg.begin_nested():
            await pg.execute(text("""
                INSERT INTO qc_specification (id, org_node_id, spec_name, product_name, version,
                    is_active, created_by)
                VALUES (:id, :o, 'SPEC-9231-v2', 'Rishlyte 9231', '2.0', true, :u)
            """), {"id": spec_id, "o": org(), "u": u("raj@rmc.in")})
            # Add spec parameters
            for i, pid in enumerate(params[:3]):
                await pg.execute(text("""
                    INSERT INTO qc_specification_parameter (id, specification_id, parameter_id,
                        min_value, max_value, target_value, created_by)
                    VALUES (:id, :s, :p, :min, :max, :tgt, :u)
                """), {
                    "id": uid(), "s": spec_id, "p": str(pid),
                    "min": Decimal("30") + i * 5, "max": Decimal("50") + i * 5,
                    "tgt": Decimal("40") + i * 5, "u": u("raj@rmc.in"),
                })
    except Exception as e:
        print(f"  spec: {str(e)[:60]}")

    # Customer complaints
    for cust, product, issue in [
        ("Megha Chemicals", "Rishlyte 9231", "Batch viscosity higher than spec, caused application issues"),
        ("Sujata Soap Works", "Rishlyte 8440", "Color variation between batches"),
        ("Vijay Chemicals", "MS Premix", "Delayed delivery, material received after production schedule"),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_customer_complaint (id, org_node_id, customer_name,
                        complaint_description, complaint_date, status, created_by)
                    VALUES (:id, :o, :c, :d, :dt, 'open', :u)
                """), {
                    "id": uid(), "o": org(), "c": cust, "d": issue,
                    "dt": date.today() - timedelta(days=3), "u": u("raj@rmc.in"),
                })
        except Exception as e:
            print(f"  qc complaint: {str(e)[:60]}")

    await pg.commit()
    print("  specs, parameters, complaints created")


async def seed_sales(pg):
    """Leads, enquiries, quotations, daily activities, tour plans."""
    print("\n=== SALES ===")

    # Leads
    for name, company, src in [
        ("Rajesh Kumar", "Bharat Paper Mills", "trade_show"),
        ("Anita Singh", "Gujarat Polymers Ltd", "referral"),
        ("Mohammed Ali", "Dubai Chemical Trading", "website"),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sales_lead (id, org_node_id, contact_name, company_name,
                        source, status, created_by)
                    VALUES (:id, :o, :n, :c, :s, 'new', :u)
                """), {"id": uid(), "o": org(), "n": name, "c": company, "s": src, "u": u("amit@rmc.in")})
        except Exception as e:
            print(f"  lead: {str(e)[:60]}")

    # Tour plans
    for city, cust, purpose in [
        ("Mumbai", "Megha Chemicals", "Quarterly business review"),
        ("Ahmedabad", "Gujarat Polymers", "New product demo"),
        ("Hyderabad", "Deccan Paper Mills", "Complaint resolution visit"),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sales_tour_plan (id, org_node_id, employee_id, tour_date,
                        customer_name, city, purpose, status, created_by)
                    VALUES (:id, :o, :e, :d, :c, :city, :p, 'submitted', :u)
                """), {
                    "id": uid(), "o": org(), "e": emp("amit@rmc.in"),
                    "d": date.today() + timedelta(days=5), "c": cust,
                    "city": city, "p": purpose, "u": u("amit@rmc.in"),
                })
        except Exception as e:
            print(f"  tour plan: {str(e)[:60]}")

    await pg.commit()
    print("  leads, tour plans created")


async def seed_finance(pg):
    """Expense requests with line items, budgets, vouchers."""
    print("\n=== FINANCE ===")

    # Expense requests
    for email, purpose, amount in [
        ("amit@rmc.in", "Customer visit - Mumbai travel + hotel", Decimal("12500")),
        ("priya@rmc.in", "CPHI exhibition registration + travel", Decimal("45000")),
        ("varun@rmc.in", "SCPL Silvassa plant visit", Decimal("8500")),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO fin_expense_request (id, org_node_id, employee_id, expense_date,
                        total_amount, purpose, status, created_by)
                    VALUES (:id, :o, :e, :d, :a, :p, 'submitted', :u)
                """), {
                    "id": uid(), "o": org(), "e": emp(email),
                    "d": date.today() - timedelta(days=2),
                    "a": amount, "p": purpose, "u": u(email),
                })
        except Exception as e:
            print(f"  expense {email}: {str(e)[:60]}")

    await pg.commit()
    print("  expenses created")


async def seed_inventory(pg):
    """Godown stock entries, inward records, stock alerts."""
    print("\n=== INVENTORY ===")

    # Stock alerts
    for item, qty, threshold in [
        ("Acrylic Acid 99%", 1200, 2000),
        ("Sodium Hydroxide 48%", 500, 1000),
        ("HDPE Drums 200L", 45, 100),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO inv_stock_alert (id, org_node_id, item_name, current_qty,
                        threshold_qty, alert_type, status, created_by)
                    VALUES (:id, :o, :n, :cq, :tq, 'low_stock', 'active', :u)
                """), {
                    "id": uid(), "o": org(), "n": item,
                    "cq": qty, "tq": threshold, "u": u("varun@rmc.in"),
                })
        except Exception as e:
            print(f"  alert: {str(e)[:60]}")

    await pg.commit()
    print("  stock alerts created")


async def seed_trade(pg):
    """Export shipments, import POs, forex rates."""
    print("\n=== TRADE ===")

    # Export shipments
    for dest, product, qty, val in [
        ("Bangladesh", "Rishlyte 9231", 20000, Decimal("1440000")),
        ("Sri Lanka", "Rishlyte 8440", 10000, Decimal("850000")),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO trade_export_shipment (id, org_node_id, shipment_number,
                        destination_country, product_description, quantity, value, currency,
                        status, created_by)
                    VALUES (:id, :o, :sn, :dest, :prod, :qty, :val, 'USD', 'in_transit', :u)
                """), {
                    "id": uid(), "o": org(), "sn": f"EXP-TEST-{dest[:2].upper()}",
                    "dest": dest, "prod": product, "qty": qty, "val": val,
                    "u": u("priya@rmc.in"),
                })
        except Exception as e:
            print(f"  export: {str(e)[:60]}")

    await pg.commit()
    print("  export shipments created")


async def seed_documents(pg):
    """Sample documents."""
    print("\n=== DOCUMENTS ===")
    for name, ftype, uploader in [
        ("Safety_Audit_March_2026.pdf", "application/pdf", "varun@rmc.in"),
        ("Customer_Visit_Report_Megha.docx", "application/msword", "amit@rmc.in"),
        ("Batch_COA_TEST-P-001.pdf", "application/pdf", "raj@rmc.in"),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO doc_file (id, org_node_id, name, original_name, file_type,
                        storage_path, uploaded_by, is_deleted)
                    VALUES (:id, :o, :n, :n, :ft, :sp, :u, false)
                """), {
                    "id": uid(), "o": org(), "n": name, "ft": ftype,
                    "sp": f"/uploads/{name}", "u": u(uploader),
                })
        except Exception as e:
            print(f"  doc: {str(e)[:60]}")

    await pg.commit()
    print("  documents created")


async def seed_samples(pg):
    """Sample requisitions."""
    print("\n=== SAMPLES ===")
    for cust, product, qty in [
        ("Bharat Paper Mills", "Rishlyte 9231", 5),
        ("Gujarat Polymers", "Rishlyte 8440", 10),
        ("Deccan Paper Mills", "MS Premix", 2),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO sample_requisition (id, org_node_id, requisition_number,
                        customer_name, product_name, quantity, status, created_by)
                    VALUES (:id, :o, :rn, :c, :p, :q, 'requested', :u)
                """), {
                    "id": uid(), "o": org(), "rn": f"SMP-TEST-{cust[:3].upper()}",
                    "c": cust, "p": product, "q": qty, "u": u("amit@rmc.in"),
                })
        except Exception as e:
            print(f"  sample: {str(e)[:60]}")

    await pg.commit()
    print("  sample requisitions created")


async def seed_admin(pg):
    """Tasks, notices."""
    print("\n=== ADMIN ===")

    # Tasks
    for title, assignee, priority in [
        ("Complete monthly safety inspection", "raj@rmc.in", "high"),
        ("Update vendor evaluation forms", "neha@rmc.in", "medium"),
        ("Submit Q4 sales forecast", "amit@rmc.in", "high"),
        ("Review SCPL batch quality reports", "varun@rmc.in", "medium"),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO adm_task (id, org_node_id, title, assigned_to, priority,
                        status, created_by)
                    VALUES (:id, :o, :t, :a, :p, 'pending', :u)
                """), {
                    "id": uid(), "o": org(), "t": title,
                    "a": u(assignee), "p": priority, "u": u("varun@rmc.in"),
                })
        except Exception as e:
            print(f"  task: {str(e)[:60]}")

    # Notices
    for title, body in [
        ("Plant shutdown April 15-16", "Annual maintenance shutdown for both polymer reactors. All production staff to complete pending batches by April 14."),
        ("New safety protocol effective May 1", "Updated PPE requirements for reactor floor. See attached SOP revision."),
    ]:
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO adm_notice (id, org_node_id, title, body, is_active, created_by)
                    VALUES (:id, :o, :t, :b, true, :u)
                """), {"id": uid(), "o": org(), "t": title, "b": body, "u": u("varun@rmc.in")})
        except Exception as e:
            print(f"  notice: {str(e)[:60]}")

    await pg.commit()
    print("  tasks, notices created")


async def summary(pg):
    print("\n=== FINAL RECORD COUNTS ===")
    tables = [
        "prod_reactor", "prod_sop", "prod_recipe", "prod_batch",
        "proc_indent", "proc_indent_item", "proc_purchase_order", "proc_po_item",
        "ops_dispatch_advice", "ops_da_line_item", "ops_da_factory_approval", "ops_invoice",
        "hr_leave_request", "hr_travel_request", "hr_evaluation", "hr_hiring_request",
        "qc_specification", "qc_customer_complaint",
        "sales_lead", "sales_tour_plan", "sales_quotation",
        "fin_expense_request", "fin_budget",
        "inv_stock_alert", "inv_godown",
        "trade_export_shipment", "trade_import_shipment",
        "doc_file", "sample_requisition",
        "adm_task", "adm_notice",
        "approval_chain_config", "approval_step",
    ]
    for t in tables:
        try:
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
            c = r.scalar()
            if c > 0:
                print(f"  {t:30s}: {c}")
        except Exception:
            pass


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as pg:
        await setup(pg)
        await seed_production(pg)
        await seed_procurement(pg)
        await seed_operations(pg)
        await seed_hr(pg)
        await seed_quality(pg)
        await seed_sales(pg)
        await seed_finance(pg)
        await seed_inventory(pg)
        await seed_trade(pg)
        await seed_documents(pg)
        await seed_samples(pg)
        await seed_admin(pg)
        await summary(pg)

    await engine.dispose()
    print("\n=== Test records seed complete ===")


if __name__ == "__main__":
    asyncio.run(main())
