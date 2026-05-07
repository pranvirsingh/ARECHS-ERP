import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def get_visible_user_ids(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Get all user IDs visible to this user (self + entire reports_to subtree)."""
    query = text("""
        WITH RECURSIVE subtree AS (
            SELECT id FROM "user" WHERE id = :user_id
            UNION ALL
            SELECT u.id FROM "user" u JOIN subtree s ON u.reports_to = s.id
            WHERE u.is_active = true
        )
        SELECT id FROM subtree
    """)
    result = await db.execute(query, {"user_id": user_id})
    return [row[0] for row in result.fetchall()]
