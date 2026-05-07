from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.modules.reporting.models import RptSavedReport, RptTextToSqlLog
from app.modules.reporting import text_to_sql, services

router = APIRouter(prefix="/api/reporting", tags=["Reporting & BI"])


@router.get("/tables")
async def list_queryable_tables(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    tables = await text_to_sql.get_available_tables(db)
    return {"tables": tables}


@router.get("/tables/{table_name}/schema")
async def get_table_schema(
    table_name: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    schema = await text_to_sql.get_table_schema(db, table_name)
    return {"schema": schema}


@router.post("/text-to-sql/generate")
async def generate_sql_from_text(
    table_name: str,
    query: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "create")),
):
    schema = await text_to_sql.get_table_schema(db, table_name)
    sql = await text_to_sql.generate_sql(query, schema, table_name)

    log = RptTextToSqlLog(
        user_id=user.id,
        natural_language_query=query,
        generated_sql=sql,
        org_node_id=user.current_company_id,
    )
    db.add(log)
    await db.commit()
    return {"sql": sql, "log_id": str(log.id)}


@router.post("/text-to-sql/execute")
async def execute_text_to_sql(
    sql: str,
    log_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "create")),
):
    result = await text_to_sql.execute_query(db, sql)

    if log_id:
        log = await db.get(RptTextToSqlLog, log_id)
        if log:
            log.was_executed = True
            log.row_count = result["row_count"]
            log.execution_time_ms = result["execution_time_ms"]

    await db.commit()
    return result


@router.get("/reports")
async def list_saved_reports(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    own = await db.scalars(
        select(RptSavedReport).where(RptSavedReport.owner_id == user.id)
    )
    public = await services.get_public_reports(db, user.current_company_id)
    return {"own": list(own.all()), "public": public}


@router.get("/dashboard/data")
async def get_dashboard_data(
    db: AsyncSession = Depends(get_db),
    user=Depends(has_permission("reporting", "view")),
):
    """
    Unified dashboard combining ERP metrics + Tally metrics.
    Cross-module call: Reporting -> finance.api.get_latest_tally_snapshot()
    """
    return await services.get_dashboard_data(db, user.current_company_id)


@router.get("/dashboard/config")
async def get_dashboard_config(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    config = await services.get_user_dashboard(db, user.id)
    if not config:
        return {"widgets": []}
    return {"widgets": config.widgets}
