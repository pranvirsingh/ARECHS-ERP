"""Cross-module access middleware.

Gates HTTP requests based on the user's permission rows. Three classes of users:

- **Superadmin** (`is_superadmin=True`): all modules allowed.
- **Legacy users** (no permission rows in `permission` / `user_role` chain):
  all modules allowed. This preserves behaviour for users who pre-date
  the permission seeding and don't have explicit role grants.
- **Scoped users** (have at least one permission row): allowed only modules
  whose URL prefix maps to a `permission.module` value they hold, plus a
  small set of always-allowed paths (auth, dashboard, notifications, error
  reporting, health, root-level endpoints).

The map below pairs URL prefixes with the canonical `permission.module` value.
Most are direct (`/api/sales` ↔ `sales`); the docstore module is exposed at
`/api/documents`, so the mapping is explicit.
"""
from __future__ import annotations

import uuid
from typing import Iterable

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.database import async_session
from app.core.models.role import Permission, RolePermission, UserRole
from app.core.models.user import User
from app.core.security import decode_token

# URL prefix → permission.module name. Order matters: longest-prefix-first.
URL_TO_MODULE: list[tuple[str, str]] = [
    ("/api/admin/automations", "admin"),
    ("/api/admin", "admin"),
    ("/api/tally-sync", "admin"),  # Tally sync is admin-only ops
    ("/api/documents", "docstore"),
    ("/api/finance", "finance"),
    ("/api/hr", "hr"),
    ("/api/inventory", "inventory"),
    ("/api/market", "market"),
    ("/api/operations", "operations"),
    ("/api/outreach", "outreach"),
    ("/api/procurement", "procurement"),
    ("/api/production", "production"),
    ("/api/quality", "quality"),
    ("/api/reporting", "reporting"),
    ("/api/sales", "sales"),
    ("/api/samples", "samples"),
    ("/api/trade", "trade"),
]

# Always-allowed (bypass module check entirely): auth flow, the user's own
# notifications, frontend error reporting, the cross-module dashboard, and
# generic lookup endpoints used everywhere.
BYPASS_PREFIXES: tuple[str, ...] = (
    "/api/auth/",
    "/api/dashboard/",  # /api/dashboard/pending-approvals etc.
    "/api/errors/",     # frontend error reporting
    "/api/rm-price-history",
    "/api/admin/notifications",  # user-facing inbox; bypasses admin gate
)


def infer_module(path: str) -> str | None:
    """Return the permission.module that owns this URL path, or None if the
    path is not under any registered module prefix."""
    for prefix, module in URL_TO_MODULE:
        if path == prefix or path.startswith(prefix + "/"):
            return module
    return None


def is_bypass_path(path: str) -> bool:
    """True if this path is exempt from the module access check."""
    if not path.startswith("/api/"):
        return True  # static assets, /docs, /openapi.json
    if path == "/api" or path == "/api/":
        return True
    for prefix in BYPASS_PREFIXES:
        if path == prefix.rstrip("/") or path.startswith(prefix):
            return True
    return False


async def _user_modules(db, user_id: uuid.UUID) -> set[str]:
    """Return the distinct set of permission.module values this user holds
    via any role. Empty set means the user has no permission rows at all."""
    result = await db.execute(
        select(Permission.module)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user_id)
        .distinct()
    )
    return {m for (m,) in result.fetchall()}


async def module_access_middleware(request: Request, call_next):
    """FastAPI HTTP middleware enforcing per-module access for scoped users."""
    path = request.url.path

    if request.method == "OPTIONS" or is_bypass_path(path):
        return await call_next(request)

    module = infer_module(path)
    if module is None:
        # Unknown API path — let the route handler 404; don't second-guess.
        return await call_next(request)

    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        # No token yet; let downstream auth dependency raise 401 with its
        # standard message. We don't want to short-circuit unauthenticated
        # requests because /docs, redirects etc. should keep working.
        return await call_next(request)

    payload = decode_token(auth_header.removeprefix("Bearer ").strip())
    if not payload or payload.get("type") != "access":
        return await call_next(request)
    user_id = payload.get("sub")
    if not user_id:
        return await call_next(request)

    async with async_session() as db:
        user = (await db.execute(
            select(User).where(User.id == uuid.UUID(user_id))
        )).scalar_one_or_none()

        if not user or not user.is_active:
            return await call_next(request)
        if user.is_superadmin:
            return await call_next(request)

        modules = await _user_modules(db, user.id)
        if not modules:
            # Legacy user — full access preserved.
            return await call_next(request)

        if module not in modules:
            return JSONResponse(
                status_code=403,
                content={"detail": f"No access to module '{module}'"},
            )

    return await call_next(request)
