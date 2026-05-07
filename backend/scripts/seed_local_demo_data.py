"""Seed local demo records for the ARECHS UI.

This is intentionally small and idempotent. It fills the local development
database with enough cross-module records for dashboards and list pages to show
real data without depending on legacy ERP/Tally sources.
"""

import asyncio
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://arechs:arechs_dev_2026@127.0.0.1:55432/arechs",
)


def uid() -> str:
    return str(uuid.uuid4())


async def scalar(db: AsyncSession, sql: str, params: dict | None = None):
    result = await db.execute(text(sql), params or {})
    return result.scalar()


async def rows(db: AsyncSession, sql: str, params: dict | None = None):
    result = await db.execute(text(sql), params or {})
    return result.fetchall()


class Demo:
    def __init__(self) -> None:
        self.org_id: str = ""
        self.admin_id: str = ""
        self.users: dict[str, str] = {}
        self.employees: dict[str, str] = {}

    async def setup(self, db: AsyncSession) -> None:
        self.org_id = str(await scalar(db, "SELECT id FROM org_node WHERE code = 'RMCPL'"))
        user_rows = await rows(db, 'SELECT id, email FROM "user"')
        self.users = {email: str(user_id) for user_id, email in user_rows}
        self.admin_id = self.users["admin@rmc.in"]

    def user(self, email: str) -> str:
        return self.users.get(email) or self.admin_id

    def employee(self, email: str) -> str:
        return self.employees.get(email, "")

    async def ensure_employees(self, db: AsyncSession) -> None:
        print("Employees")
        for email, user_id in self.users.items():
            emp_id = await scalar(db, "SELECT id FROM hr_employee WHERE user_id = :user_id", {"user_id": user_id})
            if not emp_id:
                full_name = await scalar(db, 'SELECT full_name FROM "user" WHERE id = :user_id', {"user_id": user_id})
                emp_id = uid()
                await db.execute(
                    text(
                        """
                        INSERT INTO hr_employee (
                            id, org_node_id, user_id, employee_code, full_name,
                            email_official, employee_type, employee_status,
                            is_tds_applicable, created_by
                        )
                        VALUES (
                            :id, :org_id, :user_id, :employee_code, :full_name,
                            :email, 'permanent', 'active', false, :created_by
                        )
                        """
                    ),
                    {
                        "id": emp_id,
                        "org_id": self.org_id,
                        "user_id": user_id,
                        "employee_code": email.split("@")[0].upper()[:30],
                        "full_name": full_name or email.split("@")[0],
                        "email": email,
                        "created_by": self.admin_id,
                    },
                )
            self.employees[email] = str(emp_id)
        await db.commit()
        print(f"  {len(self.employees)} employees available")

    async def seed_sales(self, db: AsyncSession) -> None:
        print("Sales")
        existing = await scalar(db, "SELECT COUNT(*) FROM sales_contact WHERE source_system = 'local_demo'")
        if existing == 0:
            contacts = [
                ("Megha Paper Mills", "Ramesh", "Patel", "customer", "ramesh@meghapaper.example", "Vapi"),
                ("Western Process Chemicals", "Nirali", "Shah", "customer", "nirali@wpc.example", "Ahmedabad"),
                ("Blue Ridge Formulators", "Karan", "Mehta", "prospect", "karan@blueridge.example", "Mumbai"),
                ("Aroma Fine Ingredients", "Ananya", "Iyer", "prospect", "ananya@aroma.example", "Bangalore"),
            ]
            for company, first, last, contact_type, email, city in contacts:
                await db.execute(
                    text(
                        """
                        INSERT INTO sales_contact (
                            id, org_node_id, owner_id, first_name, last_name, full_name,
                            email, company, city, country, contact_type, priority,
                            follow_up_done, email_engagement_score, is_active,
                            is_primary_contact, source_system, created_by
                        )
                        VALUES (
                            :id, :org_id, :owner_id, :first, :last, :full_name,
                            :email, :company, :city, 'India', :contact_type, 'medium',
                            false, 0, true, true, 'local_demo', :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "owner_id": self.user("amit@rmc.in"),
                        "first": first,
                        "last": last,
                        "full_name": f"{first} {last}",
                        "email": email,
                        "company": company,
                        "city": city,
                        "contact_type": contact_type,
                        "created_by": self.user("amit@rmc.in"),
                    },
                )

        if await scalar(db, "SELECT COUNT(*) FROM sales_lead WHERE source_system = 'local_demo'") == 0:
            for i, (company, contact, status, score) in enumerate(
                [
                    ("Blue Ridge Formulators", "Karan Mehta", "qualified", 78),
                    ("Aroma Fine Ingredients", "Ananya Iyer", "new", 61),
                    ("Eastern Textile Auxiliaries", "Mahesh Rao", "contacted", 52),
                ],
                start=1,
            ):
                await db.execute(
                    text(
                        """
                        INSERT INTO sales_lead (
                            id, org_node_id, company_name, contact_name, email,
                            lead_type, source, business_unit, status, score,
                            notes, source_system, source_id, assigned_to, created_by
                        )
                        VALUES (
                            :id, :org_id, :company, :contact, :email,
                            'customer', 'local_demo', 'RMCPL-EPIC', :status, :score,
                            :notes, 'local_demo', :source_id, :assigned_to, :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "company": company,
                        "contact": contact,
                        "email": f"lead{i}@example.com",
                        "status": status,
                        "score": score,
                        "notes": "Demo opportunity seeded for local UI testing",
                        "source_id": f"DEMO-LEAD-{i}",
                        "assigned_to": self.user("amit@rmc.in"),
                        "created_by": self.user("amit@rmc.in"),
                    },
                )

        if await scalar(db, "SELECT COUNT(*) FROM sales_tour_plan WHERE customer_name LIKE 'Demo %'") == 0:
            for i, city in enumerate(["Vapi", "Mumbai", "Ahmedabad"], start=1):
                await db.execute(
                    text(
                        """
                        INSERT INTO sales_tour_plan (
                            id, org_node_id, employee_id, employee_name, tour_date,
                            customer_name, city, purpose, mode_of_activity,
                            status, created_by
                        )
                        VALUES (
                            :id, :org_id, :employee_id, 'Amit Joshi', :tour_date,
                            :customer_name, :city, 'Customer visit', 'in_person',
                            :status, :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "employee_id": self.user("amit@rmc.in"),
                        "tour_date": date.today() + timedelta(days=i),
                        "customer_name": f"Demo Customer {i}",
                        "city": city,
                        "status": ["planned", "approved", "completed"][i - 1],
                        "created_by": self.user("amit@rmc.in"),
                    },
                )

        if await scalar(db, "SELECT COUNT(*) FROM sales_quotation WHERE quotation_number LIKE 'QT-DEMO-%'") == 0:
            for i, amount in enumerate([Decimal("185000"), Decimal("425000")], start=1):
                await db.execute(
                    text(
                        """
                        INSERT INTO sales_quotation (
                            id, org_node_id, quotation_number, quotation_date,
                            customer_name, contact_person, subject, currency,
                            subtotal, tax_amount, total_amount, status, created_by
                        )
                        VALUES (
                            :id, :org_id, :quotation_number, :quotation_date,
                            :customer_name, :contact_person, :subject, 'INR',
                            :subtotal, :tax_amount, :total_amount, :status, :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "quotation_number": f"QT-DEMO-{i:03d}",
                        "quotation_date": date.today() - timedelta(days=i),
                        "customer_name": ["Megha Paper Mills", "Western Process Chemicals"][i - 1],
                        "contact_person": ["Ramesh Patel", "Nirali Shah"][i - 1],
                        "subject": "Rishlyte product supply",
                        "subtotal": amount,
                        "tax_amount": amount * Decimal("0.18"),
                        "total_amount": amount * Decimal("1.18"),
                        "status": ["sent", "accepted"][i - 1],
                        "created_by": self.user("amit@rmc.in"),
                    },
                )
        await db.commit()

    async def seed_production(self, db: AsyncSession) -> None:
        print("Production")
        if await scalar(db, "SELECT COUNT(*) FROM prod_reactor WHERE reactor_name LIKE 'DEMO-R-%'") == 0:
            reactor_ids: list[str] = []
            for name, plant, capacity in [("DEMO-R-101", "polymer", 10000), ("DEMO-R-201", "ms_plant", 5000)]:
                reactor_id = uid()
                reactor_ids.append(reactor_id)
                await db.execute(
                    text(
                        """
                        INSERT INTO prod_reactor (
                            id, org_node_id, reactor_name, plant_type,
                            capacity, capacity_unit, is_active, created_by
                        )
                        VALUES (:id, :org_id, :name, :plant, :capacity, 'L', true, :created_by)
                        """
                    ),
                    {
                        "id": reactor_id,
                        "org_id": self.org_id,
                        "name": name,
                        "plant": plant,
                        "capacity": capacity,
                        "created_by": self.user("raj@rmc.in"),
                    },
                )
            sop_id = uid()
            await db.execute(
                text(
                    """
                    INSERT INTO prod_sop (
                        id, org_node_id, reactor_id, sop_name, product_name,
                        plant_type, is_active, created_by
                    )
                    VALUES (:id, :org_id, :reactor_id, 'DEMO-SOP-Rishlyte', 'Rishlyte 9231', 'polymer', true, :created_by)
                    """
                ),
                {"id": sop_id, "org_id": self.org_id, "reactor_id": reactor_ids[0], "created_by": self.user("raj@rmc.in")},
            )
            recipe_id = uid()
            await db.execute(
                text(
                    """
                    INSERT INTO prod_recipe (
                        id, org_node_id, recipe_code, product_name,
                        fp_code, is_active, created_by
                    )
                    VALUES (:id, :org_id, 'DEMO-RCP-9231', 'Rishlyte 9231', 'FP-9231', true, :created_by)
                    """
                ),
                {"id": recipe_id, "org_id": self.org_id, "created_by": self.user("raj@rmc.in")},
            )
            for i, status in enumerate(["planned", "in_progress", "produced"], start=1):
                await db.execute(
                    text(
                        """
                        INSERT INTO prod_batch (
                            id, org_node_id, batch_no, sop_id, reactor_id,
                            recipe_id, product_name, planned_qty, actual_produced,
                            production_date, status, is_batch_created_in_qc,
                            qa_approved, created_by
                        )
                        VALUES (
                            :id, :org_id, :batch_no, :sop_id, :reactor_id,
                            :recipe_id, 'Rishlyte 9231', :planned_qty, :actual,
                            :production_date, :status, false, :qa_approved, :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "batch_no": f"DEMO-BATCH-{i:03d}",
                        "sop_id": sop_id,
                        "reactor_id": reactor_ids[0],
                        "recipe_id": recipe_id,
                        "planned_qty": Decimal("10000"),
                        "actual": Decimal("9700") if status == "produced" else None,
                        "production_date": date.today() - timedelta(days=i),
                        "status": status,
                        "qa_approved": status == "produced",
                        "created_by": self.user("raj@rmc.in"),
                    },
                )
        await db.commit()

    async def seed_procurement(self, db: AsyncSession) -> None:
        print("Procurement")
        if await scalar(db, "SELECT COUNT(*) FROM proc_vendor WHERE company_name LIKE 'Demo %'") == 0:
            for name, category in [("Demo Acrylics Supplier", "raw_material"), ("Demo Packaging Depot", "packing")]:
                await db.execute(
                    text(
                        """
                        INSERT INTO proc_vendor (
                            id, org_node_id, company_name, vendor_name, vendor_type,
                            vendor_category, email, phone, gstin, is_active,
                            is_evaluation_done, sample_collected, sample_tested,
                            documentation_done, site_audit_done, approval_status,
                            created_by
                        )
                        VALUES (
                            :id, :org_id, :company_name, :company_name, 'supplier',
                            :category, :email, '9999999999', '27ABCDE1234F1Z5', true,
                            true, true, true, true, false, 'approved', :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "company_name": name,
                        "category": category,
                        "email": name.lower().replace(" ", ".") + "@example.com",
                        "created_by": self.user("neha@rmc.in"),
                    },
                )

        vendor_id = str(await scalar(db, "SELECT id FROM proc_vendor WHERE company_name LIKE 'Demo %' ORDER BY created_at LIMIT 1"))
        if await scalar(db, "SELECT COUNT(*) FROM proc_indent WHERE indent_no LIKE 'IND-DEMO-%'") == 0:
            for i, (item, status) in enumerate([("Acrylic Acid 99%", "approved"), ("HDPE Drum 200L", "pending_approval")], start=1):
                indent_id = uid()
                await db.execute(
                    text(
                        """
                        INSERT INTO proc_indent (
                            id, org_node_id, indent_no, indent_type, item_description,
                            unit, total_req_qty, to_be_purchase_qty, purpose, priority,
                            is_local_indent, status, is_final_approved,
                            department_name, indent_date, created_by
                        )
                        VALUES (
                            :id, :org_id, :indent_no, 'raw_material', :item,
                            'KG', :qty, :qty, 'Production planning', 'high',
                            false, :status, :is_final_approved,
                            'Production', :indent_date, :created_by
                        )
                        """
                    ),
                    {
                        "id": indent_id,
                        "org_id": self.org_id,
                        "indent_no": f"IND-DEMO-{i:03d}",
                        "item": item,
                        "qty": Decimal("5000"),
                        "status": status,
                        "is_final_approved": status == "approved",
                        "indent_date": date.today() - timedelta(days=i),
                        "created_by": self.user("neha@rmc.in"),
                    },
                )
                await db.execute(
                    text(
                        """
                        INSERT INTO proc_indent_item (
                            id, org_node_id, indent_id, item_name,
                            required_qty, unit, created_by
                        )
                        VALUES (:id, :org_id, :indent_id, :item, :qty, 'KG', :created_by)
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "indent_id": indent_id,
                        "item": item,
                        "qty": Decimal("5000"),
                        "created_by": self.user("neha@rmc.in"),
                    },
                )

        if await scalar(db, "SELECT COUNT(*) FROM proc_purchase_order WHERE po_number LIKE 'PO-DEMO-%'") == 0:
            for i, amount in enumerate([Decimal("425000"), Decimal("85000")], start=1):
                po_id = uid()
                await db.execute(
                    text(
                        """
                        INSERT INTO proc_purchase_order (
                            id, org_node_id, vendor_id, po_number, po_date,
                            total_amount, status, is_approved_vendor,
                            is_management_approval_required, department,
                            created_by
                        )
                        VALUES (
                            :id, :org_id, :vendor_id, :po_number, :po_date,
                            :total_amount, :status, true, false, 'Production', :created_by
                        )
                        """
                    ),
                    {
                        "id": po_id,
                        "org_id": self.org_id,
                        "vendor_id": vendor_id,
                        "po_number": f"PO-DEMO-{i:03d}",
                        "po_date": date.today() - timedelta(days=i),
                        "total_amount": amount,
                        "status": ["approved", "pending_approval"][i - 1],
                        "created_by": self.user("neha@rmc.in"),
                    },
                )
                await db.execute(
                    text(
                        """
                        INSERT INTO proc_po_item (
                            id, org_node_id, purchase_order_id, item_name,
                            quantity, unit_price, total_price, is_received,
                            created_by
                        )
                        VALUES (
                            :id, :org_id, :po_id, :item_name,
                            :quantity, :unit_price, :total_price, false, :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "po_id": po_id,
                        "item_name": "Acrylic Acid 99%",
                        "quantity": Decimal("5000"),
                        "unit_price": Decimal("85"),
                        "total_price": Decimal("425000"),
                        "created_by": self.user("neha@rmc.in"),
                    },
                )

        if await scalar(db, "SELECT COUNT(*) FROM proc_bill_approval WHERE invoice_number LIKE 'BILL-DEMO-%'") == 0:
            for i, status in enumerate(["pending", "approved"], start=1):
                await db.execute(
                    text(
                        """
                        INSERT INTO proc_bill_approval (
                            id, org_node_id, po_number, vendor_name, invoice_number,
                            invoice_date, bill_status, final_payable_amount,
                            basic_amount, gst_amount, created_by
                        )
                        VALUES (
                            :id, :org_id, :po_number, 'Demo Acrylics Supplier', :invoice_number,
                            :invoice_date, :status, :final_amount,
                            :basic_amount, :gst_amount, :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "po_number": f"PO-DEMO-{i:03d}",
                        "invoice_number": f"BILL-DEMO-{i:03d}",
                        "invoice_date": date.today() - timedelta(days=i),
                        "status": status,
                        "final_amount": Decimal("501500"),
                        "basic_amount": Decimal("425000"),
                        "gst_amount": Decimal("76500"),
                        "created_by": self.user("neha@rmc.in"),
                    },
                )

        if await scalar(db, "SELECT COUNT(*) FROM proc_help_ticket WHERE ticket_no LIKE 'TCK-DEMO-%'") == 0:
            await db.execute(
                text(
                    """
                    INSERT INTO proc_help_ticket (
                        id, org_node_id, ticket_no, ticket_raised_by,
                        issue, ticket_status, is_ticket_resolved,
                        is_deleted, created_by
                    )
                    VALUES (
                        :id, :org_id, 'TCK-DEMO-001', 'Neha Desai',
                        'Supplier COA pending for incoming tanker',
                        'open', false, false, :created_by
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "created_by": self.user("neha@rmc.in")},
            )
        await db.commit()

    async def seed_operations(self, db: AsyncSession) -> None:
        print("Operations")
        if await scalar(db, "SELECT COUNT(*) FROM ops_dispatch_advice WHERE da_number LIKE 'DA-DEMO-%'") == 0:
            customers = await rows(
                db,
                """
                SELECT id, company
                FROM sales_contact
                WHERE org_node_id = :org_id AND company IS NOT NULL
                ORDER BY created_at
                LIMIT 3
                """,
                {"org_id": self.org_id},
            )
            for i, customer in enumerate(customers, start=1):
                da_id = uid()
                await db.execute(
                    text(
                        """
                        INSERT INTO ops_dispatch_advice (
                            id, org_node_id, da_number, manual_id, da_date,
                            dispatch_form, dispatch_to_customer_code,
                            dispatch_to_name, c_form_required,
                            is_schedule_entered, status, factory_approved,
                            verified, total_value, created_by, in_tally
                        )
                        VALUES (
                            :id, :org_id, :da_number, :manual_id, :da_date,
                            'Rishabh Metals and Chemicals Pvt. Ltd.', :customer_code,
                            :customer_name, false, true, :status, true,
                            true, :total_value, :created_by, false
                        )
                        """
                    ),
                    {
                        "id": da_id,
                        "org_id": self.org_id,
                        "da_number": f"DA-DEMO-{i:03d}",
                        "manual_id": f"RM-DEMO-{i:03d}",
                        "da_date": date.today() - timedelta(days=i),
                        "customer_code": str(customer[0])[:50],
                        "customer_name": customer[1],
                        "status": ["draft", "pending_approval", "dispatched"][min(i - 1, 2)],
                        "total_value": Decimal("236000"),
                        "created_by": self.user("amit@rmc.in"),
                    },
                )
                await db.execute(
                    text(
                        """
                        INSERT INTO ops_da_line_item (
                            id, org_node_id, dispatch_advice_id, line_number,
                            description_of_goods, packing, quantity, rate,
                            basic_value, amount_charged_to_customer, created_by
                        )
                        VALUES (
                            :id, :org_id, :da_id, 1,
                            'Rishlyte 9231', '200 KG HDPE Drum', 2000, 118,
                            236000, 236000, :created_by
                        )
                        """
                    ),
                    {"id": uid(), "org_id": self.org_id, "da_id": da_id, "created_by": self.user("amit@rmc.in")},
                )
                await db.execute(
                    text(
                        """
                        INSERT INTO ops_invoice (
                            id, org_node_id, dispatch_advice_id, invoice_number,
                            invoice_date, total_amount, status, created_by,
                            in_tally, created_from_tally
                        )
                        VALUES (
                            :id, :org_id, :da_id, :invoice_number,
                            :invoice_date, 278480, 'generated', :created_by,
                            false, false
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "da_id": da_id,
                        "invoice_number": f"INV-DEMO-{i:03d}",
                        "invoice_date": date.today() - timedelta(days=i),
                        "created_by": self.user("amit@rmc.in"),
                    },
                )
        await db.commit()

    async def seed_hr_finance(self, db: AsyncSession) -> None:
        print("HR and finance")
        leave_type_id = await scalar(db, "SELECT id FROM hr_leave_type WHERE code = 'CL'")
        if not leave_type_id:
            leave_type_id = uid()
            await db.execute(
                text(
                    """
                    INSERT INTO hr_leave_type (
                        id, name, code, is_paid, is_carry_forward,
                        max_carry_forward_days, is_active
                    )
                    VALUES (:id, 'Casual Leave', 'CL', true, false, 0, true)
                    """
                ),
                {"id": leave_type_id},
            )
        if await scalar(db, "SELECT COUNT(*) FROM hr_leave_request WHERE reason LIKE 'Demo %'") == 0:
            for email, days in [("amit@rmc.in", 1), ("sunita@rmc.in", 2)]:
                await db.execute(
                    text(
                        """
                        INSERT INTO hr_leave_request (
                            id, org_node_id, employee_id, leave_type_id,
                            start_date, end_date, total_days, reason,
                            status, created_by
                        )
                        VALUES (
                            :id, :org_id, :employee_id, :leave_type_id,
                            :start_date, :end_date, :total_days, :reason,
                            'pending', :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "employee_id": self.employee(email),
                        "leave_type_id": leave_type_id,
                        "start_date": date.today() + timedelta(days=5),
                        "end_date": date.today() + timedelta(days=5 + days - 1),
                        "total_days": Decimal(days),
                        "reason": f"Demo leave request for {email}",
                        "created_by": self.user(email),
                    },
                )

        if await scalar(db, "SELECT COUNT(*) FROM fin_budget WHERE name LIKE 'Demo %'") == 0:
            await db.execute(
                text(
                    """
                    INSERT INTO fin_budget (
                        id, org_node_id, name, financial_year, total_amount,
                        status, is_active, created_by
                    )
                    VALUES (
                        :id, :org_id, 'Demo Production Budget', '2026-27',
                        2500000, 'approved', true, :created_by
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "created_by": self.user("deepak@rmc.in")},
            )
        if await scalar(db, "SELECT COUNT(*) FROM fin_expense_request WHERE purpose LIKE 'Demo %'") == 0:
            for email, amount in [("amit@rmc.in", Decimal("8500")), ("priya@rmc.in", Decimal("14500"))]:
                await db.execute(
                    text(
                        """
                        INSERT INTO fin_expense_request (
                            id, org_node_id, employee_id, expense_date,
                            purpose, total_amount, status, created_by
                        )
                        VALUES (
                            :id, :org_id, :employee_id, :expense_date,
                            :purpose, :total_amount, 'pending', :created_by
                        )
                        """
                    ),
                    {
                        "id": uid(),
                        "org_id": self.org_id,
                        "employee_id": self.employee(email),
                        "expense_date": date.today() - timedelta(days=2),
                        "purpose": f"Demo customer travel expense for {email}",
                        "total_amount": amount,
                        "created_by": self.user(email),
                    },
                )
        await db.commit()

    async def seed_inventory_trade_quality_samples_docs_admin(self, db: AsyncSession) -> None:
        print("Inventory, trade, quality, samples, documents, admin")
        if await scalar(db, "SELECT COUNT(*) FROM inv_stock_item WHERE item_code LIKE 'DEMO-%'") == 0:
            item_ids = []
            for code, name, stock in [("DEMO-RM-AA", "Acrylic Acid 99%", 1200), ("DEMO-FG-R9231", "Rishlyte 9231", 8500)]:
                item_id = uid()
                item_ids.append(item_id)
                await db.execute(
                    text(
                        """
                        INSERT INTO inv_stock_item (
                            id, org_node_id, item_code, item_name, category,
                            base_unit, opening_balance, opening_value,
                            current_stock, min_stock_level, is_synced,
                            is_active, created_by
                        )
                        VALUES (
                            :id, :org_id, :code, :name, 'chemical',
                            'KG', :stock, :value, :stock, 2000,
                            false, true, :created_by
                        )
                        """
                    ),
                    {
                        "id": item_id,
                        "org_id": self.org_id,
                        "code": code,
                        "name": name,
                        "stock": Decimal(stock),
                        "value": Decimal(stock * 85),
                        "created_by": self.admin_id,
                    },
                )
            godown_id = uid()
            await db.execute(
                text(
                    """
                    INSERT INTO inv_godown (
                        id, org_node_id, godown_code, godown_name,
                        city, is_bonded, is_active, created_by
                    )
                    VALUES (
                        :id, :org_id, 'DEMO-MAIN', 'Demo Main Stores',
                        'Vapi', false, true, :created_by
                    )
                    """
                ),
                {"id": godown_id, "org_id": self.org_id, "created_by": self.admin_id},
            )
            for item_id in item_ids:
                await db.execute(
                    text(
                        """
                        INSERT INTO inv_stock_alert (
                            id, org_node_id, stock_item_id, alert_type,
                            current_level, threshold_level, is_acknowledged,
                            created_by
                        )
                        VALUES (
                            :id, :org_id, :item_id, 'low_stock',
                            1200, 2000, false, :created_by
                        )
                        """
                    ),
                    {"id": uid(), "org_id": self.org_id, "item_id": item_id, "created_by": self.admin_id},
                )

        if await scalar(db, "SELECT COUNT(*) FROM trade_export_shipment WHERE export_number LIKE 'EXP-DEMO-%'") == 0:
            await db.execute(
                text(
                    """
                    INSERT INTO trade_export_shipment (
                        id, org_node_id, export_number, export_date,
                        buyer_name, buyer_country, product_description,
                        quantity, quantity_unit, value, currency,
                        duty_drawback_claimed, status, created_by
                    )
                    VALUES (
                        :id, :org_id, 'EXP-DEMO-001', :export_date,
                        'Bangladesh Paper Mills', 'BGD', 'Rishlyte 9231',
                        20000, 'KG', 1440000, 'USD', false, 'in_transit', :created_by
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "export_date": date.today(), "created_by": self.user("priya@rmc.in")},
            )
            await db.execute(
                text(
                    """
                    INSERT INTO trade_import_shipment (
                        id, org_node_id, po_number, po_date, vendor_name,
                        product_description, quantity, quantity_unit, value,
                        currency, high_seas_sale, status, current_step, created_by
                    )
                    VALUES (
                        :id, :org_id, 'IMP-DEMO-001', :po_date, 'Demo Acrylics Supplier',
                        'Acrylic Acid 99%', 25000, 'KG', 2125000,
                        'USD', false, 'documents_pending', 1, :created_by
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "po_date": date.today(), "created_by": self.user("neha@rmc.in")},
            )

        if await scalar(db, "SELECT COUNT(*) FROM qc_customer_complaint WHERE complaint_number LIKE 'QC-DEMO-%'") == 0:
            await db.execute(
                text(
                    """
                    INSERT INTO qc_customer_complaint (
                        id, org_node_id, complaint_number, complaint_from,
                        customer_name, product_name, batch_number, received_on,
                        complaint_details, is_closed, created_by
                    )
                    VALUES (
                        :id, :org_id, 'QC-DEMO-001', 'customer',
                        'Megha Paper Mills', 'Rishlyte 9231', 'DEMO-BATCH-003',
                        :received_on, 'Viscosity variation observed in sample drum',
                        false, :created_by
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "received_on": date.today(), "created_by": self.user("raj@rmc.in")},
            )
            await db.execute(
                text(
                    """
                    INSERT INTO qc_specification (
                        id, org_node_id, fp_code, spec_type,
                        shelf_life_months, is_active, created_by
                    )
                    VALUES (
                        :id, :org_id, 'FP-9231', 'finished_product',
                        12, true, :created_by
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "created_by": self.user("raj@rmc.in")},
            )

        if await scalar(db, "SELECT COUNT(*) FROM sample_requisition WHERE requisition_number LIKE 'SMP-DEMO-%'") == 0:
            await db.execute(
                text(
                    """
                    INSERT INTO sample_requisition (
                        id, org_node_id, requisition_number, requisition_date,
                        customer_name, customer_email, purpose, requested_by,
                        requested_by_name, product_name, sample_type, quantity,
                        unit, hod_approved, qc_spec_approved, qc_prepared,
                        coa_attached, stores_packed, label_printed, dispatched,
                        customer_received, po_received, current_step, status,
                        created_by
                    )
                    VALUES (
                        :id, :org_id, 'SMP-DEMO-001', :req_date,
                        'Blue Ridge Formulators', 'karan@blueridge.example',
                        'New customer validation', :requested_by,
                        'Amit Joshi', 'Rishlyte 9231', 'commercial', 2,
                        'KG', true, true, true, true, false, false, false,
                        false, false, 4, 'in_progress',
                        :created_by
                    )
                    """
                ),
                {
                    "id": uid(),
                    "org_id": self.org_id,
                    "req_date": date.today(),
                    "requested_by": self.user("amit@rmc.in"),
                    "created_by": self.user("amit@rmc.in"),
                },
            )

        if await scalar(db, "SELECT COUNT(*) FROM doc_file WHERE name LIKE 'DEMO-%'") == 0:
            await db.execute(
                text(
                    """
                    INSERT INTO doc_file (
                        id, org_node_id, name, original_name, file_type,
                        mime_type, size_bytes, storage_path, uploaded_by,
                        is_deleted
                    )
                    VALUES (
                        :id, :org_id, 'DEMO-SOP-Rishlyte.pdf',
                        'SOP Rishlyte 9231.pdf', 'QUALITY_DOCUMENT', 'application/pdf',
                        128000, '/uploads/demo/sop-rishlyte.pdf',
                        :uploaded_by, false
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "uploaded_by": self.user("raj@rmc.in")},
            )

        if await scalar(db, "SELECT COUNT(*) FROM adm_notice WHERE title LIKE 'Demo %'") == 0:
            await db.execute(
                text(
                    """
                    INSERT INTO adm_notice (
                        id, org_node_id, title, body, category,
                        is_pinned, publish_date, is_active, created_by
                    )
                    VALUES (
                        :id, :org_id, 'Demo plant shutdown notice',
                        'Annual maintenance shutdown for demo data validation.',
                        'operations', true, :publish_date, true, :created_by
                    )
                    """
                ),
                {"id": uid(), "org_id": self.org_id, "publish_date": date.today(), "created_by": self.user("varun@rmc.in")},
            )
        await db.commit()

    async def print_summary(self, db: AsyncSession) -> None:
        tables = [
            "hr_employee",
            "proc_vendor",
            "proc_indent",
            "proc_purchase_order",
            "proc_bill_approval",
            "prod_batch",
            "ops_dispatch_advice",
            "ops_invoice",
            "sales_contact",
            "sales_lead",
            "sales_tour_plan",
            "inv_stock_item",
            "inv_stock_alert",
            "trade_export_shipment",
            "trade_import_shipment",
            "qc_customer_complaint",
            "sample_requisition",
            "doc_file",
            "fin_expense_request",
            "fin_budget",
            "adm_notice",
        ]
        print("\nCounts")
        for table in tables:
            count = await scalar(db, f"SELECT COUNT(*) FROM {table}")
            print(f"  {table:26s} {count}")


async def main() -> None:
    engine = create_async_engine(DATABASE_URL)
    session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    demo = Demo()
    async with session() as db:
        await demo.setup(db)
        await demo.ensure_employees(db)
        await demo.seed_sales(db)
        await demo.seed_production(db)
        await demo.seed_procurement(db)
        await demo.seed_operations(db)
        await demo.seed_hr_finance(db)
        await demo.seed_inventory_trade_quality_samples_docs_admin(db)
        await demo.print_summary(db)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
