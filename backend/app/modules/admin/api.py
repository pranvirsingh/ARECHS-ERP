"""Public interface for Admin module."""
from typing import Type
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.admin.services import MASTER_MODELS


async def get_master_entity(db: AsyncSession, entity_type: str, entity_id: UUID):
    model = MASTER_MODELS.get(entity_type)
    if not model:
        return None
    return await db.get(model, entity_id)


async def get_master_by_name(db: AsyncSession, entity_type: str, name: str, org_node_id: UUID):
    model = MASTER_MODELS.get(entity_type)
    if not model:
        return None
    return await db.scalar(
        select(model).where(model.name == name, model.org_node_id == org_node_id).limit(1)
    )
