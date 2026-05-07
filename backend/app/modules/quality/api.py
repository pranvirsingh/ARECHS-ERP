# backend/app/modules/quality/api.py
"""Public interface for the Quality module. Other modules import from here."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.quality.services import QualityService


async def get_batch_test_status(db: AsyncSession, batch_id: UUID) -> dict | None:
    """Get QC/QA approval status for a production batch."""
    svc = QualityService(db)
    return await svc.get_batch_test_status(batch_id)


async def is_batch_approved(db: AsyncSession, batch_id: UUID) -> bool:
    """Check if a batch has passed both QC and QA approval."""
    svc = QualityService(db)
    return await svc.is_batch_fully_approved(batch_id)


async def get_coa_for_batch(db: AsyncSession, batch_id: UUID) -> dict | None:
    """Get Certificate of Analysis for a batch."""
    svc = QualityService(db)
    return await svc.get_coa(batch_id)
