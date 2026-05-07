"""/api/tally-sync admin endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.core.models.org import OrgNode
from app.core.models.user import User
from app.modules.tally_sync.bridge_client import BridgeClient
from app.modules.tally_sync.pdf_renderer import render_sales_invoice_pdf, render_voucher_pdf
from app.modules.tally_sync.models import TallySyncState, TallyVoucherReview
from app.modules.tally_sync.schemas import (
    BridgeVoucherDetail,
    SyncRunResult,
    TallySyncStateOut,
    TallyVoucherReviewOut,
    TallyVoucherReviewResolution,
)
from app.core.models.tally_xml import TallyLink
from app.modules.tally_sync.services import (
    sync_all_companies_sales,
    sync_one_company_voucher_type,
)

router = APIRouter(prefix="/api/tally-sync", tags=["tally_sync"])


@router.get("/status", response_model=list[TallySyncStateOut])
async def status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    q = (
        select(TallySyncState, OrgNode.tally_company_key)
        .join(OrgNode, OrgNode.id == TallySyncState.org_node_id)
    )
    rows = (await db.execute(q)).all()
    return [
        TallySyncStateOut(
            org_node_id=s.org_node_id,
            tally_company_key=key or "",
            voucher_type=s.voucher_type,
            last_alter_id=s.last_alter_id,
            last_sync_at=s.last_sync_at,
            last_success_at=s.last_success_at,
            last_error=s.last_error,
            is_locked=s.is_locked,
        )
        for s, key in rows
    ]


@router.post("/run", response_model=list[SyncRunResult])
async def run_now(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    """Trigger immediate sync run for all companies, Sales only."""
    bridge = BridgeClient()
    return await sync_all_companies_sales(db, bridge)


@router.post("/run/{company_key}/{voucher_type}", response_model=SyncRunResult)
async def run_one(
    company_key: str,
    voucher_type: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    node = (
        await db.execute(
            select(OrgNode).where(OrgNode.tally_company_key == company_key)
        )
    ).scalar_one_or_none()
    if node is None:
        raise HTTPException(404, f"No org_node with tally_company_key={company_key!r}")
    bridge = BridgeClient()
    return await sync_one_company_voucher_type(
        db,
        org_node_id=node.id,
        tally_company_key=company_key,
        voucher_type=voucher_type,
        bridge_client=bridge,
    )


@router.get("/review", response_model=list[TallyVoucherReviewOut])
async def list_reviews(
    status: str = Query("unresolved", pattern="^(unresolved|resolved|all)$"),
    company: str | None = None,
    voucher_type: str | None = None,
    limit: int = Query(100, le=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "view")),
):
    q = select(TallyVoucherReview)
    if status == "unresolved":
        q = q.where(TallyVoucherReview.resolved_at.is_(None))
    elif status == "resolved":
        q = q.where(TallyVoucherReview.resolved_at.is_not(None))
    if company:
        q = q.where(TallyVoucherReview.tally_company_key == company)
    if voucher_type:
        q = q.where(TallyVoucherReview.voucher_type == voucher_type)
    q = q.order_by(TallyVoucherReview.created_at.desc()).limit(limit)
    rows = (await db.execute(q)).scalars().all()
    return [TallyVoucherReviewOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/review/{review_id}/resolve", response_model=TallyVoucherReviewOut)
async def resolve_review(
    review_id: uuid.UUID,
    body: TallyVoucherReviewResolution,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(has_permission("admin", "edit")),
):
    review = (
        await db.execute(
            select(TallyVoucherReview).where(TallyVoucherReview.id == review_id)
        )
    ).scalar_one_or_none()
    if review is None:
        raise HTTPException(404, "Review not found")
    if review.resolved_at is not None:
        raise HTTPException(409, "Already resolved")

    now = datetime.now(timezone.utc)
    review.resolved_at = now
    review.resolved_by_user_id = getattr(user, "id", None)
    review.resolution_action = body.action
    review.resolution_target_id = body.target_id
    if body.notes:
        review.notes = (review.notes or "") + f"\n[{now.isoformat()}] {body.notes}"

    await db.commit()
    await db.refresh(review)
    return TallyVoucherReviewOut.model_validate(review, from_attributes=True)


@router.get("/invoice/{master_id}/pdf")
async def invoice_pdf(
    master_id: str,
    company: str = Query(..., description="Tally company key (RMCPL/SCPL/CETL/RMCPCPL)"),
    _user: User = Depends(get_current_user),
    _perm: None = Depends(has_permission("admin", "view")),
):
    bridge = BridgeClient()
    try:
        detail = await bridge.get_voucher_detail(company=company, master_id=master_id)
    except Exception as e:
        raise HTTPException(502, f"Bridge error: {e}")

    pdf = render_sales_invoice_pdf(detail, company_name=f"Tally company: {company}")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="invoice-{master_id}.pdf"'},
    )


# ---- Generic by-ARECHS-entity link / PDF endpoints ----------------------
# Used by the entity detail pages (DA, invoice, voucher, PO, bill) to surface
# a "Save as PDF" button when the row has a Tally link with cached voucher_data.

_ALLOWED_TABLES = {
    "ops_invoice",
    "ops_dispatch_advice",
    "fin_voucher",
    "proc_bill_approval",
    "proc_purchase_order",
}


def _check_table(table: str) -> None:
    if table not in _ALLOWED_TABLES:
        raise HTTPException(400, f"Unsupported table '{table}'. Allowed: {sorted(_ALLOWED_TABLES)}")


@router.get("/by-arechs/{table}/{arechs_id}/link")
async def link_for_arechs(
    table: str,
    arechs_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Tells the frontend whether a Tally PDF is available for this row."""
    _check_table(table)
    link = (await db.execute(
        select(TallyLink)
        .where(TallyLink.arechs_table == table, TallyLink.arechs_id == arechs_id)
        .order_by(TallyLink.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    if link is None or not link.tally_master_id:
        return {"has_tally_link": False}
    return {
        "has_tally_link": True,
        "master_id": link.tally_master_id,
        "voucher_type": link.tally_voucher_type,
        "alter_id": link.tally_alter_id,
        "is_cancelled": link.tally_is_cancelled,
        "voucher_number": link.tally_voucher_number,
        "tally_date": link.tally_date.isoformat() if link.tally_date else None,
        "has_cached_data": link.voucher_data is not None,
    }


@router.get("/by-arechs/{table}/{arechs_id}/pdf")
async def pdf_for_arechs(
    table: str,
    arechs_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Render PDF from cached voucher_data; fall back to live bridge fetch."""
    _check_table(table)
    link = (await db.execute(
        select(TallyLink, OrgNode.tally_company_key)
        .join(OrgNode, OrgNode.id == TallyLink.org_node_id)
        .where(TallyLink.arechs_table == table, TallyLink.arechs_id == arechs_id)
        .order_by(TallyLink.created_at.desc())
        .limit(1)
    )).first()
    if link is None:
        raise HTTPException(404, "No Tally link for this record")
    link_obj, company_key = link
    if not link_obj.tally_master_id:
        raise HTTPException(404, "Tally link exists but has no master_id (legacy row)")

    detail: BridgeVoucherDetail
    if link_obj.voucher_data:
        detail = BridgeVoucherDetail.model_validate(link_obj.voucher_data)
    else:
        if not company_key:
            raise HTTPException(409, "Tally link not cached and company has no tally_company_key")
        bridge = BridgeClient()
        try:
            detail = await bridge.get_voucher_detail(
                company=company_key, master_id=link_obj.tally_master_id
            )
        except Exception as e:
            raise HTTPException(502, f"Bridge error: {e}")

    pdf = render_voucher_pdf(
        detail,
        company_name=f"Tally company: {company_key or 'unknown'}",
        voucher_kind=link_obj.tally_voucher_type or detail.type,
    )
    fname = f"{table}-{arechs_id}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{fname}"'},
    )
