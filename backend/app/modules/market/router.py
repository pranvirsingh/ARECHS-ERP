"""Market Map module HTTP endpoints."""

import uuid
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import (
    get_current_user,
    get_market_visible_verticals,
    require_market_view,
)
from app.modules.market.services.crud import (
    ChemistryService, CompanyService, RepService, PipelineService,
)
from app.modules.market.services.adapters import (
    ApolloOrgAdapter, ApifyLeadsAdapter, ApifyLinkedInAdapter,
)
from app.modules.market.services.playwright_linkedin import (
    LinkedInBrowserManager, _PLAYWRIGHT_AVAILABLE,
)
from app.modules.market.schemas import (
    ChemistryFamilyOut, CompanyOut, CompanyDetail,
    FacilityOut, LicenseOut,
    RepCandidateOut, RepCandidateDetail, RepCompanyLinkOut, RepOutreachOut,
    RepIngestionResult,
    SourceRunOut, CoverageSnapshotOut, MarketDashboard,
    CostSummaryOut, SourceRunDetailOut,
    ApolloOrgSearchRequest, ApifyLeadsRequest, ApifyLinkedInRequest,
    CostEstimateOut,
    PromoteRequest, DismissRequest, PromotionResult, PromotionConfig,
    RepEnrollRequest, BulkRepEnrollRequest, RepEnrollResult,
    RepConvertResult, CustomerMatchResult,
    LinkedInNavigateRequest, LinkedInClickRequest, LinkedInTypeRequest,
    LinkedInKeyRequest, LinkedInScrollRequest, LinkedInSessionStatus,
)
from app.modules.market.services.promotion import (
    promote_company,
    bulk_promote,
    dismiss_company,
    bulk_dismiss,
    undismiss_company,
    list_promotable_companies,
    get_promotion_config,
)
from app.modules.market.services.rep_enrollment import (
    enroll_rep_in_sequence,
    bulk_enroll_reps,
)
from app.modules.market.services.rep_conversion import convert_rep
from app.modules.market.services.customer_matcher import run_customer_match
from app.modules.market.models import (
    MarketRepCandidate, MarketRepCompanyLink, MarketCompany,
    MarketChemistryEdge, MarketChemistryFamily, MarketChemistryMolecule,
    MarketFacility, MarketLicense, MarketRepOutreach,
)
from app.modules.market.services.scope_filter import (
    apply_company_vertical_scope,
    apply_rep_vertical_fit_scope,
)
from app.modules.market.services.coverage import plan_coverage
from app.modules.market.clients.cost_tracker import (
    get_monthly_spend,
    get_cost_summary,
    BudgetExceededError,
)
from app.modules.market.clients.apify import (
    estimate_leads_finder_cost,
    estimate_linkedin_scraper_cost,
)

router = APIRouter(prefix="/api/market", tags=["Market Map"])


def _normalize_phone(phone: str | None) -> str | None:
    """Normalize US phone numbers to +1 format."""
    if not phone:
        return None
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    return phone  # Return as-is if not standard US format


async def _assert_company_in_scope(
    db: AsyncSession,
    company_id: uuid.UUID,
    visible_verticals: list[str] | None,
) -> None:
    """Raise 404 if `company_id` doesn't exist OR is outside the user's scope.

    A 404 is intentional — we don't leak the existence of out-of-scope rows.
    """
    q = select(MarketCompany.id).where(MarketCompany.id == company_id)
    q = apply_company_vertical_scope(q, visible_verticals)
    if not (await db.execute(q)).scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Company not found")


def _rep_in_scope(rep: MarketRepCandidate, visible_verticals: list[str] | None) -> bool:
    """Return True if rep should be visible to a user with the given scope.

    None scope = admin / superadmin (sees everything). Non-None scope requires
    rep.vertical_fit to be a JSONB array intersecting the scope list. Scalar
    legacy rows are excluded for scoped users.
    """
    if visible_verticals is None:
        return True
    vf = rep.vertical_fit if isinstance(rep.vertical_fit, list) else None
    return bool(vf) and any(v in visible_verticals for v in vf)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@router.get("/dashboard", dependencies=[Depends(require_market_view())], response_model=MarketDashboard)
async def get_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    stats = await PipelineService.get_dashboard_stats(db)
    coverage = await PipelineService.get_coverage_by_vertical(db)
    runs = await PipelineService.list_runs(db, limit=10)
    return MarketDashboard(
        **stats,
        coverage=[CoverageSnapshotOut(**c) for c in coverage],
        recent_runs=[SourceRunOut.model_validate(r) for r in runs],
    )


# ---------------------------------------------------------------------------
# Chemistry taxonomy
# ---------------------------------------------------------------------------
@router.get("/chemistry/autocomplete", dependencies=[Depends(require_market_view())])
async def chemistry_autocomplete(
    q: str = Query("", min_length=0),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Autocomplete for chemistry families and molecules.
    Returns up to 20 results: families first, then molecules.
    """
    if not q or not q.strip():
        return []

    q_stripped = q.strip()

    # Families matching q (case-insensitive contains)
    family_rows = (await db.execute(text("""
        SELECT
            f.id::text,
            f.name,
            COUNT(m.id) AS molecule_count
        FROM market_chemistry_family f
        LEFT JOIN market_chemistry_molecule m ON m.family_id = f.id
        WHERE f.name ILIKE :pat
        GROUP BY f.id, f.name
        ORDER BY f.name
        LIMIT 10
    """), {"pat": f"%{q_stripped}%"})).fetchall()

    # Molecules matching q (via name stored in common_names JSONB array or iupac_name)
    mol_rows = (await db.execute(text("""
        SELECT
            mol.id::text,
            mol.cas_number,
            mol.iupac_name,
            mol.common_names,
            fam.name AS family_name
        FROM market_chemistry_molecule mol
        LEFT JOIN market_chemistry_family fam ON fam.id = mol.family_id
        WHERE
            mol.iupac_name ILIKE :pat
            OR mol.cas_number ILIKE :pat
            OR EXISTS (
                SELECT 1
                FROM jsonb_array_elements_text(
                    CASE WHEN mol.common_names IS NOT NULL
                         AND jsonb_typeof(mol.common_names) = 'array'
                    THEN mol.common_names ELSE '[]'::jsonb END
                ) AS cn
                WHERE cn ILIKE :pat
            )
        ORDER BY mol.iupac_name
        LIMIT 15
    """), {"pat": f"%{q_stripped}%"})).fetchall()

    results = []

    for row in family_rows:
        results.append({
            "kind": "family",
            "id": row[0],
            "name": row[1],
            "molecules": row[2],
        })

    for row in mol_rows:
        # Pick display name: first common_name or iupac_name
        common = row[3]
        if isinstance(common, list) and common:
            display_name = common[0]
        elif isinstance(common, str):
            # JSONB returned as string in some driver paths
            import json as _json
            try:
                parsed = _json.loads(common)
                display_name = parsed[0] if parsed else (row[2] or row[1])
            except Exception:
                display_name = row[2] or row[1]
        else:
            display_name = row[2] or row[1]

        results.append({
            "kind": "molecule",
            "id": row[0],
            "name": display_name,
            "cas": row[1],
            "family": row[4],
        })

    return results[:20]


@router.get("/chemistry/{kind}/{chem_id}/usage")
async def chemistry_usage(
    kind: str,
    chem_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    """
    Returns all facilities using the specified chemistry (family or molecule),
    with company info and top 5 nearby RA contacts per facility.
    """
    if kind not in ("family", "molecule"):
        raise HTTPException(status_code=400, detail="kind must be 'family' or 'molecule'")

    # Resolve chemistry name
    chem_name: str | None = None
    if kind == "family":
        row = await db.execute(
            select(MarketChemistryFamily).where(MarketChemistryFamily.id == chem_id)
        )
        fam = row.scalar_one_or_none()
        if not fam:
            raise HTTPException(status_code=404, detail="Chemistry family not found")
        chem_name = fam.name
    else:
        row = await db.execute(
            select(MarketChemistryMolecule).where(MarketChemistryMolecule.id == chem_id)
        )
        mol = row.scalar_one_or_none()
        if not mol:
            raise HTTPException(status_code=404, detail="Chemistry molecule not found")
        common = mol.common_names
        if isinstance(common, list) and common:
            chem_name = common[0]
        else:
            chem_name = mol.iupac_name or mol.cas_number

    # Confidence ordering for SQL CASE
    id_str = str(chem_id)
    if kind == "family":
        where_clause = "e.family_id = :chem_id"
    else:
        where_clause = "e.molecule_id = :chem_id"

    scope_clause = ""
    sql_params: dict = {"chem_id": id_str}
    if visible_verticals is not None:
        scope_clause = " AND c.verticals ?| string_to_array(:vv_csv, ',')"
        sql_params["vv_csv"] = ",".join(visible_verticals)

    facility_rows = (await db.execute(text(f"""
        SELECT DISTINCT ON (f.id)
            f.id::text AS facility_id,
            f.name AS facility_name,
            f.city,
            f.state_province,
            f.country,
            f.latitude,
            f.longitude,
            c.id::text AS company_id,
            c.name AS company_name,
            c.verticals,
            e.confidence,
            CASE e.confidence
                WHEN 'confirmed' THEN 1
                WHEN 'probable'  THEN 2
                WHEN 'possible'  THEN 3
                ELSE 4
            END AS conf_rank
        FROM market_chemistry_edge e
        JOIN market_facility f ON f.id = e.facility_id
        JOIN market_company c ON c.id = f.company_id
        WHERE {where_clause}{scope_clause}
        ORDER BY f.id, conf_rank
    """), sql_params)).fetchall()

    # Sort: confirmed first, then by company name
    facility_rows_sorted = sorted(
        facility_rows,
        key=lambda r: (r[11], r[8]),  # conf_rank, company_name
    )
    facility_rows_sorted = facility_rows_sorted[:100]

    facility_count = len(facility_rows)

    # Build facility list with nearby reps
    facilities_out = []
    for r in facility_rows_sorted:
        fac_id, fac_name, city, state, country, lat, lng, comp_id, comp_name, verticals, confidence, _conf_rank = r

        nearby_reps = []

        if lat is not None and lng is not None:
            rep_rows = (await db.execute(text("""
                SELECT
                    rc.id::text,
                    rc.full_name,
                    rc.job_title,
                    rc.company_name,
                    rc.final_score,
                    (6371 * acos(LEAST(1.0, GREATEST(-1.0,
                        cos(radians(:lat)) * cos(radians(rc.latitude))
                        * cos(radians(rc.longitude) - radians(:lng))
                        + sin(radians(:lat)) * sin(radians(rc.latitude))
                    )))) AS distance_km
                FROM market_rep_candidate rc
                WHERE rc.latitude IS NOT NULL
                  AND rc.longitude IS NOT NULL
                  AND (6371 * acos(LEAST(1.0, GREATEST(-1.0,
                      cos(radians(:lat)) * cos(radians(rc.latitude))
                      * cos(radians(rc.longitude) - radians(:lng))
                      + sin(radians(:lat)) * sin(radians(rc.latitude))
                  )))) <= 500
                ORDER BY distance_km
                LIMIT 5
            """), {"lat": float(lat), "lng": float(lng)})).fetchall()

            for rr in rep_rows:
                nearby_reps.append({
                    "id": rr[0],
                    "name": rr[1],
                    "title": rr[2],
                    "company": rr[3],
                    "score": rr[4],
                    "distance_km": round(float(rr[5]), 1),
                })

        facilities_out.append({
            "facility_id": fac_id,
            "facility_name": fac_name,
            "city": city,
            "state_province": state,
            "country": country,
            "latitude": float(lat) if lat is not None else None,
            "longitude": float(lng) if lng is not None else None,
            "company_id": comp_id,
            "company_name": comp_name,
            "company_vertical": (verticals[0] if isinstance(verticals, list) and verticals else None),
            "confidence": confidence,
            "nearby_reps": nearby_reps,
        })

    return {
        "chemistry": {"kind": kind, "id": id_str, "name": chem_name},
        "facility_count": facility_count,
        "facilities": facilities_out,
    }


@router.get("/chemistry/families", dependencies=[Depends(require_market_view())], response_model=list[ChemistryFamilyOut])
async def list_chemistry_families(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    families = await ChemistryService.list_families(db)
    return [ChemistryFamilyOut.model_validate(f) for f in families]


@router.get("/chemistry/families/{family_id}", dependencies=[Depends(require_market_view())], response_model=ChemistryFamilyOut)
async def get_chemistry_family(
    family_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    family = await ChemistryService.get_family(db, family_id)
    if not family:
        raise HTTPException(status_code=404, detail="Chemistry family not found")
    return ChemistryFamilyOut.model_validate(family)


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
@router.get("/companies")
async def list_companies(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    vertical: Optional[str] = None,
    tier: Optional[str] = None,
    country: Optional[str] = None,
    search: Optional[str] = None,
    promoted: Optional[bool] = None,
    relationship_type: Optional[str] = None,
    contacted: Optional[str] = None,
    types: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    types_list = [t.strip() for t in types.split(",") if t.strip()] if types else None
    companies, total = await CompanyService.list_companies(
        db, page, page_size, vertical, tier, country, search, promoted, relationship_type,
        contacted=contacted, types=types_list,
        visible_verticals=visible_verticals,
    )

    # Post-process: compute facilities_count, chemistry_edges_count, best_confidence
    items = []
    for c in companies:
        out = CompanyOut.model_validate(c)

        fac_r = await db.execute(
            select(func.count()).select_from(MarketFacility)
            .where(MarketFacility.company_id == c.id)
        )
        out.facilities_count = fac_r.scalar() or 0

        # Primary location: first facility with city data
        loc_r = await db.execute(
            select(MarketFacility.city, MarketFacility.state_province, MarketFacility.country)
            .where(MarketFacility.company_id == c.id)
            .where(MarketFacility.city.is_not(None))
            .where(MarketFacility.city != "")
            .limit(1)
        )
        loc_row = loc_r.first()
        if loc_row:
            parts = [p for p in [loc_row[0], loc_row[1], loc_row[2]] if p]
            out.primary_location = ", ".join(parts)
        else:
            out.primary_location = None

        edge_r = await db.execute(
            select(func.count()).select_from(MarketChemistryEdge)
            .join(MarketFacility, MarketFacility.id == MarketChemistryEdge.facility_id)
            .where(MarketFacility.company_id == c.id)
        )
        out.chemistry_edges_count = edge_r.scalar() or 0

        # Best confidence: confirmed > probable > possible
        conf_order = ["confirmed", "probable", "possible"]
        best_conf_r = await db.execute(
            select(MarketChemistryEdge.confidence)
            .join(MarketFacility, MarketFacility.id == MarketChemistryEdge.facility_id)
            .where(MarketFacility.company_id == c.id)
            .limit(100)
        )
        seen_confs = {row[0] for row in best_conf_r.all()}
        out.best_confidence = None
        for conf in conf_order:
            if conf in seen_confs:
                out.best_confidence = conf
                break

        items.append(out)

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/companies/{company_id}", response_model=CompanyDetail)
async def get_company(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    await _assert_company_in_scope(db, company_id, visible_verticals)
    company = await CompanyService.get_company(db, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return CompanyDetail.model_validate(company)


@router.get("/facilities/map")
async def get_map_facilities(
    vertical: Optional[str] = None,
    country: Optional[str] = None,
    relationship_type: Optional[str] = None,
    types: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    """Get ALL geocoded facilities for the map view, with company info attached."""
    query = (
        select(
            MarketFacility.id,
            MarketFacility.name,
            MarketFacility.city,
            MarketFacility.state_province,
            MarketFacility.country,
            MarketFacility.latitude,
            MarketFacility.longitude,
            MarketFacility.facility_type,
            MarketCompany.id.label("company_id"),
            MarketCompany.name.label("company_name"),
            MarketCompany.verticals,
            MarketCompany.company_type,
            MarketCompany.relationship_type,
        )
        .join(MarketCompany, MarketCompany.id == MarketFacility.company_id)
        .where(MarketFacility.latitude.is_not(None))
        .where(MarketFacility.longitude.is_not(None))
    )
    query = apply_company_vertical_scope(query, visible_verticals)
    if vertical:
        query = query.where(MarketCompany.verticals.contains([vertical]))
    if country:
        query = query.where(MarketCompany.country == country)
    if relationship_type:
        query = query.where(MarketCompany.relationship_type == relationship_type)
    if types:
        # Unified type filter — matches relationship_type OR company_type
        from sqlalchemy import or_
        type_list = [t.strip() for t in types.split(",") if t.strip()]
        if type_list:
            query = query.where(
                or_(
                    MarketCompany.relationship_type.in_(type_list),
                    MarketCompany.company_type.in_(type_list),
                )
            )

    result = await db.execute(query.limit(10000))
    rows = result.all()

    return [
        {
            "id": str(r[0]),
            "name": r[1],
            "city": r[2],
            "state_province": r[3],
            "country": r[4],
            "latitude": float(r[5]) if r[5] else None,
            "longitude": float(r[6]) if r[6] else None,
            "facility_type": r[7],
            "_company": {
                "id": str(r[8]),
                "name": r[9],
                "verticals": r[10],
                "company_type": r[11],
                "relationship_type": r[12],
            },
        }
        for r in rows
    ]


@router.get("/reps/map")
async def get_map_reps(
    vertical: Optional[str] = None,
    company_type: Optional[str] = None,
    min_score: int = 0,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    """Get ALL geocoded RA candidates for the map view."""
    query = (
        select(
            MarketRepCandidate.id,
            MarketRepCandidate.full_name,
            MarketRepCandidate.job_title,
            MarketRepCandidate.company_name,
            MarketRepCandidate.company_domain,
            MarketRepCandidate.vertical_fit,
            MarketRepCandidate.latitude,
            MarketRepCandidate.longitude,
            MarketRepCandidate.city,
            MarketRepCandidate.state_province,
            MarketRepCandidate.linkedin_url,
            MarketRepCandidate.mobile_number,
            MarketRepCandidate.seniority_level,
            MarketRepCandidate.title_score,
            MarketRepCandidate.final_score,
            MarketRepCandidate.source_type,
        )
        .where(MarketRepCandidate.latitude.is_not(None))
        .where(MarketRepCandidate.longitude.is_not(None))
        .where(MarketRepCandidate.company_domain.is_not(None))
    )
    query = apply_rep_vertical_fit_scope(query, visible_verticals)
    if vertical:
        query = query.where(MarketRepCandidate.vertical_fit.contains([vertical]))
    if company_type:
        # Map company_type filter to source_type or join to market_company
        query = query.where(MarketRepCandidate.source_type == company_type)
    if min_score > 0:
        query = query.where(MarketRepCandidate.final_score >= min_score)
    if status:
        query = query.where(MarketRepCandidate.status == status)

    result = await db.execute(query.limit(10000))
    rows = result.all()

    # Get company_type from market_company for each rep's domain
    domains = set(r[4] for r in rows if r[4])
    company_types = {}
    if domains:
        ct_result = await db.execute(
            select(MarketCompany.website, MarketCompany.company_type)
            .where(MarketCompany.website.in_(domains))
        )
        for ct_row in ct_result.all():
            company_types[ct_row[0]] = ct_row[1]

    return [
        {
            "id": str(r[0]),
            "full_name": r[1],
            "job_title": r[2],
            "company_name": r[3],
            "company_domain": r[4],
            "company_type": company_types.get(r[4], "unknown"),
            "verticals": r[5] or [],
            "latitude": float(r[6]) if r[6] else None,
            "longitude": float(r[7]) if r[7] else None,
            "city": r[8],
            "state": r[9],
            "linkedin_url": r[10],
            "mobile_number": _normalize_phone(r[11]),
            "seniority_level": r[12],
            "title_score": r[13],
            "final_score": r[14],
        }
        for r in rows
    ]


@router.get("/reps/{rep_id}/radius")
async def get_rep_radius(
    rep_id: uuid.UUID,
    radius_km: float = 321.869,  # 200 miles
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    """Get customer facilities within radius of a rep's location."""
    # Get rep location
    rep = await db.get(MarketRepCandidate, rep_id)
    if not rep or not rep.latitude or not rep.longitude:
        raise HTTPException(status_code=404, detail="Rep not found or not geocoded")
    if not _rep_in_scope(rep, visible_verticals):
        raise HTTPException(status_code=404, detail="Rep not found")

    rep_lat = float(rep.latitude)
    rep_lng = float(rep.longitude)

    # Haversine query for nearby facilities (LEAST/GREATEST clamps acos input to [-1,1])
    result = await db.execute(text("""
        SELECT
            f.id, f.name as facility_name, f.city, f.state_province,
            f.latitude, f.longitude,
            c.id as company_id, c.name as company_name, c.verticals, c.tier,
            (6371 * acos(LEAST(1.0, GREATEST(-1.0,
                cos(radians(:lat)) * cos(radians(f.latitude))
                * cos(radians(f.longitude) - radians(:lng))
                + sin(radians(:lat)) * sin(radians(f.latitude))
            )))) as distance_km
        FROM market_facility f
        JOIN market_company c ON f.company_id = c.id
        WHERE f.latitude IS NOT NULL AND f.longitude IS NOT NULL
        AND c.relationship_type = 'prospect'
        AND c.country = 'USA'
        AND (6371 * acos(LEAST(1.0, GREATEST(-1.0,
            cos(radians(:lat)) * cos(radians(f.latitude))
            * cos(radians(f.longitude) - radians(:lng))
            + sin(radians(:lat)) * sin(radians(f.latitude))
        )))) <= :radius
        ORDER BY distance_km
        LIMIT 100
    """), {"lat": rep_lat, "lng": rep_lng, "radius": radius_km})

    rows = result.fetchall()

    # Get chemistry families for nearby companies
    company_ids = list(set(str(r[6]) for r in rows))
    chem_families = {}
    if company_ids:
        chem_result = await db.execute(text("""
            SELECT DISTINCT c.id, cf.name
            FROM market_company c
            JOIN market_facility f ON f.company_id = c.id
            JOIN market_chemistry_edge e ON e.facility_id = f.id
            JOIN market_chemistry_family cf ON cf.id = e.family_id
            WHERE c.id::text = ANY(:ids)
        """), {"ids": company_ids})
        for cr in chem_result.fetchall():
            chem_families.setdefault(str(cr[0]), []).append(cr[1])

    return {
        "rep": {
            "id": str(rep.id),
            "full_name": rep.full_name,
            "job_title": rep.job_title,
            "company_name": rep.company_name,
            "latitude": rep_lat,
            "longitude": rep_lng,
        },
        "radius_km": radius_km,
        "facilities": [
            {
                "id": str(r[0]),
                "facility_name": r[1],
                "city": r[2],
                "state": r[3],
                "latitude": float(r[4]),
                "longitude": float(r[5]),
                "company_id": str(r[6]),
                "company_name": r[7],
                "verticals": r[8] or [],
                "tier": r[9],
                "distance_km": round(float(r[10]), 1),
                "chemistry_families": chem_families.get(str(r[6]), []),
            }
            for r in rows
        ],
        "total_customers": len(set(str(r[6]) for r in rows)),
        "total_facilities": len(rows),
    }


@router.get("/companies/{company_id}/facilities", response_model=list[FacilityOut])
async def get_company_facilities(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    await _assert_company_in_scope(db, company_id, visible_verticals)
    result = await db.execute(
        select(MarketFacility).where(MarketFacility.company_id == company_id)
    )
    return [FacilityOut.model_validate(f) for f in result.scalars().all()]


@router.get("/companies/{company_id}/chemistry-edges")
async def get_company_chemistry(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    await _assert_company_in_scope(db, company_id, visible_verticals)
    result = await db.execute(
        select(MarketChemistryEdge)
        .join(MarketFacility, MarketFacility.id == MarketChemistryEdge.facility_id)
        .where(MarketFacility.company_id == company_id)
        .options(selectinload(MarketChemistryEdge.evidence))
    )
    edges = result.scalars().all()
    items = []
    for e in edges:
        item = {
            "id": str(e.id),
            "facility_id": str(e.facility_id),
            "molecule_id": str(e.molecule_id) if e.molecule_id else None,
            "family_id": str(e.family_id),
            "confidence": e.confidence,
            "usage_context": e.usage_context,
            "family_name": None,
            "molecule_name": None,
            "molecule_cas": None,
            "evidence": [
                {
                    "id": str(ev.id),
                    "source_type": ev.source_type,
                    "excerpt": ev.excerpt,
                    "source_url": ev.source_url,
                }
                for ev in e.evidence
            ],
        }
        if e.family_id:
            fam = await db.get(MarketChemistryFamily, e.family_id)
            if fam:
                item["family_name"] = fam.name
        if e.molecule_id:
            mol = await db.get(MarketChemistryMolecule, e.molecule_id)
            if mol:
                item["molecule_name"] = (
                    mol.common_names[0] if mol.common_names else mol.iupac_name
                )
                item["molecule_cas"] = mol.cas_number
        items.append(item)
    return items


@router.get("/companies/{company_id}/licenses", response_model=list[LicenseOut])
async def get_company_licenses(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    await _assert_company_in_scope(db, company_id, visible_verticals)
    result = await db.execute(
        select(MarketLicense)
        .join(MarketFacility, MarketFacility.id == MarketLicense.facility_id)
        .where(MarketFacility.company_id == company_id)
    )
    return [LicenseOut.model_validate(l) for l in result.scalars().all()]


# ---------------------------------------------------------------------------
# Coverage Plan — minimum RAs needed to service all customers in a region
# ---------------------------------------------------------------------------
@router.get("/coverage/plan")
async def coverage_plan(
    radius_km: float = Query(160.934, ge=10, le=2000, description="Max service radius per RA"),
    country: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    """Greedy set-cover: how few RAs (and where) are needed to service every
    geocoded customer facility within `radius_km`?

    Honors the user's RBAC vertical scope and optional country filter.
    Returns the proposed hub list (descending coverage), the total minimum
    count, and how many RAs the user already has in the same scope+country
    (so the UI can show the gap).
    """
    fac_query = (
        select(
            MarketFacility.latitude,
            MarketFacility.longitude,
            MarketFacility.city,
            MarketFacility.state_province,
            MarketFacility.country,
        )
        .join(MarketCompany, MarketCompany.id == MarketFacility.company_id)
        .where(MarketFacility.latitude.is_not(None))
        .where(MarketFacility.longitude.is_not(None))
    )
    fac_query = apply_company_vertical_scope(fac_query, visible_verticals)
    if country:
        # Filter on facility location, not company HQ — a US-headquartered
        # company might have plants in China; we want USA facilities only.
        fac_query = fac_query.where(MarketFacility.country == country)
    fac_rows = (await db.execute(fac_query)).all()
    facilities = [
        {
            "lat": float(lat),
            "lng": float(lng),
            "city": city,
            "state_province": state,
            "country": cty,
        }
        for lat, lng, city, state, cty in fac_rows
        if lat is not None and lng is not None
    ]

    # Existing RA count for the same scope/country (used for the gap KPI).
    rep_query = (
        select(func.count())
        .select_from(MarketRepCandidate)
        .where(MarketRepCandidate.latitude.is_not(None))
        .where(MarketRepCandidate.longitude.is_not(None))
    )
    rep_query = apply_rep_vertical_fit_scope(rep_query, visible_verticals)
    if country:
        rep_query = rep_query.where(MarketRepCandidate.country == country)
    current_ras = int((await db.execute(rep_query)).scalar() or 0)

    hubs = plan_coverage(facilities, radius_km)
    minimum_ras = len(hubs)

    return {
        "radius_km": radius_km,
        "country": country,
        "facilities_total": len(facilities),
        "current_ras": current_ras,
        "minimum_ras": minimum_ras,
        "gap": max(0, minimum_ras - current_ras),
        "hubs": hubs,
    }


# ---------------------------------------------------------------------------
# RA Stats
# ---------------------------------------------------------------------------
@router.get("/ras/stats")
async def ras_stats(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    # Apply RBAC scope by injecting an extra WHERE clause and bind param.
    # vertical_fit can be a scalar in legacy rows — guard with jsonb_typeof.
    if visible_verticals is not None:
        scope_clause = (
            " AND jsonb_typeof(vertical_fit) = 'array'"
            " AND vertical_fit ?| string_to_array(:vv_csv, ',')"
        )
        scope_params = {"vv_csv": ",".join(visible_verticals)}
    else:
        scope_clause = ""
        scope_params = {}

    total = (await db.execute(
        text(f"SELECT count(*) FROM market_rep_candidate WHERE TRUE{scope_clause}"),
        scope_params,
    )).scalar()

    by_status = (await db.execute(
        text(
            f"SELECT status, count(*) FROM market_rep_candidate"
            f" WHERE TRUE{scope_clause} GROUP BY status"
        ),
        scope_params,
    )).fetchall()

    by_score_bucket = (await db.execute(
        text(f"""
            SELECT
              CASE
                WHEN final_score >= 60 THEN '60+'
                WHEN final_score >= 40 THEN '40-59'
                WHEN final_score >= 20 THEN '20-39'
                ELSE '0-19'
              END AS bucket,
              count(*)
            FROM market_rep_candidate
            WHERE TRUE{scope_clause}
            GROUP BY bucket ORDER BY bucket DESC
        """),
        scope_params,
    )).fetchall()

    # by_vertical already requires jsonb array — keep its existing typeof guard
    # and additionally narrow to visible scope when set.
    by_vertical_extra = (
        " AND r.vertical_fit ?| string_to_array(:vv_csv, ',')"
        if visible_verticals is not None else ""
    )
    by_vertical = (await db.execute(
        text(f"""
            SELECT v, count(*) AS cnt
            FROM market_rep_candidate r
            CROSS JOIN LATERAL jsonb_array_elements_text(r.vertical_fit) v
            WHERE r.vertical_fit IS NOT NULL
              AND jsonb_typeof(r.vertical_fit) = 'array'
              {by_vertical_extra}
            GROUP BY v ORDER BY cnt DESC
        """),
        scope_params,
    )).fetchall()

    by_country = (await db.execute(
        text(f"""
            SELECT country, count(*) AS cnt FROM market_rep_candidate
            WHERE country IS NOT NULL{scope_clause}
            GROUP BY country ORDER BY cnt DESC LIMIT 15
        """),
        scope_params,
    )).fetchall()

    contacted = (await db.execute(
        text(
            f"SELECT count(*) FROM market_rep_candidate"
            f" WHERE status NOT IN ('new','rejected'){scope_clause}"
        ),
        scope_params,
    )).scalar()

    return {
        "total": total,
        "contacted": contacted,
        "uncontacted": total - contacted,
        "by_status": [{"status": r[0], "count": r[1]} for r in by_status],
        "by_score_bucket": [{"bucket": r[0], "count": r[1]} for r in by_score_bucket],
        "by_vertical": [{"vertical": r[0], "count": r[1]} for r in by_vertical],
        "by_country": [{"country": r[0], "count": r[1]} for r in by_country],
    }


# ---------------------------------------------------------------------------
# Reps
# ---------------------------------------------------------------------------
@router.get("/reps")
async def list_reps(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    status: Optional[str] = None,
    min_score: Optional[int] = None,
    country: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    reps, total = await RepService.list_reps(
        db, page, page_size, status, min_score, country,
        visible_verticals=visible_verticals,
    )
    return {
        "items": [RepCandidateOut.model_validate(r) for r in reps],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/reps/search")
async def search_reps(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    vertical: Optional[str] = None,
    country: Optional[str] = None,
    retirement_tier: Optional[str] = None,
    min_score: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    chemistry_family_id: Optional[uuid.UUID] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    """Enhanced rep search with chemistry family, vertical, retirement tier filters."""
    query = select(MarketRepCandidate)
    query = apply_rep_vertical_fit_scope(query, visible_verticals)

    if status:
        query = query.where(MarketRepCandidate.status == status)
    if min_score is not None:
        query = query.where(MarketRepCandidate.final_score >= min_score)
    if country:
        query = query.where(MarketRepCandidate.country == country)
    if retirement_tier:
        query = query.where(MarketRepCandidate.retirement_tier == retirement_tier)
    if vertical:
        query = query.where(MarketRepCandidate.vertical_fit.contains([vertical]))
    if search:
        query = query.where(
            MarketRepCandidate.full_name.ilike(f"%{search}%")
            | MarketRepCandidate.company_name.ilike(f"%{search}%")
            | MarketRepCandidate.job_title.ilike(f"%{search}%")
        )
    if chemistry_family_id:
        # Filter reps linked to companies that have chemistry edges for this family
        query = query.where(
            MarketRepCandidate.id.in_(
                select(MarketRepCompanyLink.rep_id).where(
                    MarketRepCompanyLink.company_id.in_(
                        select(MarketFacility.company_id).where(
                            MarketFacility.id.in_(
                                select(MarketChemistryEdge.facility_id).where(
                                    MarketChemistryEdge.family_id == chemistry_family_id
                                )
                            )
                        )
                    )
                )
            )
        )

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.order_by(MarketRepCandidate.final_score.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    reps = list(result.scalars().all())

    return {
        "items": [RepCandidateOut.model_validate(r) for r in reps],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/reps/{rep_id}", response_model=RepCandidateOut)
async def get_rep(
    rep_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    rep = await RepService.get_rep(db, rep_id)
    if not rep or not _rep_in_scope(rep, visible_verticals):
        raise HTTPException(status_code=404, detail="Rep not found")
    return RepCandidateOut.model_validate(rep)


@router.get("/reps/{rep_id}/detail", response_model=RepCandidateDetail)
async def get_rep_detail(
    rep_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    visible_verticals: list[str] | None = Depends(get_market_visible_verticals),
):
    """Get full rep detail including score breakdown, linked companies, outreach logs."""
    result = await db.execute(
        select(MarketRepCandidate)
        .where(MarketRepCandidate.id == rep_id)
        .options(
            selectinload(MarketRepCandidate.company_links).selectinload(MarketRepCompanyLink.company),
            selectinload(MarketRepCandidate.outreach_logs),
        )
    )
    rep = result.scalar_one_or_none()
    if not rep or not _rep_in_scope(rep, visible_verticals):
        raise HTTPException(status_code=404, detail="Rep not found")

    # Build company links with company name/country
    company_links = []
    for link in rep.company_links:
        company = link.company
        company_links.append(RepCompanyLinkOut(
            id=link.id,
            company_id=link.company_id,
            company_name=company.name if company else None,
            company_country=company.country if company else None,
            distance_km=link.distance_km,
            match_score=link.match_score,
            is_primary=link.is_primary,
        ))

    outreach_logs = [RepOutreachOut.model_validate(o) for o in rep.outreach_logs]

    return RepCandidateDetail(
        id=rep.id,
        full_name=rep.full_name,
        job_title=rep.job_title,
        headline=rep.headline,
        company_name=rep.company_name,
        company_domain=rep.company_domain,
        company_website=rep.company_website,
        email=rep.email,
        personal_email=rep.personal_email,
        linkedin_url=rep.linkedin_url,
        mobile_number=rep.mobile_number,
        city=rep.city,
        state_province=rep.state_province,
        country=rep.country,
        seniority_level=rep.seniority_level,
        functional_level=rep.functional_level,
        vertical_fit=rep.vertical_fit if isinstance(rep.vertical_fit, list) else None,
        source_type=rep.source_type,
        graduation_year=rep.graduation_year,
        estimated_age=rep.estimated_age,
        retirement_tier=rep.retirement_tier,
        contact_score=rep.contact_score,
        title_score=rep.title_score,
        source_score=rep.source_score,
        geo_score=rep.geo_score,
        retirement_bonus=rep.retirement_bonus,
        final_score=rep.final_score,
        status=rep.status,
        converted_contact_id=rep.converted_contact_id,
        found_at=rep.found_at,
        last_contacted_at=rep.last_contacted_at,
        companies_covered=len(company_links),
        company_links=company_links,
        outreach_logs=outreach_logs,
    )


@router.post("/reps/{rep_id}/outreach", dependencies=[Depends(require_market_view())])
async def log_rep_outreach(
    rep_id: uuid.UUID,
    channel: str = Query(...),
    action: str = Query(...),
    details: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    log = await RepService.log_outreach(db, rep_id, channel, action, details, user.id)
    await db.commit()
    return {"id": str(log.id), "status": "logged"}


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
@router.get("/pipeline/runs", dependencies=[Depends(require_market_view())], response_model=list[SourceRunOut])
async def list_pipeline_runs(
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    runs = await PipelineService.list_runs(db, limit)
    return [SourceRunOut.model_validate(r) for r in runs]


@router.get("/pipeline/coverage", dependencies=[Depends(require_market_view())], response_model=list[CoverageSnapshotOut])
async def get_coverage(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    snapshots = await PipelineService.get_latest_coverage(db)
    return [CoverageSnapshotOut.model_validate(s) for s in snapshots]


# ---------------------------------------------------------------------------
# Pipeline Triggers (Phase 1: Regulator source adapters)
# ---------------------------------------------------------------------------
_REGULATOR_ADAPTER_MAP = {
    "fda_decrs": "FDADecrsAdapter",
    "openfda": "OpenFDAAdapter",
    "dailymed_spl": "DailyMedSPLAdapter",
    "ema_article57": "EMAArticle57Adapter",
    "ema_spor": "EMASPORAdapter",
    "pharmexcil": "PharmexcilAdapter",
    "ifra": "IFRAAdapter",
    "fema_gras": "FEMAGrasAdapter",
    "india_hpc": "IndiaHPCAdapter",
    "japan_companies": "JapanCompaniesAdapter",
    "anvisa": "ANVISAAdapter",
    "uk_companies": "UKCompaniesAdapter",
    "china_companies": "ChinaCompaniesAdapter",
    "korea_companies": "KoreaCompaniesAdapter",
    "pharmacompass": "PharmaCompassAdapter",
    "us_hpc_manufacturers": "USHPCManufacturersAdapter",
}


@router.post("/pipeline/run/{source_type}", dependencies=[Depends(require_market_view())])
async def trigger_pipeline_run(
    source_type: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Manually trigger a source adapter run.

    Supported source_type values: fda_decrs, openfda, dailymed_spl,
    ema_article57, ema_spor, pharmexcil, ifra, fema_gras, india_hpc,
    japan_companies, anvisa, uk_companies, china_companies, korea_companies,
    pharmacompass, us_hpc_manufacturers

    NOTE: dailymed_spl is a long-running adapter (30-60 min) that fetches
    thousands of SPL XMLs from DailyMed to extract establishment data.
    NOTE: ema_spor tries the SPOR OMS API (requires guest auth) then falls
    back to curated EU manufacturing sites + Nominatim geocoding.
    NOTE: pharmacompass scrapes PharmaCompass manufacturer pages per molecule
    to enrich companies with real manufacturing site addresses. Rate limited
    to 2s between requests. Runtime depends on molecule count in taxonomy.
    """
    if source_type not in _REGULATOR_ADAPTER_MAP:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown source_type: {source_type}. "
                   f"Supported: {', '.join(sorted(_REGULATOR_ADAPTER_MAP.keys()))}",
        )

    from app.modules.market.adapters import (
        FDADecrsAdapter,
        OpenFDAAdapter,
        DailyMedSPLAdapter,
        EMAArticle57Adapter,
        EMASPORAdapter,
        PharmexcilAdapter,
        IFRAAdapter,
        FEMAGrasAdapter,
        IndiaHPCAdapter,
        JapanCompaniesAdapter,
        ANVISAAdapter,
        UKCompaniesAdapter,
        ChinaCompaniesAdapter,
        KoreaCompaniesAdapter,
        PharmaCompassAdapter,
        USHPCManufacturersAdapter,  # noqa: F401
    )

    adapter_cls = {
        "fda_decrs": FDADecrsAdapter,
        "openfda": OpenFDAAdapter,
        "dailymed_spl": DailyMedSPLAdapter,
        "ema_article57": EMAArticle57Adapter,
        "ema_spor": EMASPORAdapter,
        "pharmexcil": PharmexcilAdapter,
        "ifra": IFRAAdapter,
        "fema_gras": FEMAGrasAdapter,
        "india_hpc": IndiaHPCAdapter,
        "japan_companies": JapanCompaniesAdapter,
        "anvisa": ANVISAAdapter,
        "uk_companies": UKCompaniesAdapter,
        "china_companies": ChinaCompaniesAdapter,
        "korea_companies": KoreaCompaniesAdapter,
        "pharmacompass": PharmaCompassAdapter,
        "us_hpc_manufacturers": USHPCManufacturersAdapter,
    }[source_type]

    adapter = adapter_cls(db)
    run = await adapter.execute()

    return {
        "run_id": str(run.id),
        "source_type": run.source_type,
        "status": run.status,
        "rows_fetched": run.rows_fetched,
        "rows_new": run.rows_new,
        "rows_updated": run.rows_updated,
        "error_message": run.error_message,
    }


@router.post("/pipeline/snapshot", dependencies=[Depends(require_market_view())])
async def trigger_coverage_snapshot(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Manually trigger a coverage snapshot computation."""
    from app.modules.market.background import _compute_coverage_snapshot

    await _compute_coverage_snapshot(db)
    return {"status": "completed"}


@router.post("/pipeline/customer-match", dependencies=[Depends(require_market_view())], response_model=CustomerMatchResult)
async def trigger_customer_match(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Manually trigger existing customer matching (improved: domain + fuzzy name)."""
    stats = await run_customer_match(db)
    return CustomerMatchResult(**stats)


# ---------------------------------------------------------------------------
# Pipeline Triggers (Phase 2: Apollo + Apify)
# ---------------------------------------------------------------------------
@router.post("/pipeline/apollo-org-search", dependencies=[Depends(require_market_view())], response_model=SourceRunDetailOut)
async def trigger_apollo_org_search(
    body: ApolloOrgSearchRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Trigger an Apollo org search. FREE, no cost."""
    source_run = await ApolloOrgAdapter.run_org_search(
        db,
        industry_tag_ids=body.industry_tag_ids,
        keyword=body.keyword,
        locations=body.locations,
        employee_ranges=body.employee_ranges,
        max_results=body.max_results,
        key_name=body.key_name,
    )
    return SourceRunDetailOut.model_validate(source_run)


@router.post("/pipeline/apify-leads/estimate", dependencies=[Depends(require_market_view())], response_model=CostEstimateOut)
async def estimate_apify_leads_cost(
    body: ApifyLeadsRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get cost estimate for an Apify leads-finder run BEFORE executing."""
    estimated = estimate_leads_finder_cost(body.fetch_count)
    monthly_spent = await get_monthly_spend(db)
    budget = Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD))

    return CostEstimateOut(
        estimated_cost_usd=float(estimated),
        monthly_spent_usd=float(monthly_spent),
        monthly_budget_usd=float(budget),
        would_exceed_budget=(monthly_spent + estimated) > budget,
        message=(
            f"Estimated ${estimated:.2f} for {body.fetch_count} leads. "
            f"Monthly spend: ${monthly_spent:.2f} / ${budget:.2f} budget."
        ),
    )


@router.post("/pipeline/apify-leads/run", dependencies=[Depends(require_market_view())], response_model=SourceRunDetailOut)
async def trigger_apify_leads_run(
    body: ApifyLeadsRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Trigger an Apify leads-finder run. PAID (~$1.5/1K leads).

    Call /estimate first to check cost. Set force_budget=true to override budget check.
    """
    try:
        source_run = await ApifyLeadsAdapter.run_leads_enrichment(
            db,
            company_domains=body.company_domains,
            contact_job_titles=body.contact_job_titles,
            seniority_levels=body.seniority_levels,
            contact_locations=body.contact_locations,
            fetch_count=body.fetch_count,
            force_budget=body.force_budget,
        )
        return SourceRunDetailOut.model_validate(source_run)
    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail=str(exc),
        )


@router.post("/pipeline/apify-linkedin/estimate", dependencies=[Depends(require_market_view())], response_model=CostEstimateOut)
async def estimate_apify_linkedin_cost(
    body: ApifyLinkedInRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get cost estimate for LinkedIn profile scraping BEFORE executing."""
    estimated = estimate_linkedin_scraper_cost(body.max_profiles)
    monthly_spent = await get_monthly_spend(db)
    budget = Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD))

    return CostEstimateOut(
        estimated_cost_usd=float(estimated),
        monthly_spent_usd=float(monthly_spent),
        monthly_budget_usd=float(budget),
        would_exceed_budget=(monthly_spent + estimated) > budget,
        message=(
            f"Estimated ${estimated:.4f} for {body.max_profiles} profiles. "
            f"Monthly spend: ${monthly_spent:.2f} / ${budget:.2f} budget."
        ),
    )


@router.post("/pipeline/apify-linkedin/run", dependencies=[Depends(require_market_view())], response_model=SourceRunDetailOut)
async def trigger_apify_linkedin_run(
    body: ApifyLinkedInRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Trigger LinkedIn profile scraping for graduation years. PAID ($0.004/profile).

    Call /estimate first to check cost. Set force_budget=true to override budget check.
    """
    try:
        source_run = await ApifyLinkedInAdapter.enrich_graduation_years(
            db,
            rep_ids=body.rep_ids,
            max_profiles=body.max_profiles,
            force_budget=body.force_budget,
        )
        return SourceRunDetailOut.model_validate(source_run)
    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail=str(exc),
        )


# ---------------------------------------------------------------------------
# Cost Dashboard
# ---------------------------------------------------------------------------
@router.get("/pipeline/cost-summary", dependencies=[Depends(require_market_view())], response_model=CostSummaryOut)
async def get_pipeline_cost_summary(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get Apify cost summary for the current month."""
    summary = await get_cost_summary(db)
    return CostSummaryOut(**summary)


# ---------------------------------------------------------------------------
# Promotion
# ---------------------------------------------------------------------------
@router.get("/promote", dependencies=[Depends(require_market_view())])
async def get_promotion_queue(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    country: Optional[str] = None,
    vertical: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """List companies eligible for promotion (the promotion queue)."""
    companies, total = await list_promotable_companies(
        db, page, page_size, country, vertical
    )
    return {
        "items": [CompanyOut.model_validate(c) for c in companies],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/promote/config", dependencies=[Depends(require_market_view())], response_model=PromotionConfig)
async def get_promo_config(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get current promotion rule configuration."""
    config = await get_promotion_config(db)
    return PromotionConfig(**config)


@router.post("/promote", dependencies=[Depends(require_market_view())], response_model=list[PromotionResult])
async def promote_companies(
    req: PromoteRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Bulk promote market companies to sales_distributor."""
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    results = await bulk_promote(db, req.company_ids, org_node_id, user.id)
    return [PromotionResult(**r) for r in results]


@router.post("/promote/dismiss", dependencies=[Depends(require_market_view())], response_model=list[PromotionResult])
async def dismiss_companies(
    req: DismissRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Dismiss companies from the promotion queue."""
    results = await bulk_dismiss(db, req.company_ids)
    return [PromotionResult(**r) for r in results]


@router.post("/promote/{company_id}/undismiss", dependencies=[Depends(require_market_view())])
async def undismiss_company_endpoint(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Remove dismiss flag, returning a company to the promotion queue."""
    result = await undismiss_company(db, company_id)
    return result


# ---------------------------------------------------------------------------
# Rep Enrollment
# ---------------------------------------------------------------------------
@router.post("/reps/{rep_id}/enroll", dependencies=[Depends(require_market_view())], response_model=RepEnrollResult)
async def enroll_rep(
    rep_id: uuid.UUID,
    req: RepEnrollRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Enroll a single rep candidate in an outreach email sequence."""
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    result = await enroll_rep_in_sequence(
        db, rep_id, req.sequence_id, org_node_id, user.id
    )
    return RepEnrollResult(**result)


@router.post("/reps/enroll/bulk", dependencies=[Depends(require_market_view())], response_model=list[RepEnrollResult])
async def bulk_enroll_reps_endpoint(
    req: BulkRepEnrollRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Enroll multiple rep candidates in an outreach email sequence."""
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    results = await bulk_enroll_reps(
        db, req.rep_ids, req.sequence_id, org_node_id, user.id
    )
    return [RepEnrollResult(**r) for r in results]


# ---------------------------------------------------------------------------
# Rep Conversion
# ---------------------------------------------------------------------------
@router.post("/reps/{rep_id}/convert", dependencies=[Depends(require_market_view())], response_model=RepConvertResult)
async def convert_rep_endpoint(
    rep_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Convert a rep candidate into a permanent sales_contact."""
    org_node_id = user.current_company_id
    if not org_node_id:
        raise HTTPException(
            status_code=400,
            detail="No company selected. Use the company switcher first.",
        )

    result = await convert_rep(db, rep_id, org_node_id, user.id)
    return RepConvertResult(**result)


# ---------------------------------------------------------------------------
# LinkedIn browser (Playwright)
# ---------------------------------------------------------------------------

def _check_playwright():
    """Raise 501 if playwright is not installed."""
    if not _PLAYWRIGHT_AVAILABLE:
        raise HTTPException(
            status_code=501,
            detail=(
                "Playwright is not installed on this server. "
                "Install with: pip install playwright && playwright install chromium"
            ),
        )


@router.post("/linkedin/navigate", dependencies=[Depends(require_market_view())], response_model=LinkedInSessionStatus)
async def linkedin_navigate(
    body: LinkedInNavigateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Navigate the Playwright browser to a LinkedIn profile URL.
    If rep_id is provided, auto-logs 'linkedin_profile_viewed' to outreach.
    First call lazily initializes the browser.
    """
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()

    try:
        await manager.navigate(user.id, body.linkedin_url)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    # Track which rep is being viewed
    if body.rep_id:
        manager.set_current_rep(user.id, body.rep_id)

        # Auto-log profile view
        await RepService.log_outreach(
            db, body.rep_id, "linkedin", "linkedin_profile_viewed",
            details=f"Viewed: {body.linkedin_url}", performed_by=user.id,
        )
        await db.commit()

    return await manager.get_status(user.id)


@router.get("/linkedin/screenshot", dependencies=[Depends(require_market_view())])
async def linkedin_screenshot(
    user=Depends(get_current_user),
):
    """
    Return a JPEG screenshot of the current Playwright page.
    Frontend polls this endpoint at ~500ms intervals.
    Returns 204 No Content if no active session.
    """
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()
    data = await manager.screenshot(user.id)

    if data is None:
        return Response(status_code=204)

    return Response(
        content=data,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@router.post("/linkedin/click", dependencies=[Depends(require_market_view())])
async def linkedin_click(
    body: LinkedInClickRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Forward a mouse click at (x, y) to the Playwright page."""
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()

    # Capture URL before click for action detection
    status_before = await manager.get_status(user.id)
    url_before = status_before.get("current_url", "")

    success = await manager.click(user.id, body.x, body.y)

    # After click, check for URL-based action detection
    if success:
        status_after = await manager.get_status(user.id)
        url_after = status_after.get("current_url", "")
        action = manager.detect_action_from_url(url_before, url_after)
        rep_id_str = status_after.get("current_rep_id")

        if action and rep_id_str:
            await RepService.log_outreach(
                db, uuid.UUID(rep_id_str), "linkedin", action,
                details=f"URL: {url_after}", performed_by=user.id,
            )
            await db.commit()

    return {"success": success}


@router.post("/linkedin/type", dependencies=[Depends(require_market_view())])
async def linkedin_type(
    body: LinkedInTypeRequest,
    user=Depends(get_current_user),
):
    """Forward keyboard text input to the Playwright page."""
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()
    success = await manager.type_text(user.id, body.text)
    return {"success": success}


@router.post("/linkedin/key", dependencies=[Depends(require_market_view())])
async def linkedin_key(
    body: LinkedInKeyRequest,
    user=Depends(get_current_user),
):
    """Forward a special key press (Enter, Tab, Backspace, etc.) to the Playwright page."""
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()
    success = await manager.key_press(user.id, body.key)
    return {"success": success}


@router.post("/linkedin/scroll", dependencies=[Depends(require_market_view())])
async def linkedin_scroll(
    body: LinkedInScrollRequest,
    user=Depends(get_current_user),
):
    """Forward a scroll event to the Playwright page."""
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()
    success = await manager.scroll(user.id, body.delta_y)
    return {"success": success}


@router.get("/linkedin/status", dependencies=[Depends(require_market_view())], response_model=LinkedInSessionStatus)
async def linkedin_status(
    user=Depends(get_current_user),
):
    """Return the current LinkedIn session status for this user."""
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()
    return await manager.get_status(user.id)


@router.post("/linkedin/close", dependencies=[Depends(require_market_view())])
async def linkedin_close(
    user=Depends(get_current_user),
):
    """Close the user's LinkedIn browser session and free the page."""
    _check_playwright()
    manager = LinkedInBrowserManager.get_instance()
    await manager.close_page(user.id)
    return {"status": "closed"}
