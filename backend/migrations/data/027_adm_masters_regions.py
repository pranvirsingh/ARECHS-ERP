"""
Migrate regions, territories, and areas from Old ERP SQL Server
to ARECHS PostgreSQL adm_region / adm_territory / adm_area tables.

Source tables (Old ERP):
  - RMCPL_REGION_MASTER -> adm_region
  - RMCPL_TERRITORY_MASTER -> adm_territory
  - RMCPL_AREA_MASTER -> adm_area

Source: Old ERP SQL Server
"""
import asyncio
import logging
import uuid

import pyodbc
from sqlalchemy import select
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


async def migrate(org_node_id: uuid.UUID, created_by: uuid.UUID):
    """Run region/territory/area migration from Old ERP."""
    from app.modules.admin.models import AdmArea, AdmRegion, AdmTerritory

    conn = get_legacy_connection()
    cursor = conn.cursor()

    # Step 1: Regions
    cursor.execute(
        "SELECT RMCPL_REGION_CD, RMCPL_REGION_NAME FROM RMCPL_REGION_MASTER ORDER BY RMCPL_REGION_NAME"
    )
    region_rows = cursor.fetchall()
    region_map: dict[str, uuid.UUID] = {}  # legacy code -> new UUID
    regions_migrated = 0

    async with async_session() as db:
        for row in region_rows:
            code = str(row.RMCPL_REGION_CD).strip()
            name = (row.RMCPL_REGION_NAME or "").strip()
            if not name:
                continue

            existing = await db.scalar(
                select(AdmRegion).where(
                    AdmRegion.code == code,
                    AdmRegion.org_node_id == org_node_id,
                )
            )
            if existing:
                region_map[code] = existing.id
                continue

            region = AdmRegion(
                name=name,
                code=code,
                org_node_id=org_node_id,
                created_by=created_by,
            )
            db.add(region)
            await db.flush()
            region_map[code] = region.id
            regions_migrated += 1

        # Step 2: Territories
        cursor.execute("""
            SELECT RMCPL_TERRITORY_CD, RMCPL_TERRITORY_NAME, RMCPL_REGION_CD
            FROM RMCPL_TERRITORY_MASTER
            ORDER BY RMCPL_TERRITORY_NAME
        """)
        territory_rows = cursor.fetchall()
        territory_map: dict[str, uuid.UUID] = {}
        territories_migrated = 0

        for row in territory_rows:
            code = str(row.RMCPL_TERRITORY_CD).strip()
            name = (row.RMCPL_TERRITORY_NAME or "").strip()
            if not name:
                continue

            region_code = str(row.RMCPL_REGION_CD).strip() if row.RMCPL_REGION_CD else None
            region_id = region_map.get(region_code) if region_code else None

            existing = await db.scalar(
                select(AdmTerritory).where(
                    AdmTerritory.code == code,
                    AdmTerritory.org_node_id == org_node_id,
                )
            )
            if existing:
                territory_map[code] = existing.id
                continue

            territory = AdmTerritory(
                name=name,
                code=code,
                region_id=region_id,
                org_node_id=org_node_id,
                created_by=created_by,
            )
            db.add(territory)
            await db.flush()
            territory_map[code] = territory.id
            territories_migrated += 1

        # Step 3: Areas
        cursor.execute("""
            SELECT RMCPL_AREA_CD, RMCPL_AREA_NAME, RMCPL_TERRITORY_CD
            FROM RMCPL_AREA_MASTER
            ORDER BY RMCPL_AREA_NAME
        """)
        area_rows = cursor.fetchall()
        areas_migrated = 0

        for row in area_rows:
            code = str(row.RMCPL_AREA_CD).strip()
            name = (row.RMCPL_AREA_NAME or "").strip()
            if not name:
                continue

            territory_code = str(row.RMCPL_TERRITORY_CD).strip() if row.RMCPL_TERRITORY_CD else None
            territory_id = territory_map.get(territory_code) if territory_code else None

            existing = await db.scalar(
                select(AdmArea).where(
                    AdmArea.code == code,
                    AdmArea.org_node_id == org_node_id,
                )
            )
            if existing:
                continue

            area = AdmArea(
                name=name,
                code=code,
                territory_id=territory_id,
                org_node_id=org_node_id,
                created_by=created_by,
            )
            db.add(area)
            areas_migrated += 1

        await db.commit()

    cursor.close()
    conn.close()
    logger.info(
        "Region/territory/area migration complete: %d regions, %d territories, %d areas",
        regions_migrated, territories_migrated, areas_migrated,
    )
    return {
        "regions_migrated": regions_migrated,
        "territories_migrated": territories_migrated,
        "areas_migrated": areas_migrated,
        "source": "old_erp.RMCPL_REGION_MASTER + RMCPL_TERRITORY_MASTER + RMCPL_AREA_MASTER",
    }


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    org_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))
    asyncio.run(migrate(org_id, user_id))
