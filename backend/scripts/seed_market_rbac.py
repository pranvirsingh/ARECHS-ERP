"""Provision Market Mapper RBAC.

Idempotent. Safe to re-run.

Creates four Permission rows:
  - (market, view, NULL)     — full access (admin tier)
  - (market, view, "hpc")    — HPC-only
  - (market, view, "pharma") — Pharma-only
  - (market, view, "ff")     — F&F-only

For every active company (org_node where node_type='company' and is_active),
creates one role copy of each of:
  - market_admin             (binds the unscoped permission)
  - market_hpc_viewer        (binds the hpc-scoped permission)
  - market_pharma_viewer     (binds the pharma-scoped permission)
  - market_ff_viewer         (binds the ff-scoped permission)

Then reads env vars and grants:
  - MARKET_FULL_USER     — single email; gets market_admin
  - MARKET_HPC_USERS     — comma-separated emails; each gets market_hpc_viewer
  - MARKET_PHARMA_USERS  — comma-separated emails; each gets market_pharma_viewer
  - MARKET_FF_USERS      — comma-separated emails; each gets market_ff_viewer

Users must already exist in the user table. Missing emails are logged and
skipped. Role assignment is idempotent — re-running does not duplicate
user_role rows.

Usage (local):
    docker compose exec \\
        -e MARKET_FULL_USER=shaurya@scpl.biz \\
        -e MARKET_HPC_USERS=brijesh.s@scpl.biz,komal.m@scpl.biz \\
        backend python scripts/seed_market_rbac.py

Usage (production .66): see docs/superpowers/plans/2026-05-04-market-rbac-vertical-scope.md
Task 14.
"""
import asyncio
import os
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.models import OrgNode, User
from app.core.models.role import Permission, Role, RolePermission, UserRole
from app.core.models.user import UserOrgAccess
from app.core.security import hash_password


# Placeholder password for auto-created users. They are expected to log in
# once and change it via the user-profile / admin flow. Document on hand-off.
DUMMY_PASSWORD = "ChangeMe@2026"


async def upsert_permission(
    db: AsyncSession, module: str, action: str, scope: str | None
) -> uuid.UUID:
    q = select(Permission).where(
        Permission.module == module,
        Permission.action == action,
        Permission.scope.is_(None) if scope is None else Permission.scope == scope,
    )
    existing = (await db.execute(q)).scalar_one_or_none()
    if existing:
        return existing.id
    perm = Permission(id=uuid.uuid4(), module=module, action=action, scope=scope)
    db.add(perm)
    await db.flush()
    return perm.id


async def upsert_role(
    db: AsyncSession, name: str, company_id: uuid.UUID, permission_id: uuid.UUID
) -> uuid.UUID:
    q = select(Role).where(Role.name == name, Role.company_id == company_id)
    existing = (await db.execute(q)).scalar_one_or_none()
    if existing:
        rid = existing.id
    else:
        role = Role(
            id=uuid.uuid4(),
            name=name,
            company_id=company_id,
            description=f"Auto-seeded by seed_market_rbac for {name}",
        )
        db.add(role)
        await db.flush()
        rid = role.id

    rp = (await db.execute(
        select(RolePermission).where(
            RolePermission.role_id == rid,
            RolePermission.permission_id == permission_id,
        )
    )).scalar_one_or_none()
    if not rp:
        db.add(RolePermission(id=uuid.uuid4(), role_id=rid, permission_id=permission_id))
        await db.flush()
    return rid


async def ensure_user_exists(db: AsyncSession, email: str) -> User:
    """Find user by email or create a stub with a placeholder password.

    A newly-created user gets `is_active=True`, `is_superadmin=False`, a
    sensible derived `full_name` (e.g. "brijesh.s@scpl.biz" -> "Brijesh S"),
    `org_node_id` pointing at the first active company (alphabetical), and a
    `UserOrgAccess` row for every active company so they can switch between
    them. Idempotent — returns the existing row unchanged on subsequent calls.
    """
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing:
        return existing

    companies = (await db.execute(
        select(OrgNode)
        .where(OrgNode.node_type == "company", OrgNode.is_active == True)  # noqa: E712
        .order_by(OrgNode.code)
    )).scalars().all()
    if not companies:
        raise RuntimeError("No active company org_nodes — cannot create user")
    # Pick home company by email-domain match (e.g. @scpl.biz -> SCPL); fall
    # back to alphabetical first if no domain match. They have access to all.
    domain = email.split("@", 1)[1].lower() if "@" in email else ""
    home_company = next(
        (c for c in companies if c.code and c.code.lower() in domain),
        companies[0],
    )

    local = email.split("@", 1)[0]
    full_name = " ".join(p.capitalize() for p in local.replace(".", " ").split())

    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password(DUMMY_PASSWORD),
        full_name=full_name,
        org_node_id=home_company.id,
        is_active=True,
        is_superadmin=False,
        must_change_password=True,
    )
    db.add(user)
    for c in companies:
        db.add(UserOrgAccess(
            id=uuid.uuid4(),
            user_id=user.id,
            org_node_id=c.id,
            is_default=(c.id == home_company.id),
        ))
    await db.flush()
    print(f"  Created user {email} (password '{DUMMY_PASSWORD}', "
          f"home={home_company.code}, access={[c.code for c in companies]})")
    return user


async def grant_role_to_user(db: AsyncSession, user_email: str, role_name: str) -> bool:
    user = await ensure_user_exists(db, user_email)
    roles = (await db.execute(select(Role).where(Role.name == role_name))).scalars().all()
    if not roles:
        print(f"  WARN: no roles named {role_name}; skipping")
        return False
    granted = 0
    for role in roles:
        existing = (await db.execute(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id)
        )).scalar_one_or_none()
        if existing:
            continue
        db.add(UserRole(id=uuid.uuid4(), user_id=user.id, role_id=role.id))
        granted += 1
    await db.flush()
    print(f"  OK: granted {role_name} to {user_email} across {granted} new company role(s)")
    return True


def _parse_emails(raw: str) -> list[str]:
    return [e.strip() for e in raw.split(",") if e.strip()]


async def main() -> None:
    full_user = os.environ.get("MARKET_FULL_USER", "").strip()
    hpc_users = _parse_emails(os.environ.get("MARKET_HPC_USERS", ""))
    pharma_users = _parse_emails(os.environ.get("MARKET_PHARMA_USERS", ""))
    ff_users = _parse_emails(os.environ.get("MARKET_FF_USERS", ""))

    if not (full_user or hpc_users or pharma_users or ff_users):
        print(
            "ERROR: set at least one of MARKET_FULL_USER / MARKET_HPC_USERS /"
            " MARKET_PHARMA_USERS / MARKET_FF_USERS env vars"
        )
        sys.exit(1)

    engine = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        # 1. Seed permissions (always all four — schema scaffold)
        perm_ids = {
            "admin":  await upsert_permission(db, "market", "view", None),
            "hpc":    await upsert_permission(db, "market", "view", "hpc"),
            "pharma": await upsert_permission(db, "market", "view", "pharma"),
            "ff":     await upsert_permission(db, "market", "view", "ff"),
        }
        print(f"Permissions: {perm_ids}")

        # 2. Seed roles for every active company (always all four — schema scaffold)
        companies = (await db.execute(
            select(OrgNode).where(OrgNode.node_type == "company", OrgNode.is_active == True)  # noqa: E712
        )).scalars().all()
        print(f"Found {len(companies)} active companies: {[c.code for c in companies]}")

        role_perm_map = {
            "market_admin":         perm_ids["admin"],
            "market_hpc_viewer":    perm_ids["hpc"],
            "market_pharma_viewer": perm_ids["pharma"],
            "market_ff_viewer":     perm_ids["ff"],
        }
        for c in companies:
            for role_name, pid in role_perm_map.items():
                await upsert_role(db, role_name, c.id, pid)
        await db.commit()

        # 3. Grant roles to users
        grants: list[tuple[str, str]] = []
        if full_user:
            grants.append((full_user, "market_admin"))
        grants.extend((e, "market_hpc_viewer") for e in hpc_users)
        grants.extend((e, "market_pharma_viewer") for e in pharma_users)
        grants.extend((e, "market_ff_viewer") for e in ff_users)

        for email, role_name in grants:
            print(f"Granting {role_name} to {email}")
            async with db.begin():
                await grant_role_to_user(db, email, role_name)

    await engine.dispose()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
