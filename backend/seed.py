"""
Seed initial data for ARECHS.
Run: python seed.py
"""
import asyncio
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session, engine
from app.core.models import Base, OrgNode, User, UserOrgAccess, Permission
from app.core.models.integration_status import ModuleIntegrationStatus
from app.core.models.tally import TallyCompanyMap
from app.core.security import hash_password
from app.modules.sales.models import SalesContact, SalesPipelineStage


MODULES = [
    "operations", "production", "procurement", "trade", "quality",
    "inventory", "sales", "outreach", "hr", "finance",
    "reporting", "admin", "docstore",
]

ACTIONS = ["view", "create", "edit", "delete", "approve", "export"]


async def seed():
    async with async_session() as db:
        # Check if already seeded
        result = await db.execute(select(OrgNode).limit(1))
        if result.scalar_one_or_none():
            print("Database already seeded. Skipping.")
            return

        print("Seeding ARECHS database...")

        # ---------------------------------------------------------------
        # Companies
        # ---------------------------------------------------------------
        rmcpl = OrgNode(
            id=uuid.uuid4(),
            node_type="company",
            name="Rishabh Metals & Chemicals Pvt Ltd",
            code="RMCPL",
        )
        scpl = OrgNode(
            id=uuid.uuid4(),
            node_type="company",
            name="Siddharth Carbochem Products Ltd",
            code="SCPL",
        )
        rrepl = OrgNode(
            id=uuid.uuid4(),
            node_type="company",
            name="RREPL",
            code="RREPL",
        )
        cetl = OrgNode(
            id=uuid.uuid4(),
            node_type="company",
            name="CETL",
            code="CETL",
        )
        db.add_all([rmcpl, scpl, rrepl, cetl])
        await db.flush()

        # ---------------------------------------------------------------
        # RMCPL Business Units
        # ---------------------------------------------------------------
        rmcpl_bus = [
            OrgNode(
                id=uuid.uuid4(),
                parent_id=rmcpl.id,
                node_type="business_unit",
                name="Paper & Pulp",
                code="RMCPL-PP",
                sort_order=1,
            ),
            OrgNode(
                id=uuid.uuid4(),
                parent_id=rmcpl.id,
                node_type="business_unit",
                name="Environment & Process Industry Chemicals",
                code="RMCPL-EPIC",
                sort_order=2,
            ),
            OrgNode(
                id=uuid.uuid4(),
                parent_id=rmcpl.id,
                node_type="business_unit",
                name="Textiles",
                code="RMCPL-TEX",
                sort_order=3,
            ),
            OrgNode(
                id=uuid.uuid4(),
                parent_id=rmcpl.id,
                node_type="business_unit",
                name="Instrumentation",
                code="RMCPL-INST",
                sort_order=4,
            ),
        ]
        db.add_all(rmcpl_bus)

        # ---------------------------------------------------------------
        # SCPL Business Units
        # ---------------------------------------------------------------
        scpl_bus = [
            OrgNode(
                id=uuid.uuid4(),
                parent_id=scpl.id,
                node_type="business_unit",
                name="Pharma",
                code="SCPL-PHARMA",
                sort_order=1,
            ),
            OrgNode(
                id=uuid.uuid4(),
                parent_id=scpl.id,
                node_type="business_unit",
                name="F&F",
                code="SCPL-FF",
                sort_order=2,
            ),
            OrgNode(
                id=uuid.uuid4(),
                parent_id=scpl.id,
                node_type="business_unit",
                name="H&PC",
                code="SCPL-HPC",
                sort_order=3,
            ),
        ]
        db.add_all(scpl_bus)

        # ---------------------------------------------------------------
        # Permissions (13 modules x 6 actions = 78)
        # ---------------------------------------------------------------
        permissions = []
        for module in MODULES:
            for action in ACTIONS:
                p = Permission(id=uuid.uuid4(), module=module, action=action)
                permissions.append(p)
        db.add_all(permissions)

        # ---------------------------------------------------------------
        # Super admin user
        # ---------------------------------------------------------------
        admin = User(
            id=uuid.uuid4(),
            email="admin@rmc.in",
            password_hash=hash_password("admin123"),
            full_name="System Admin",
            org_node_id=rmcpl.id,
            is_active=True,
            is_superadmin=True,
        )
        db.add(admin)
        await db.flush()

        # Admin access to all 4 companies
        for company in [rmcpl, scpl, rrepl, cetl]:
            db.add(
                UserOrgAccess(
                    user_id=admin.id,
                    org_node_id=company.id,
                    is_default=(company == rmcpl),
                )
            )

        # ---------------------------------------------------------------
        # Tally company mappings
        # ---------------------------------------------------------------
        tally_mappings = [
            TallyCompanyMap(
                id=uuid.uuid4(),
                org_node_id=rmcpl.id,
                tally_company_name="RISHABH METALS & CHEMICALS PVT. LTD. (25-26)",
                tally_bridge_url="http://tally-bridge-chemicals:9090",
                is_active=True,
                mapped_by=admin.id,
            ),
            TallyCompanyMap(
                id=uuid.uuid4(),
                org_node_id=scpl.id,
                tally_company_name="SIDDHARTH CARBOCHEM PRODUCTS LTD. (25-26)",
                tally_bridge_url="http://tally-bridge-chemicals:9090",
                is_active=True,
                mapped_by=admin.id,
            ),
            TallyCompanyMap(
                id=uuid.uuid4(),
                org_node_id=rrepl.id,
                tally_company_name="RREPL (placeholder)",
                tally_bridge_url="http://tally-bridge-rrepl:9091",
                is_active=True,
                mapped_by=admin.id,
            ),
        ]
        db.add_all(tally_mappings)

        # ---------------------------------------------------------------
        # Module integration statuses (all pending)
        # ---------------------------------------------------------------
        integrations = [
            ("operations", "tally_write_sync"),
            ("operations", "transport_gps"),
            ("production", "tally_write_sync"),
            ("procurement", "tally_write_sync"),
            ("quality", "lab_instruments"),
            ("inventory", "tally_stock_sync"),
            ("sales", "apollo_enrichment"),
            ("outreach", "gmail_oauth"),
            ("outreach", "apollo_api"),
            ("hr", "biometric_devices"),
            ("hr", "tally_salary_sync"),
            ("finance", "tally_read"),
            ("reporting", "tally_dashboard"),
        ]
        for module, integration in integrations:
            db.add(
                ModuleIntegrationStatus(
                    id=uuid.uuid4(),
                    module=module,
                    integration=integration,
                    status="pending",
                )
            )

        # ---------------------------------------------------------------
        # Default pipeline stages (matches MPS Relationship statuses)
        # ---------------------------------------------------------------
        PIPELINE_STAGES = [
            {"name": "Contacted", "sort_order": 1, "color": "#6366f1"},
            {"name": "Interested", "sort_order": 2, "color": "#f59e0b"},
            {"name": "Negotiating", "sort_order": 3, "color": "#3b82f6"},
            {"name": "Proposal Sent", "sort_order": 4, "color": "#8b5cf6"},
            {"name": "Won", "sort_order": 5, "color": "#22c55e", "is_won": True},
            {"name": "Lost", "sort_order": 6, "color": "#ef4444", "is_lost": True},
        ]

        pipeline_stages = []
        for company in [rmcpl, scpl, rrepl, cetl]:
            for stage_def in PIPELINE_STAGES:
                stage = SalesPipelineStage(
                    id=uuid.uuid4(),
                    org_node_id=company.id,
                    created_by=admin.id,
                    name=stage_def["name"],
                    sort_order=stage_def["sort_order"],
                    color=stage_def.get("color"),
                    is_won=stage_def.get("is_won", False),
                    is_lost=stage_def.get("is_lost", False),
                )
                pipeline_stages.append(stage)
        db.add_all(pipeline_stages)

        # ---------------------------------------------------------------
        # Sales module integration statuses
        # ---------------------------------------------------------------
        sales_integrations = [
            ("sales", "tally_customer_outstanding"),
            ("sales", "old_erp_customer_migration"),
            ("sales", "new_erp_crm_migration"),
            ("sales", "mps_catalyst_migration"),
            ("sales", "contactswift_migration"),
            ("sales", "business_card_ocr"),
        ]
        for module, integration in sales_integrations:
            db.add(
                ModuleIntegrationStatus(
                    id=uuid.uuid4(),
                    module=module,
                    integration=integration,
                    status="pending",
                )
            )

        # ---------------------------------------------------------------
        # Outreach module integration statuses
        # ---------------------------------------------------------------
        outreach_integrations = [
            ("outreach", "reply_detection"),
            ("outreach", "whatsapp_bridge"),
            ("outreach", "campaign_migration_mps"),
            ("outreach", "campaign_migration_contactswift"),
        ]
        for module, integration in outreach_integrations:
            db.add(
                ModuleIntegrationStatus(
                    id=uuid.uuid4(),
                    module=module,
                    integration=integration,
                    status="pending",
                )
            )

        # ---------------------------------------------------------------
        # Sample contacts for development (10 across different types)
        # ---------------------------------------------------------------
        sample_contacts = [
            {"first_name": "Rajesh", "last_name": "Kumar", "email": "rajesh@papermill.in",
             "company": "National Paper Mills", "contact_type": "customer",
             "city": "Mumbai", "country": "India", "tally_ledger_name": "NATIONAL PAPER MILLS"},
            {"first_name": "Priya", "last_name": "Sharma", "email": "priya@chemtech.in",
             "company": "ChemTech Industries", "contact_type": "customer",
             "city": "Ahmedabad", "country": "India"},
            {"first_name": "James", "last_name": "Wilson", "email": "jwilson@buckman.com",
             "company": "Buckman Laboratories", "contact_type": "distributor_contact",
             "city": "Memphis", "state": "TN", "country": "USA"},
            {"first_name": "Lisa", "last_name": "Chen", "email": "lchen@solenis.com",
             "company": "Solenis LLC", "contact_type": "distributor_contact",
             "city": "Wilmington", "state": "DE", "country": "USA"},
            {"first_name": "Ahmed", "last_name": "Hassan", "email": "ahmed@gulfchem.ae",
             "company": "Gulf Chemical Trading", "contact_type": "lead",
             "city": "Dubai", "country": "UAE"},
            {"first_name": "Maria", "last_name": "Garcia", "email": "mgarcia@quimicos.mx",
             "company": "Quimicos Industriales", "contact_type": "lead",
             "city": "Monterrey", "country": "Mexico"},
            {"first_name": "Vikram", "last_name": "Patel", "email": "vpatel@texdye.in",
             "company": "TexDye Processors", "contact_type": "customer",
             "city": "Surat", "country": "India"},
            {"first_name": "Thomas", "last_name": "Mueller", "email": "tmueller@basf.de",
             "company": "BASF SE", "contact_type": "field_contact",
             "city": "Ludwigshafen", "country": "Germany"},
            {"first_name": "Sanjay", "last_name": "Mehta", "email": "smehta@epochem.in",
             "company": "Epoch Chem", "contact_type": "prospect",
             "city": "Delhi", "country": "India"},
            {"first_name": "Sarah", "last_name": "Thompson", "email": "sthompson@domtar.com",
             "company": "Domtar Corporation", "contact_type": "lead",
             "city": "Fort Mill", "state": "SC", "country": "USA"},
        ]

        for c in sample_contacts:
            full_name = f"{c['first_name']} {c['last_name']}"
            contact = SalesContact(
                id=uuid.uuid4(),
                org_node_id=rmcpl.id,
                created_by=admin.id,
                owner_id=admin.id,
                first_name=c["first_name"],
                last_name=c["last_name"],
                full_name=full_name,
                email=c.get("email"),
                company=c.get("company"),
                contact_type=c.get("contact_type", "lead"),
                city=c.get("city"),
                state=c.get("state"),
                country=c.get("country"),
                tally_ledger_name=c.get("tally_ledger_name"),
                source_system="seed",
            )
            db.add(contact)

        await db.commit()

        print(f"Seeded: 4 companies, {len(rmcpl_bus)} RMCPL BUs, {len(scpl_bus)} SCPL BUs")
        print(f"Seeded: {len(permissions)} permissions ({len(MODULES)} modules x {len(ACTIONS)} actions)")
        print("Seeded: 1 admin user (admin@rmc.in / admin123)")
        print(f"Seeded: {len(tally_mappings)} Tally company mappings (RMCPL + SCPL via chemicals bridge, RREPL via RREPL bridge)")
        print(f"Seeded: {len(integrations)} integration status entries (all pending)")
        print(f"Seeded: {len(pipeline_stages)} pipeline stages ({len(PIPELINE_STAGES)} stages x 4 companies)")
        print(f"Seeded: {len(sales_integrations)} sales integration statuses")
        print(f"Seeded: {len(outreach_integrations)} outreach integration statuses")
        print(f"Seeded: {len(sample_contacts)} sample contacts")
        print("Done.")


if __name__ == "__main__":
    asyncio.run(seed())
