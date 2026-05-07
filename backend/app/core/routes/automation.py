import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, has_permission
from app.core.models.automation import AutomationRule
from app.core.services.automation_seed import seed_automation_rules

router = APIRouter(prefix="/api/admin/automations", tags=["admin-automations"])


@router.get("")
async def list_automation_rules(
    category: str | None = None,
    enabled_only: bool = False,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("admin", "view")),
):
    query = select(AutomationRule).order_by(
        AutomationRule.category, AutomationRule.priority
    )
    if category:
        query = query.where(AutomationRule.category == category)
    if enabled_only:
        query = query.where(AutomationRule.is_enabled == True)  # noqa: E712
    result = await db.execute(query)
    rules = result.scalars().all()
    return [
        {
            "id": str(r.id),
            "rule_key": r.rule_key,
            "name": r.name,
            "description": r.description,
            "trigger_module": r.trigger_module,
            "trigger_event": r.trigger_event,
            "action_module": r.action_module,
            "action_type": r.action_type,
            "is_enabled": r.is_enabled,
            "category": r.category,
            "effort_estimate": r.effort_estimate,
            "priority": r.priority,
            "company_id": str(r.company_id) if r.company_id else None,
        }
        for r in rules
    ]


@router.post("/{rule_id}/toggle")
async def toggle_automation_rule(
    rule_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("admin", "edit")),
):
    rule = await db.get(AutomationRule, rule_id)
    if not rule:
        raise HTTPException(404, "Rule not found")
    rule.is_enabled = not rule.is_enabled
    await db.commit()
    return {
        "id": str(rule.id),
        "rule_key": rule.rule_key,
        "is_enabled": rule.is_enabled,
    }


@router.post("/seed")
async def seed_rules(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    _=Depends(has_permission("admin", "edit")),
):
    result = await seed_automation_rules(db)
    await db.commit()
    return result
