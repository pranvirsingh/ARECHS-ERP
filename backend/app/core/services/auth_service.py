import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.user import User, UserOrgAccess
from app.core.security import create_access_token, create_refresh_token, decode_token, verify_password


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    result = await db.execute(
        select(User)
        .where(User.email == email, User.is_active == True)  # noqa: E712
        .options(selectinload(User.org_access))
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        return None
    return user


async def login(db: AsyncSession, email: str, password: str) -> dict | None:
    user = await authenticate_user(db, email, password)
    if not user:
        return None

    default_access = next(
        (a for a in user.org_access if a.is_default),
        user.org_access[0] if user.org_access else None,
    )
    company_id = str(default_access.org_node_id) if default_access else None

    token_data = {"sub": str(user.id), "company_id": company_id}
    return {
        "access_token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "company_id": company_id,
            "is_superadmin": user.is_superadmin,
        },
    }


async def refresh_access_token(db: AsyncSession, refresh_token: str) -> dict | None:
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        return None

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        return None

    token_data = {"sub": str(user.id), "company_id": payload.get("company_id")}
    return {"access_token": create_access_token(token_data)}


async def switch_company(db: AsyncSession, user_id: uuid.UUID, target_company_id: uuid.UUID) -> dict | None:
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        return None

    if not user.is_superadmin:
        result = await db.execute(
            select(UserOrgAccess).where(
                UserOrgAccess.user_id == user_id,
                UserOrgAccess.org_node_id == target_company_id,
            )
        )
        if not result.scalar_one_or_none():
            return None

    token_data = {"sub": str(user_id), "company_id": str(target_company_id)}
    return {
        "access_token": create_access_token(token_data),
        "refresh_token": create_refresh_token(token_data),
        "company_id": str(target_company_id),
    }
