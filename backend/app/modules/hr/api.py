"""Public interface for other modules to import HR data."""
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.hr.models import HrEmployee


async def get_employee_by_user_id(db: AsyncSession, user_id: UUID) -> HrEmployee | None:
    return await db.scalar(select(HrEmployee).where(HrEmployee.user_id == user_id))


async def get_employee(db: AsyncSession, employee_id: UUID) -> HrEmployee | None:
    return await db.get(HrEmployee, employee_id)


async def get_employees_by_org(db: AsyncSession, org_node_id: UUID) -> list[HrEmployee]:
    result = await db.scalars(
        select(HrEmployee).where(
            HrEmployee.org_node_id == org_node_id,
            HrEmployee.employee_status == "ACTIVE",
        )
    )
    return list(result.all())
