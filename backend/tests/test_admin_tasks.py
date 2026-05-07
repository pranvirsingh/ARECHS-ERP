"""Tests for task CRUD with checklists and time logging."""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import OrgNode, User
from app.modules.admin.models import AdmTask, AdmTaskChecklist, AdmTaskTimeLog


# ---------------------------------------------------------------------------
# Task CRUD
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_task(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Create a task with all fields populated."""
    task = AdmTask(
        id=uuid.uuid4(),
        title="Implement payroll module",
        description="Build payroll calculation service with PF/ESI/TDS",
        category="Development",
        status="open",
        priority="high",
        assigned_to=test_user.id,
        assigned_by=test_user.id,
        estimated_hours=40,
        start_date=date(2026, 4, 9),
        end_date=date(2026, 4, 20),
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    assert task.id is not None
    assert task.status == "open"
    assert task.priority == "high"
    assert task.estimated_hours == 40


@pytest.mark.asyncio
async def test_task_status_transitions(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Task moves through open -> in_progress -> review -> completed."""
    task = AdmTask(
        id=uuid.uuid4(),
        title="Status transition test",
        status="open",
        priority="medium",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(task)
    await db.commit()

    for status in ["in_progress", "review", "completed"]:
        task.status = status
        if status == "completed":
            task.completed_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(task)
        assert task.status == status

    assert task.completed_at is not None


@pytest.mark.asyncio
async def test_cancel_task(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Task can be cancelled."""
    task = AdmTask(
        id=uuid.uuid4(),
        title="Cancellable task",
        status="open",
        priority="low",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(task)
    await db.commit()

    task.status = "cancelled"
    await db.commit()
    await db.refresh(task)
    assert task.status == "cancelled"


# ---------------------------------------------------------------------------
# Task checklists
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_task_with_checklist(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Task with sub-task checklist items."""
    task = AdmTask(
        id=uuid.uuid4(),
        title="Multi-step task",
        status="open",
        priority="medium",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(task)
    await db.flush()

    items = [
        AdmTaskChecklist(id=uuid.uuid4(), task_id=task.id, text="Design schema", sort_order=1),
        AdmTaskChecklist(id=uuid.uuid4(), task_id=task.id, text="Write models", sort_order=2),
        AdmTaskChecklist(id=uuid.uuid4(), task_id=task.id, text="Write tests", sort_order=3),
    ]
    db.add_all(items)
    await db.commit()

    checklist = (await db.scalars(
        select(AdmTaskChecklist)
        .where(AdmTaskChecklist.task_id == task.id)
        .order_by(AdmTaskChecklist.sort_order)
    )).all()

    assert len(checklist) == 3
    assert checklist[0].text == "Design schema"
    assert checklist[2].text == "Write tests"
    assert all(item.is_done is False for item in checklist)


@pytest.mark.asyncio
async def test_checklist_item_toggle(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Toggle checklist item done/undone."""
    task = AdmTask(
        id=uuid.uuid4(),
        title="Toggle test",
        status="in_progress",
        priority="medium",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(task)
    await db.flush()

    item = AdmTaskChecklist(
        id=uuid.uuid4(), task_id=task.id, text="Step 1", sort_order=1, is_done=False
    )
    db.add(item)
    await db.commit()

    # Mark done
    item.is_done = True
    await db.commit()
    await db.refresh(item)
    assert item.is_done is True

    # Toggle back
    item.is_done = False
    await db.commit()
    await db.refresh(item)
    assert item.is_done is False


# ---------------------------------------------------------------------------
# Task time logging
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_task_time_log(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Log time against a task."""
    task = AdmTask(
        id=uuid.uuid4(),
        title="Time logged task",
        status="in_progress",
        priority="medium",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(task)
    await db.flush()

    log1 = AdmTaskTimeLog(
        id=uuid.uuid4(),
        task_id=task.id,
        user_id=test_user.id,
        hours=Decimal("3.5"),
        description="Initial implementation",
        log_date=date(2026, 4, 9),
    )
    log2 = AdmTaskTimeLog(
        id=uuid.uuid4(),
        task_id=task.id,
        user_id=test_user.id,
        hours=Decimal("2.0"),
        description="Bug fixes",
        log_date=date(2026, 4, 10),
    )
    db.add_all([log1, log2])
    await db.commit()

    logs = (await db.scalars(
        select(AdmTaskTimeLog).where(AdmTaskTimeLog.task_id == task.id)
    )).all()

    assert len(logs) == 2
    total_hours = sum(log.hours for log in logs)
    assert total_hours == Decimal("5.5")


# ---------------------------------------------------------------------------
# Manager remarks
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_task_manager_remark(
    db: AsyncSession, test_company: OrgNode, test_user: User
):
    """Manager can add a remark to a task."""
    task = AdmTask(
        id=uuid.uuid4(),
        title="Needs review",
        status="review",
        priority="high",
        org_node_id=test_company.id,
        created_by=test_user.id,
    )
    db.add(task)
    await db.commit()

    task.manager_remark = "Good progress, needs edge case handling"
    task.remark_by = test_user.id
    task.remark_date = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(task)

    assert task.manager_remark is not None
    assert "edge case" in task.manager_remark
    assert task.remark_by == test_user.id
