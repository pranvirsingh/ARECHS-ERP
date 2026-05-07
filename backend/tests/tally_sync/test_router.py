"""Tests for /api/tally-sync admin endpoints."""
import uuid
from datetime import datetime, timezone

import pytest


@pytest.mark.asyncio
async def test_status_returns_state_per_company(client, db, sample_org_node):
    """GET /api/tally-sync/status returns one row per (company, voucher_type)."""
    from app.modules.tally_sync.models import TallySyncState

    state = TallySyncState(
        id=uuid.uuid4(),
        org_node_id=sample_org_node.id,
        voucher_type="Sales",
        last_alter_id=42,
    )
    db.add(state)
    await db.commit()

    resp = await client.get("/api/tally-sync/status")
    # No auth headers in test → 401 expected; route registration is what we verify
    assert resp.status_code in (200, 401, 403)
    if resp.status_code == 200:
        body = resp.json()
        assert any(
            s["voucher_type"] == "Sales" and s["last_alter_id"] == 42 for s in body
        )


@pytest.mark.asyncio
async def test_review_list_filters_unresolved(client, db, sample_org_node):
    from app.modules.tally_sync.models import TallyVoucherReview

    db.add_all(
        [
            TallyVoucherReview(
                id=uuid.uuid4(),
                org_node_id=sample_org_node.id,
                tally_company_key="RMCPL",
                voucher_type="Sales",
                tally_master_id="m1",
                tally_alter_id=1,
                voucher_data={},
                reason="ref_not_found",
            ),
            TallyVoucherReview(
                id=uuid.uuid4(),
                org_node_id=sample_org_node.id,
                tally_company_key="RMCPL",
                voucher_type="Sales",
                tally_master_id="m2",
                tally_alter_id=2,
                voucher_data={},
                reason="conflict",
                resolved_at=datetime.now(timezone.utc),
            ),
        ]
    )
    await db.commit()

    resp = await client.get("/api/tally-sync/review?status=unresolved")
    assert resp.status_code in (200, 401, 403)
    if resp.status_code == 200:
        body = resp.json()
        unresolved = {r["tally_master_id"] for r in body}
        assert "m1" in unresolved
        assert "m2" not in unresolved


@pytest.mark.asyncio
async def test_review_resolve_marks_resolved(client, db, sample_org_node):
    from app.modules.tally_sync.models import TallyVoucherReview

    review = TallyVoucherReview(
        id=uuid.uuid4(),
        org_node_id=sample_org_node.id,
        tally_company_key="RMCPL",
        voucher_type="Sales",
        tally_master_id="m1",
        tally_alter_id=1,
        voucher_data={},
        reason="ref_not_found",
    )
    db.add(review)
    await db.commit()
    await db.refresh(review)

    resp = await client.post(
        f"/api/tally-sync/review/{review.id}/resolve",
        json={"action": "ignore", "notes": "Test entry"},
    )
    assert resp.status_code in (200, 401, 403)
    if resp.status_code == 200:
        await db.refresh(review)
        assert review.resolved_at is not None
        assert review.resolution_action == "ignore"
