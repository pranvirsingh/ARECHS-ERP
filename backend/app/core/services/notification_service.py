import logging
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.notification import Notification
from app.core.models.user import User
from app.core.services.email_service import send_email

logger = logging.getLogger(__name__)


async def create_notification(
    db: AsyncSession,
    user_id: uuid.UUID,
    title: str,
    body: str | None = None,
    module: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    channel: str = "both",
) -> Notification:
    """Create a notification record.

    When channel is "email" or "both", also sends an email to the user.
    """
    notif = Notification(
        id=uuid.uuid4(),
        user_id=user_id,
        title=title,
        body=body,
        module=module,
        entity_type=entity_type,
        entity_id=entity_id,
        channel=channel,
    )
    db.add(notif)
    await db.commit()
    await db.refresh(notif)

    if channel in ("email", "both"):
        await _send_notification_email(db, notif)

    return notif


async def _send_notification_email(db: AsyncSession, notif: Notification) -> None:
    """Look up the user's email and send the notification via SMTP."""
    result = await db.execute(
        select(User.email).where(User.id == notif.user_id)
    )
    email_addr = result.scalar_one_or_none()
    if not email_addr:
        logger.warning("Cannot send notification email: user %s not found", notif.user_id)
        return

    html_body = notif.body or notif.title
    sent = await send_email([email_addr], f"ARECHS: {notif.title}", html_body)

    if sent:
        await db.execute(
            update(Notification)
            .where(Notification.id == notif.id)
            .values(email_sent=True)
        )
        await db.commit()


async def get_unread_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Return the count of unread notifications for a user."""
    result = await db.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user_id, Notification.is_read == False)  # noqa: E712
    )
    return result.scalar_one()


async def get_notifications(
    db: AsyncSession, user_id: uuid.UUID, limit: int = 20, offset: int = 0
) -> list[Notification]:
    """List notifications for a user, newest first."""
    result = await db.execute(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def mark_as_read(db: AsyncSession, notification_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Mark a single notification as read. Only updates if user_id matches."""
    await db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user_id)
        .values(is_read=True)
    )
    await db.commit()


async def mark_all_as_read(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Mark all unread notifications as read for a user."""
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read == False)  # noqa: E712
        .values(is_read=True)
    )
    await db.commit()
