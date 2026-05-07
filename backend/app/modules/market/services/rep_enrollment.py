"""Rep enrollment: market_rep_candidate -> outreach sequence.

Flow:
1. Create a sales_contact from the rep (source_system="chemrep", contact_type="rep_agent")
2. Enroll the sales_contact in the specified outreach sequence
3. Log the enrollment to market_rep_outreach
4. Update rep status to "contacted" and last_contacted_at
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketRepCandidate,
    MarketRepOutreach,
)

logger = logging.getLogger(__name__)


async def _get_or_create_contact_for_rep(
    db: AsyncSession,
    rep: MarketRepCandidate,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> uuid.UUID:
    """Create a sales_contact from a rep candidate if one doesn't exist.

    If the rep already has a converted_contact_id, returns that.
    Otherwise creates a new sales_contact with source_system="chemrep".

    Returns the sales_contact.id.
    """
    from app.modules.sales.models import SalesContact

    if rep.converted_contact_id:
        return rep.converted_contact_id

    # Check for existing contact with same email to avoid duplicates
    if rep.email:
        existing = await db.execute(
            select(SalesContact).where(
                SalesContact.email == rep.email,
                SalesContact.source_system == "chemrep",
            )
        )
        existing_contact = existing.scalar_one_or_none()
        if existing_contact:
            return existing_contact.id

    # Parse first/last name
    first_name = rep.first_name or (rep.full_name.split()[0] if rep.full_name else "Unknown")
    last_name = rep.last_name or (
        " ".join(rep.full_name.split()[1:]) if rep.full_name and len(rep.full_name.split()) > 1 else None
    )

    contact = SalesContact(
        org_node_id=org_node_id,
        created_by=user_id,
        owner_id=user_id,
        first_name=first_name,
        last_name=last_name,
        full_name=rep.full_name or first_name,
        email=rep.email,
        phone=rep.mobile_number,
        title=rep.job_title,
        company=rep.company_name,
        website=rep.company_website,
        linkedin_url=rep.linkedin_url,
        contact_type="rep_agent",
        city=rep.city,
        state=rep.state_province,
        country=rep.country,
        source_system="chemrep",
        source_id=str(rep.id),
        tags=["chemrep", "rep_candidate"],
        personal_email=rep.personal_email,
    )
    db.add(contact)
    await db.flush()
    return contact.id


async def enroll_rep_in_sequence(
    db: AsyncSession,
    rep_id: uuid.UUID,
    sequence_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Enroll a rep candidate in an outreach email sequence.

    1. Gets or creates a sales_contact from the rep
    2. Enrolls the contact in the sequence via SequenceService
    3. Logs the enrollment action to market_rep_outreach
    4. Updates rep.status and rep.last_contacted_at

    Returns dict with keys: success, rep_id, contact_id, enrollment_count, reason
    """
    from app.modules.outreach.sequence_service import SequenceService

    rep = await db.get(MarketRepCandidate, rep_id)
    if not rep:
        return {"success": False, "rep_id": str(rep_id), "reason": "rep not found"}

    if not rep.email:
        return {"success": False, "rep_id": str(rep_id), "reason": "rep has no email"}

    if rep.status == "converted":
        return {"success": False, "rep_id": str(rep_id), "reason": "rep already converted"}

    if rep.status == "rejected":
        return {"success": False, "rep_id": str(rep_id), "reason": "rep is rejected"}

    # Create or find the sales_contact
    contact_id = await _get_or_create_contact_for_rep(db, rep, org_node_id, user_id)

    # Enroll in sequence
    svc = SequenceService(db)
    try:
        enrollments = await svc.enroll_contacts(sequence_id, [contact_id])
    except ValueError as e:
        return {"success": False, "rep_id": str(rep_id), "reason": str(e)}

    # Log the outreach action
    outreach_log = MarketRepOutreach(
        rep_id=rep.id,
        channel="email",
        action="sequence_enrolled",
        details=f"Enrolled in sequence {sequence_id}",
        performed_by=user_id,
    )
    db.add(outreach_log)

    # Update rep status
    if rep.status == "new":
        rep.status = "contacted"
    rep.last_contacted_at = datetime.now(timezone.utc)

    await db.commit()

    logger.info(
        "Enrolled rep %s (%s) in sequence %s -> contact %s, %d enrollments",
        rep.id, rep.full_name, sequence_id, contact_id, len(enrollments),
    )
    return {
        "success": True,
        "rep_id": str(rep.id),
        "contact_id": str(contact_id),
        "enrollment_count": len(enrollments),
        "reason": "enrolled",
    }


async def bulk_enroll_reps(
    db: AsyncSession,
    rep_ids: list[uuid.UUID],
    sequence_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[dict]:
    """Enroll multiple reps in a sequence. Returns per-rep result list."""
    results = []
    for rid in rep_ids:
        result = await enroll_rep_in_sequence(db, rid, sequence_id, org_node_id, user_id)
        results.append(result)
    return results
