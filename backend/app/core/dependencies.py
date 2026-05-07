import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.models.role import Permission, Role, RolePermission, UserRole
from app.core.models.user import User
from app.core.security import decode_token

bearer_scheme = HTTPBearer()


def _permission_query_base(user_id: uuid.UUID, company_id: uuid.UUID | None):
    """Pre-joined SELECT over the (Permission → RolePermission → UserRole → Role) chain.

    Returns module/action/scope columns. Callers narrow with extra .where() and
    decide whether to add .distinct(). Used by get_module_scopes, has_permission,
    and the /api/auth/me handler — single source of truth for the join shape.
    """
    return (
        select(Permission.module, Permission.action, Permission.scope)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.user_id == user_id)
        .where((Role.company_id == company_id) if company_id else True)
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    payload = decode_token(credentials.credentials)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user_id = payload.get("sub")
    result = await db.execute(
        select(User)
        .where(User.id == uuid.UUID(user_id), User.is_active == True)  # noqa: E712
        .options(selectinload(User.org_access))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    user.current_company_id = uuid.UUID(payload["company_id"]) if payload.get("company_id") else None
    if user.current_company_id and not user.is_superadmin:
        from app.core.models.user import UserOrgAccess
        access = await db.execute(
            select(UserOrgAccess).where(
                UserOrgAccess.user_id == user.id,
                UserOrgAccess.org_node_id == user.current_company_id,
            )
        )
        if not access.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to this company")
    return user


def has_permission(module: str, action: str):
    async def checker(
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if user.is_superadmin:
            return user

        result = await db.execute(
            select(Permission)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.user_id == user.id,
                Permission.module == module,
                Permission.action == action,
            )
            .where(
                (Role.company_id == user.current_company_id) if user.current_company_id else True
            )
        )
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return checker


async def get_module_scopes(
    user: User,
    db: AsyncSession,
    module: str,
    action: str,
) -> list[str] | None:
    """Return the user's permission scopes for (module, action).

    Resolution rules:
      - Superadmin -> None (full access, no scope filter).
      - User has a permission row with scope IS NULL -> None (null wins).
      - User has only scoped rows -> list of distinct scope strings.
      - User has no matching permission at all -> raises HTTPException(403).

    A None return means "no filter, see everything". A list means "limit to
    rows whose scope tag is in this list".
    """
    if user.is_superadmin:
        return None

    q = (
        _permission_query_base(user.id, user.current_company_id)
        .where(Permission.module == module, Permission.action == action)
        .with_only_columns(Permission.scope)
        .distinct()
    )
    result = await db.execute(q)
    rows = [r[0] for r in result.fetchall()]
    if not rows:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    if any(r is None for r in rows):
        return None
    return rows


async def get_accessible_org_nodes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[uuid.UUID]:
    """Return the org node UUIDs the current user can access.

    If the JWT carries a `company_id`, we narrow to the subtree rooted at that
    company so module endpoints return only that company's data. Without a
    company_id, superadmins see everything; regular users see their grant set.
    """
    from app.core.services.org_service import (
        get_accessible_org_nodes as _get_accessible,
        get_org_subtree_ids,
    )

    if user.current_company_id:
        return await get_org_subtree_ids(db, user.current_company_id)

    if user.is_superadmin:
        from app.core.models.org import OrgNode
        result = await db.execute(
            select(OrgNode.id).where(OrgNode.is_active == True)  # noqa: E712
        )
        return [row[0] for row in result.fetchall()]

    return await _get_accessible(db, user.id)


async def get_team_user_ids(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    scope: str = "team",
) -> list[uuid.UUID] | None:
    """Return the user IDs visible to the current user based on reporting chain.

    Scope values (passed as query param `scope`):
      - "mine"  — only the logged-in user
      - "team"  — logged-in user + all employees in their downward reporting chain (recursive)
      - "all"   — no filter (superadmin only)

    Returns None when no filter should be applied (superadmin + all scope).
    Returns a list of user UUIDs for everyone else.

    Usage in a router:
        visible_users = Depends(get_team_user_ids)
        if visible_users is not None:
            query = query.where(Model.created_by.in_(visible_users))
    """
    if user.is_superadmin and scope != "mine":
        return None

    from sqlalchemy import text as _text

    if scope == "mine":
        return [user.id]

    # Walk the employee reporting chain downward from my employee record
    # to find all employee IDs, then map those to user IDs
    result = await db.execute(_text("""
        WITH RECURSIVE chain AS (
            SELECT e.id, e.user_id FROM hr_employee e WHERE e.user_id = :uid
            UNION ALL
            SELECT e.id, e.user_id FROM hr_employee e JOIN chain c ON e.reporting_manager_id = c.id
        )
        SELECT user_id FROM chain WHERE user_id IS NOT NULL
    """), {"uid": user.id})
    team_uids = [row[0] for row in result.fetchall()]

    # Always include self even if not linked to employee
    if user.id not in team_uids:
        team_uids.append(user.id)

    return team_uids


async def resolve_team_ids(
    user, db: AsyncSession, scope: str = "team",
) -> list[uuid.UUID] | None:
    """Plain helper (not a FastAPI dependency) that returns visible user IDs.

    Returns None when no filter should be applied (superadmin + all scope).
    Otherwise returns a list of user UUIDs whose records should be visible.
    """
    if user.is_superadmin and scope != "mine":
        return None

    from sqlalchemy import text as _text

    if scope == "mine":
        return [user.id]

    result = await db.execute(_text("""
        WITH RECURSIVE chain AS (
            SELECT e.id, e.user_id FROM hr_employee e WHERE e.user_id = :uid
            UNION ALL
            SELECT e.id, e.user_id FROM hr_employee e JOIN chain c ON e.reporting_manager_id = c.id
        )
        SELECT user_id FROM chain WHERE user_id IS NOT NULL
    """), {"uid": user.id})
    team_uids = [row[0] for row in result.fetchall()]

    if user.id not in team_uids:
        team_uids.append(user.id)

    return team_uids


async def get_shared_master_org_nodes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[uuid.UUID]:
    """Return the org nodes for "shared master" endpoints.

    Business rule (2026-04-10):
      - RMCPL and SCPL share customer master, vendor master, QC parameters.
        Both companies sell to the same customers and buy from the same vendors,
        so the user expects to see the same rows regardless of which company
        (RMCPL / SCPL) the switcher is on.
      - CETL is intentionally isolated. If the user is on CETL, they should see
        ONLY CETL-scoped rows (empty for most masters — acknowledged).

    Transactional tables (DAs, invoices, POs, bills, batches, attendance, etc.)
    still use `get_accessible_org_nodes` which narrows strictly by the switcher.
    """
    from app.core.models.org import OrgNode
    from app.core.services.org_service import (
        get_accessible_org_nodes as _get_accessible,
        get_org_subtree_ids,
    )

    # Figure out which company the user is currently "in"
    current_code = None
    if user.current_company_id:
        r = await db.execute(
            select(OrgNode.code).where(OrgNode.id == user.current_company_id)
        )
        current_code = r.scalar_one_or_none()

    # CETL is isolated
    if current_code == "CETL":
        return await get_org_subtree_ids(db, user.current_company_id)

    # RMCPL / SCPL share — return both subtrees
    if current_code in ("RMCPL", "SCPL"):
        r = await db.execute(
            select(OrgNode.id).where(OrgNode.code.in_(("RMCPL", "SCPL")), OrgNode.is_active == True)  # noqa: E712
        )
        shared_roots = [row[0] for row in r.fetchall()]
        all_ids: list[uuid.UUID] = []
        for root in shared_roots:
            all_ids.extend(await get_org_subtree_ids(db, root))
        return all_ids

    # No company selected, superadmin -> everything
    if user.is_superadmin and not user.current_company_id:
        result = await db.execute(
            select(OrgNode.id).where(OrgNode.is_active == True)  # noqa: E712
        )
        return [row[0] for row in result.fetchall()]

    return await _get_accessible(db, user.id)


async def get_market_visible_verticals(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[str] | None:
    """Return the verticals an HPC-scoped user can see in the market module.

    Use as ``verticals = Depends(get_market_visible_verticals)`` in route
    signatures. Tests may call it directly by passing user and db explicitly.

    None means "no filter" (full access). A non-empty list (e.g. ["hpc"])
    means callers must filter market data to rows whose verticals JSONB
    array intersects the list.
    """
    return await get_module_scopes(user, db, "market", "view")


def require_market_view():
    """FastAPI dependency that gates a route on market/view permission.

    Raises 403 if the user has no market/view permission, regardless of scope.
    Most market endpoints can skip this and just inject
    ``Depends(get_market_visible_verticals)`` directly — that dependency both
    gates (raises 403 when no permission) and yields the scope list. Use
    require_market_view only on endpoints that don't otherwise consume the
    scope list. Both share the same underlying dependency, so FastAPI's
    per-request dependency cache resolves it once.
    """
    async def checker(
        _: list[str] | None = Depends(get_market_visible_verticals),
    ) -> None:
        return None
    return checker
