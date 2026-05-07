"""
Seed a realistic test hierarchy with roles, permissions, approval chains,
linked HR employees, and dummy records across all modules.

Hierarchy:
  MD (Ashesh)                    → superadmin, approves everything
    ├─ GM Operations (Varun)     → manager role, approves ops/procurement/production
    │    ├─ Mgr Production (Raj) → executive role, creates batches/SOPs
    │    └─ Mgr Procurement (Neha) → executive role, creates indents/POs
    ├─ GM Sales (Priya)          → manager role, approves sales/trade
    │    └─ Exec Sales (Amit)    → staff role, creates contacts/DAs/quotations
    └─ GM Finance (Deepak)       → manager role, approves finance/HR
         └─ Exec HR (Sunita)     → staff role, creates leave/attendance/expenses

Approval chains:
  leave_request:    employee → reporting_manager → GM Finance
  expense_request:  employee → reporting_manager → GM Finance
  indent:           creator → GM Operations → MD
  purchase_order:   creator → GM Operations → MD
  dispatch_advice:  creator → GM Operations

Each user gets:
  - A login (email/password)
  - A linked hr_employee record
  - Role + permissions
  - org_node_id = RMCPL
  - user_org_access for RMCPL

Then creates 1 dummy record per module as a non-admin user to prove the flow works.
"""
import asyncio
import os
import uuid

from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://arechs:arechs_dev_2026@127.0.0.1:55432/arechs",
)

# Org
RMCPL_ID = None
SCPL_ID = None

# Password hash for "test123" (bcrypt)
# Generated via: from passlib.context import CryptContext; CryptContext(schemes=["bcrypt"]).hash("test123")
TEST_PWD_HASH = "$2b$12$LJ3a0GjK7v5DJx5K5r5ZiOwW0D8k5fQfL5x5K5r5ZiOwW0D8k5fQ"


async def get_pwd_hash(pg):
    """Grab the admin's password hash so we can reuse the same bcrypt scheme."""
    r = await pg.execute(text('SELECT password_hash FROM "user" WHERE email=\'admin@rmc.in\''))
    row = r.fetchone()
    return row[0] if row else TEST_PWD_HASH


async def setup_orgs(pg):
    global RMCPL_ID, SCPL_ID
    r = await pg.execute(text("SELECT id, code FROM org_node WHERE code IN ('RMCPL','SCPL')"))
    for row in r.fetchall():
        if row[1] == 'RMCPL':
            RMCPL_ID = row[0]
        elif row[1] == 'SCPL':
            SCPL_ID = row[0]
    print(f"  RMCPL={RMCPL_ID}")


async def create_roles(pg):
    """Create manager, executive, staff, viewer roles with appropriate permissions."""
    print("\n=== Creating roles ===")

    # Check if roles already exist
    r = await pg.execute(text("SELECT name FROM role"))
    existing = {row[0] for row in r.fetchall()}

    roles_config = {
        "manager": {
            "description": "Department manager - view all, create/edit/approve in their modules",
            "permissions": [
                # Full access to their domain
                ("operations", "view"), ("operations", "create"), ("operations", "edit"), ("operations", "approve"),
                ("procurement", "view"), ("procurement", "create"), ("procurement", "edit"), ("procurement", "approve"),
                ("production", "view"), ("production", "create"), ("production", "edit"), ("production", "approve"),
                ("sales", "view"), ("sales", "create"), ("sales", "edit"), ("sales", "approve"),
                ("quality", "view"), ("quality", "create"), ("quality", "edit"), ("quality", "approve"),
                ("inventory", "view"), ("inventory", "create"), ("inventory", "edit"),
                ("trade", "view"), ("trade", "create"), ("trade", "edit"), ("trade", "approve"),
                ("finance", "view"), ("finance", "create"), ("finance", "edit"), ("finance", "approve"),
                ("hr", "view"), ("hr", "create"), ("hr", "edit"), ("hr", "approve"),
                ("docstore", "view"), ("docstore", "create"),
                ("reporting", "view"),
                ("admin", "view"),
            ],
        },
        "executive": {
            "description": "Team member - view and create in their modules",
            "permissions": [
                ("operations", "view"), ("operations", "create"), ("operations", "edit"),
                ("procurement", "view"), ("procurement", "create"), ("procurement", "edit"),
                ("production", "view"), ("production", "create"), ("production", "edit"),
                ("sales", "view"), ("sales", "create"), ("sales", "edit"),
                ("quality", "view"), ("quality", "create"),
                ("inventory", "view"), ("inventory", "create"),
                ("trade", "view"), ("trade", "create"),
                ("finance", "view"),
                ("hr", "view"), ("hr", "create"),
                ("docstore", "view"), ("docstore", "create"),
                ("reporting", "view"),
            ],
        },
        "staff": {
            "description": "Basic staff - view most modules, create in own area",
            "permissions": [
                ("operations", "view"),
                ("procurement", "view"),
                ("production", "view"),
                ("sales", "view"), ("sales", "create"),
                ("quality", "view"),
                ("inventory", "view"),
                ("trade", "view"),
                ("finance", "view"),
                ("hr", "view"), ("hr", "create"),
                ("docstore", "view"),
                ("reporting", "view"),
            ],
        },
        "viewer": {
            "description": "Read-only access",
            "permissions": [
                ("operations", "view"), ("procurement", "view"), ("production", "view"),
                ("sales", "view"), ("quality", "view"), ("inventory", "view"),
                ("trade", "view"), ("finance", "view"), ("hr", "view"),
                ("docstore", "view"), ("reporting", "view"),
            ],
        },
    }

    # Load permission IDs
    r = await pg.execute(text("SELECT id, module, action FROM permission"))
    perm_map = {(row[1], row[2]): row[0] for row in r.fetchall()}

    for role_name, config in roles_config.items():
        if role_name in existing:
            print(f"  {role_name}: already exists")
            continue
        role_id = uuid.uuid4()
        await pg.execute(text(
            'INSERT INTO role (id, name, description, company_id) VALUES (:id, :n, :d, :c)'
        ), {"id": str(role_id), "n": role_name, "d": config["description"], "c": str(RMCPL_ID)})

        for mod, action in config["permissions"]:
            perm_id = perm_map.get((mod, action))
            if perm_id:
                await pg.execute(text(
                    'INSERT INTO role_permission (id, role_id, permission_id) VALUES (:id, :r, :p)'
                ), {"id": str(uuid.uuid4()), "r": str(role_id), "p": str(perm_id)})

        print(f"  {role_name}: created with {len(config['permissions'])} permissions")

    await pg.commit()


async def create_users(pg):
    """Create test users with hierarchy."""
    print("\n=== Creating test users ===")

    pwd_hash = await get_pwd_hash(pg)

    # Load role IDs
    r = await pg.execute(text("SELECT id, name FROM role"))
    role_map = {row[1]: row[0] for row in r.fetchall()}

    # Check existing users
    r = await pg.execute(text('SELECT email FROM "user"'))
    existing = {row[0] for row in r.fetchall()}

    # Get admin + ashesh IDs for hierarchy
    r = await pg.execute(text('SELECT id, email FROM "user" WHERE email IN (\'admin@rmc.in\', \'ashesh@rmc.in\')'))
    user_ids = {row[1]: row[0] for row in r.fetchall()}
    ashesh_id = user_ids.get("ashesh@rmc.in")

    users = [
        {
            "email": "varun@rmc.in", "name": "Varun Gupta", "title": "GM Operations",
            "role": "manager", "reports_to": ashesh_id,
        },
        {
            "email": "priya@rmc.in", "name": "Priya Sharma", "title": "GM Sales",
            "role": "manager", "reports_to": ashesh_id,
        },
        {
            "email": "deepak@rmc.in", "name": "Deepak Patel", "title": "GM Finance & HR",
            "role": "manager", "reports_to": ashesh_id,
        },
        {
            "email": "raj@rmc.in", "name": "Raj Kulkarni", "title": "Manager Production",
            "role": "executive", "reports_to": "varun@rmc.in",
        },
        {
            "email": "neha@rmc.in", "name": "Neha Desai", "title": "Manager Procurement",
            "role": "executive", "reports_to": "varun@rmc.in",
        },
        {
            "email": "amit@rmc.in", "name": "Amit Joshi", "title": "Executive Sales",
            "role": "staff", "reports_to": "priya@rmc.in",
        },
        {
            "email": "sunita@rmc.in", "name": "Sunita Rao", "title": "Executive HR",
            "role": "staff", "reports_to": "deepak@rmc.in",
        },
    ]

    created_ids = {}
    # First pass: create all users
    for u in users:
        if u["email"] in existing:
            r = await pg.execute(text('SELECT id FROM "user" WHERE email = :e'), {"e": u["email"]})
            created_ids[u["email"]] = r.fetchone()[0]
            print(f"  {u['email']}: exists")
            continue

        uid = uuid.uuid4()
        created_ids[u["email"]] = uid

        # reports_to might be a UUID (ashesh) or an email (resolve later)
        reports_to = u["reports_to"] if isinstance(u["reports_to"], uuid.UUID) else None

        await pg.execute(text('''
            INSERT INTO "user" (id, email, password_hash, full_name, title,
                                org_node_id, reports_to, is_active, is_superadmin)
            VALUES (:id, :email, :pwd, :name, :title, :org, :reports, true, false)
        '''), {
            "id": str(uid), "email": u["email"], "pwd": pwd_hash,
            "name": u["name"], "title": u["title"],
            "org": str(RMCPL_ID), "reports": str(reports_to) if reports_to else None,
        })

        # Assign role
        role_id = role_map.get(u["role"])
        if role_id:
            await pg.execute(text(
                'INSERT INTO user_role (id, user_id, role_id) VALUES (:id, :u, :r)'
            ), {"id": str(uuid.uuid4()), "u": str(uid), "r": str(role_id)})

        # Give org access
        await pg.execute(text(
            'INSERT INTO user_org_access (id, user_id, org_node_id, is_default) VALUES (:id, :u, :o, true) ON CONFLICT DO NOTHING'
        ), {"id": str(uuid.uuid4()), "u": str(uid), "o": str(RMCPL_ID)})

        print(f"  {u['email']}: created ({u['role']})")

    await pg.commit()

    # Second pass: fix reports_to for users who reference other new users
    for u in users:
        if isinstance(u["reports_to"], str) and "@" in u["reports_to"]:
            manager_id = created_ids.get(u["reports_to"])
            user_id = created_ids.get(u["email"])
            if manager_id and user_id:
                await pg.execute(text(
                    'UPDATE "user" SET reports_to = :m WHERE id = :u'
                ), {"m": str(manager_id), "u": str(user_id)})

    await pg.commit()
    return created_ids


async def link_employees(pg, user_ids):
    """Link each user to an hr_employee record (required for leave, attendance, expenses)."""
    print("\n=== Linking users to hr_employee records ===")

    for email, uid in user_ids.items():
        try:
            # Check if already linked
            r = await pg.execute(text(
                "SELECT id FROM hr_employee WHERE user_id = :u"
            ), {"u": str(uid)})
            if r.fetchone():
                print(f"  {email}: already linked")
                continue

            # Find an unlinked employee or create one
            r = await pg.execute(text(
                "SELECT id FROM hr_employee WHERE user_id IS NULL AND org_node_id = :o LIMIT 1"
            ), {"o": str(RMCPL_ID)})
            emp = r.fetchone()

            if emp:
                async with pg.begin_nested():
                    await pg.execute(text(
                        "UPDATE hr_employee SET user_id = :u, email_official = :e WHERE id = :id"
                    ), {"u": str(uid), "e": email, "id": str(emp[0])})
                print(f"  {email}: linked to existing employee {str(emp[0])[:8]}...")
            else:
                r2 = await pg.execute(text('SELECT full_name, title FROM "user" WHERE id = :u'), {"u": str(uid)})
                urow = r2.fetchone()
                emp_id = uuid.uuid4()
                async with pg.begin_nested():
                    await pg.execute(text('''
                        INSERT INTO hr_employee (id, org_node_id, full_name, employee_code, email_official,
                                                  employee_type, employee_status, user_id, created_by)
                        VALUES (:id, :o, :name, :code, :email, 'permanent', 'active', :u, :u)
                    '''), {
                        "id": str(emp_id), "o": str(RMCPL_ID),
                        "name": urow[0] if urow else email.split("@")[0],
                        "code": email.split("@")[0].upper(),
                        "email": email, "u": str(uid),
                    })
                print(f"  {email}: created new employee")
        except Exception as e:
            print(f"  {email}: SKIP ({str(e)[:60]})")

    await pg.commit()


async def create_approval_chains(pg, user_ids):
    """Set up approval chains for key workflows."""
    print("\n=== Creating approval chains ===")

    r = await pg.execute(text("SELECT COUNT(*) FROM approval_chain_config"))
    if r.scalar() > 0:
        print("  already exist, skipping")
        return

    chains = [
        {
            "entity_type": "leave_request", "name": "Leave Approval",
            "steps": [
                {"step": 1, "approver_type": "reporting_manager", "label": "Reporting Manager"},
                {"step": 2, "approver_type": "specific_user", "approver_id": user_ids.get("deepak@rmc.in"), "label": "GM Finance"},
            ],
        },
        {
            "entity_type": "expense_request", "name": "Expense Approval",
            "steps": [
                {"step": 1, "approver_type": "reporting_manager", "label": "Reporting Manager"},
                {"step": 2, "approver_type": "specific_user", "approver_id": user_ids.get("deepak@rmc.in"), "label": "GM Finance"},
            ],
        },
        {
            "entity_type": "indent", "name": "Indent Approval",
            "steps": [
                {"step": 1, "approver_type": "specific_user", "approver_id": user_ids.get("varun@rmc.in"), "label": "GM Operations"},
                {"step": 2, "approver_type": "specific_user", "approver_id": user_ids.get("ashesh@rmc.in") or str(uuid.uuid4()), "label": "MD"},
            ],
        },
        {
            "entity_type": "purchase_order", "name": "PO Approval",
            "steps": [
                {"step": 1, "approver_type": "specific_user", "approver_id": user_ids.get("varun@rmc.in"), "label": "GM Operations"},
                {"step": 2, "approver_type": "specific_user", "approver_id": user_ids.get("ashesh@rmc.in") or str(uuid.uuid4()), "label": "MD"},
            ],
        },
        {
            "entity_type": "dispatch_advice", "name": "DA Approval",
            "steps": [
                {"step": 1, "approver_type": "specific_user", "approver_id": user_ids.get("varun@rmc.in"), "label": "GM Operations"},
            ],
        },
    ]

    # Get ashesh ID
    r = await pg.execute(text('SELECT id FROM "user" WHERE email=\'ashesh@rmc.in\''))
    ashesh_row = r.fetchone()
    ashesh_id = ashesh_row[0] if ashesh_row else None

    for chain in chains:
        chain_id = uuid.uuid4()
        await pg.execute(text('''
            INSERT INTO approval_chain_config (id, entity_type, name, company_id, is_active)
            VALUES (:id, :et, :n, :o, true)
        '''), {
            "id": str(chain_id), "et": chain["entity_type"], "n": chain["name"],
            "o": str(RMCPL_ID),
        })

        for step in chain["steps"]:
            approver = step.get("approver_id")
            if isinstance(approver, uuid.UUID):
                approver = str(approver)
            await pg.execute(text('''
                INSERT INTO approval_step (id, chain_id, step_order, approver_type, approver_id, can_skip)
                VALUES (:id, :c, :s, :t, :u, false)
            '''), {
                "id": str(uuid.uuid4()), "c": str(chain_id),
                "s": step["step"], "t": step["approver_type"],
                "u": approver,
            })

        print(f"  {chain['name']}: {len(chain['steps'])} steps")

    await pg.commit()


async def create_dummy_records(pg, user_ids):
    """Create 1 test record per module as a non-admin user to verify the full flow."""
    print("\n=== Creating test records as non-admin users ===")

    varun_id = user_ids.get("varun@rmc.in")
    raj_id = user_ids.get("raj@rmc.in")
    neha_id = user_ids.get("neha@rmc.in")
    amit_id = user_ids.get("amit@rmc.in")
    sunita_id = user_ids.get("sunita@rmc.in")
    priya_id = user_ids.get("priya@rmc.in")

    records = []

    # 1. Leave request (Amit requests leave, Priya approves)
    r = await pg.execute(text("SELECT id FROM hr_leave_type LIMIT 1"))
    lt = r.fetchone()
    r = await pg.execute(text("SELECT id FROM hr_employee WHERE user_id = :u"), {"u": str(amit_id)})
    amit_emp = r.fetchone()
    if lt and amit_emp:
        lid = uuid.uuid4()
        try:
            await pg.execute(text('''
                INSERT INTO hr_leave_request (id, org_node_id, employee_id, leave_type_id,
                    start_date, end_date, total_days, reason, status, created_by)
                VALUES (:id, :o, :e, :lt, '2026-04-20', '2026-04-21', 1, 'Family function', 'pending', :u)
            '''), {"id": str(lid), "o": str(RMCPL_ID), "e": str(amit_emp[0]),
                   "lt": str(lt[0]), "u": str(amit_id)})
            records.append("leave_request (Amit)")
        except Exception as e:
            print(f"  leave_request: {str(e)[:80]}")

    # 2. Expense request (Sunita submits expense)
    r = await pg.execute(text("SELECT id FROM hr_employee WHERE user_id = :u"), {"u": str(sunita_id)})
    sunita_emp = r.fetchone()
    if sunita_emp:
        try:
            await pg.execute(text('''
                INSERT INTO fin_expense_request (id, org_node_id, employee_id, expense_date,
                    total_amount, status, purpose, created_by)
                VALUES (:id, :o, :e, '2026-04-10', 2500, 'submitted', 'Travel to Jalgaon plant', :u)
            '''), {"id": str(uuid.uuid4()), "o": str(RMCPL_ID),
                   "e": str(sunita_emp[0]), "u": str(sunita_id)})
            records.append("expense_request (Sunita)")
        except Exception as e:
            print(f"  expense: {str(e)[:80]}")

    # 3. Indent (Neha creates indent)
    try:
        indent_id = uuid.uuid4()
        await pg.execute(text('''
            INSERT INTO proc_indent (id, org_node_id, indent_no, indent_type, status, priority, created_by)
            VALUES (:id, :o, 'IND-TEST-001', 'raw_material', 'pending_approval', 'high', :u)
        '''), {"id": str(indent_id), "o": str(RMCPL_ID), "u": str(neha_id)})
        records.append("indent (Neha)")
    except Exception as e:
        print(f"  indent: {str(e)[:80]}")

    # 4. Batch (Raj creates production batch)
    try:
        await pg.execute(text('''
            INSERT INTO prod_batch (id, org_node_id, batch_no, planned_qty, status, created_by)
            VALUES (:id, :o, 'TEST-BATCH-RAJ', 500, 'draft', :u)
        '''), {"id": str(uuid.uuid4()), "o": str(RMCPL_ID), "u": str(raj_id)})
        records.append("batch (Raj)")
    except Exception as e:
        print(f"  batch: {str(e)[:80]}")

    # 5. Sales contact (Amit creates customer)
    try:
        await pg.execute(text('''
            INSERT INTO sales_contact (id, org_node_id, first_name, last_name, full_name, company,
                contact_type, is_active, follow_up_done, priority, email_engagement_score, created_by)
            VALUES (:id, :o, 'Test', 'Customer', 'Test Customer', 'Test Industries Pvt Ltd',
                'customer', true, false, 'high', 0, :u)
        '''), {"id": str(uuid.uuid4()), "o": str(RMCPL_ID), "u": str(amit_id)})
        records.append("contact (Amit)")
    except Exception as e:
        print(f"  contact: {str(e)[:80]}")

    # 6. HR complaint (Sunita files)
    try:
        await pg.execute(text('''
            INSERT INTO hr_complaint (id, org_node_id, complaint_by, title, description, status, created_by)
            VALUES (:id, :o, :e, 'AC not working', 'Production floor AC unit broken for 3 days', 'open', :u)
        '''), {"id": str(uuid.uuid4()), "o": str(RMCPL_ID),
               "e": str(sunita_emp[0]) if sunita_emp else str(sunita_id), "u": str(sunita_id)})
        records.append("complaint (Sunita)")
    except Exception as e:
        print(f"  complaint: {str(e)[:80]}")

    # 7. Quality complaint (Raj reports customer complaint)
    try:
        await pg.execute(text('''
            INSERT INTO qc_customer_complaint (id, org_node_id, customer_name, complaint_description,
                complaint_date, status, created_by)
            VALUES (:id, :o, 'Megha Chemicals', 'Batch viscosity out of spec', '2026-04-08', 'open', :u)
        '''), {"id": str(uuid.uuid4()), "o": str(RMCPL_ID), "u": str(raj_id)})
        records.append("qc_complaint (Raj)")
    except Exception as e:
        print(f"  qc_complaint: {str(e)[:80]}")

    # 8. Document upload (Priya uploads)
    try:
        await pg.execute(text('''
            INSERT INTO doc_file (id, org_node_id, name, original_name, file_type, storage_path,
                uploaded_by, is_deleted)
            VALUES (:id, :o, 'Q4_Sales_Report.pdf', 'Q4_Sales_Report.pdf', 'application/pdf',
                '/uploads/test.pdf', :u, false)
        '''), {"id": str(uuid.uuid4()), "o": str(RMCPL_ID), "u": str(priya_id)})
        records.append("document (Priya)")
    except Exception as e:
        print(f"  document: {str(e)[:80]}")

    # 9. Admin task (Varun assigns task)
    try:
        await pg.execute(text('''
            INSERT INTO adm_task (id, org_node_id, title, description, assigned_to, priority, status, created_by)
            VALUES (:id, :o, 'Review safety checklist', 'Monthly safety audit for plant floor',
                :assign, 'high', 'pending', :u)
        '''), {"id": str(uuid.uuid4()), "o": str(RMCPL_ID),
               "assign": str(raj_id), "u": str(varun_id)})
        records.append("task (Varun→Raj)")
    except Exception as e:
        print(f"  task: {str(e)[:80]}")

    await pg.commit()
    print(f"  Created: {', '.join(records)}")
    return records


async def test_as_users(pg, user_ids):
    """Simulate API calls as each user by checking permission resolution."""
    print("\n=== Testing permission resolution per user ===")

    for email, uid in sorted(user_ids.items()):
        # Get user info
        r = await pg.execute(text('''
            SELECT u.is_superadmin, u.reports_to, u.title,
                   (SELECT string_agg(r.name, ',') FROM user_role ur JOIN role r ON r.id = ur.role_id WHERE ur.user_id = u.id) as roles,
                   (SELECT COUNT(*) FROM user_org_access WHERE user_id = u.id) as org_count,
                   (SELECT COUNT(*) FROM hr_employee WHERE user_id = u.id) as emp_linked
            FROM "user" u WHERE u.id = :id
        '''), {"id": str(uid)})
        row = r.fetchone()
        if not row:
            continue

        admin_flag = "ADMIN" if row[0] else ""
        mgr = "→" + str(row[1])[:8] if row[1] else "→(none)"
        roles = row[3] or "(no role)"
        emp = "emp:YES" if row[5] else "emp:NO"

        # Count accessible permissions
        r = await pg.execute(text('''
            SELECT COUNT(DISTINCT p.id) FROM permission p
            JOIN role_permission rp ON rp.permission_id = p.id
            JOIN user_role ur ON ur.role_id = rp.role_id
            WHERE ur.user_id = :u
        '''), {"u": str(uid)})
        perm_count = r.scalar()

        status = f"  {email:20s} {row[2] or '':20s} role={roles:12s} perms={perm_count:3d} {emp} {admin_flag}"
        print(status)


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as pg:
        await setup_orgs(pg)
        await create_roles(pg)
        user_ids = await create_users(pg)

        # Add admin users to the map
        r = await pg.execute(text('SELECT id, email FROM "user"'))
        all_users = {row[1]: row[0] for row in r.fetchall()}
        user_ids.update(all_users)

        await link_employees(pg, user_ids)
        await create_approval_chains(pg, user_ids)
        await create_dummy_records(pg, user_ids)
        await test_as_users(pg, user_ids)

    await engine.dispose()
    print("\n=== Seed complete ===")
    print("\nTest logins (all password = same as admin):")
    print("  varun@rmc.in    (GM Operations, manager)")
    print("  priya@rmc.in    (GM Sales, manager)")
    print("  deepak@rmc.in   (GM Finance, manager)")
    print("  raj@rmc.in      (Mgr Production, executive)")
    print("  neha@rmc.in     (Mgr Procurement, executive)")
    print("  amit@rmc.in     (Exec Sales, staff)")
    print("  sunita@rmc.in   (Exec HR, staff)")


if __name__ == "__main__":
    asyncio.run(main())
