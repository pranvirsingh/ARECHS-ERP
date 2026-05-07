"""
Migrate agents from Old ERP SQL Server (RMCPL_AGENT_MASTER)
to ARECHS PostgreSQL sales_contact table with contact_type='agent'.

Agents are stored as sales_contact records, following the same pattern as dealers.
Region/territory/area associations are stored in tags.

Source: Old ERP SQL Server, table RMCPL_AGENT_MASTER
"""
import asyncio
import hashlib
import logging
import uuid

import pyodbc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session

logger = logging.getLogger(__name__)


def get_legacy_connection():
    conn_str = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={settings.OLD_ERP_HOST};"
        f"DATABASE={settings.OLD_ERP_DB};"
        f"UID={settings.OLD_ERP_USER};"
        f"PWD={settings.OLD_ERP_PASSWORD};"
        f"TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str)


def _normalize_company(name: str | None) -> str:
    if not name or not name.strip():
        return ""
    return name.strip().lower()


def _make_dedupe_key(company: str | None, email: str | None) -> str | None:
    parts: list[str] = []
    c = _normalize_company(company)
    e = (email or "").strip().lower()
    if c:
        parts.append(c)
    if e:
        parts.append(e)
    if not parts:
        return None
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:40]


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run agent migration from Old ERP."""
    conn = get_legacy_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            a.RMCPL_AGENT_CD, a.RMCPL_AGENT_NAME,
            a.RMCPL_AGENT_CITY, a.RMCPL_AGENT_STATE,
            a.RMCPL_AGENT_PHONE, a.RMCPL_AGENT_EMAIL,
            a.RMCPL_AGENT_ADDRESS,
            a.RMCPL_REGION_CD, a.RMCPL_TERRITORY_CD,
            r.RMCPL_REGION_NAME, t.RMCPL_TERRITORY_NAME
        FROM RMCPL_AGENT_MASTER a
        LEFT JOIN RMCPL_REGION_MASTER r ON a.RMCPL_REGION_CD = r.RMCPL_REGION_CD
        LEFT JOIN RMCPL_TERRITORY_MASTER t ON a.RMCPL_TERRITORY_CD = t.RMCPL_TERRITORY_CD
        ORDER BY a.RMCPL_AGENT_NAME
    """)

    rows = cursor.fetchall()
    migrated = 0
    skipped = 0

    async with async_session() as db:
        for row in rows:
            agent_name = (row.RMCPL_AGENT_NAME or "").strip()
            if not agent_name:
                skipped += 1
                continue

            email = (row.RMCPL_AGENT_EMAIL or "").strip() or None
            dedupe_key = _make_dedupe_key(agent_name, email)

            # Check for existing contact
            if dedupe_key:
                existing = await db.scalar(
                    text("SELECT id FROM sales_contact WHERE dedupe_key = :dk"),
                    {"dk": dedupe_key},
                )
                if existing:
                    skipped += 1
                    continue

            agent_code = str(row.RMCPL_AGENT_CD).strip()
            region_name = (row.RMCPL_REGION_NAME or "").strip() or None
            territory_name = (row.RMCPL_TERRITORY_NAME or "").strip() or None

            name_parts = agent_name.split(None, 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else None

            await db.execute(
                text("""
                    INSERT INTO sales_contact (
                        id, org_node_id, created_by, owner_id,
                        first_name, last_name, full_name,
                        email, phone, company, contact_type,
                        address, city, state, country,
                        source_system, source_id, dedupe_key,
                        tags, is_active, created_at, updated_at
                    ) VALUES (
                        :id, :org_node_id, :created_by, :owner_id,
                        :first_name, :last_name, :full_name,
                        :email, :phone, :company, :contact_type,
                        :address, :city, :state, :country,
                        :source_system, :source_id, :dedupe_key,
                        :tags, true, NOW(), NOW()
                    )
                    ON CONFLICT (dedupe_key) DO NOTHING
                """),
                {
                    "id": str(uuid.uuid4()),
                    "org_node_id": str(org_node_id),
                    "created_by": str(created_by),
                    "owner_id": str(created_by),
                    "first_name": first_name,
                    "last_name": last_name,
                    "full_name": agent_name,
                    "email": email,
                    "phone": (row.RMCPL_AGENT_PHONE or "").strip() or None,
                    "company": agent_name,
                    "contact_type": "agent",
                    "address": (row.RMCPL_AGENT_ADDRESS or "").strip() or None,
                    "city": (row.RMCPL_AGENT_CITY or "").strip() or None,
                    "state": (row.RMCPL_AGENT_STATE or "").strip() or None,
                    "country": "India",
                    "source_system": "old_erp",
                    "source_id": f"agent_{agent_code}",
                    "dedupe_key": dedupe_key,
                    "tags": [t for t in [region_name, territory_name, "agent"] if t],
                },
            )
            migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info("Agent migration complete: %d migrated, %d skipped", migrated, skipped)
    return {"migrated": migrated, "skipped": skipped, "source": "old_erp.RMCPL_AGENT_MASTER"}


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
