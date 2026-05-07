"""Internal helper for resolving contact IDs to recipient dicts for campaign sending."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sales.models import SalesContact


async def resolve_contacts(
    db: AsyncSession, contact_ids: list[str]
) -> list[dict]:
    """Resolve a list of contact ID strings to recipient dicts for campaign sending.

    Returns a list of dicts with keys: email, name, company, contact_id.
    Skips contacts without an email address.
    """
    if not contact_ids:
        return []

    uuids = [uuid.UUID(cid) for cid in contact_ids]
    result = await db.execute(
        select(SalesContact).where(
            SalesContact.id.in_(uuids),
            SalesContact.is_active == True,  # noqa: E712
        )
    )
    contacts = result.scalars().all()

    recipients = []
    for c in contacts:
        if not c.email:
            continue
        recipients.append({
            "email": c.email,
            "name": c.full_name or f"{c.first_name or ''} {c.last_name or ''}".strip(),
            "company": c.company or "",
            "contact_id": str(c.id),
        })

    return recipients
