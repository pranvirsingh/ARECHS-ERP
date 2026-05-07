import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User, UserOrgAccess
from app.core.security import hash_password
from app.core.services.org_service import get_org_subtree, get_accessible_org_nodes
from app.core.services.user_service import get_visible_user_ids


@pytest.mark.asyncio
async def test_org_subtree(db: AsyncSession, test_company: OrgNode):
    bu = OrgNode(
        id=uuid.uuid4(),
        parent_id=test_company.id,
        node_type="business_unit",
        name="Paper & Pulp",
        code="PP",
    )
    db.add(bu)
    await db.commit()

    subtree = await get_org_subtree(db, test_company.id)
    ids = [n.id for n in subtree]
    assert test_company.id in ids
    assert bu.id in ids


@pytest.mark.asyncio
async def test_hierarchy_visibility(db: AsyncSession, test_company: OrgNode):
    manager = User(
        id=uuid.uuid4(),
        email="manager@rmc.in",
        password_hash=hash_password("pass"),
        full_name="Manager",
        org_node_id=test_company.id,
        is_active=True,
    )
    subordinate = User(
        id=uuid.uuid4(),
        email="sub@rmc.in",
        password_hash=hash_password("pass"),
        full_name="Subordinate",
        org_node_id=test_company.id,
        reports_to=manager.id,
        is_active=True,
    )
    db.add_all([manager, subordinate])
    await db.commit()

    visible = await get_visible_user_ids(db, manager.id)
    assert manager.id in visible
    assert subordinate.id in visible

    visible_sub = await get_visible_user_ids(db, subordinate.id)
    assert subordinate.id in visible_sub
    assert manager.id not in visible_sub
