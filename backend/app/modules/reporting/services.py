"""
Reporting business logic.

Combines ERP metrics (from direct queries across all modules) with
Tally metrics (from finance.api cached snapshots) into a unified
dashboard payload for frontend widgets.
"""
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.reporting.models import RptSavedReport, RptScheduledReport, RptDashboardConfig


async def get_user_dashboard(db: AsyncSession, user_id: UUID) -> RptDashboardConfig | None:
    return await db.scalar(
        select(RptDashboardConfig).where(RptDashboardConfig.user_id == user_id)
    )


async def get_public_reports(db: AsyncSession, org_node_id: UUID) -> list[RptSavedReport]:
    result = await db.scalars(
        select(RptSavedReport).where(
            RptSavedReport.org_node_id == org_node_id,
            RptSavedReport.is_public.is_(True),
        )
    )
    return list(result.all())


async def get_dashboard_data(db: AsyncSession, org_node_id: UUID) -> dict:
    """
    Build the unified dashboard payload combining:
    1. ERP metrics (total DAs this month, batches produced, open indents, etc.) via direct queries
    2. Tally metrics (revenue, outstanding, stock value) via finance.api
    Returns a combined dict for frontend dashboard widgets.

    Cross-module call: Reporting -> finance.api.get_latest_tally_snapshot()
    """
    now = datetime.utcnow()
    first_of_month = date(now.year, now.month, 1)

    # ---- 1. ERP Metrics ----
    erp_metrics = {}

    # Admin: open tasks
    try:
        from app.modules.admin.models import AdmTask
        open_tasks = await db.scalar(
            select(func.count()).where(
                AdmTask.org_node_id == org_node_id,
                AdmTask.status.in_(["open", "in_progress"]),
            )
        )
        erp_metrics["open_tasks"] = open_tasks or 0
    except Exception:
        erp_metrics["open_tasks"] = 0

    # Documents: total files
    try:
        from app.modules.docstore.models import DocFile
        doc_count = await db.scalar(
            select(func.count()).where(
                DocFile.org_node_id == org_node_id,
                DocFile.is_deleted.is_(False),
            )
        )
        erp_metrics["total_documents"] = doc_count or 0
    except Exception:
        erp_metrics["total_documents"] = 0

    # HR: active employee count (if HR module exists)
    try:
        from app.modules.hr.models import HrEmployee
        emp_count = await db.scalar(
            select(func.count()).where(
                HrEmployee.org_node_id == org_node_id,
                HrEmployee.employee_status == "ACTIVE",
            )
        )
        erp_metrics["active_employees"] = emp_count or 0
    except Exception:
        erp_metrics["active_employees"] = 0

    # HR: pending leave requests this month (if HR module exists)
    try:
        from app.modules.hr.models import HrLeaveRequest
        pending_leaves = await db.scalar(
            select(func.count()).where(
                HrLeaveRequest.org_node_id == org_node_id,
                HrLeaveRequest.status == "pending",
                HrLeaveRequest.created_at >= first_of_month,
            )
        )
        erp_metrics["pending_leave_requests"] = pending_leaves or 0
    except Exception:
        erp_metrics["pending_leave_requests"] = 0

    # Finance: expense requests this month (if Finance module exists)
    try:
        from app.modules.finance.models import FinExpenseRequest
        expense_count = await db.scalar(
            select(func.count()).where(
                FinExpenseRequest.org_node_id == org_node_id,
                FinExpenseRequest.created_at >= first_of_month,
            )
        )
        erp_metrics["expense_requests_this_month"] = expense_count or 0

        expense_total = await db.scalar(
            select(func.sum(FinExpenseRequest.total_amount)).where(
                FinExpenseRequest.org_node_id == org_node_id,
                FinExpenseRequest.created_at >= first_of_month,
                FinExpenseRequest.status == "approved",
            )
        )
        erp_metrics["approved_expenses_amount"] = float(expense_total or 0)
    except Exception:
        erp_metrics["expense_requests_this_month"] = 0
        erp_metrics["approved_expenses_amount"] = 0

    # ---- 2. Tally Metrics (via finance.api cross-module call) ----
    tally_metrics = {}
    try:
        from app.modules.finance import api as finance_api

        pl_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "pl")
        if pl_snapshot and pl_snapshot.data:
            tally_metrics["revenue"] = pl_snapshot.data.get("total_income", 0)
            tally_metrics["net_profit"] = pl_snapshot.data.get("net_profit", 0)
            tally_metrics["pl_fetched_at"] = pl_snapshot.fetched_at.isoformat() if pl_snapshot.fetched_at else None

        recv_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "outstanding_receivable")
        if recv_snapshot and recv_snapshot.data:
            tally_metrics["outstanding_receivables"] = recv_snapshot.data.get("total", 0)

        pay_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "outstanding_payable")
        if pay_snapshot and pay_snapshot.data:
            tally_metrics["outstanding_payables"] = pay_snapshot.data.get("total", 0)

        stock_snapshot = await finance_api.get_latest_tally_snapshot(db, org_node_id, "stock_summary")
        if stock_snapshot and stock_snapshot.data:
            tally_metrics["stock_value"] = stock_snapshot.data.get("total_value", 0)
    except Exception:
        # Finance module may not exist yet
        pass

    # ---- 3. Combined payload ----
    return {
        "erp": erp_metrics,
        "tally": tally_metrics,
        "generated_at": datetime.utcnow().isoformat(),
        "org_node_id": str(org_node_id),
    }
