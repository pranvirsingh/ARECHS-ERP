"""Public interface for the Sales module.

Other modules (Outreach, Analytics, etc.) should import from here,
never from models or services directly. This keeps inter-module
coupling to a thin, stable API surface.
"""

import uuid
from typing import Optional

from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sales.models import SalesContact, SalesDistributor, SalesDeal
from app.core.tally_client import get_tally_client_for_company
from app.modules.sales.services import SalesTallyService


async def get_contact_by_id(
    db: AsyncSession, contact_id: uuid.UUID
) -> Optional[SalesContact]:
    """Retrieve a contact by ID.

    Used by Outreach module to resolve recipients.
    """
    result = await db.execute(
        select(SalesContact).where(SalesContact.id == contact_id)
    )
    return result.scalar_one_or_none()


async def get_contact_by_email(
    db: AsyncSession, email: str
) -> Optional[SalesContact]:
    """Retrieve a contact by email.

    Used by Outreach module for reply matching.
    """
    result = await db.execute(
        select(SalesContact).where(
            SalesContact.email == email.lower().strip()
        )
    )
    return result.scalar_one_or_none()


async def get_contacts_by_filter(
    db: AsyncSession,
    org_node_ids: list[uuid.UUID],
    contact_type: Optional[str] = None,
    company: Optional[str] = None,
    tags: Optional[list[str]] = None,
    limit: int = 100,
) -> list[SalesContact]:
    """Retrieve contacts matching a set of filters.

    Used by Outreach module to build campaign recipient lists,
    and by Analytics for segment queries.
    """
    query = select(SalesContact).where(
        SalesContact.org_node_id.in_(org_node_ids),
        SalesContact.is_active.is_(True),
    )

    if contact_type:
        query = query.where(SalesContact.contact_type == contact_type)
    if company:
        query = query.where(SalesContact.company.ilike(f"%{company}%"))
    if tags:
        for tag in tags:
            query = query.where(SalesContact.tags.contains([tag]))

    query = query.order_by(SalesContact.full_name).limit(limit)
    result = await db.execute(query)
    return list(result.scalars().all())


async def update_contact_engagement(
    db: AsyncSession,
    contact_id: uuid.UUID,
    email_status: str,
    last_email_sent: Optional[str] = None,
    last_email_replied: Optional[str] = None,
) -> None:
    """Update email engagement fields on a contact.

    Called by Outreach module after email sends and reply detection.
    Updates email_status (never_contacted, sent, opened, clicked, replied)
    and optionally the last_email_sent / last_email_replied timestamps.
    """
    result = await db.execute(
        select(SalesContact).where(SalesContact.id == contact_id)
    )
    contact = result.scalar_one_or_none()
    if contact:
        contact.email_status = email_status
        if last_email_sent:
            contact.last_email_sent = last_email_sent
        if last_email_replied:
            contact.last_email_replied = last_email_replied
        await db.commit()


async def update_pipeline_stage(
    db: AsyncSession,
    deal_id: uuid.UUID,
    new_stage_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Optional[SalesDeal]:
    """Move a deal to a new pipeline stage.

    Used by automation rules (e.g., auto-advance deal on reply detected).
    Returns the updated deal or None if not found.
    """
    result = await db.execute(
        select(SalesDeal).where(SalesDeal.id == deal_id)
    )
    deal = result.scalar_one_or_none()
    if not deal:
        return None

    deal.stage_id = new_stage_id
    deal.updated_by = user_id
    await db.commit()
    await db.refresh(deal)
    return deal


async def get_customer_outstanding(
    db: AsyncSession,
    contact_id: uuid.UUID,
) -> Optional[float]:
    """Fetch Tally outstanding for a contact's linked ledger.

    Used by dashboard widgets and contact detail views.
    Returns the outstanding amount in INR, or None if unavailable.
    """
    result = await db.execute(
        select(SalesContact).where(SalesContact.id == contact_id)
    )
    contact = result.scalar_one_or_none()
    if not contact or not contact.tally_ledger_name:
        return None

    client_info = await get_tally_client_for_company(db, contact.org_node_id)
    if not client_info:
        return None

    tally_client, tally_company_name = client_info
    svc = SalesTallyService(tally_client)
    return await svc.get_customer_outstanding(
        tally_company_name, contact.tally_ledger_name
    )


async def get_distributor_by_id(
    db: AsyncSession, distributor_id: uuid.UUID
) -> Optional[SalesDistributor]:
    """Retrieve a distributor by ID.

    Used by Outreach module to resolve distributor context for campaigns.
    """
    result = await db.execute(
        select(SalesDistributor).where(SalesDistributor.id == distributor_id)
    )
    return result.scalar_one_or_none()
