import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import User
from app.core.models.notification import Notification
from app.core.services.notification_service import (
    create_notification,
    get_notifications,
    get_unread_count,
    mark_all_as_read,
    mark_as_read,
)


@pytest.mark.asyncio
async def test_create_notification(db: AsyncSession, test_user: User):
    notif = await create_notification(
        db,
        user_id=test_user.id,
        title="DA needs approval",
        body="Dispatch Advice #123 is pending your approval",
        module="operations",
        entity_type="dispatch_advice",
        entity_id=uuid.uuid4(),
        channel="both",
    )
    assert notif.id is not None
    assert notif.is_read is False


@pytest.mark.asyncio
async def test_unread_count(db: AsyncSession, test_user: User):
    for i in range(3):
        await create_notification(db, user_id=test_user.id, title=f"Notif {i}")
    count = await get_unread_count(db, test_user.id)
    assert count == 3


@pytest.mark.asyncio
async def test_mark_as_read(db: AsyncSession, test_user: User):
    notif = await create_notification(db, user_id=test_user.id, title="Test")
    await mark_as_read(db, notif.id, test_user.id)

    result = await db.execute(select(Notification).where(Notification.id == notif.id))
    updated = result.scalar_one()
    assert updated.is_read is True


@pytest.mark.asyncio
async def test_mark_all_as_read(db: AsyncSession, test_user: User):
    for i in range(3):
        await create_notification(db, user_id=test_user.id, title=f"Notif {i}")

    count_before = await get_unread_count(db, test_user.id)
    assert count_before == 3

    await mark_all_as_read(db, test_user.id)

    count_after = await get_unread_count(db, test_user.id)
    assert count_after == 0


@pytest.mark.asyncio
async def test_get_notifications_ordered(db: AsyncSession, test_user: User):
    for i in range(5):
        await create_notification(db, user_id=test_user.id, title=f"Notif {i}")

    notifications = await get_notifications(db, test_user.id, limit=3, offset=0)
    assert len(notifications) == 3
    # newest first
    assert notifications[0].title == "Notif 4"
    assert notifications[1].title == "Notif 3"
    assert notifications[2].title == "Notif 2"


@pytest.mark.asyncio
async def test_mark_as_read_wrong_user(db: AsyncSession, test_user: User):
    """Marking another user's notification should not update anything."""
    notif = await create_notification(db, user_id=test_user.id, title="Private")
    fake_user_id = uuid.uuid4()
    await mark_as_read(db, notif.id, fake_user_id)

    result = await db.execute(select(Notification).where(Notification.id == notif.id))
    updated = result.scalar_one()
    assert updated.is_read is False


@pytest.mark.asyncio
async def test_create_notification_in_app_only(db: AsyncSession, test_user: User):
    """in_app channel should not attempt email delivery."""
    notif = await create_notification(
        db,
        user_id=test_user.id,
        title="In-app only",
        channel="in_app",
    )
    assert notif.email_sent is False
    assert notif.channel == "in_app"
