"""Tests for Sales contact CRUD, dedup, search, filtering, and org isolation."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.sales.models import SalesContact
from app.modules.sales.schemas import ContactCreate, ContactUpdate
from app.modules.sales.services import SalesContactService, build_dedupe_key


# --------------------------------------------------------------------------
# Dedup key tests
# --------------------------------------------------------------------------

class TestDedupeKey:
    def test_build_dedupe_key_both(self):
        key = build_dedupe_key("Acme Corp", "john@acme.com")
        assert key is not None
        assert len(key) == 40

    def test_build_dedupe_key_company_only(self):
        key = build_dedupe_key("Acme Corp", None)
        assert key is not None

    def test_build_dedupe_key_email_only(self):
        key = build_dedupe_key(None, "john@acme.com")
        assert key is not None

    def test_build_dedupe_key_none_inputs(self):
        key = build_dedupe_key(None, None)
        assert key is None

    def test_build_dedupe_key_empty_inputs(self):
        key = build_dedupe_key("", "")
        assert key is None

    def test_dedupe_key_strips_company_suffix(self):
        """Verify company suffix stripping produces same key."""
        key1 = build_dedupe_key("Rishabh Metals & Chemicals Pvt. Ltd.", "info@rmc.in")
        key2 = build_dedupe_key("Rishabh Metals & Chemicals", "info@rmc.in")
        assert key1 == key2

    def test_dedupe_key_case_insensitive(self):
        key1 = build_dedupe_key("Acme Corp", "JOHN@ACME.COM")
        key2 = build_dedupe_key("acme corp", "john@acme.com")
        assert key1 == key2

    def test_dedupe_key_strips_ltd(self):
        key1 = build_dedupe_key("Test Ltd", "a@b.com")
        key2 = build_dedupe_key("Test", "a@b.com")
        assert key1 == key2

    def test_dedupe_key_strips_llc(self):
        key1 = build_dedupe_key("Test LLC", "a@b.com")
        key2 = build_dedupe_key("Test", "a@b.com")
        assert key1 == key2

    def test_dedupe_key_strips_inc(self):
        key1 = build_dedupe_key("Test Inc.", "a@b.com")
        key2 = build_dedupe_key("Test", "a@b.com")
        assert key1 == key2


# --------------------------------------------------------------------------
# Contact CRUD tests (require DB)
# --------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_contact(db: AsyncSession, test_company: OrgNode, test_user: User):
    svc = SalesContactService(db)
    data = ContactCreate(
        first_name="John",
        last_name="Doe",
        email="john.doe@acme.com",
        company="Acme Corp",
        contact_type="lead",
    )
    contact = await svc.create_contact(data, test_company.id, test_user.id)
    assert contact.id is not None
    assert contact.full_name == "John Doe"
    assert contact.email == "john.doe@acme.com"
    assert contact.dedupe_key is not None
    assert contact.source_system == "manual"


@pytest.mark.asyncio
async def test_create_duplicate_contact_returns_existing(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    svc = SalesContactService(db)
    data = ContactCreate(
        first_name="Jane",
        last_name="Doe",
        email="jane@acme.com",
        company="Acme Corp",
    )
    contact1 = await svc.create_contact(data, test_company.id, test_user.id)
    contact2 = await svc.create_contact(data, test_company.id, test_user.id)
    assert contact1.id == contact2.id


@pytest.mark.asyncio
async def test_list_contacts_with_search(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    svc = SalesContactService(db)
    for name in ["Alice Smith", "Bob Jones", "Alice Johnson"]:
        first, last = name.split()
        await svc.create_contact(
            ContactCreate(first_name=first, last_name=last, company=f"{first} Co"),
            test_company.id,
            test_user.id,
        )

    results, total = await svc.list_contacts([test_company.id], search="Alice")
    assert total == 2
    assert all("Alice" in c.full_name for c in results)


@pytest.mark.asyncio
async def test_list_contacts_filtered_by_type(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    svc = SalesContactService(db)
    await svc.create_contact(
        ContactCreate(first_name="Lead", last_name="Person", contact_type="lead"),
        test_company.id,
        test_user.id,
    )
    await svc.create_contact(
        ContactCreate(first_name="Customer", last_name="Person", contact_type="customer"),
        test_company.id,
        test_user.id,
    )

    results, total = await svc.list_contacts(
        [test_company.id], contact_type="customer"
    )
    assert total == 1
    assert results[0].contact_type == "customer"


@pytest.mark.asyncio
async def test_update_contact(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    svc = SalesContactService(db)
    contact = await svc.create_contact(
        ContactCreate(first_name="Old", last_name="Name", email="old@co.com"),
        test_company.id,
        test_user.id,
    )
    updated = await svc.update_contact(
        contact.id,
        ContactUpdate(first_name="New", last_name="Name"),
        test_user.id,
    )
    assert updated is not None
    assert updated.full_name == "New Name"
    assert updated.updated_by == test_user.id


@pytest.mark.asyncio
async def test_contact_org_isolation(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Contacts from one org should not appear when querying another org."""
    svc = SalesContactService(db)
    await svc.create_contact(
        ContactCreate(first_name="Visible", company="OrgA Co"),
        test_company.id,
        test_user.id,
    )

    other_org = OrgNode(
        id=uuid.uuid4(), node_type="company", name="Other Company", code="OTHER"
    )
    db.add(other_org)
    await db.commit()

    results, total = await svc.list_contacts([other_org.id])
    assert total == 0
