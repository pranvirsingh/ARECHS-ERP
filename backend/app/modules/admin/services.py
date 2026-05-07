"""Admin business logic: master CRUD, task management."""
from datetime import datetime
from typing import Type
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.models import (
    AdmArea, AdmDepartment, AdmDesignation, AdmDivision, AdmGrade,
    AdmIndustry, AdmLocation, AdmNotice, AdmRegion, AdmTask,
    AdmTaskTimeLog, AdmTerritory,
)


# Master entity model registry
MASTER_MODELS: dict[str, Type] = {
    "region": AdmRegion,
    "regions": AdmRegion,
    "territory": AdmTerritory,
    "territories": AdmTerritory,
    "area": AdmArea,
    "areas": AdmArea,
    "designation": AdmDesignation,
    "designations": AdmDesignation,
    "department": AdmDepartment,
    "departments": AdmDepartment,
    "division": AdmDivision,
    "divisions": AdmDivision,
    "industry": AdmIndustry,
    "industries": AdmIndustry,
    "location": AdmLocation,
    "locations": AdmLocation,
    "grade": AdmGrade,
    "grades": AdmGrade,
}


async def list_master_entities(
    db: AsyncSession, entity_type: str, org_node_id: UUID, active_only: bool = True
) -> list:
    model = MASTER_MODELS.get(entity_type)
    if not model:
        raise ValueError(f"Unknown master entity type: {entity_type}")
    query = select(model).where(model.org_node_id == org_node_id)
    if active_only:
        query = query.where(model.is_active.is_(True))
    query = query.order_by(model.name)
    result = await db.scalars(query)
    return list(result.all())


async def create_master_entity(
    db: AsyncSession, entity_type: str, name: str, code: str | None,
    org_node_id: UUID, created_by: UUID, **kwargs
):
    model = MASTER_MODELS.get(entity_type)
    if not model:
        raise ValueError(f"Unknown master entity type: {entity_type}")
    entity = model(name=name, code=code, org_node_id=org_node_id, created_by=created_by, **kwargs)
    db.add(entity)
    await db.flush()
    return entity


async def list_tasks(
    db: AsyncSession, org_node_id: UUID, assigned_to: UUID | None = None,
    status: str | None = None,
) -> list[AdmTask]:
    query = select(AdmTask).where(AdmTask.org_node_id == org_node_id)
    if assigned_to:
        query = query.where(AdmTask.assigned_to == assigned_to)
    if status:
        query = query.where(AdmTask.status == status)
    query = query.order_by(AdmTask.created_at.desc())
    result = await db.scalars(query)
    return list(result.all())


async def list_notices(db: AsyncSession, org_node_id: UUID) -> list[AdmNotice]:
    result = await db.scalars(
        select(AdmNotice).where(
            AdmNotice.org_node_id == org_node_id,
            AdmNotice.is_active.is_(True),
        ).order_by(AdmNotice.is_pinned.desc(), AdmNotice.publish_date.desc())
    )
    return list(result.all())
