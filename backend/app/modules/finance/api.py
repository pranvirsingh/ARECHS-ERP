"""Public interface for Finance module."""
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.finance.models import FinBudget, FinTallySnapshot


async def get_budget(db: AsyncSession, budget_id: UUID) -> FinBudget | None:
    return await db.get(FinBudget, budget_id)


async def get_latest_tally_snapshot(
    db: AsyncSession, org_node_id: UUID, snapshot_type: str
) -> FinTallySnapshot | None:
    return await db.scalar(
        select(FinTallySnapshot)
        .where(
            FinTallySnapshot.org_node_id == org_node_id,
            FinTallySnapshot.snapshot_type == snapshot_type,
        )
        .order_by(FinTallySnapshot.fetched_at.desc())
        .limit(1)
    )
