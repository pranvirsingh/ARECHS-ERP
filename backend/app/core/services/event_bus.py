"""
Cross-module event bus for factory automation.

Usage in a service method:
    from app.core.services.event_bus import emit_event

    # After approving an indent:
    await emit_event(db, "procurement", "indent.approved", {
        "indent_id": str(indent.id),
        "org_node_id": str(indent.org_node_id),
        "user_id": str(user_id),
    })

The event bus:
1. Looks up AutomationRule rows matching trigger_module + trigger_event
2. Filters to rules enabled for the entity's company (or global defaults)
3. Executes each matching rule's action handler
4. Logs the result

All rules are DISABLED by default. Nothing fires until explicitly enabled.
"""
import logging
from typing import Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.automation import AutomationRule

logger = logging.getLogger("automation")


# Registry of action handlers
# Key: "{action_module}.{action_type}" -> async handler function
_handlers: dict[str, Any] = {}


def register_handler(action_module: str, action_type: str):
    """Decorator to register an automation handler."""
    def decorator(func):
        key = f"{action_module}.{action_type}"
        _handlers[key] = func
        return func
    return decorator


async def emit_event(
    db: AsyncSession,
    trigger_module: str,
    trigger_event: str,
    payload: dict,
) -> list[dict]:
    """
    Emit an event and execute any enabled automation rules that match.

    Returns a list of results from executed handlers.
    """
    org_node_id = payload.get("org_node_id")

    # Find matching rules (company-specific or global, enabled only)
    query = (
        select(AutomationRule)
        .where(AutomationRule.trigger_module == trigger_module)
        .where(AutomationRule.trigger_event == trigger_event)
        .where(AutomationRule.is_enabled == True)  # noqa: E712
    )

    if org_node_id:
        # Company-specific rules OR global (company_id IS NULL)
        query = query.where(
            (AutomationRule.company_id == org_node_id)
            | (AutomationRule.company_id.is_(None))
        )
    else:
        query = query.where(AutomationRule.company_id.is_(None))

    query = query.order_by(AutomationRule.priority)

    result = await db.execute(query)
    rules = result.scalars().all()

    if not rules:
        return []

    results = []
    for rule in rules:
        handler_key = f"{rule.action_module}.{rule.action_type}"
        handler = _handlers.get(handler_key)

        if not handler:
            logger.warning(
                f"Automation rule '{rule.rule_key}' matched but no handler "
                f"registered for '{handler_key}'"
            )
            continue

        try:
            result_data = await handler(db, payload, rule)
            results.append({
                "rule_key": rule.rule_key,
                "status": "executed",
                "result": result_data,
            })
            logger.info(f"Automation '{rule.rule_key}' executed successfully")
        except Exception as e:
            logger.error(f"Automation '{rule.rule_key}' failed: {e}", exc_info=True)
            results.append({
                "rule_key": rule.rule_key,
                "status": "error",
                "error": str(e),
            })

    return results
