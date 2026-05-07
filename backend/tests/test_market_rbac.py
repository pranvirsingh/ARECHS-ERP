import uuid
import pytest
from httpx import AsyncClient
from app.core.models import OrgNode, User
from app.core.models.role import Permission, Role, RolePermission, UserRole
from app.core.models.user import UserOrgAccess
from app.core.security import hash_password, create_access_token
from app.core.dependencies import get_module_scopes, get_market_visible_verticals
from app.modules.market.models import MarketCompany, MarketFacility, MarketRepCandidate


async def _make_user_with_perm(db, company, scope_value: str | None):
    user = User(
        id=uuid.uuid4(),
        email=f"u{uuid.uuid4().hex[:8]}@rmc.in",
        password_hash=hash_password("x"),
        full_name="X",
        org_node_id=company.id,
        is_active=True,
        is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=company.id, is_default=True))
    perm = Permission(module="market", action="view", scope=scope_value)
    db.add(perm)
    await db.flush()
    role = Role(name=f"r-{uuid.uuid4().hex[:6]}", company_id=company.id)
    db.add(role)
    await db.flush()
    db.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.commit()
    user.current_company_id = company.id
    return user


@pytest.mark.asyncio
async def test_get_module_scopes_returns_none_for_superadmin(db, test_user):
    # test_user fixture is a superadmin
    scopes = await get_module_scopes(test_user, db, "market", "view")
    assert scopes is None


@pytest.mark.asyncio
async def test_get_module_scopes_returns_none_when_unscoped_perm_present(db, test_company):
    user = await _make_user_with_perm(db, test_company, scope_value=None)
    scopes = await get_module_scopes(user, db, "market", "view")
    assert scopes is None


@pytest.mark.asyncio
async def test_get_module_scopes_returns_list_for_scoped_user(db, test_company):
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    scopes = await get_module_scopes(user, db, "market", "view")
    assert scopes == ["hpc"]


@pytest.mark.asyncio
async def test_get_module_scopes_raises_when_no_permission(db, test_company):
    user = User(
        id=uuid.uuid4(), email=f"nope-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="No",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    user.current_company_id = test_company.id

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        await get_module_scopes(user, db, "market", "view")
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_get_market_visible_verticals_superadmin(db, test_user):
    result = await get_market_visible_verticals(test_user, db)
    assert result is None


@pytest.mark.asyncio
async def test_get_market_visible_verticals_hpc_user(db, test_company):
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    result = await get_market_visible_verticals(user, db)
    assert result == ["hpc"]


@pytest.mark.asyncio
async def test_get_market_visible_verticals_full_user(db, test_company):
    user = await _make_user_with_perm(db, test_company, scope_value=None)
    result = await get_market_visible_verticals(user, db)
    assert result is None


@pytest.mark.asyncio
async def test_auth_me_returns_permissions(client: AsyncClient, db, test_company):
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(user.org_node_id)})
    resp = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert "permissions" in body
    perms = body["permissions"]
    assert any(p["module"] == "market" and p["action"] == "view" and p["scope"] == "hpc" for p in perms)


@pytest.mark.asyncio
async def test_auth_me_superadmin_no_permission_rows_needed(client: AsyncClient, test_user):
    token = create_access_token({"sub": str(test_user.id), "company_id": str(test_user.org_node_id)})
    resp = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_superadmin"] is True
    # superadmins return [] — their access is signaled by is_superadmin, not permission rows
    assert body["permissions"] == []


async def _seed_companies(db):
    db.add(MarketCompany(
        id=uuid.uuid4(), name="HPC Co", verticals=["hpc"],
        company_type="brand_owner", country="USA",
    ))
    db.add(MarketCompany(
        id=uuid.uuid4(), name="Pharma Co", verticals=["pharma"],
        company_type="manufacturer", country="USA",
    ))
    db.add(MarketCompany(
        id=uuid.uuid4(), name="FF Co", verticals=["ff"],
        company_type="manufacturer", country="USA",
    ))
    await db.commit()


@pytest.mark.asyncio
async def test_companies_list_blocked_without_permission(client: AsyncClient, db, test_company):
    user = User(
        id=uuid.uuid4(), email=f"bare-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="Bare",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/companies", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_companies_list_full_access_returns_all(client: AsyncClient, db, test_user):
    await _seed_companies(db)
    token = create_access_token({"sub": str(test_user.id), "company_id": str(test_user.org_node_id)})
    resp = await client.get("/api/market/companies", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    items = resp.json().get("items", [])
    names = {c["name"] for c in items}
    assert {"HPC Co", "Pharma Co", "FF Co"}.issubset(names)


@pytest.mark.asyncio
async def test_companies_list_hpc_user_sees_only_hpc(client: AsyncClient, db, test_company):
    await _seed_companies(db)
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/companies", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    items = resp.json().get("items", [])
    names = {c["name"] for c in items}
    assert "HPC Co" in names
    assert "Pharma Co" not in names
    assert "FF Co" not in names


@pytest.mark.asyncio
async def test_company_detail_404_for_out_of_scope_company(client: AsyncClient, db, test_company):
    pharma = MarketCompany(
        id=uuid.uuid4(), name="Pharma Only", verticals=["pharma"],
        company_type="manufacturer", country="USA",
    )
    db.add(pharma)
    await db.commit()
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get(
        f"/api/market/companies/{pharma.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_company_detail_200_for_in_scope_company(client: AsyncClient, db, test_company):
    hpc = MarketCompany(
        id=uuid.uuid4(), name="HPC Visible", verticals=["hpc"],
        company_type="brand_owner", country="USA",
    )
    db.add(hpc)
    await db.commit()
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get(
        f"/api/market/companies/{hpc.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_company_facilities_404_for_out_of_scope_company(client: AsyncClient, db, test_company):
    pharma = MarketCompany(
        id=uuid.uuid4(), name="Pharma Only 2", verticals=["pharma"],
        company_type="manufacturer", country="USA",
    )
    db.add(pharma)
    await db.commit()
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get(
        f"/api/market/companies/{pharma.id}/facilities",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_facilities_map_hpc_user_sees_only_hpc_facilities(client: AsyncClient, db, test_company):
    hpc_co = MarketCompany(
        id=uuid.uuid4(), name="HPC Co M", verticals=["hpc"],
        company_type="brand_owner", country="USA",
    )
    pharma_co = MarketCompany(
        id=uuid.uuid4(), name="Pharma Co M", verticals=["pharma"],
        company_type="manufacturer", country="USA",
    )
    db.add(hpc_co)
    db.add(pharma_co)
    await db.flush()
    db.add(MarketFacility(
        id=uuid.uuid4(), company_id=hpc_co.id, name="HPC Site M",
        latitude=40, longitude=-74, country="USA",
    ))
    db.add(MarketFacility(
        id=uuid.uuid4(), company_id=pharma_co.id, name="Pharma Site M",
        latitude=41, longitude=-75, country="USA",
    ))
    await db.commit()

    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get(
        "/api/market/facilities/map",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    names = {f["name"] for f in resp.json()}
    assert "HPC Site M" in names
    assert "Pharma Site M" not in names


@pytest.mark.asyncio
async def test_facilities_map_blocked_without_permission(client: AsyncClient, db, test_company):
    user = User(
        id=uuid.uuid4(), email=f"baremap-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="No",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/facilities/map", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


async def _seed_reps(db):
    db.add(MarketRepCandidate(
        id=uuid.uuid4(), full_name="HPC Rep", vertical_fit=["hpc"],
        country="USA", latitude=40, longitude=-74, status="new", final_score=10,
    ))
    db.add(MarketRepCandidate(
        id=uuid.uuid4(), full_name="Pharma Rep", vertical_fit=["pharma"],
        country="USA", latitude=41, longitude=-75, status="new", final_score=10,
    ))
    db.add(MarketRepCandidate(
        id=uuid.uuid4(), full_name="FF Rep", vertical_fit=["ff"],
        country="USA", latitude=42, longitude=-76, status="new", final_score=10,
    ))
    await db.commit()


@pytest.mark.asyncio
async def test_reps_list_hpc_user_sees_only_hpc(client: AsyncClient, db, test_company):
    await _seed_reps(db)
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/reps", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    items = resp.json().get("items", [])
    names = {r["full_name"] for r in items}
    assert "HPC Rep" in names
    assert "Pharma Rep" not in names
    assert "FF Rep" not in names


@pytest.mark.asyncio
async def test_reps_search_hpc_user_filtered(client: AsyncClient, db, test_company):
    await _seed_reps(db)
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/reps/search", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    items = resp.json().get("items", [])
    names = {r["full_name"] for r in items}
    assert "HPC Rep" in names
    assert "Pharma Rep" not in names


@pytest.mark.asyncio
async def test_reps_detail_404_for_out_of_scope(client: AsyncClient, db, test_company):
    pharma = MarketRepCandidate(
        id=uuid.uuid4(), full_name="Pharma Only Rep", vertical_fit=["pharma"],
        country="USA", status="new", final_score=10,
    )
    db.add(pharma)
    await db.commit()
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get(
        f"/api/market/reps/{pharma.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_ras_stats_hpc_user_filtered(client: AsyncClient, db, test_company):
    await _seed_reps(db)
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/ras/stats", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    by_v = {row["vertical"]: row["count"] for row in body.get("by_vertical", [])}
    assert by_v.get("hpc") == 1
    assert "pharma" not in by_v
    assert "ff" not in by_v


@pytest.mark.asyncio
async def test_reps_list_blocked_without_permission(client: AsyncClient, db, test_company):
    user = User(
        id=uuid.uuid4(), email=f"barerep-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="No",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/reps", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_dashboard_blocked_without_permission(client: AsyncClient, db, test_company):
    user = User(
        id=uuid.uuid4(), email=f"baredash-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="No",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_chemistry_families_blocked_without_permission(client: AsyncClient, db, test_company):
    user = User(
        id=uuid.uuid4(), email=f"barechem-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="No",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/chemistry/families", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_promote_blocked_without_permission(client: AsyncClient, db, test_company):
    user = User(
        id=uuid.uuid4(), email=f"barepromo-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="No",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    resp = await client.get("/api/market/promote", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_scoped_user_cannot_access_other_modules(client: AsyncClient, db, test_company):
    """An HPC user with only (market, view, hpc) cannot reach /api/sales, /api/admin, etc."""
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    headers = {"Authorization": f"Bearer {token}"}

    # market is allowed
    r = await client.get("/api/market/dashboard", headers=headers)
    assert r.status_code != 403, "market should be reachable for hpc user"

    # other modules should 403
    for path in [
        "/api/sales/contacts",
        "/api/admin/users",
        "/api/finance/budgets",
        "/api/hr/employees",
        "/api/procurement/vendors",
        "/api/operations/dispatch-advice",
        "/api/inventory/stock-items",
        "/api/quality/parameters",
        "/api/trade/imports",
        "/api/outreach/campaigns",
        "/api/documents/files",
        "/api/reporting/saved-reports",
        "/api/samples/requisitions",
        "/api/production/batches",
        "/api/tally-sync/runs",
    ]:
        r = await client.get(path, headers=headers)
        assert r.status_code == 403, f"expected 403 on {path}, got {r.status_code}"


@pytest.mark.asyncio
async def test_legacy_user_with_no_permissions_keeps_full_access(client: AsyncClient, db, test_company):
    """A user with zero permission rows is treated as legacy and bypasses the gate."""
    user = User(
        id=uuid.uuid4(), email=f"legacy-{uuid.uuid4().hex[:6]}@rmc.in",
        password_hash=hash_password("x"), full_name="Legacy",
        org_node_id=test_company.id, is_active=True, is_superadmin=False,
    )
    db.add(user)
    db.add(UserOrgAccess(user_id=user.id, org_node_id=test_company.id, is_default=True))
    await db.commit()
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    # Hitting /api/sales/contacts should NOT 403 — gate bypasses legacy users.
    r = await client.get("/api/sales/contacts", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code != 403


@pytest.mark.asyncio
async def test_superadmin_passes_all_modules(client: AsyncClient, test_user):
    """test_user fixture is a superadmin — should reach everywhere."""
    token = create_access_token({"sub": str(test_user.id), "company_id": str(test_user.org_node_id)})
    headers = {"Authorization": f"Bearer {token}"}
    for path in ["/api/market/dashboard", "/api/sales/contacts", "/api/admin/users"]:
        r = await client.get(path, headers=headers)
        assert r.status_code != 403, f"superadmin got 403 on {path}"


@pytest.mark.asyncio
async def test_bypass_paths_open_for_scoped_users(client: AsyncClient, db, test_company):
    """Auth, dashboard, notifications, error reporting paths bypass the gate."""
    user = await _make_user_with_perm(db, test_company, scope_value="hpc")
    token = create_access_token({"sub": str(user.id), "company_id": str(test_company.id)})
    headers = {"Authorization": f"Bearer {token}"}

    # /api/auth/me — must work even though it doesn't map to any module
    r = await client.get("/api/auth/me", headers=headers)
    assert r.status_code == 200
    # /api/admin/notifications — user-facing inbox bypass
    r = await client.get("/api/admin/notifications", headers=headers)
    assert r.status_code != 403
    # /api/dashboard/summary — landing page bypass
    r = await client.get("/api/dashboard/summary", headers=headers)
    assert r.status_code != 403
