import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.core.models.approval import ApprovalChainConfig, ApprovalStep
from app.core.security import hash_password
from app.core.services.approval_service import (
    get_instance,
    get_pending_for_user,
    submit_for_approval,
    take_action,
)


@pytest.mark.asyncio
async def test_submit_for_approval(db: AsyncSession, test_company: OrgNode, test_user: User):
    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="dispatch_advice",
        name="DA Approval",
        is_active=True,
    )
    step = ApprovalStep(
        id=uuid.uuid4(),
        chain_id=chain.id,
        step_order=1,
        approver_type="specific_user",
        approver_id=test_user.id,
    )
    db.add_all([chain, step])
    await db.commit()

    instance = await submit_for_approval(
        db,
        company_id=test_company.id,
        entity_type="dispatch_advice",
        entity_id=uuid.uuid4(),
        submitted_by=test_user.id,
    )
    assert instance is not None
    assert instance.status == "pending"
    assert instance.current_step == 1


@pytest.mark.asyncio
async def test_approve_advances_step(db: AsyncSession, test_company: OrgNode, test_user: User):
    approver2 = User(
        id=uuid.uuid4(),
        email="approver2@rmc.in",
        password_hash=hash_password("pass"),
        full_name="Approver 2",
        org_node_id=test_company.id,
        is_active=True,
    )
    db.add(approver2)
    await db.flush()

    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="leave_request",
        name="Leave Approval",
        is_active=True,
    )
    step1 = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=1,
        approver_type="specific_user", approver_id=test_user.id,
    )
    step2 = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=2,
        approver_type="specific_user", approver_id=approver2.id,
    )
    db.add_all([chain, step1, step2])
    await db.commit()

    entity_id = uuid.uuid4()
    instance = await submit_for_approval(
        db, test_company.id, "leave_request", entity_id, test_user.id
    )

    updated = await take_action(db, instance.id, test_user.id, "approved", "Looks good")
    assert updated.current_step == 2
    assert updated.status == "pending"

    final = await take_action(db, instance.id, approver2.id, "approved", "Final OK")
    assert final.status == "approved"


@pytest.mark.asyncio
async def test_reject_stops_chain(db: AsyncSession, test_company: OrgNode, test_user: User):
    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="indent",
        name="Indent Approval",
        is_active=True,
    )
    step = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=1,
        approver_type="specific_user", approver_id=test_user.id,
    )
    db.add_all([chain, step])
    await db.commit()

    instance = await submit_for_approval(
        db, test_company.id, "indent", uuid.uuid4(), test_user.id
    )

    result = await take_action(db, instance.id, test_user.id, "rejected", "Not approved")
    assert result.status == "rejected"


@pytest.mark.asyncio
async def test_get_instance(db: AsyncSession, test_company: OrgNode, test_user: User):
    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="purchase_order",
        name="PO Approval",
        is_active=True,
    )
    step = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=1,
        approver_type="specific_user", approver_id=test_user.id,
    )
    db.add_all([chain, step])
    await db.commit()

    entity_id = uuid.uuid4()
    instance = await submit_for_approval(
        db, test_company.id, "purchase_order", entity_id, test_user.id
    )

    fetched = await get_instance(db, instance.id)
    assert fetched is not None
    assert fetched.id == instance.id
    assert fetched.entity_id == entity_id

    missing = await get_instance(db, uuid.uuid4())
    assert missing is None


@pytest.mark.asyncio
async def test_get_pending_for_user(db: AsyncSession, test_company: OrgNode, test_user: User):
    approver = User(
        id=uuid.uuid4(),
        email="pending_approver@rmc.in",
        password_hash=hash_password("pass"),
        full_name="Pending Approver",
        org_node_id=test_company.id,
        is_active=True,
    )
    db.add(approver)
    await db.flush()

    chain = ApprovalChainConfig(
        id=uuid.uuid4(),
        company_id=test_company.id,
        entity_type="expense_claim",
        name="Expense Approval",
        is_active=True,
    )
    step = ApprovalStep(
        id=uuid.uuid4(), chain_id=chain.id, step_order=1,
        approver_type="specific_user", approver_id=approver.id,
    )
    db.add_all([chain, step])
    await db.commit()

    await submit_for_approval(
        db, test_company.id, "expense_claim", uuid.uuid4(), test_user.id
    )

    pending = await get_pending_for_user(db, approver.id)
    assert len(pending) == 1
    assert pending[0].status == "pending"

    none_pending = await get_pending_for_user(db, test_user.id)
    assert len(none_pending) == 0
