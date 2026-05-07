import asyncio
import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.models import Base, OrgNode, User
from app.core.database import get_db
from app.core.security import hash_password
from app.main import app

TEST_DB_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs_test"

engine = create_async_engine(TEST_DB_URL)
test_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def override_get_db():
    async with test_session() as session:
        try:
            yield session
        finally:
            await session.close()


app.dependency_overrides[get_db] = override_get_db


@pytest_asyncio.fixture
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with test_session() as session:
        yield session


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def test_company(db: AsyncSession) -> OrgNode:
    company = OrgNode(
        id=uuid.uuid4(),
        node_type="company",
        name="Test Company",
        code="TEST",
        is_active=True,
    )
    db.add(company)
    await db.commit()
    await db.refresh(company)
    return company


@pytest_asyncio.fixture
async def test_user(db: AsyncSession, test_company: OrgNode) -> User:
    from app.core.models import UserOrgAccess

    user = User(
        id=uuid.uuid4(),
        email="test@rmc.in",
        password_hash=hash_password("testpass123"),
        full_name="Test User",
        org_node_id=test_company.id,
        is_active=True,
        is_superadmin=True,
    )
    db.add(user)
    await db.flush()

    access = UserOrgAccess(
        user_id=user.id,
        org_node_id=test_company.id,
        is_default=True,
    )
    db.add(access)
    await db.commit()
    await db.refresh(user)
    return user
