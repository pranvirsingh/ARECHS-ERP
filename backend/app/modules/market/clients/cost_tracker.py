"""
Cost tracking for Apify runs.

Enforces a monthly budget threshold (APIFY_MONTHLY_BUDGET_USD from settings).
Every Apify run creates/updates a market_source_run row with:
  - estimated_cost_usd (before run)
  - cost_usd (after run, from Apify usageTotalUsd)
  - apify_run_id, apify_dataset_id
  - leads_requested, rows_fetched

Monthly spend is computed from market_source_run rows where source_type
starts with 'apify_' and started_at is within the current calendar month.
"""

import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.market.models import MarketSourceRun

logger = logging.getLogger(__name__)


class BudgetExceededError(Exception):
    """Raised when a run would exceed the monthly Apify budget."""

    def __init__(self, monthly_spent: Decimal, estimated_cost: Decimal, budget: Decimal):
        self.monthly_spent = monthly_spent
        self.estimated_cost = estimated_cost
        self.budget = budget
        super().__init__(
            f"Budget exceeded: ${monthly_spent:.2f} already spent + "
            f"${estimated_cost:.2f} estimated = ${monthly_spent + estimated_cost:.2f} "
            f"(budget: ${budget:.2f}/month)"
        )


async def get_monthly_spend(db: AsyncSession) -> Decimal:
    """
    Get total Apify spend for the current calendar month.

    Sums cost_usd from all market_source_run rows where:
    - source_type starts with 'apify_'
    - started_at is in the current calendar month
    - status is not 'failed' (failed runs may still have partial cost)
    """
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    result = await db.execute(
        select(func.coalesce(func.sum(MarketSourceRun.cost_usd), 0)).where(
            and_(
                MarketSourceRun.source_type.startswith("apify_"),
                MarketSourceRun.started_at >= month_start,
            )
        )
    )
    return Decimal(str(result.scalar()))


async def check_budget(
    db: AsyncSession,
    estimated_cost: Decimal,
    force: bool = False,
) -> Decimal:
    """
    Check if estimated cost fits within the monthly budget.

    Args:
        db: Database session.
        estimated_cost: Estimated cost of the planned run.
        force: If True, skip budget check (for admin overrides).

    Returns:
        Current monthly spend.

    Raises:
        BudgetExceededError: If the run would exceed the budget.
    """
    monthly_spent = await get_monthly_spend(db)
    budget = Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD))

    if not force and (monthly_spent + estimated_cost) > budget:
        raise BudgetExceededError(monthly_spent, estimated_cost, budget)

    logger.info(
        "Budget check passed: $%.2f spent + $%.2f estimated = $%.2f (budget: $%.2f)",
        monthly_spent, estimated_cost, monthly_spent + estimated_cost, budget,
    )
    return monthly_spent


async def create_source_run(
    db: AsyncSession,
    *,
    source_type: str,
    estimated_cost_usd: Decimal | None = None,
    leads_requested: int | None = None,
    apollo_key_used: str | None = None,
) -> MarketSourceRun:
    """
    Create a new market_source_run entry before starting an external API call.

    Args:
        db: Database session.
        source_type: One of: "apollo_org", "apollo_people", "apify_leads", "apify_linkedin".
        estimated_cost_usd: Pre-run cost estimate (Apify only).
        leads_requested: Number of leads requested (Apify fetch_count).
        apollo_key_used: Which Apollo key ("people", "org", "companies").

    Returns:
        The created MarketSourceRun (status="running").
    """
    run = MarketSourceRun(
        source_type=source_type,
        status="running",
        estimated_cost_usd=estimated_cost_usd,
        leads_requested=leads_requested,
        apollo_key_used=apollo_key_used,
    )
    db.add(run)
    await db.flush()
    logger.info("Created source run %s (type=%s)", run.id, source_type)
    return run


async def complete_source_run(
    db: AsyncSession,
    run: MarketSourceRun,
    *,
    status: str = "completed",
    rows_fetched: int = 0,
    rows_new: int = 0,
    rows_updated: int = 0,
    cost_usd: Decimal | None = None,
    apify_run_id: str | None = None,
    apify_dataset_id: str | None = None,
    apollo_pages_fetched: int | None = None,
    error_message: str | None = None,
) -> MarketSourceRun:
    """
    Mark a source run as completed/failed and record results.

    Args:
        db: Database session.
        run: The MarketSourceRun to update.
        status: Final status ("completed" or "failed").
        rows_fetched: Total rows returned from the API.
        rows_new: New rows written to the DB.
        rows_updated: Existing rows updated.
        cost_usd: Actual cost (from Apify usageTotalUsd).
        apify_run_id: Apify run ID.
        apify_dataset_id: Apify dataset ID.
        apollo_pages_fetched: Number of Apollo pages fetched.
        error_message: Error details if failed.

    Returns:
        The updated MarketSourceRun.
    """
    run.status = status
    run.completed_at = datetime.now(timezone.utc)
    run.rows_fetched = rows_fetched
    run.rows_new = rows_new
    run.rows_updated = rows_updated
    if cost_usd is not None:
        run.cost_usd = cost_usd
    if apify_run_id:
        run.apify_run_id = apify_run_id
    if apify_dataset_id:
        run.apify_dataset_id = apify_dataset_id
    if apollo_pages_fetched is not None:
        run.apollo_pages_fetched = apollo_pages_fetched
    if error_message:
        run.error_message = error_message

    await db.flush()
    logger.info(
        "Completed source run %s: status=%s fetched=%d new=%d cost=$%.4f",
        run.id, status, rows_fetched, rows_new, cost_usd or 0,
    )
    return run


async def get_cost_summary(db: AsyncSession) -> dict:
    """
    Get cost summary for the pipeline admin dashboard.

    Returns:
        Dict with monthly_spend, budget, runs_this_month, leads_enriched_this_month.
    """
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    apify_filter = and_(
        MarketSourceRun.source_type.startswith("apify_"),
        MarketSourceRun.started_at >= month_start,
    )

    monthly_spend = Decimal(str(
        (await db.execute(
            select(func.coalesce(func.sum(MarketSourceRun.cost_usd), 0)).where(apify_filter)
        )).scalar()
    ))

    runs_count = (await db.execute(
        select(func.count(MarketSourceRun.id)).where(apify_filter)
    )).scalar() or 0

    leads_enriched = (await db.execute(
        select(func.coalesce(func.sum(MarketSourceRun.rows_fetched), 0)).where(apify_filter)
    )).scalar() or 0

    return {
        "monthly_spend_usd": float(monthly_spend),
        "monthly_budget_usd": settings.APIFY_MONTHLY_BUDGET_USD,
        "budget_remaining_usd": float(
            Decimal(str(settings.APIFY_MONTHLY_BUDGET_USD)) - monthly_spend
        ),
        "runs_this_month": runs_count,
        "leads_enriched_this_month": int(leads_enriched),
        "month": now.strftime("%Y-%m"),
    }
