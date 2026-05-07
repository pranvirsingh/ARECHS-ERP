"""Sales module HTTP endpoints.

Provides REST API for contacts, distributors, leads, enquiries, follow-ups,
activities, pipeline/deals, Tally outstanding, and the distributor geo endpoint
for the coverage map.
"""

import uuid
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    get_current_user,
    get_accessible_org_nodes,
    get_shared_master_org_nodes,
    has_permission,
    resolve_team_ids,
)
from app.core.tally_client import get_tally_client_for_company
from app.modules.sales.schemas import (
    ContactCreate,
    ContactUpdate,
    ContactResponse,
    ContactList,
    DistributorCreate,
    DistributorUpdate,
    DistributorResponse,
    DistributorGeoPoint,
    GapAnalysisItem,
    LeadCreate,
    LeadUpdate,
    LeadResponse,
    EnquiryCreate,
    EnquiryUpdate,
    EnquiryResponse,
    FollowUpCreate,
    FollowUpUpdate,
    FollowUpResponse,
    ActivityCreate,
    ActivityResponse,
    DealCreate,
    DealUpdate,
    DealResponse,
    PipelineBoard,
    PipelineColumn,
    PipelineStageResponse,
    MatchResponse,
    OCRRequest,
    OCRResponse,
    TallyOutstandingResponse,
)
from app.modules.sales.services import (
    SalesContactService,
    SalesDistributorService,
    SalesLeadService,
    SalesEnquiryService,
    SalesFollowUpService,
    SalesActivityService,
    SalesPipelineService,
    SalesTallyService,
)

router = APIRouter(prefix="/api/sales", tags=["Sales & CRM"])


# =========================================================================
# Contacts
# =========================================================================

@router.get("/contacts", response_model=ContactList)
async def list_contacts(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    contact_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    # Customer master is shared across RMCPL + SCPL (both sell to same customers)
    org_nodes=Depends(get_shared_master_org_nodes),
):
    svc = SalesContactService(db)
    items, total = await svc.list_contacts(
        org_node_ids=org_nodes,
        page=page,
        page_size=page_size,
        search=search,
        contact_type=contact_type,
    )
    return ContactList(
        items=[ContactResponse.model_validate(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/contacts", response_model=ContactResponse, status_code=201)
async def create_contact(
    data: ContactCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesContactService(db)
    org_node_id = user.current_company_id or user.org_node_id
    contact = await svc.create_contact(data, org_node_id, user.id)
    return ContactResponse.model_validate(contact)


@router.get("/contacts/search", response_model=list[ContactResponse])
async def search_contacts(
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """Quick search for contact autocomplete."""
    svc = SalesContactService(db)
    items = await svc.search_contacts(org_nodes, q, limit)
    return [ContactResponse.model_validate(c) for c in items]


@router.get("/contacts/{contact_id}", response_model=ContactResponse)
async def get_contact(
    contact_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_shared_master_org_nodes),
):
    svc = SalesContactService(db)
    contact = await svc.get_contact(contact_id, org_nodes)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return ContactResponse.model_validate(contact)


@router.patch("/contacts/{contact_id}", response_model=ContactResponse)
async def update_contact(
    contact_id: uuid.UUID,
    data: ContactUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesContactService(db)
    contact = await svc.update_contact(contact_id, data, user.id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return ContactResponse.model_validate(contact)


@router.get("/contacts/{contact_id}/outstanding", response_model=TallyOutstandingResponse)
async def get_contact_outstanding(
    contact_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_shared_master_org_nodes),
):
    """Fetch Tally outstanding for a contact's linked ledger."""
    svc = SalesContactService(db)
    contact = await svc.get_contact(contact_id, org_nodes)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")

    if not contact.tally_ledger_name:
        return TallyOutstandingResponse(
            outstanding=None,
            message="No Tally ledger linked",
        )

    client_info = await get_tally_client_for_company(db, contact.org_node_id)
    if not client_info:
        return TallyOutstandingResponse(
            outstanding=None,
            message="No Tally company mapped",
        )

    tally_client, tally_company_name = client_info
    tally_svc = SalesTallyService(tally_client)
    amount = await tally_svc.get_customer_outstanding(
        tally_company_name, contact.tally_ledger_name
    )
    return TallyOutstandingResponse(
        outstanding=amount,
        ledger_name=contact.tally_ledger_name,
    )


# =========================================================================
# Business Card OCR (placeholder)
# =========================================================================

@router.post("/contacts/ocr", response_model=OCRResponse)
async def ocr_business_card(
    data: OCRRequest,
    user=Depends(get_current_user),
):
    """Extract contact info from business card image using AI.

    Port from ContactSwift server/openai.ts OCR endpoint.
    Implementation will call OpenAI GPT-4o or Gemini vision API.
    """
    raise HTTPException(
        status_code=501,
        detail="OCR not yet implemented; wire up GPT-4o vision",
    )


# =========================================================================
# Distributors
# =========================================================================

@router.get("/distributors", response_model=list[DistributorResponse])
async def list_distributors(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    region: Optional[str] = None,
    business_unit: Optional[str] = None,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """List distributors with optional region/BU/search filtering."""
    svc = SalesDistributorService(db)
    items, _ = await svc.list_distributors(
        org_node_ids=org_nodes,
        page=page,
        page_size=page_size,
        region=region,
        business_unit=business_unit,
        search=search,
    )
    return [DistributorResponse.model_validate(d) for d in items]


@router.post("/distributors", response_model=DistributorResponse, status_code=201)
async def create_distributor(
    data: DistributorCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesDistributorService(db)
    org_node_id = user.current_company_id or user.org_node_id
    distributor = await svc.create_distributor(data, org_node_id, user.id)
    return DistributorResponse.model_validate(distributor)


@router.get("/distributors/geo", response_model=list[DistributorGeoPoint])
async def get_distributors_geo(
    business_unit: Optional[str] = None,
    country: Optional[str] = None,
    classification_status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """Return distributor lat/lng data for the coverage map.

    Response: list of DistributorGeoPoint with coordinates for Leaflet markers.
    Filters: business_unit (e.g. "Paper & Pulp"), country, classification_status.
    """
    svc = SalesDistributorService(db)
    distributors = await svc.get_geo_data(
        org_node_ids=org_nodes,
        business_unit=business_unit,
        country=country,
        classification_status=classification_status,
    )
    return [
        DistributorGeoPoint(
            id=d.id,
            company_name=d.company_name,
            latitude=d.latitude,
            longitude=d.longitude,
            city=d.city,
            state=d.state,
            country=d.country,
            region=d.region,
            business_units=d.business_units or [],
            product_type=d.product_type,
            enrichment_confidence=d.enrichment_confidence,
            email_engagement_status=d.email_engagement_status,
            total_emails_sent=d.total_emails_sent,
            total_emails_replied=d.total_emails_replied,
            website=d.website,
            scrape_status=d.scrape_status,
        )
        for d in distributors
    ]


@router.get("/distributors/{distributor_id}", response_model=DistributorResponse)
async def get_distributor(
    distributor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesDistributorService(db)
    distributor = await svc.get_distributor(distributor_id)
    if not distributor:
        raise HTTPException(status_code=404, detail="Distributor not found")
    return DistributorResponse.model_validate(distributor)


@router.patch("/distributors/{distributor_id}", response_model=DistributorResponse)
async def update_distributor(
    distributor_id: uuid.UUID,
    data: DistributorUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesDistributorService(db)
    distributor = await svc.update_distributor(distributor_id, data, user.id)
    if not distributor:
        raise HTTPException(status_code=404, detail="Distributor not found")
    return DistributorResponse.model_validate(distributor)


# =========================================================================
# Leads
# =========================================================================

@router.get("/leads", response_model=list[LeadResponse])
async def list_leads(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SalesLeadService(db)
    items, _ = await svc.list_leads(
        org_node_ids=org_nodes,
        status=status,
        page=page,
        page_size=page_size,
    )
    return [LeadResponse.model_validate(lead) for lead in items]


@router.post("/leads", response_model=LeadResponse, status_code=201)
async def create_lead(
    data: LeadCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesLeadService(db)
    org_node_id = user.current_company_id or user.org_node_id
    lead = await svc.create_lead(data, org_node_id, user.id)
    return LeadResponse.model_validate(lead)


@router.get("/leads/{lead_id}", response_model=LeadResponse)
async def get_lead(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SalesLeadService(db)
    lead = await svc.get_lead(lead_id, org_nodes)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return LeadResponse.model_validate(lead)


@router.patch("/leads/{lead_id}", response_model=LeadResponse)
async def update_lead(
    lead_id: uuid.UUID,
    data: LeadUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesLeadService(db)
    lead = await svc.update_lead(lead_id, data, user.id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return LeadResponse.model_validate(lead)


# =========================================================================
# Enquiries
# =========================================================================

@router.get("/enquiries", response_model=list[EnquiryResponse])
async def list_enquiries(
    status: Optional[str] = None,
    scope: str = Query("team", regex="^(mine|team|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    team_ids = await resolve_team_ids(user, db, scope)
    svc = SalesEnquiryService(db)
    items, _ = await svc.list_enquiries(
        org_node_ids=org_nodes,
        status=status,
        page=page,
        page_size=page_size,
        created_by_in=team_ids,
    )
    return [EnquiryResponse.model_validate(e) for e in items]


@router.post("/enquiries", response_model=EnquiryResponse, status_code=201)
async def create_enquiry(
    data: EnquiryCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesEnquiryService(db)
    org_node_id = user.current_company_id or user.org_node_id
    enquiry = await svc.create_enquiry(data, org_node_id, user.id)
    return EnquiryResponse.model_validate(enquiry)


@router.get("/enquiries/{enquiry_id}", response_model=EnquiryResponse)
async def get_enquiry(
    enquiry_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SalesEnquiryService(db)
    enquiry = await svc.get_enquiry(enquiry_id, org_nodes)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return EnquiryResponse.model_validate(enquiry)


@router.patch("/enquiries/{enquiry_id}", response_model=EnquiryResponse)
async def update_enquiry(
    enquiry_id: uuid.UUID,
    data: EnquiryUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesEnquiryService(db)
    enquiry = await svc.update_enquiry(enquiry_id, data, user.id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return EnquiryResponse.model_validate(enquiry)


# =========================================================================
# Follow-Ups
# =========================================================================

@router.get("/follow-ups", response_model=list[FollowUpResponse])
async def list_follow_ups(
    assigned_to: Optional[uuid.UUID] = None,
    pending_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SalesFollowUpService(db)
    items, _ = await svc.list_follow_ups(
        org_node_ids=org_nodes,
        assigned_to=assigned_to,
        pending_only=pending_only,
        page=page,
        page_size=page_size,
    )
    return [FollowUpResponse.model_validate(f) for f in items]


@router.post("/follow-ups", response_model=FollowUpResponse, status_code=201)
async def create_follow_up(
    data: FollowUpCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesFollowUpService(db)
    org_node_id = user.current_company_id or user.org_node_id
    follow_up = await svc.create_follow_up(data, org_node_id, user.id)
    return FollowUpResponse.model_validate(follow_up)


@router.patch("/follow-ups/{follow_up_id}", response_model=FollowUpResponse)
async def update_follow_up(
    follow_up_id: uuid.UUID,
    data: FollowUpUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesFollowUpService(db)
    follow_up = await svc.update_follow_up(follow_up_id, data, user.id)
    if not follow_up:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    return FollowUpResponse.model_validate(follow_up)


# =========================================================================
# Activities
# =========================================================================

@router.get("/activities", response_model=list[ActivityResponse])
async def list_activities(
    entity_type: str = Query(...),
    entity_id: uuid.UUID = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesActivityService(db)
    items, _ = await svc.list_activities(
        entity_type=entity_type,
        entity_id=entity_id,
        page=page,
        page_size=page_size,
    )
    return [ActivityResponse.model_validate(a) for a in items]


@router.post("/activities", response_model=ActivityResponse, status_code=201)
async def create_activity(
    data: ActivityCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesActivityService(db)
    org_node_id = user.current_company_id or user.org_node_id
    activity = await svc.log_activity(data, org_node_id, user.id)
    return ActivityResponse.model_validate(activity)


# =========================================================================
# Pipeline / Deals
# =========================================================================

@router.get("/pipeline", response_model=PipelineBoard)
async def get_pipeline(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    svc = SalesPipelineService(db)
    board = await svc.get_board(org_nodes)
    columns = [
        PipelineColumn(
            stage=PipelineStageResponse.model_validate(col["stage"]),
            deals=[DealResponse.model_validate(d) for d in col["deals"]],
            total_value=col["total_value"],
        )
        for col in board
    ]
    return PipelineBoard(columns=columns)


@router.post("/deals", response_model=DealResponse, status_code=201)
async def create_deal(
    data: DealCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesPipelineService(db)
    org_node_id = user.current_company_id or user.org_node_id
    deal = await svc.create_deal(data, org_node_id, user.id)
    return DealResponse.model_validate(deal)


@router.patch("/deals/{deal_id}", response_model=DealResponse)
async def update_deal(
    deal_id: uuid.UUID,
    data: DealUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    svc = SalesPipelineService(db)
    deal = await svc.update_deal(deal_id, data, user.id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    return DealResponse.model_validate(deal)


@router.patch("/deals/{deal_id}/move")
async def move_deal(
    deal_id: uuid.UUID,
    stage_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Move a deal to a new pipeline stage (Kanban drag-and-drop)."""
    svc = SalesPipelineService(db)
    deal = await svc.move_deal(deal_id, stage_id, user.id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    return DealResponse.model_validate(deal)


# =========================================================================
# Matches
# =========================================================================

@router.get("/matches", response_model=list[MatchResponse])
async def list_matches(
    distributor_id: Optional[uuid.UUID] = None,
    product_ref: Optional[str] = None,
    min_score: float = Query(0.0, ge=0.0),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
):
    """List product-distributor matches, filtered by distributor, product, or score."""
    from sqlalchemy import select
    from app.modules.sales.models import SalesMatch

    query = select(SalesMatch).where(
        SalesMatch.org_node_id.in_(org_nodes),
        SalesMatch.total_score >= min_score,
    )

    if distributor_id:
        query = query.where(SalesMatch.distributor_id == distributor_id)
    if product_ref:
        query = query.where(SalesMatch.product_ref == product_ref)

    query = query.order_by(SalesMatch.total_score.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    return [MatchResponse.model_validate(m) for m in result.scalars().all()]


# =========================================================================
# Quotations
# =========================================================================

@router.get("/quotations")
async def list_quotations(
    scope: str = Query("team", regex="^(mine|team|all)$"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("sales", "view")),
):
    from app.modules.sales.models import SalesQuotation
    team_ids = await resolve_team_ids(user, db, scope)
    query = select(SalesQuotation).where(SalesQuotation.org_node_id.in_(org_nodes))
    if team_ids is not None:
        query = query.where(SalesQuotation.created_by.in_(team_ids))
    query = query.order_by(SalesQuotation.created_at.desc()).limit(100)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "quotation_number": i.quotation_number,
            "quotation_date": i.quotation_date.isoformat() if i.quotation_date else None,
            "customer_name": i.customer_name,
            "customer_code": i.customer_code,
            "subject": i.subject,
            "total_amount": str(i.total_amount) if i.total_amount is not None else None,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/quotations", status_code=201)
async def create_quotation(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("sales", "create")),
):
    from app.modules.sales.models import SalesQuotation
    from datetime import date
    org_node_id = user.current_company_id or user.org_node_id
    q = SalesQuotation(
        id=uuid.uuid4(),
        org_node_id=org_node_id,
        quotation_number=data.get("quotation_number") or f"QT-{uuid.uuid4().hex[:8]}",
        quotation_date=date.today(),
        customer_name=data.get("customer_name"),
        customer_code=data.get("customer_code"),
        contact_person=data.get("contact_person"),
        contact_email=data.get("contact_email"),
        subject=data.get("subject"),
        validity_days=data.get("validity_days"),
        delivery_terms=data.get("delivery_terms"),
        payment_terms=data.get("payment_terms"),
        currency=data.get("currency") or "INR",
        subtotal=data.get("subtotal"),
        tax_amount=data.get("tax_amount"),
        total_amount=data.get("total_amount"),
        status=data.get("status") or "draft",
        remarks=data.get("remarks"),
        created_by=user.id,
    )
    db.add(q)
    await db.commit()
    return {"id": str(q.id), "quotation_number": q.quotation_number}


@router.get("/quotations/{quotation_id}")
async def get_quotation(
    quotation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("sales", "view")),
):
    from app.modules.sales.models import SalesQuotation
    result = await db.execute(
        select(SalesQuotation).where(
            SalesQuotation.id == quotation_id,
            SalesQuotation.org_node_id.in_(org_nodes),
        )
    )
    q = result.scalar_one_or_none()
    if not q:
        raise HTTPException(status_code=404, detail="Quotation not found")
    return {
        "id": str(q.id),
        "quotation_number": q.quotation_number,
        "quotation_date": q.quotation_date.isoformat() if q.quotation_date else None,
        "enquiry_id": str(q.enquiry_id) if q.enquiry_id else None,
        "customer_name": q.customer_name,
        "customer_code": q.customer_code,
        "contact_person": q.contact_person,
        "contact_email": q.contact_email,
        "subject": q.subject,
        "validity_days": q.validity_days,
        "delivery_terms": q.delivery_terms,
        "payment_terms": q.payment_terms,
        "currency": q.currency,
        "subtotal": str(q.subtotal) if q.subtotal is not None else None,
        "tax_amount": str(q.tax_amount) if q.tax_amount is not None else None,
        "total_amount": str(q.total_amount) if q.total_amount is not None else None,
        "status": q.status,
        "remarks": q.remarks,
        "file_path": q.file_path,
        "created_at": q.created_at.isoformat() if q.created_at else None,
    }


# =========================================================================
# Tour Plans
# =========================================================================

@router.get("/tour-plans")
async def list_tour_plans(
    scope: str = Query("team", regex="^(mine|team|all)$"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("sales", "view")),
):
    from app.modules.sales.models import SalesTourPlan
    team_ids = await resolve_team_ids(user, db, scope)
    query = select(SalesTourPlan).where(SalesTourPlan.org_node_id.in_(org_nodes))
    if team_ids is not None:
        query = query.where(SalesTourPlan.created_by.in_(team_ids))
    query = query.order_by(SalesTourPlan.created_at.desc()).limit(100)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "employee_id": str(i.employee_id) if i.employee_id else None,
            "employee_name": i.employee_name,
            "tour_date": i.tour_date.isoformat() if i.tour_date else None,
            "start_time": i.start_time,
            "end_time": i.end_time,
            "customer_name": i.customer_name,
            "customer_code": i.customer_code,
            "city": i.city,
            "purpose": i.purpose,
            "mode_of_activity": i.mode_of_activity,
            "status": i.status,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/tour-plans", status_code=201)
async def create_tour_plan(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("sales", "create")),
):
    from app.modules.sales.models import SalesTourPlan
    from datetime import date as _date
    org_node_id = user.current_company_id or user.org_node_id
    tour_date_str = data.get("tour_date")
    tour_date_val = _date.fromisoformat(tour_date_str) if tour_date_str else None
    next_fu_str = data.get("next_follow_up_date")
    next_fu_val = _date.fromisoformat(next_fu_str) if next_fu_str else None
    tp = SalesTourPlan(
        id=uuid.uuid4(),
        org_node_id=org_node_id,
        employee_id=data.get("employee_id") or user.id,
        employee_name=data.get("employee_name"),
        tour_date=tour_date_val,
        start_time=data.get("start_time"),
        end_time=data.get("end_time"),
        customer_name=data.get("customer_name"),
        customer_code=data.get("customer_code"),
        city=data.get("city"),
        purpose=data.get("purpose"),
        mode_of_activity=data.get("mode_of_activity"),
        status=data.get("status") or "planned",
        next_follow_up_date=next_fu_val,
        created_by=user.id,
    )
    db.add(tp)
    await db.commit()
    return {"id": str(tp.id)}


# =========================================================================
# Daily Activity (DCR)
# =========================================================================

@router.get("/daily-activity")
async def list_daily_activity(
    scope: str = Query("team", regex="^(mine|team|all)$"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("sales", "view")),
):
    from app.modules.sales.models import SalesDailyActivity
    team_ids = await resolve_team_ids(user, db, scope)
    query = select(SalesDailyActivity).where(SalesDailyActivity.org_node_id.in_(org_nodes))
    if team_ids is not None:
        query = query.where(SalesDailyActivity.created_by.in_(team_ids))
    query = query.order_by(SalesDailyActivity.created_at.desc()).limit(100)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "employee_id": str(i.employee_id) if i.employee_id else None,
            "employee_name": i.employee_name,
            "activity_date": i.activity_date.isoformat() if i.activity_date else None,
            "customer_name": i.customer_name,
            "customer_code": i.customer_code,
            "mode_of_activity": i.mode_of_activity,
            "activity_purpose": i.activity_purpose,
            "discussion_details": i.discussion_details,
            "proposed_action": i.proposed_action,
            "next_follow_up_date": i.next_follow_up_date.isoformat() if i.next_follow_up_date else None,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/daily-activity", status_code=201)
async def create_daily_activity(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("sales", "create")),
):
    from app.modules.sales.models import SalesDailyActivity
    from datetime import date as _date
    org_node_id = user.current_company_id or user.org_node_id
    activity_date_str = data.get("activity_date")
    activity_date_val = _date.fromisoformat(activity_date_str) if activity_date_str else _date.today()
    next_fu_str = data.get("next_follow_up_date")
    next_fu_val = _date.fromisoformat(next_fu_str) if next_fu_str else None
    da = SalesDailyActivity(
        id=uuid.uuid4(),
        org_node_id=org_node_id,
        employee_id=data.get("employee_id") or user.id,
        employee_name=data.get("employee_name"),
        activity_date=activity_date_val,
        customer_name=data.get("customer_name"),
        customer_code=data.get("customer_code"),
        mode_of_activity=data.get("mode_of_activity"),
        activity_purpose=data.get("activity_purpose"),
        discussion_details=data.get("discussion_details"),
        proposed_action=data.get("proposed_action"),
        confidential_report=data.get("confidential_report"),
        next_follow_up_date=next_fu_val,
        created_by=user.id,
    )
    db.add(da)
    await db.commit()
    return {"id": str(da.id)}


# =========================================================================
# Customer Complaints
# =========================================================================

@router.get("/complaints")
async def list_complaints(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("sales", "view")),
):
    from app.modules.sales.models import SalesCustomerComplaint
    result = await db.execute(
        select(SalesCustomerComplaint)
        .where(SalesCustomerComplaint.org_node_id.in_(org_nodes))
        .order_by(SalesCustomerComplaint.created_at.desc())
        .limit(100)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "complaint_number": i.complaint_number,
            "customer_name": i.customer_name,
            "customer_code": i.customer_code,
            "complaint_type": i.complaint_type,
            "subject": i.subject,
            "description": i.description,
            "priority": i.priority,
            "status": i.status,
            "assigned_to": str(i.assigned_to) if i.assigned_to else None,
            "resolution": i.resolution,
            "resolved_date": i.resolved_date.isoformat() if i.resolved_date else None,
            "created_at": i.created_at.isoformat() if i.created_at else None,
        }
        for i in items
    ]


@router.post("/complaints", status_code=201)
async def create_complaint(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("sales", "create")),
):
    from app.modules.sales.models import SalesCustomerComplaint
    org_node_id = user.current_company_id or user.org_node_id
    c = SalesCustomerComplaint(
        id=uuid.uuid4(),
        org_node_id=org_node_id,
        complaint_number=data.get("complaint_number") or f"CMP-{uuid.uuid4().hex[:8]}",
        customer_name=data.get("customer_name"),
        customer_code=data.get("customer_code"),
        complaint_type=data.get("complaint_type"),
        subject=data.get("subject"),
        description=data.get("description"),
        priority=data.get("priority") or "medium",
        status=data.get("status") or "open",
        assigned_to=data.get("assigned_to"),
        created_by=user.id,
    )
    db.add(c)
    await db.commit()
    return {"id": str(c.id), "complaint_number": c.complaint_number}


# =========================================================================
# Pipeline Summary
# =========================================================================

@router.get("/pipeline/summary")
async def pipeline_summary(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("sales", "view")),
):
    """Return pipeline stats: total deals per stage plus aggregate value."""
    from app.modules.sales.models import SalesDeal, SalesPipelineStage
    result = await db.execute(
        select(
            SalesDeal.stage_id,
            func.count(SalesDeal.id).label("deal_count"),
            func.coalesce(func.sum(SalesDeal.value), 0).label("total_value"),
        )
        .where(SalesDeal.org_node_id.in_(org_nodes))
        .group_by(SalesDeal.stage_id)
    )
    rows = result.all()

    stage_result = await db.execute(
        select(SalesPipelineStage).where(SalesPipelineStage.org_node_id.in_(org_nodes))
    )
    stages = {s.id: s for s in stage_result.scalars().all()}

    by_stage = []
    grand_total_value = 0.0
    grand_total_count = 0
    for stage_id, deal_count, total_value in rows:
        stage = stages.get(stage_id)
        value_float = float(total_value or 0)
        by_stage.append({
            "stage_id": str(stage_id),
            "stage_name": stage.name if stage else None,
            "sort_order": stage.sort_order if stage else None,
            "deal_count": int(deal_count or 0),
            "total_value": value_float,
        })
        grand_total_value += value_float
        grand_total_count += int(deal_count or 0)

    by_stage.sort(key=lambda x: (x["sort_order"] is None, x["sort_order"] or 0))
    return {
        "total_deals": grand_total_count,
        "total_value": grand_total_value,
        "by_stage": by_stage,
    }


# =========================================================================
# Follow-ups due filter
# =========================================================================

@router.get("/follow-ups/due")
async def list_follow_ups_due(
    due: str = Query("today", description="Filter window: today"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    org_nodes=Depends(get_accessible_org_nodes),
    _=Depends(has_permission("sales", "view")),
):
    """Return follow-ups due (scheduled_at <= end-of-today) and not yet completed."""
    from datetime import datetime, time, timezone
    from app.modules.sales.models import SalesFollowUp

    today = datetime.now(tz=timezone.utc).date()
    end_of_today = datetime.combine(today, time.max, tzinfo=timezone.utc)

    query = (
        select(SalesFollowUp)
        .where(
            SalesFollowUp.org_node_id.in_(org_nodes),
            SalesFollowUp.scheduled_at <= end_of_today,
            SalesFollowUp.completed_at.is_(None),
        )
        .order_by(SalesFollowUp.scheduled_at.asc())
        .limit(200)
    )
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        {
            "id": str(i.id),
            "contact_id": str(i.contact_id) if i.contact_id else None,
            "enquiry_id": str(i.enquiry_id) if i.enquiry_id else None,
            "assigned_to": str(i.assigned_to) if i.assigned_to else None,
            "scheduled_at": i.scheduled_at.isoformat() if i.scheduled_at else None,
            "follow_up_type": i.follow_up_type,
            "notes": i.notes,
            "outcome": i.outcome,
        }
        for i in items
    ]
