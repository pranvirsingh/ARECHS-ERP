"""
Migrate dealers from Old ERP SQL Server (RMCPL_DEALER_MASTER)
to ARECHS PostgreSQL sales_contact table with contact_type='dealer'.

Dealers are stored as sales_contact records since there is no separate dealer model.
Region/territory/area links are resolved against adm_region/adm_territory/adm_area
and stored in the contact's state/city fields + extra JSONB.

Source: Old ERP SQL Server, table RMCPL_DEALER_MASTER
"""
import asyncio
import hashlib
import logging
import uuid

import pyodbc
from sqlalchemy import select, text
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
    """Run dealer migration from Old ERP."""
    from app.modules.admin.models import AdmArea, AdmRegion, AdmTerritory

    conn = get_legacy_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            d.RMCPL_DEALER_CD, d.RMCPL_DEALER_NAME,
            d.RMCPL_DEALER_CITY, d.RMCPL_DEALER_STATE,
            d.RMCPL_DEALER_PHONE, d.RMCPL_DEALER_EMAIL,
            d.RMCPL_DEALER_ADDRESS,
            d.RMCPL_REGION_CD, d.RMCPL_TERRITORY_CD, d.RMCPL_AREA_CD,
            r.RMCPL_REGION_NAME, t.RMCPL_TERRITORY_NAME, a.RMCPL_AREA_NAME
        FROM RMCPL_DEALER_MASTER d
        LEFT JOIN RMCPL_REGION_MASTER r ON d.RMCPL_REGION_CD = r.RMCPL_REGION_CD
        LEFT JOIN RMCPL_TERRITORY_MASTER t ON d.RMCPL_TERRITORY_CD = t.RMCPL_TERRITORY_CD
        LEFT JOIN RMCPL_AREA_MASTER a ON d.RMCPL_AREA_CD = a.RMCPL_AREA_CD
        ORDER BY d.RMCPL_DEALER_NAME
    """)

    rows = cursor.fetchall()
    migrated = 0
    skipped = 0

    async with async_session() as db:
        for row in rows:
            dealer_name = (row.RMCPL_DEALER_NAME or "").strip()
            if not dealer_name:
                skipped += 1
                continue

            email = (row.RMCPL_DEALER_EMAIL or "").strip() or None
            dedupe_key = _make_dedupe_key(dealer_name, email)

            # Check for existing contact with same dedupe_key
            if dedupe_key:
                existing = await db.scalar(
                    text("SELECT id FROM sales_contact WHERE dedupe_key = :dk"),
                    {"dk": dedupe_key},
                )
                if existing:
                    skipped += 1
                    continue

            dealer_code = str(row.RMCPL_DEALER_CD).strip()
            region_name = (row.RMCPL_REGION_NAME or "").strip() or None
            territory_name = (row.RMCPL_TERRITORY_NAME or "").strip() or None
            area_name = (row.RMCPL_AREA_NAME or "").strip() or None

            # Split dealer_name into first/last
            name_parts = dealer_name.split(None, 1)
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
                    "full_name": dealer_name,
                    "email": email,
                    "phone": (row.RMCPL_DEALER_PHONE or "").strip() or None,
                    "company": dealer_name,
                    "contact_type": "dealer",
                    "address": (row.RMCPL_DEALER_ADDRESS or "").strip() or None,
                    "city": (row.RMCPL_DEALER_CITY or "").strip() or None,
                    "state": (row.RMCPL_DEALER_STATE or "").strip() or None,
                    "country": "India",
                    "source_system": "old_erp",
                    "source_id": f"dealer_{dealer_code}",
                    "dedupe_key": dedupe_key,
                    "tags": [t for t in [region_name, territory_name, area_name, "dealer"] if t],
                },
            )
            migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info("Dealer migration complete: %d migrated, %d skipped", migrated, skipped)
    return {"migrated": migrated, "skipped": skipped, "source": "old_erp.RMCPL_DEALER_MASTER"}


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
