import uuid

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.org import OrgNode
from app.core.models.user import User, UserOrgAccess


async def get_org_subtree(db: AsyncSession, root_id: uuid.UUID) -> list[OrgNode]:
    """Get all OrgNode objects in the subtree rooted at root_id (inclusive)."""
    query = text("""
        WITH RECURSIVE subtree AS (
            SELECT id, parent_id, node_type, name, code, is_active, sort_order
            FROM org_node WHERE id = :root_id
            UNION ALL
            SELECT o.id, o.parent_id, o.node_type, o.name, o.code, o.is_active, o.sort_order
            FROM org_node o JOIN subtree s ON o.parent_id = s.id
        )
        SELECT id FROM subtree WHERE is_active = true
    """)
    result = await db.execute(query, {"root_id": root_id})
    node_ids = [row[0] for row in result.fetchall()]

    nodes = await db.execute(
        select(OrgNode).where(OrgNode.id.in_(node_ids)).order_by(OrgNode.sort_order)
    )
    return list(nodes.scalars().all())


async def get_org_subtree_ids(db: AsyncSession, root_id: uuid.UUID) -> list[uuid.UUID]:
    """Get just the UUIDs of all active nodes in the subtree rooted at root_id."""
    query = text("""
        WITH RECURSIVE subtree AS (
            SELECT id FROM org_node WHERE id = :root_id AND is_active = true
            UNION ALL
            SELECT o.id FROM org_node o JOIN subtree s ON o.parent_id = s.id WHERE o.is_active = true
        )
        SELECT id FROM subtree
    """)
    result = await db.execute(query, {"root_id": root_id})
    return [row[0] for row in result.fetchall()]


async def get_accessible_org_nodes(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Get all org node IDs a user can access (their org node subtree + explicit grants)."""
    user_result = await db.execute(select(User.org_node_id).where(User.id == user_id))
    user_org_node_id = user_result.scalar_one_or_none()

    all_ids: set[uuid.UUID] = set()

    if user_org_node_id:
        subtree_ids = await get_org_subtree_ids(db, user_org_node_id)
        all_ids.update(subtree_ids)

    grants = await db.execute(
        select(UserOrgAccess.org_node_id).where(UserOrgAccess.user_id == user_id)
    )
    for row in grants.fetchall():
        grant_subtree = await get_org_subtree_ids(db, row[0])
        all_ids.update(grant_subtree)

    return list(all_ids)
