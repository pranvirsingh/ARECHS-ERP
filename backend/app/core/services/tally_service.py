"""Tally company mapping service.

Manages the mapping between ARECHS OrgNode companies and their
corresponding Tally company names / Tally Bridge URLs.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.tally import TallyCompanyMap


async def map_company_to_tally(
    db: AsyncSession,
    org_node_id: uuid.UUID,
    tally_company_name: str,
    tally_bridge_url: str = "http://localhost:9090",
    mapped_by: uuid.UUID | None = None,
) -> TallyCompanyMap:
    """Create or update the Tally mapping for an ARECHS company.

    If a mapping already exists for *org_node_id* it is updated in place;
    otherwise a new row is inserted.
    """
    result = await db.execute(
        select(TallyCompanyMap).where(TallyCompanyMap.org_node_id == org_node_id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.tally_company_name = tally_company_name
        existing.tally_bridge_url = tally_bridge_url
        existing.mapped_by = mapped_by
    else:
        existing = TallyCompanyMap(
            id=uuid.uuid4(),
            org_node_id=org_node_id,
            tally_company_name=tally_company_name,
            tally_bridge_url=tally_bridge_url,
            mapped_by=mapped_by,
            is_active=True,
        )
        db.add(existing)

    await db.commit()
    await db.refresh(existing)
    return existing


async def get_tally_company_name(
    db: AsyncSession, org_node_id: uuid.UUID
) -> str | None:
    """Return the Tally company name for an ARECHS company, or None."""
    result = await db.execute(
        select(TallyCompanyMap.tally_company_name).where(
            TallyCompanyMap.org_node_id == org_node_id,
            TallyCompanyMap.is_active.is_(True),
        )
    )
    return result.scalar_one_or_none()


async def get_tally_bridge_url(
    db: AsyncSession, org_node_id: uuid.UUID
) -> str | None:
    """Return which Tally Bridge URL to use for an ARECHS company, or None."""
    result = await db.execute(
        select(TallyCompanyMap.tally_bridge_url).where(
            TallyCompanyMap.org_node_id == org_node_id,
            TallyCompanyMap.is_active.is_(True),
        )
    )
    return result.scalar_one_or_none()


async def get_all_mappings(db: AsyncSession) -> list[TallyCompanyMap]:
    """Return all Tally company mappings, newest first."""
    result = await db.execute(
        select(TallyCompanyMap).order_by(TallyCompanyMap.mapped_at.desc())
    )
    return list(result.scalars().all())
