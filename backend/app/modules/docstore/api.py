"""Public interface for Document Store module."""
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.docstore.models import DocFile


async def get_file(db: AsyncSession, file_id: UUID) -> DocFile | None:
    return await db.get(DocFile, file_id)


async def get_files_by_org(db: AsyncSession, org_node_id: UUID) -> list[DocFile]:
    result = await db.scalars(
        select(DocFile).where(
            DocFile.org_node_id == org_node_id,
            DocFile.is_deleted.is_(False),
        )
    )
    return list(result.all())
