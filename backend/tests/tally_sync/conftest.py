"""Local conftest for tally_sync tests.

Provides DB-backed fixtures for matcher tests (factories for DispatchAdvice,
OpsInvoice, TallyLink, OrgNode). Uses the parent conftest's autouse `setup_db`
fixture which creates/drops the schema in the `arechs_test` database.

Bridge-client tests in this directory don't touch the DB — they use httpx mocks
— so the autouse setup_db is harmless overhead for them.
"""
import uuid
from datetime import date

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.org import OrgNode
from app.core.models.tally_xml import TallyLink
from app.modules.operations.models import DispatchAdvice, OpsInvoice


@pytest_asyncio.fixture
async def sample_org_node(db: AsyncSession) -> OrgNode:
    node = OrgNode(
        id=uuid.uuid4(),
        name="Test RMCPL",
        node_type="company",
        tally_company_key="RMCPL",
    )
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return node


@pytest_asyncio.fixture
async def da_factory(db: AsyncSession, sample_org_node: OrgNode):
    counter = {"i": 0}

    async def _create(manual_id: str, **kwargs) -> DispatchAdvice:
        counter["i"] += 1
        da = DispatchAdvice(
            id=uuid.uuid4(),
            org_node_id=sample_org_node.id,
            da_number=f"TEST-DA-{counter['i']:04d}",
            manual_id=manual_id,
            da_date=date.today(),
            **kwargs,
        )
        db.add(da)
        await db.commit()
        await db.refresh(da)
        return da

    return _create


@pytest_asyncio.fixture
async def invoice_factory(db: AsyncSession, sample_org_node: OrgNode):
    counter = {"i": 0}

    async def _create(**kwargs) -> OpsInvoice:
        counter["i"] += 1
        inv = OpsInvoice(
            id=uuid.uuid4(),
            org_node_id=sample_org_node.id,
            invoice_number=kwargs.pop("invoice_number", f"TEST-INV-{counter['i']:04d}"),
            invoice_date=kwargs.pop("invoice_date", date.today()),
            **kwargs,
        )
        db.add(inv)
        await db.commit()
        await db.refresh(inv)
        return inv

    return _create


@pytest_asyncio.fixture
async def tally_link_factory(db: AsyncSession, sample_org_node: OrgNode):
    async def _create(**kwargs) -> TallyLink:
        link = TallyLink(
            id=uuid.uuid4(),
            org_node_id=sample_org_node.id,
            **kwargs,
        )
        db.add(link)
        await db.commit()
        await db.refresh(link)
        return link

    return _create
