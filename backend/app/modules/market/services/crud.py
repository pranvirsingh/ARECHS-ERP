"""Market Map module services. Basic CRUD for market entities."""

import logging
import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.market.models import (
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketFacility,
    MarketLicense,
    MarketChemistryEdge,
    MarketEvidence,
    MarketRepCandidate,
    MarketRepCompanyLink,
    MarketRepOutreach,
    MarketSourceRun,
    MarketCoverageSnapshot,
)
from app.modules.market.services.scope_filter import (
    apply_company_vertical_scope,
    apply_rep_vertical_fit_scope,
)

logger = logging.getLogger(__name__)


class ChemistryService:
    """Read-only access to chemistry taxonomy."""

    @staticmethod
    async def list_families(db: AsyncSession) -> list[MarketChemistryFamily]:
        result = await db.execute(
            select(MarketChemistryFamily)
            .options(selectinload(MarketChemistryFamily.molecules))
            .order_by(MarketChemistryFamily.name)
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_family(db: AsyncSession, family_id: uuid.UUID) -> MarketChemistryFamily | None:
        result = await db.execute(
            select(MarketChemistryFamily)
            .where(MarketChemistryFamily.id == family_id)
            .options(selectinload(MarketChemistryFamily.molecules))
        )
        return result.scalar_one_or_none()


class CompanyService:
    """CRUD for market companies."""

    @staticmethod
    async def list_companies(
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
        vertical: Optional[str] = None,
        tier: Optional[str] = None,
        country: Optional[str] = None,
        search: Optional[str] = None,
        promoted: Optional[bool] = None,
        relationship_type: Optional[str] = None,
        contacted: Optional[str] = None,
        types: Optional[list[str]] = None,
        visible_verticals: Optional[list[str]] = None,
    ) -> tuple[list[MarketCompany], int]:
        query = select(MarketCompany)

        if relationship_type:
            query = query.where(MarketCompany.relationship_type == relationship_type)
        if types:
            # types is a unified filter that matches EITHER relationship_type OR company_type
            from sqlalchemy import or_
            query = query.where(
                or_(
                    MarketCompany.relationship_type.in_(types),
                    MarketCompany.company_type.in_(types),
                )
            )
        if vertical:
            query = query.where(MarketCompany.verticals.contains([vertical]))
        if tier:
            query = query.where(MarketCompany.tier == tier)
        if country:
            query = query.where(MarketCompany.country == country)
        if search:
            query = query.where(MarketCompany.name.ilike(f"%{search}%"))
        if promoted is True:
            query = query.where(MarketCompany.promoted_to_sales_at.is_not(None))
        elif promoted is False:
            query = query.where(MarketCompany.promoted_to_sales_at.is_(None))
        if contacted == "true":
            query = query.where(MarketCompany.promoted_to_sales_at.is_not(None))
        elif contacted == "false":
            query = query.where(MarketCompany.promoted_to_sales_at.is_(None))

        query = apply_company_vertical_scope(query, visible_verticals)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await db.execute(count_q)).scalar() or 0

        query = query.order_by(MarketCompany.name)
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await db.execute(query)
        return list(result.scalars().all()), total

    @staticmethod
    async def get_company(db: AsyncSession, company_id: uuid.UUID) -> MarketCompany | None:
        result = await db.execute(
            select(MarketCompany)
            .where(MarketCompany.id == company_id)
            .options(
                selectinload(MarketCompany.facilities).selectinload(MarketFacility.licenses),
                selectinload(MarketCompany.facilities).selectinload(MarketFacility.chemistry_edges),
                selectinload(MarketCompany.business_units),
            )
        )
        return result.scalar_one_or_none()


class RepService:
    """CRUD for rep candidates."""

    @staticmethod
    async def list_reps(
        db: AsyncSession,
        page: int = 1,
        page_size: int = 25,
        status: Optional[str] = None,
        min_score: Optional[int] = None,
        country: Optional[str] = None,
        visible_verticals: Optional[list[str]] = None,
    ) -> tuple[list[MarketRepCandidate], int]:
        query = select(MarketRepCandidate)

        if status:
            query = query.where(MarketRepCandidate.status == status)
        if min_score is not None:
            query = query.where(MarketRepCandidate.final_score >= min_score)
        if country:
            query = query.where(MarketRepCandidate.country == country)
        query = apply_rep_vertical_fit_scope(query, visible_verticals)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await db.execute(count_q)).scalar() or 0

        query = query.order_by(MarketRepCandidate.final_score.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await db.execute(query)
        return list(result.scalars().all()), total

    @staticmethod
    async def get_rep(db: AsyncSession, rep_id: uuid.UUID) -> MarketRepCandidate | None:
        result = await db.execute(
            select(MarketRepCandidate)
            .where(MarketRepCandidate.id == rep_id)
            .options(
                selectinload(MarketRepCandidate.company_links),
                selectinload(MarketRepCandidate.outreach_logs),
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def log_outreach(
        db: AsyncSession,
        rep_id: uuid.UUID,
        channel: str,
        action: str,
        details: str | None = None,
        performed_by: uuid.UUID | None = None,
    ) -> MarketRepOutreach:
        log = MarketRepOutreach(
            rep_id=rep_id,
            channel=channel,
            action=action,
            details=details,
            performed_by=performed_by,
        )
        db.add(log)
        await db.flush()
        return log


class PipelineService:
    """Source run tracking and coverage snapshots."""

    @staticmethod
    async def list_runs(
        db: AsyncSession, limit: int = 20
    ) -> list[MarketSourceRun]:
        result = await db.execute(
            select(MarketSourceRun)
            .order_by(MarketSourceRun.started_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_latest_coverage(db: AsyncSession) -> list[MarketCoverageSnapshot]:
        # Get most recent snapshot date
        latest_date = await db.execute(
            select(func.max(MarketCoverageSnapshot.snapshot_date))
        )
        max_date = latest_date.scalar()
        if not max_date:
            return []

        result = await db.execute(
            select(MarketCoverageSnapshot)
            .where(MarketCoverageSnapshot.snapshot_date == max_date)
            .order_by(
                MarketCoverageSnapshot.vertical,
                MarketCoverageSnapshot.tier,
                MarketCoverageSnapshot.country,
            )
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_dashboard_stats(db: AsyncSession) -> dict:
        companies = (await db.execute(select(func.count(MarketCompany.id)))).scalar() or 0
        facilities = (await db.execute(select(func.count(MarketFacility.id)))).scalar() or 0
        edges = (await db.execute(select(func.count(MarketChemistryEdge.id)))).scalar() or 0
        confirmed = (await db.execute(
            select(func.count(MarketChemistryEdge.id))
            .where(MarketChemistryEdge.confidence == "confirmed")
        )).scalar() or 0
        return {
            "total_companies": companies,
            "total_facilities": facilities,
            "total_chemistry_edges": edges,
            "total_confirmed_edges": confirmed,
        }

    @staticmethod
    async def get_coverage_by_vertical(db: AsyncSession) -> list[dict]:
        """Compute coverage by vertical x tier from actual company data."""
        results = []
        for vertical in ["pharma", "hpc", "ff"]:
            for tier in ["tier_1", "tier_2", "tier_3"]:
                r = await db.execute(
                    select(func.count(MarketCompany.id)).where(
                        MarketCompany.verticals.contains([vertical]),
                        MarketCompany.tier == tier,
                    )
                )
                count = r.scalar() or 0

                edge_r = await db.execute(
                    select(func.count(MarketChemistryEdge.id))
                    .join(MarketFacility, MarketFacility.id == MarketChemistryEdge.facility_id)
                    .join(MarketCompany, MarketCompany.id == MarketFacility.company_id)
                    .where(
                        MarketCompany.verticals.contains([vertical]),
                        MarketCompany.tier == tier,
                        MarketChemistryEdge.confidence == "confirmed",
                    )
                )
                edges = edge_r.scalar() or 0

                if count > 0:
                    results.append({
                        "vertical": vertical,
                        "tier": tier,
                        "country": "",
                        "companies_count": count,
                        "facilities_count": 0,
                        "chemistry_edges_count": edges,
                        "confirmed_edges_count": edges,
                    })
        return results
