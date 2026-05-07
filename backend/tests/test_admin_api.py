import pytest
from httpx import AsyncClient

from app.core.models import User


async def get_auth_headers(client: AsyncClient, test_user: User) -> dict:
    resp = await client.post(
        "/api/auth/login",
        json={"email": "test@rmc.in", "password": "testpass123"},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_create_org_node(client: AsyncClient, test_user: User, test_company):
    headers = await get_auth_headers(client, test_user)
    resp = await client.post(
        "/api/admin/org-nodes",
        json={
            "parent_id": str(test_company.id),
            "node_type": "business_unit",
            "name": "Paper & Pulp",
            "code": "PP",
        },
        headers=headers,
    )
    assert resp.status_code == 201
    assert resp.json()["name"] == "Paper & Pulp"


@pytest.mark.asyncio
async def test_list_org_tree(client: AsyncClient, test_user: User, test_company):
    headers = await get_auth_headers(client, test_user)
    resp = await client.get("/api/admin/org-nodes", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


@pytest.mark.asyncio
async def test_create_user(client: AsyncClient, test_user: User, test_company):
    headers = await get_auth_headers(client, test_user)
    resp = await client.post(
        "/api/admin/users",
        json={
            "email": "newuser@rmc.in",
            "password": "newpass123",
            "full_name": "New User",
            "org_node_id": str(test_company.id),
        },
        headers=headers,
    )
    assert resp.status_code == 201
    assert resp.json()["email"] == "newuser@rmc.in"


@pytest.mark.asyncio
async def test_list_users(client: AsyncClient, test_user: User):
    headers = await get_auth_headers(client, test_user)
    resp = await client.get("/api/admin/users", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


@pytest.mark.asyncio
async def test_get_notifications(client: AsyncClient, test_user: User):
    headers = await get_auth_headers(client, test_user)
    resp = await client.get("/api/admin/notifications", headers=headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_unauthorized_without_token(client: AsyncClient):
    resp = await client.get("/api/admin/users")
    assert resp.status_code == 403 or resp.status_code == 401
