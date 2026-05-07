import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.approval import (
    ApprovalAction,
    ApprovalChainConfig,
    ApprovalInstance,
    ApprovalStep,
)


async def submit_for_approval(
    db: AsyncSession,
    company_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    submitted_by: uuid.UUID,
) -> ApprovalInstance | None:
    """Find the active chain config for the given company/entity_type,
    then create an ApprovalInstance at step 1 with status 'pending'.
    Returns None if no active chain config exists."""
    result = await db.execute(
        select(ApprovalChainConfig)
        .where(
            ApprovalChainConfig.company_id == company_id,
            ApprovalChainConfig.entity_type == entity_type,
            ApprovalChainConfig.is_active == True,  # noqa: E712
        )
        .options(selectinload(ApprovalChainConfig.steps))
    )
    chain = result.scalar_one_or_none()
    if not chain or not chain.steps:
        return None

    instance = ApprovalInstance(
        id=uuid.uuid4(),
        chain_id=chain.id,
        entity_type=entity_type,
        entity_id=entity_id,
        current_step=1,
        status="pending",
        submitted_by=submitted_by,
    )
    db.add(instance)
    await db.commit()
    await db.refresh(instance)
    return instance


async def take_action(
    db: AsyncSession,
    instance_id: uuid.UUID,
    acted_by: uuid.UUID,
    action: str,
    remarks: str | None = None,
) -> ApprovalInstance:
    """Record an approval action on the instance's current step.

    - 'approved': advance to the next step, or mark 'approved' if this
      was the final step in the chain.
    - 'rejected': stop the chain and mark status 'rejected'.
    - 'escalated': mark status 'escalated'.
    """
    result = await db.execute(
        select(ApprovalInstance)
        .where(ApprovalInstance.id == instance_id)
        .options(selectinload(ApprovalInstance.actions))
        .with_for_update()
    )
    instance = result.scalar_one_or_none()
    if not instance:
        raise ValueError("Approval instance not found")

    chain_result = await db.execute(
        select(ApprovalChainConfig)
        .where(ApprovalChainConfig.id == instance.chain_id)
        .options(selectinload(ApprovalChainConfig.steps))
    )
    chain = chain_result.scalar_one_or_none()
    if not chain:
        raise ValueError("Approval chain not found")
    if not chain.steps:
        raise ValueError("Approval chain has no steps configured")
    max_step = max(s.step_order for s in chain.steps)

    approval_action = ApprovalAction(
        id=uuid.uuid4(),
        instance_id=instance.id,
        step_order=instance.current_step,
        action=action,
        acted_by=acted_by,
        remarks=remarks,
    )
    db.add(approval_action)

    if action == "rejected":
        instance.status = "rejected"
    elif action == "approved":
        if instance.current_step >= max_step:
            instance.status = "approved"
        else:
            instance.current_step += 1
    elif action == "escalated":
        instance.status = "escalated"

    await db.commit()
    await db.refresh(instance)
    return instance


async def get_instance(
    db: AsyncSession,
    instance_id: uuid.UUID,
) -> ApprovalInstance | None:
    """Retrieve an approval instance with all its actions eagerly loaded."""
    result = await db.execute(
        select(ApprovalInstance)
        .where(ApprovalInstance.id == instance_id)
        .options(selectinload(ApprovalInstance.actions))
    )
    return result.scalar_one_or_none()


async def get_pending_for_user(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> list[ApprovalInstance]:
    """Return all pending approval instances where the current step's
    approver matches the given user_id (approver_type='specific_user')."""
    # Subquery: step rows whose approver_id matches and approver_type is specific_user
    step_subq = (
        select(ApprovalStep.chain_id, ApprovalStep.step_order)
        .where(
            ApprovalStep.approver_type == "specific_user",
            ApprovalStep.approver_id == user_id,
        )
        .subquery()
    )

    result = await db.execute(
        select(ApprovalInstance)
        .join(
            step_subq,
            (ApprovalInstance.chain_id == step_subq.c.chain_id)
            & (ApprovalInstance.current_step == step_subq.c.step_order),
        )
        .where(ApprovalInstance.status == "pending")
        .options(selectinload(ApprovalInstance.actions))
    )
    return list(result.scalars().all())
