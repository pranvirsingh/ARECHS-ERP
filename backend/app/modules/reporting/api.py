"""Public interface for Reporting module."""
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.reporting.models import RptSavedReport


async def get_report(db: AsyncSession, report_id: UUID) -> RptSavedReport | None:
    return await db.get(RptSavedReport, report_id)
