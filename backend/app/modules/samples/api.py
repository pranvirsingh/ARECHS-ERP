# backend/app/modules/samples/api.py
"""Public interface for the Samples module. Other modules import from here."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.samples.services import SampleRequisitionService


async def get_sample_status(db: AsyncSession, requisition_id: UUID) -> str | None:
    """Get current workflow status of a sample requisition."""
    svc = SampleRequisitionService(db)
    return await svc.get_sample_status(requisition_id)


async def get_pending_samples_for_step(
    db: AsyncSession, step: int, org_node_ids: list[UUID]
) -> list[dict]:
    """
    Get all sample requisitions pending at a given workflow step.

    Useful for department dashboards:
      step=3 -> QC pending spec approval
      step=6 -> Stores pending packing
      step=7 -> Operations pending dispatch
    """
    svc = SampleRequisitionService(db)
    return await svc.get_pending_samples_for_step(step, org_node_ids)
