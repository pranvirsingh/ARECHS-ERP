"""Apollo API enrichment placeholder.

Uses dummy API keys initially. Full enrichment deferred per spec.
When ready, port the 3-tier dedup logic from Enrichment Gateway:
- apollo_id match
- email match
- SHA256 dedupe_key match

This service also handles the credit audit trail (out_enrichment_log).
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.models import OutEnrichmentLog

logger = logging.getLogger(__name__)

DUMMY_API_KEY = "dummy-apollo-key-replace-when-ready"


class EnrichmentService:
    """Placeholder enrichment service with dummy API key.

    When Apollo is configured:
    1. Replace DUMMY_API_KEY with real key from settings
    2. Call Apollo People Search API at https://api.apollo.io/v1/people/search
    3. Call Apollo People Enrich API at https://api.apollo.io/v1/people/match
    4. Dedup via apollo_id -> email -> SHA256 dedupe_key
    5. Log every call to out_enrichment_log for credit tracking
    """

    def __init__(self, db: AsyncSession | None = None):
        self.db = db

    async def search_person(
        self,
        email: str | None = None,
        company: str | None = None,
        name: str | None = None,
    ) -> dict:
        """Search for a person via Apollo. Returns empty result with dummy key."""
        logger.info(
            "Enrichment search called (dummy mode): email=%s, company=%s",
            email,
            company,
        )

        if self.db:
            log_entry = OutEnrichmentLog(
                provider="apollo",
                request_type="search",
                request_data={"email": email, "company": company, "name": name},
                response_data=None,
                credits_used=0,
                status="dummy",
                error_message="Apollo enrichment not configured. Using dummy key.",
            )
            self.db.add(log_entry)
            await self.db.commit()

        return {
            "status": "dummy",
            "message": "Apollo enrichment not configured. Replace DUMMY_API_KEY with real key.",
            "results": [],
        }

    async def enrich_contact(self, contact_id: str, email: str) -> dict:
        """Enrich a contact via Apollo. Returns empty result with dummy key."""
        logger.info("Enrichment called (dummy mode) for contact %s", contact_id)

        if self.db:
            log_entry = OutEnrichmentLog(
                contact_id=uuid.UUID(contact_id) if contact_id else None,
                provider="apollo",
                request_type="enrich",
                request_data={"email": email},
                response_data=None,
                credits_used=0,
                status="dummy",
                error_message="Apollo enrichment not configured. Using dummy key.",
            )
            self.db.add(log_entry)
            await self.db.commit()

        return {
            "status": "dummy",
            "enriched": False,
        }

    async def get_enrichment_logs(
        self, contact_id: uuid.UUID | None = None, limit: int = 50
    ) -> list[dict]:
        """Retrieve enrichment audit logs."""
        if not self.db:
            return []

        from sqlalchemy import select

        query = select(OutEnrichmentLog).order_by(
            OutEnrichmentLog.created_at.desc()
        )
        if contact_id:
            query = query.where(OutEnrichmentLog.contact_id == contact_id)
        query = query.limit(limit)

        result = await self.db.execute(query)
        logs = result.scalars().all()
        return [
            {
                "id": str(log.id),
                "contact_id": str(log.contact_id) if log.contact_id else None,
                "provider": log.provider,
                "request_type": log.request_type,
                "credits_used": log.credits_used,
                "status": log.status,
                "error_message": log.error_message,
                "created_at": str(log.created_at) if log.created_at else None,
            }
            for log in logs
        ]
