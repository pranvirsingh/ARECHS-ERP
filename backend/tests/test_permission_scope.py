import pytest
from sqlalchemy import select

from app.core.models.role import Permission


@pytest.mark.asyncio
async def test_permission_has_scope_column(db):
    p = Permission(module="market", action="view", scope="hpc")
    db.add(p)
    await db.commit()
    result = await db.execute(select(Permission).where(Permission.scope == "hpc"))
    found = result.scalar_one()
    assert found.module == "market"
    assert found.action == "view"
    assert found.scope == "hpc"


@pytest.mark.asyncio
async def test_permission_scope_nullable(db):
    p = Permission(module="market", action="view", scope=None)
    db.add(p)
    await db.commit()
    result = await db.execute(select(Permission).where(Permission.scope.is_(None)))
    found = result.scalar_one()
    assert found.scope is None
