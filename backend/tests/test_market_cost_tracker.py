"""Tests for Market Map cost tracking service.

Uses real DB (test database) for source_run queries.
"""

from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import MarketSourceRun
from app.modules.market.clients.cost_tracker import (
    get_monthly_spend,
    check_budget,
    create_source_run,
    complete_source_run,
    get_cost_summary,
    BudgetExceededError,
)


class TestCostTracker:
    @pytest_asyncio.fixture
    async def seed_runs(self, db: AsyncSession):
        """Create some Apify source runs for this month."""
        run1 = MarketSourceRun(
            source_type="apify_leads",
            status="completed",
            rows_fetched=100,
            cost_usd=Decimal("0.17"),
        )
        run2 = MarketSourceRun(
            source_type="apify_leads",
            status="completed",
            rows_fetched=500,
            cost_usd=Decimal("0.77"),
        )
        run3 = MarketSourceRun(
            source_type="apify_linkedin",
            status="completed",
            rows_fetched=25,
            cost_usd=Decimal("0.12"),
        )
        # Apollo run (no cost)
        run4 = MarketSourceRun(
            source_type="apollo_org",
            status="completed",
            rows_fetched=200,
        )
        db.add_all([run1, run2, run3, run4])
        await db.commit()
        return [run1, run2, run3, run4]

    @pytest.mark.asyncio
    async def test_monthly_spend(self, db: AsyncSession, seed_runs):
        spend = await get_monthly_spend(db)
        # Only apify_ runs count: 0.17 + 0.77 + 0.12 = 1.06
        assert spend == Decimal("1.06")

    @pytest.mark.asyncio
    async def test_check_budget_passes(self, db: AsyncSession, seed_runs):
        # With $50 budget and $1.06 spent, $5 estimate should pass
        monthly = await check_budget(db, Decimal("5.00"))
        assert monthly == Decimal("1.06")

    @pytest.mark.asyncio
    async def test_check_budget_fails(self, db: AsyncSession, seed_runs):
        # With $50 budget and $1.06 spent, $49 estimate should fail
        with pytest.raises(BudgetExceededError) as exc_info:
            await check_budget(db, Decimal("49.00"))
        assert exc_info.value.monthly_spent == Decimal("1.06")
        assert exc_info.value.estimated_cost == Decimal("49.00")

    @pytest.mark.asyncio
    async def test_check_budget_force_override(self, db: AsyncSession, seed_runs):
        # force=True bypasses budget check
        monthly = await check_budget(db, Decimal("49.00"), force=True)
        assert monthly == Decimal("1.06")

    @pytest.mark.asyncio
    async def test_create_and_complete_run(self, db: AsyncSession):
        run = await create_source_run(
            db,
            source_type="apify_leads",
            estimated_cost_usd=Decimal("1.52"),
            leads_requested=1000,
        )
        await db.flush()
        assert run.status == "running"
        assert run.estimated_cost_usd == Decimal("1.52")

        completed = await complete_source_run(
            db,
            run,
            status="completed",
            rows_fetched=950,
            rows_new=800,
            cost_usd=Decimal("1.45"),
            apify_run_id="run_test_123",
            apify_dataset_id="ds_test_456",
        )
        assert completed.status == "completed"
        assert completed.cost_usd == Decimal("1.45")
        assert completed.apify_run_id == "run_test_123"
        assert completed.rows_new == 800

    @pytest.mark.asyncio
    async def test_get_cost_summary(self, db: AsyncSession, seed_runs):
        summary = await get_cost_summary(db)
        assert summary["monthly_spend_usd"] == pytest.approx(1.06, abs=0.01)
        assert summary["runs_this_month"] == 3  # 3 apify_ runs
        assert summary["leads_enriched_this_month"] == 625  # 100 + 500 + 25
        assert summary["monthly_budget_usd"] == 50.0
