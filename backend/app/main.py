import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select as _select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import _permission_query_base, get_current_user
from app.core.error_middleware import ErrorLoggingMiddleware
from app.core.module_access_middleware import module_access_middleware
from app.core.models.org import OrgNode
from app.core.models.user import User
from app.core.services.auth_service import login, refresh_access_token, switch_company
from app.modules.admin.router import router as admin_router
from app.modules.operations.router import router as operations_router
from app.modules.production.router import router as production_router
from app.modules.procurement.router import router as procurement_router
from app.modules.sales.router import router as sales_router
from app.modules.outreach.router import router as outreach_router
from app.modules.inventory.router import router as inventory_router
from app.modules.trade.router import router as trade_router
from app.modules.quality.router import router as quality_router
from app.modules.reporting.router import router as reporting_router
from app.modules.docstore.router import router as docstore_router
from app.modules.samples.router import router as samples_router
from app.modules.hr.router import router as hr_router
from app.modules.finance.router import router as finance_router
from app.modules.market.router import router as market_router
from app.modules.tally_sync.router import router as tally_sync_router
from app.core.routes.automation import router as automation_router
import app.core.services.automation_handlers  # noqa: F401  -- registers handlers


@asynccontextmanager
async def lifespan(app):
    import asyncio
    from app.core.config import settings
    from app.modules.outreach.background import start_background_tasks, stop_background_tasks
    from app.modules.inventory.tally_sync import tally_sync_scheduler
    from app.modules.reporting.scheduler import start_report_scheduler, stop_report_scheduler
    from app.modules.market.background import (
        start_background_tasks as start_market_bg,
        stop_background_tasks as stop_market_bg,
    )
    from app.modules.tally_sync.tasks import start_scheduler as start_tally_sync_scheduler, stop_scheduler as stop_tally_sync_scheduler

    await start_background_tasks()
    inventory_sync_task = None
    if settings.TALLY_SYNC_ENABLED:
        inventory_sync_task = asyncio.create_task(tally_sync_scheduler())
    await start_report_scheduler()
    await start_market_bg()
    start_tally_sync_scheduler()
    yield
    # Shutdown: close Playwright browser if it was initialized
    try:
        from app.modules.market.services.playwright_linkedin import LinkedInBrowserManager
        manager = LinkedInBrowserManager.get_instance()
        await manager.shutdown()
    except Exception:
        pass
    stop_tally_sync_scheduler()
    await stop_market_bg()
    await stop_report_scheduler()
    if inventory_sync_task:
        inventory_sync_task.cancel()
        try:
            await inventory_sync_task
        except asyncio.CancelledError:
            pass
    await stop_background_tasks()


app = FastAPI(title="ARECHS", version="0.1.0", lifespan=lifespan)

app.add_middleware(ErrorLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://27.107.115.66:9000",
        "http://27.107.115.66:3000",
        "http://27.107.115.66",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Cross-module access gate: scoped users (those with at least one permission
# row) can only reach modules they're explicitly granted. Superadmins and
# legacy users (no permission rows) bypass.
app.middleware("http")(module_access_middleware)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "arechs-backend"}


# --- Client error logging ---


class ClientErrorReport(BaseModel):
    error_type: str
    error_message: str
    stack: str | None = None
    module: str | None = None
    endpoint: str | None = None
    user_agent: str | None = None
    url: str | None = None


@app.post("/api/errors/client")
async def log_client_error(
    req: ClientErrorReport,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Log a client-side (frontend) error to the error_log table.

    This endpoint is intentionally not auth-required so errors on the login
    page can still be captured. User ID is extracted from the JWT if present.
    """
    from app.core.error_middleware import _extract_user_id_from_request
    from app.core.models.error_log import ErrorLog

    user_id = _extract_user_id_from_request(request)
    module = req.module or "frontend"
    # Extract module from URL path if provided
    if req.url and not req.module:
        try:
            from urllib.parse import urlparse
            path = urlparse(req.url).path
            parts = [p for p in path.split("/") if p]
            if parts:
                module = f"frontend:{parts[0]}"
        except Exception:
            pass

    err = ErrorLog(
        id=uuid.uuid4(),
        module=module,
        endpoint=req.endpoint or req.url,
        method="CLIENT",
        error_type=req.error_type,
        error_message=req.error_message[:5000],
        traceback=req.stack,
        user_id=user_id,
        ip_address=request.client.host if request.client else None,
        user_agent=req.user_agent or request.headers.get("user-agent", "")[:500],
        email_sent=False,
    )
    db.add(err)
    await db.commit()
    return {"logged": True, "error_id": str(err.id)}


# --- Auth schemas ---


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class SwitchCompanyRequest(BaseModel):
    company_id: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


# --- Auth routes ---


@app.post("/api/auth/login")
async def auth_login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await login(db, req.email, req.password)
    if not result:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return result


@app.post("/api/auth/refresh")
async def auth_refresh(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    result = await refresh_access_token(db, req.refresh_token)
    if not result:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    return result


@app.post("/api/auth/change-password")
async def auth_change_password(
    req: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Verify the current password and replace it with new_password.

    Also clears the `must_change_password` flag so the forced-change redirect
    stops firing on subsequent /api/auth/me calls.
    """
    from app.core.security import hash_password, verify_password
    if not verify_password(req.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if len(req.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 8 characters",
        )
    if req.new_password == req.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from the current password",
        )
    user.password_hash = hash_password(req.new_password)
    user.must_change_password = False
    await db.commit()
    return {"changed": True}


@app.post("/api/auth/switch-company")
async def auth_switch_company(
    req: SwitchCompanyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await switch_company(db, user.id, uuid.UUID(req.company_id))
    if not result:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to this company")
    return result


@app.get("/api/auth/me")
async def auth_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.is_superadmin:
        result = await db.execute(
            _select(OrgNode)
            .where(OrgNode.is_active == True, OrgNode.node_type == "company")  # noqa: E712
            .order_by(OrgNode.sort_order)
        )
        nodes = result.scalars().all()
        companies = [
            {"id": str(n.id), "code": n.code, "name": n.name, "is_default": False}
            for n in nodes
        ]
    else:
        access_ids = [a.org_node_id for a in user.org_access]
        if access_ids:
            result = await db.execute(
                _select(OrgNode)
                .where(OrgNode.id.in_(access_ids), OrgNode.is_active == True)  # noqa: E712
                .order_by(OrgNode.sort_order)
            )
            nodes = result.scalars().all()
            default_set = {a.org_node_id: a.is_default for a in user.org_access}
            companies = [
                {
                    "id": str(n.id),
                    "code": n.code,
                    "name": n.name,
                    "is_default": default_set.get(n.id, False),
                }
                for n in nodes
            ]
        else:
            companies = []

    # Resolve this user's effective permissions for frontend gating
    perm_rows: list[dict] = []
    if not user.is_superadmin:
        perm_q = await db.execute(
            _permission_query_base(user.id, user.current_company_id).distinct()
        )
        perm_rows = [
            {"module": m, "action": a, "scope": s}
            for (m, a, s) in perm_q.fetchall()
        ]

    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "is_superadmin": user.is_superadmin,
        "must_change_password": bool(user.must_change_password),
        "company_id": str(user.current_company_id) if hasattr(user, "current_company_id") and user.current_company_id else None,
        "companies": companies,
        "permissions": perm_rows,
    }


@app.get("/api/dashboard/pending-approvals")
async def dashboard_pending_approvals(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return items pending the current user's approval across all chains."""
    from app.core.services.approval_service import get_pending_for_user
    from app.core.models.approval import ApprovalInstance, ApprovalChainConfig, ApprovalStep

    instances = await get_pending_for_user(db, user.id)

    # Also check for reporting_manager type steps
    # Find employee IDs that report to the current user
    my_emp = await db.execute(text(
        "SELECT e.id FROM hr_employee e WHERE e.user_id = :uid"
    ), {"uid": user.id})
    my_emp_row = my_emp.fetchone()

    rm_instances = []
    if my_emp_row:
        # Find employees who report to me
        reports = await db.execute(text(
            "SELECT e.user_id FROM hr_employee e WHERE e.reporting_manager_id = :mid AND e.user_id IS NOT NULL"
        ), {"mid": my_emp_row[0]})
        report_user_ids = [r[0] for r in reports.fetchall()]

        if report_user_ids:
            # Find pending instances submitted by those users where current step has reporting_manager type
            from sqlalchemy import select as _sel
            rm_result = await db.execute(
                _sel(ApprovalInstance)
                .join(ApprovalStep, (ApprovalInstance.chain_id == ApprovalStep.chain_id) & (ApprovalInstance.current_step == ApprovalStep.step_order))
                .where(
                    ApprovalInstance.status == "pending",
                    ApprovalStep.approver_type == "reporting_manager",
                    ApprovalInstance.submitted_by.in_(report_user_ids),
                )
            )
            rm_instances = list(rm_result.scalars().all())

    all_pending = {str(i.id): i for i in instances + rm_instances}

    items = []
    for inst in all_pending.values():
        items.append({
            "id": str(inst.id),
            "entity_type": inst.entity_type,
            "entity_id": str(inst.entity_id),
            "current_step": inst.current_step,
            "submitted_at": inst.submitted_at.isoformat() if inst.submitted_at else None,
        })

    return {"count": len(items), "items": items}


@app.get("/api/dashboard/summary")
async def dashboard_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Dashboard KPI summary with recent records for each module."""
    from sqlalchemy import select as _sel, func
    from app.core.dependencies import get_accessible_org_nodes
    from app.core.services.org_service import get_org_subtree_ids

    org_ids = []
    if user.current_company_id:
        org_ids = await get_org_subtree_ids(db, user.current_company_id)
    elif user.is_superadmin:
        from app.core.models.org import OrgNode
        r = await db.execute(_sel(OrgNode.id).where(OrgNode.is_active == True))  # noqa: E712
        org_ids = [row[0] for row in r.fetchall()]

    oid_strs = [str(i) for i in org_ids]

    async def count_table(table_name: str, extra: str = "") -> int:
        try:
            r = await db.execute(text(
                f"SELECT COUNT(*) FROM {table_name} WHERE org_node_id::text = ANY(:ids) {extra}"
            ), {"ids": oid_strs})
            return r.scalar() or 0
        except Exception:
            await db.rollback()
            return 0

    total_das = await count_table("ops_dispatch_advice")
    active_batches = await count_table("prod_batch", "AND status IN ('draft','in_progress','planned')")
    open_pos = await count_table("proc_purchase_order", "AND status NOT IN ('completed','cancelled')")
    pending_bills = await count_table("proc_bill_approval", "AND bill_status NOT IN ('approved','paid','rejected')")
    employees = await count_table("hr_employee", "AND employee_status = 'active'")
    open_tickets = await count_table("proc_help_ticket", "AND ticket_status NOT IN ('resolved','closed')")

    async def recent(table: str, cols: str, order: str = "created_at DESC", limit: int = 5) -> list:
        try:
            r = await db.execute(text(
                f"SELECT {cols} FROM {table} WHERE org_node_id::text = ANY(:ids) ORDER BY {order} LIMIT {limit}"
            ), {"ids": oid_strs})
            rows = []
            for row in r.fetchall():
                d = dict(row._mapping)
                for k, v in d.items():
                    if hasattr(v, 'isoformat'):
                        d[k] = v.isoformat()
                    elif not isinstance(v, (str, int, float, bool, type(None))):
                        d[k] = str(v)
                rows.append(d)
            return rows
        except Exception as e:
            await db.rollback()
            import logging
            logging.error(f"Dashboard recent query failed for {table}: {e}")
            return []

    recent_dispatch = await recent(
        "ops_dispatch_advice",
        "id, da_number, dispatch_to_name as customer, status, created_at"
    )
    recent_batches = await recent(
        "prod_batch",
        "id, batch_no as batch_number, product_name as product, status, created_at"
    )
    recent_indents = await recent(
        "proc_indent",
        "id, indent_no as indent_number, item_description as material, status, created_at"
    )
    recent_pos = await recent(
        "proc_purchase_order",
        "id, po_number, '' as vendor, status, created_at"
    )
    recent_samples = await recent(
        "sample_requisition",
        "id, requisition_number, product_name, current_step, created_at"
    )

    return {
        "total_das": total_das,
        "active_batches": active_batches,
        "open_pos": open_pos,
        "pending_bills": pending_bills,
        "employees": employees,
        "open_tickets": open_tickets,
        "recent_dispatch": recent_dispatch,
        "recent_batches": recent_batches,
        "recent_indents": recent_indents,
        "recent_pos": recent_pos,
        "recent_samples": recent_samples,
    }


@app.get("/api/rm-price-history/{rm_name}")
async def get_rm_price_history(
    rm_name: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get price history for a specific raw material over time."""
    result = await db.execute(text("""
        SELECT raw_material_name, new_price, old_price, price_date
        FROM rm_price_history
        WHERE raw_material_name = :name
        ORDER BY price_date ASC
    """), {"name": rm_name})
    rows = result.fetchall()
    history = []
    for row in rows:
        history.append({
            "date": row[3].isoformat() if row[3] else None,
            "price": float(row[1]) if row[1] else None,
            "old_price": float(row[2]) if row[2] else None,
        })
    return {"material": rm_name, "history": history}


@app.get("/api/rm-price-history")
async def search_rm_price_history(
    q: str = "",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List RMs that have price history, optionally filtered."""
    result = await db.execute(text("""
        SELECT raw_material_name, COUNT(*) changes,
               MIN(new_price) min_price, MAX(new_price) max_price,
               MAX(price_date) last_update
        FROM rm_price_history
        WHERE raw_material_name ILIKE :q
        GROUP BY raw_material_name
        ORDER BY changes DESC
        LIMIT 30
    """), {"q": f"%{q}%"})
    return [
        {
            "name": row[0],
            "changes": row[1],
            "min_price": float(row[2]) if row[2] else None,
            "max_price": float(row[3]) if row[3] else None,
            "last_update": row[4].isoformat() if row[4] else None,
        }
        for row in result.fetchall()
    ]


app.include_router(admin_router)
app.include_router(operations_router)
app.include_router(production_router)
app.include_router(procurement_router)
app.include_router(sales_router)
app.include_router(outreach_router)
app.include_router(inventory_router)
app.include_router(trade_router)
app.include_router(quality_router)
app.include_router(reporting_router)
app.include_router(docstore_router)
app.include_router(samples_router)
app.include_router(hr_router)
app.include_router(finance_router)
app.include_router(market_router)
app.include_router(tally_sync_router)
app.include_router(automation_router)
