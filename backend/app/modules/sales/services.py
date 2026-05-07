"""Sales module services.

Contains business logic for contacts, distributors, leads, enquiries,
follow-ups, activities, pipeline/deals, and Tally outstanding lookups.
"""

import hashlib
import logging
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tally_client import TallyBridgeClient, get_tally_client_for_company
from app.modules.sales.models import (
    SalesContact,
    SalesDistributor,
    SalesLead,
    SalesEnquiry,
    SalesFollowUp,
    SalesActivity,
    SalesPipelineStage,
    SalesDeal,
    SalesMatch,
)
from app.modules.sales.schemas import (
    ContactCreate,
    ContactUpdate,
    DistributorCreate,
    DistributorUpdate,
    LeadCreate,
    LeadUpdate,
    EnquiryCreate,
    EnquiryUpdate,
    FollowUpCreate,
    FollowUpUpdate,
    ActivityCreate,
    DealCreate,
    DealUpdate,
)

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------
# Dedup helper
# --------------------------------------------------------------------------

def build_dedupe_key(company: str | None, email: str | None) -> str | None:
    """Generate a deterministic dedup key from company name + email.

    Strategy:
    1. Normalize company name: lowercase, strip whitespace, remove common suffixes
       (Ltd, LLC, Inc, Pvt, Private, Limited, Corp, Co, GmbH, S.A.)
    2. Normalize email: lowercase, strip whitespace
    3. SHA-256 hash of "company|email"

    If both are None/empty, returns None (no dedup possible).
    """
    parts: list[str] = []

    if company and company.strip():
        norm = company.strip().lower()
        for suffix in [
            " pvt. ltd.", " pvt ltd", " pvt. ltd", " private limited",
            " limited", " ltd.", " ltd", " llc", " inc.", " inc",
            " corp.", " corp", " co.", " co", " gmbh", " s.a.",
        ]:
            if norm.endswith(suffix):
                norm = norm[: -len(suffix)]
                break
        parts.append(norm.strip())

    if email and email.strip():
        parts.append(email.strip().lower())

    if not parts:
        return None

    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


# --------------------------------------------------------------------------
# Contact Service
# --------------------------------------------------------------------------

class SalesContactService:
    """Service for unified contact CRUD with dedup support."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_contact(
        self,
        data: ContactCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesContact:
        full_name = f"{data.first_name} {data.last_name or ''}".strip()
        dedupe_key = build_dedupe_key(data.company, data.email)

        # Check for existing contact with same dedup key
        if dedupe_key:
            existing = await self.db.execute(
                select(SalesContact).where(SalesContact.dedupe_key == dedupe_key)
            )
            existing_contact = existing.scalar_one_or_none()
            if existing_contact:
                return existing_contact

        contact = SalesContact(
            org_node_id=org_node_id,
            created_by=user_id,
            owner_id=user_id,
            first_name=data.first_name,
            last_name=data.last_name,
            full_name=full_name,
            email=data.email,
            phone=data.phone,
            title=data.title,
            company=data.company,
            website=data.website,
            linkedin_url=data.linkedin_url,
            contact_type=data.contact_type,
            address=data.address,
            city=data.city,
            state=data.state,
            country=data.country,
            postal_code=data.postal_code,
            tags=data.tags,
            priority=data.priority,
            next_action=data.next_action,
            follow_up_at=data.follow_up_at,
            notes=data.notes,
            distributor_id=data.distributor_id,
            tally_ledger_name=data.tally_ledger_name,
            dedupe_key=dedupe_key,
            source_system="manual",
        )
        self.db.add(contact)
        await self.db.commit()
        await self.db.refresh(contact)
        return contact

    async def list_contacts(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 50,
        search: str | None = None,
        contact_type: str | None = None,
        tags: list[str] | None = None,
    ) -> tuple[list[SalesContact], int]:
        query = select(SalesContact).where(
            SalesContact.org_node_id.in_(org_node_ids),
            SalesContact.is_active.is_(True),
        )

        if search:
            search_pattern = f"%{search}%"
            query = query.where(
                or_(
                    SalesContact.full_name.ilike(search_pattern),
                    SalesContact.email.ilike(search_pattern),
                    SalesContact.company.ilike(search_pattern),
                    SalesContact.phone.ilike(search_pattern),
                )
            )

        if contact_type:
            query = query.where(SalesContact.contact_type == contact_type)

        if tags:
            # Filter contacts that have at least one of the requested tags
            for tag in tags:
                query = query.where(SalesContact.tags.contains([tag]))

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        # Paginate
        query = query.order_by(SalesContact.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_contact(self, contact_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> SalesContact | None:
        query = select(SalesContact).where(SalesContact.id == contact_id)
        if org_node_ids is not None:
            query = query.where(SalesContact.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def update_contact(
        self, contact_id: uuid.UUID, data: ContactUpdate, user_id: uuid.UUID
    ) -> SalesContact | None:
        contact = await self.get_contact(contact_id)
        if not contact:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(contact, key, value)

        # Recalculate full_name if name fields changed
        if "first_name" in update_data or "last_name" in update_data:
            contact.full_name = f"{contact.first_name} {contact.last_name or ''}".strip()

        # Recalculate dedupe key if company or email changed
        if "company" in update_data or "email" in update_data:
            contact.dedupe_key = build_dedupe_key(contact.company, contact.email)

        contact.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(contact)
        return contact

    async def search_contacts(
        self,
        org_node_ids: list[uuid.UUID],
        query_str: str,
        limit: int = 20,
    ) -> list[SalesContact]:
        """Quick search for contact autocomplete. Searches name, email, company."""
        pattern = f"%{query_str}%"
        result = await self.db.execute(
            select(SalesContact)
            .where(
                SalesContact.org_node_id.in_(org_node_ids),
                SalesContact.is_active.is_(True),
                or_(
                    SalesContact.full_name.ilike(pattern),
                    SalesContact.email.ilike(pattern),
                    SalesContact.company.ilike(pattern),
                ),
            )
            .order_by(SalesContact.full_name)
            .limit(limit)
        )
        return list(result.scalars().all())


# --------------------------------------------------------------------------
# Distributor Service
# --------------------------------------------------------------------------

class SalesDistributorService:
    """Service for distributor CRUD."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_distributor(
        self,
        data: DistributorCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesDistributor:
        distributor = SalesDistributor(
            org_node_id=org_node_id,
            created_by=user_id,
            company_name=data.company_name,
            website=data.website,
            phone=data.phone,
            email=data.email,
            address=data.address,
            city=data.city,
            state=data.state,
            country=data.country,
            region=data.region,
            postal_code=data.postal_code,
            specialization=data.specialization,
            business_units=data.business_units,
            target_industries=data.target_industries,
            has_website=bool(data.website),
            source_system="manual",
        )
        self.db.add(distributor)
        await self.db.commit()
        await self.db.refresh(distributor)
        return distributor

    async def list_distributors(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 50,
        region: str | None = None,
        business_unit: str | None = None,
        search: str | None = None,
    ) -> tuple[list[SalesDistributor], int]:
        query = select(SalesDistributor).where(
            SalesDistributor.org_node_id.in_(org_node_ids),
            SalesDistributor.is_active.is_(True),
        )

        if region:
            query = query.where(SalesDistributor.region == region)
        if business_unit:
            query = query.where(SalesDistributor.business_units.contains([business_unit]))
        if search:
            pattern = f"%{search}%"
            query = query.where(
                or_(
                    SalesDistributor.company_name.ilike(pattern),
                    SalesDistributor.city.ilike(pattern),
                    SalesDistributor.country.ilike(pattern),
                )
            )

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(SalesDistributor.company_name)
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_distributor(self, distributor_id: uuid.UUID) -> SalesDistributor | None:
        result = await self.db.execute(
            select(SalesDistributor).where(SalesDistributor.id == distributor_id)
        )
        return result.scalar_one_or_none()

    async def update_distributor(
        self, distributor_id: uuid.UUID, data: DistributorUpdate, user_id: uuid.UUID
    ) -> SalesDistributor | None:
        distributor = await self.get_distributor(distributor_id)
        if not distributor:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(distributor, key, value)

        distributor.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(distributor)
        return distributor

    async def get_geo_data(
        self,
        org_node_ids: list[uuid.UUID],
        business_unit: str | None = None,
        country: str | None = None,
        classification_status: str | None = None,
    ) -> list[SalesDistributor]:
        """Return distributors with lat/lng for the coverage map."""
        query = select(SalesDistributor).where(
            SalesDistributor.org_node_id.in_(org_node_ids),
            SalesDistributor.is_active.is_(True),
            SalesDistributor.latitude.isnot(None),
            SalesDistributor.longitude.isnot(None),
        )

        if business_unit:
            query = query.where(SalesDistributor.business_units.contains([business_unit]))
        if country:
            query = query.where(SalesDistributor.country == country)
        if classification_status:
            query = query.where(SalesDistributor.scrape_status == classification_status)

        result = await self.db.execute(query.order_by(SalesDistributor.company_name))
        return list(result.scalars().all())


# --------------------------------------------------------------------------
# Lead Service
# --------------------------------------------------------------------------

class SalesLeadService:
    """Service for lead CRUD."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_lead(
        self,
        data: LeadCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesLead:
        lead = SalesLead(
            org_node_id=org_node_id,
            created_by=user_id,
            assigned_to=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(lead)
        await self.db.commit()
        await self.db.refresh(lead)
        return lead

    async def list_leads(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        assigned_to: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[SalesLead], int]:
        query = select(SalesLead).where(SalesLead.org_node_id.in_(org_node_ids))

        if status:
            query = query.where(SalesLead.status == status)
        if assigned_to:
            query = query.where(SalesLead.assigned_to == assigned_to)

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(SalesLead.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_lead(self, lead_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> SalesLead | None:
        query = select(SalesLead).where(SalesLead.id == lead_id)
        if org_node_ids is not None:
            query = query.where(SalesLead.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def update_lead(
        self, lead_id: uuid.UUID, data: LeadUpdate, user_id: uuid.UUID
    ) -> SalesLead | None:
        lead = await self.get_lead(lead_id)
        if not lead:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(lead, key, value)

        lead.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(lead)
        return lead


# --------------------------------------------------------------------------
# Enquiry Service
# --------------------------------------------------------------------------

class SalesEnquiryService:
    """Service for enquiry CRUD."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_enquiry(
        self,
        data: EnquiryCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesEnquiry:
        enquiry = SalesEnquiry(
            org_node_id=org_node_id,
            created_by=user_id,
            taken_by=user_id,
            assigned_to=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(enquiry)
        await self.db.commit()
        await self.db.refresh(enquiry)
        return enquiry

    async def list_enquiries(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 50,
        created_by_in: list[uuid.UUID] | None = None,
    ) -> tuple[list[SalesEnquiry], int]:
        query = select(SalesEnquiry).where(SalesEnquiry.org_node_id.in_(org_node_ids))

        if status:
            query = query.where(SalesEnquiry.status == status)
        if created_by_in is not None:
            query = query.where(SalesEnquiry.created_by.in_(created_by_in))

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(SalesEnquiry.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_enquiry(self, enquiry_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> SalesEnquiry | None:
        query = select(SalesEnquiry).where(SalesEnquiry.id == enquiry_id)
        if org_node_ids is not None:
            query = query.where(SalesEnquiry.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def update_enquiry(
        self, enquiry_id: uuid.UUID, data: EnquiryUpdate, user_id: uuid.UUID
    ) -> SalesEnquiry | None:
        enquiry = await self.get_enquiry(enquiry_id)
        if not enquiry:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(enquiry, key, value)

        enquiry.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(enquiry)
        return enquiry


# --------------------------------------------------------------------------
# Follow-Up Service
# --------------------------------------------------------------------------

class SalesFollowUpService:
    """Service for follow-up scheduling and completion."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_follow_up(
        self,
        data: FollowUpCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesFollowUp:
        follow_up = SalesFollowUp(
            org_node_id=org_node_id,
            created_by=user_id,
            contact_id=data.contact_id,
            enquiry_id=data.enquiry_id,
            assigned_to=data.assigned_to,
            scheduled_at=data.scheduled_at,
            follow_up_type=data.follow_up_type,
            notes=data.notes,
        )
        self.db.add(follow_up)
        await self.db.commit()
        await self.db.refresh(follow_up)
        return follow_up

    async def list_follow_ups(
        self,
        org_node_ids: list[uuid.UUID],
        assigned_to: uuid.UUID | None = None,
        pending_only: bool = False,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[SalesFollowUp], int]:
        query = select(SalesFollowUp).where(
            SalesFollowUp.org_node_id.in_(org_node_ids),
        )

        if assigned_to:
            query = query.where(SalesFollowUp.assigned_to == assigned_to)
        if pending_only:
            query = query.where(SalesFollowUp.completed_at.is_(None))

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(SalesFollowUp.scheduled_at)
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_follow_up(
        self, follow_up_id: uuid.UUID, data: FollowUpUpdate, user_id: uuid.UUID
    ) -> SalesFollowUp | None:
        result = await self.db.execute(
            select(SalesFollowUp).where(SalesFollowUp.id == follow_up_id)
        )
        follow_up = result.scalar_one_or_none()
        if not follow_up:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(follow_up, key, value)

        follow_up.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(follow_up)
        return follow_up


# --------------------------------------------------------------------------
# Activity Service
# --------------------------------------------------------------------------

class SalesActivityService:
    """Service for logging activities on sales entities."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def log_activity(
        self,
        data: ActivityCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesActivity:
        activity = SalesActivity(
            org_node_id=org_node_id,
            created_by=user_id,
            entity_type=data.entity_type,
            entity_id=data.entity_id,
            activity_type=data.activity_type,
            subject=data.subject,
            body=data.body,
            metadata=data.metadata,
        )
        self.db.add(activity)
        await self.db.commit()
        await self.db.refresh(activity)
        return activity

    async def list_activities(
        self,
        entity_type: str,
        entity_id: uuid.UUID,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[SalesActivity], int]:
        query = select(SalesActivity).where(
            SalesActivity.entity_type == entity_type,
            SalesActivity.entity_id == entity_id,
        )

        count_query = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_query)).scalar() or 0

        query = query.order_by(SalesActivity.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total


# --------------------------------------------------------------------------
# Pipeline / Deal Service
# --------------------------------------------------------------------------

class SalesPipelineService:
    """Service for deal pipeline / Kanban operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_board(self, org_node_ids: list[uuid.UUID]) -> list[dict]:
        """Get Kanban board: stages with their deals."""
        stages_result = await self.db.execute(
            select(SalesPipelineStage)
            .where(
                SalesPipelineStage.org_node_id.in_(org_node_ids),
                SalesPipelineStage.is_active.is_(True),
            )
            .order_by(SalesPipelineStage.sort_order)
        )
        board = []
        for stage in stages_result.scalars().all():
            deals_result = await self.db.execute(
                select(SalesDeal)
                .where(SalesDeal.stage_id == stage.id)
                .order_by(SalesDeal.created_at.desc())
            )
            deals = list(deals_result.scalars().all())
            total_value = sum(d.value or 0 for d in deals)
            board.append({
                "stage": stage,
                "deals": deals,
                "total_value": total_value,
            })
        return board

    async def create_deal(
        self,
        data: DealCreate,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SalesDeal:
        deal = SalesDeal(
            org_node_id=org_node_id,
            created_by=user_id,
            owner_id=user_id,
            title=data.title,
            contact_id=data.contact_id,
            distributor_id=data.distributor_id,
            enquiry_id=data.enquiry_id,
            stage_id=data.stage_id,
            value=data.value,
            currency=data.currency,
            probability=data.probability,
            expected_close=data.expected_close,
            notes=data.notes,
        )
        self.db.add(deal)
        await self.db.commit()
        await self.db.refresh(deal)
        return deal

    async def update_deal(
        self, deal_id: uuid.UUID, data: DealUpdate, user_id: uuid.UUID
    ) -> SalesDeal | None:
        result = await self.db.execute(
            select(SalesDeal).where(SalesDeal.id == deal_id)
        )
        deal = result.scalar_one_or_none()
        if not deal:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(deal, key, value)

        deal.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(deal)
        return deal

    async def move_deal(
        self, deal_id: uuid.UUID, new_stage_id: uuid.UUID, user_id: uuid.UUID
    ) -> SalesDeal | None:
        result = await self.db.execute(
            select(SalesDeal).where(SalesDeal.id == deal_id)
        )
        deal = result.scalar_one_or_none()
        if not deal:
            return None
        deal.stage_id = new_stage_id
        deal.updated_by = user_id
        await self.db.commit()
        await self.db.refresh(deal)
        return deal


# --------------------------------------------------------------------------
# Tally Outstanding Service
# --------------------------------------------------------------------------

class SalesTallyService:
    """Read customer outstanding from Tally Bridge for the sales dashboard."""

    def __init__(self, tally_client: TallyBridgeClient):
        self.tally = tally_client

    async def get_customer_outstanding(
        self, tally_company_name: str, ledger_name: str
    ) -> float | None:
        """Fetch outstanding amount for a customer ledger from Tally Bridge.

        Uses the TallyBridgeClient.get_outstanding_receivables method which
        returns a list of receivable entries. Matches by ledger name.
        Returns None if Tally Bridge is unavailable or ledger not found.
        """
        try:
            receivables = await self.tally.get_outstanding_receivables(
                company=tally_company_name,
            )
            for entry in receivables:
                entry_ledger = entry.get("ledger_name", "") or entry.get("name", "")
                if entry_ledger.lower() == ledger_name.lower():
                    return float(entry.get("amount", 0.0))
        except Exception:
            logger.warning("Tally Bridge unavailable for outstanding lookup")
        return None

    @staticmethod
    async def get_outstanding_for_contact(
        db: AsyncSession, contact: SalesContact
    ) -> float | None:
        """Convenience: resolve Tally client from org node, then look up outstanding."""
        if not contact.tally_ledger_name:
            return None

        client_info = await get_tally_client_for_company(db, contact.org_node_id)
        if not client_info:
            return None

        tally_client, tally_company_name = client_info
        svc = SalesTallyService(tally_client)
        return await svc.get_customer_outstanding(tally_company_name, contact.tally_ledger_name)
