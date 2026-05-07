"""Rep conversion: market_rep_candidate -> sales_contact (permanent).

When a rep is converted:
1. Creates (or reuses) a sales_contact with source_system="chemrep", contact_type="rep_agent"
2. Sets market_rep_candidate.status = "converted"
3. Sets market_rep_candidate.converted_contact_id
4. Transfers company assignments from market_rep_company_link into sales_contact metadata
"""

import json
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.market.models import (
    MarketRepCandidate,
    MarketRepCompanyLink,
    MarketRepOutreach,
    MarketCompany,
)

logger = logging.getLogger(__name__)


async def convert_rep(
    db: AsyncSession,
    rep_id: uuid.UUID,
    org_node_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict:
    """Convert a rep candidate into a permanent sales_contact.

    Args:
        db: async session
        rep_id: market_rep_candidate.id
        org_node_id: org node for the new sales_contact
        user_id: the user performing the conversion

    Returns:
        dict with keys: success, rep_id, contact_id, companies_transferred, reason
    """
    from app.modules.sales.models import SalesContact

    rep = await db.execute(
        select(MarketRepCandidate)
        .where(MarketRepCandidate.id == rep_id)
        .options(selectinload(MarketRepCandidate.company_links))
    )
    rep = rep.scalar_one_or_none()
    if not rep:
        return {"success": False, "rep_id": str(rep_id), "reason": "rep not found"}

    if rep.status == "converted" and rep.converted_contact_id:
        return {
            "success": False,
            "rep_id": str(rep_id),
            "contact_id": str(rep.converted_contact_id),
            "reason": "already converted",
        }

    # Build company assignment metadata from rep_company_links
    company_assignments = []
    for link in rep.company_links:
        company = await db.get(MarketCompany, link.company_id)
        company_assignments.append({
            "market_company_id": str(link.company_id),
            "company_name": company.name if company else "unknown",
            "distance_km": float(link.distance_km) if link.distance_km else None,
            "match_score": float(link.match_score) if link.match_score else None,
            "is_primary": link.is_primary,
        })

    # Check for existing contact with same email
    contact = None
    if rep.email:
        existing = await db.execute(
            select(SalesContact).where(
                SalesContact.email == rep.email,
                SalesContact.source_system == "chemrep",
            )
        )
        contact = existing.scalar_one_or_none()

    if not contact:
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
            tags=["chemrep", "converted_rep"],
            personal_email=rep.personal_email,
            notes=f"Converted from Market Map rep candidate. Score: {rep.final_score}. "
                  f"Companies assigned: {len(company_assignments)}.",
        )
        db.add(contact)
        await db.flush()

    # Store company assignments in contact notes
    if company_assignments:
        assignment_summary = json.dumps(company_assignments)
        existing_notes = contact.notes or ""
        contact.notes = (
            existing_notes + "\n\n--- Assigned Companies ---\n" + assignment_summary
        ).strip()

    # Mark rep as converted
    rep.status = "converted"
    rep.converted_contact_id = contact.id

    # Log the conversion
    outreach_log = MarketRepOutreach(
        rep_id=rep.id,
        channel="email",
        action="converted",
        details=f"Converted to sales_contact {contact.id}. {len(company_assignments)} companies transferred.",
        performed_by=user_id,
    )
    db.add(outreach_log)

    await db.commit()
    await db.refresh(contact)

    logger.info(
        "Converted rep %s (%s) -> sales_contact %s, %d companies transferred",
        rep.id, rep.full_name, contact.id, len(company_assignments),
    )
    return {
        "success": True,
        "rep_id": str(rep.id),
        "contact_id": str(contact.id),
        "companies_transferred": len(company_assignments),
        "reason": "converted",
    }
