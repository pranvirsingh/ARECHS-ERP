"""Tests for Sales pipeline/deal operations: create deal, move between stages, board view, org isolation."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.sales.models import SalesPipelineStage, SalesDeal
from app.modules.sales.schemas import DealCreate
from app.modules.sales.services import SalesPipelineService


@pytest_asyncio.fixture
async def pipeline_stages(db: AsyncSession, test_company: OrgNode, test_user: User):
    """Create default pipeline stages for testing."""
    stages = []
    for i, (name, is_won, is_lost) in enumerate(
        [
            ("Contacted", False, False),
            ("Interested", False, False),
            ("Negotiating", False, False),
            ("Won", True, False),
            ("Lost", False, True),
        ],
        start=1,
    ):
        stage = SalesPipelineStage(
            id=uuid.uuid4(),
            org_node_id=test_company.id,
            created_by=test_user.id,
            name=name,
            sort_order=i,
            is_won=is_won,
            is_lost=is_lost,
        )
        db.add(stage)
        stages.append(stage)
    await db.commit()
    for s in stages:
        await db.refresh(s)
    return stages


@pytest.mark.asyncio
async def test_create_deal(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pipeline_stages: list[SalesPipelineStage],
):
    svc = SalesPipelineService(db)
    data = DealCreate(
        title="Test Deal",
        stage_id=pipeline_stages[0].id,
        value=50000.0,
        currency="INR",
        probability=30,
    )
    deal = await svc.create_deal(data, test_company.id, test_user.id)
    assert deal.id is not None
    assert deal.title == "Test Deal"
    assert deal.value == 50000.0
    assert deal.stage_id == pipeline_stages[0].id


@pytest.mark.asyncio
async def test_move_deal_between_stages(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pipeline_stages: list[SalesPipelineStage],
):
    svc = SalesPipelineService(db)
    deal = await svc.create_deal(
        DealCreate(title="Movable Deal", stage_id=pipeline_stages[0].id, value=10000.0),
        test_company.id,
        test_user.id,
    )
    assert deal.stage_id == pipeline_stages[0].id

    moved = await svc.move_deal(deal.id, pipeline_stages[2].id, test_user.id)
    assert moved is not None
    assert moved.stage_id == pipeline_stages[2].id


@pytest.mark.asyncio
async def test_pipeline_board_returns_all_stages(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pipeline_stages: list[SalesPipelineStage],
):
    svc = SalesPipelineService(db)
    # Add a deal in the first stage
    await svc.create_deal(
        DealCreate(title="Board Deal", stage_id=pipeline_stages[0].id, value=5000.0),
        test_company.id,
        test_user.id,
    )

    board = await svc.get_board([test_company.id])
    assert len(board) == len(pipeline_stages)
    # First stage should have 1 deal
    first_stage_entry = board[0]
    assert len(first_stage_entry["deals"]) == 1
    assert first_stage_entry["total_value"] == 5000.0


@pytest.mark.asyncio
async def test_pipeline_org_isolation(
    db: AsyncSession,
    test_company: OrgNode,
    test_user: User,
    pipeline_stages: list[SalesPipelineStage],
):
    """Pipeline board for a different org should not show this org's stages."""
    svc = SalesPipelineService(db)
    other_org = OrgNode(
        id=uuid.uuid4(), node_type="company", name="Other Org", code="OTH"
    )
    db.add(other_org)
    await db.commit()

    board = await svc.get_board([other_org.id])
    assert len(board) == 0
