"""
Migrate distributors from MPS Commercial -> sales_distributor.

Source: MPS Commercial PostgreSQL (Cloud SQL)
Table: distributors (50+ fields)

All fields map directly to the SalesDistributor model.
Contact-to-distributor linking is handled in 010_sales_contacts_migration.py
(via distributor_source_id -> new distributor UUID lookup).

After loading distributors, a second pass updates sales_contact.distributor_id
for contacts that reference an MPS distributor by source_id.

Run: python -m backend.migrations.data.011_sales_distributors_migration
"""

import asyncio
import logging
import os
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Extract from MPS Commercial
# ---------------------------------------------------------------------------

MPS_DISTRIBUTOR_QUERY = """
    SELECT id, company_name, website, phone, email,
           address, city, state, country, region, postal_code,
           latitude, longitude,
           specialization, established_year, employee_count, revenue_range,
           target_industries, product_type, key_products, industry_category,
           ownership_type, parent_company, revenue_usd_millions,
           geographic_scope, product_scale_types, certifications,
           enrichment_confidence, data_sources,
           business_units, business_unit_confidence, business_units_assigned_at,
           has_website, enriched, enriched_at,
           scrape_status, scraped_at, classification_source, scraped_content,
           last_interaction, email_engagement_status,
           total_emails_sent, total_emails_replied,
           created_at
    FROM distributors
"""


async def extract_mps_distributors(mps_db_url: str) -> list[dict[str, Any]]:
    """Read all distributors from MPS Commercial PostgreSQL."""
    distributors: list[dict[str, Any]] = []
    logger.info("Extracting MPS Commercial distributors...")

    engine = create_async_engine(mps_db_url)
    async with engine.connect() as conn:
        result = await conn.execute(text(MPS_DISTRIBUTOR_QUERY))
        for row in result.mappings():
            distributors.append(dict(row))

    await engine.dispose()
    logger.info("Extracted %d distributors from MPS", len(distributors))
    return distributors


# ---------------------------------------------------------------------------
# Load into target database
# ---------------------------------------------------------------------------

def _trunc(value: Any, maxlen: int) -> str | None:
    """Safely truncate a string to maxlen characters (returns None for empty)."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    return s[:maxlen]


def _safe_int(value: Any) -> int | None:
    """Parse a value as an int, return None on any failure."""
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    try:
        # Strip non-numeric chars ("~200", "500+", "1,000")
        s = str(value).strip().replace(",", "").replace("+", "")
        if not s:
            return None
        # Some rows use ranges like "100-500"; take the lower bound
        if "-" in s:
            s = s.split("-")[0].strip()
        return int(float(s))
    except (ValueError, TypeError):
        return None


def _jsonify(value: Any) -> str | None:
    """Coerce a Python value into a JSON string for a JSONB bind parameter.

    Handles three common cases from the MPS distributors source table:
    - None / empty   -> None (SQL NULL)
    - list / dict    -> json.dumps
    - JSON-already   -> pass through after parse-and-reserialize
    - Wrapped JSON   -> source stored as double-encoded string
                        (e.g. '"[\\"Pharma\\"]"'), unwrap then re-encode
    """
    import json
    if value is None or value == "":
        return None
    if isinstance(value, (list, dict)):
        return json.dumps(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        # Try parsing as JSON
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            # Not JSON at all - treat as a scalar string, wrap as ["value"]
            return json.dumps([stripped])
        # If the parse gave us another string, it was double-encoded -
        # try to parse the inner string too
        if isinstance(parsed, str):
            try:
                inner = json.loads(parsed)
                return json.dumps(inner)
            except json.JSONDecodeError:
                return json.dumps(parsed)
        # Parsed to dict/list/number/bool - re-serialize cleanly
        return json.dumps(parsed)
    return json.dumps(value)


async def load_distributors(
    target_db: AsyncSession,
    distributors: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Insert distributors into sales_distributor.

    Returns:
        stats dict and a mapping of mps_source_id -> new_uuid for contact linking.
    """
    stats = {"inserted": 0, "skipped": 0, "errors": 0, "already_exists": 0}
    source_id_map: dict[str, str] = {}

    # Preload existing (source_system, source_id) -> id map for idempotency
    existing_map: dict[str, str] = {}
    existing_result = await target_db.execute(
        text("""
            SELECT source_id, id::text FROM sales_distributor
            WHERE source_system = 'mps_catalyst' AND source_id IS NOT NULL
        """)
    )
    for row in existing_result:
        existing_map[row[0]] = row[1]
    logger.info("Found %d existing mps_catalyst distributors in target", len(existing_map))

    for dist in distributors:
        mps_id = str(dist["id"])
        company_name = (dist["company_name"] or "").strip()
        if not company_name:
            stats["skipped"] += 1
            continue

        # Idempotency: skip if already imported
        if mps_id in existing_map:
            source_id_map[mps_id] = existing_map[mps_id]
            stats["already_exists"] += 1
            continue

        new_id = str(uuid.uuid4())

        try:
            # Savepoint per row so one bad row doesn't poison the whole batch
            async with target_db.begin_nested():
                await target_db.execute(
                    text("""
                        INSERT INTO sales_distributor (
                            id, org_node_id, created_by,
                            company_name, website, phone, email,
                            address, city, state, country, region, postal_code,
                            latitude, longitude,
                            specialization, established_year, employee_count, revenue_range,
                            target_industries, product_type, key_products, industry_category,
                            ownership_type, parent_company, revenue_usd_millions,
                            geographic_scope, product_scale_types, certifications,
                            enrichment_confidence, data_sources,
                            business_units, business_unit_confidence, business_units_assigned_at,
                            has_website, enriched, enriched_at,
                            scrape_status, scraped_at, classification_source, scraped_content,
                            last_interaction, email_engagement_status,
                            total_emails_sent, total_emails_replied,
                            source_system, source_id,
                            is_active, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :created_by,
                            :company_name, :website, :phone, :email,
                            :address, :city, :state, :country, :region, :postal_code,
                            :latitude, :longitude,
                            :specialization, :established_year, :employee_count, :revenue_range,
                            :target_industries, :product_type, :key_products, :industry_category,
                            :ownership_type, :parent_company, :revenue_usd_millions,
                            :geographic_scope, :product_scale_types, :certifications,
                            :enrichment_confidence, :data_sources,
                            :business_units, :business_unit_confidence, :business_units_assigned_at,
                            :has_website, :enriched, :enriched_at,
                            :scrape_status, :scraped_at, :classification_source, :scraped_content,
                            :last_interaction, :email_engagement_status,
                            :total_emails_sent, :total_emails_replied,
                            'mps_catalyst', :source_id,
                            true, COALESCE(:created_at_src, NOW()), NOW()
                        )
                    """),
                    {
                        "id": new_id,
                        "org_node_id": str(org_node_id),
                        "created_by": str(system_user_id),
                        "company_name": _trunc(company_name, 255),
                        "website": _trunc(dist.get("website"), 500),
                        "phone": _trunc(dist.get("phone"), 50),
                        "email": _trunc(dist.get("email"), 255),
                        "address": dist.get("address"),
                        "city": _trunc(dist.get("city"), 100),
                        "state": _trunc(dist.get("state"), 100),
                        "country": _trunc(dist.get("country"), 100),
                        "region": _trunc(dist.get("region"), 100),
                        "postal_code": _trunc(dist.get("postal_code"), 20),
                        "latitude": dist.get("latitude"),
                        "longitude": dist.get("longitude"),
                        "specialization": dist.get("specialization"),
                        "established_year": _safe_int(dist.get("established_year")),
                        "employee_count": _safe_int(dist.get("employee_count")),
                        "revenue_range": _trunc(dist.get("revenue_range"), 50),
                        "target_industries": _jsonify(dist.get("target_industries")),
                        "product_type": _trunc(dist.get("product_type"), 20),
                        "key_products": _jsonify(dist.get("key_products")),
                        "industry_category": _trunc(dist.get("industry_category"), 100),
                        "ownership_type": _trunc(dist.get("ownership_type"), 30),
                        "parent_company": _trunc(dist.get("parent_company"), 255),
                        "revenue_usd_millions": dist.get("revenue_usd_millions"),
                        "geographic_scope": _trunc(dist.get("geographic_scope"), 30),
                        "product_scale_types": _jsonify(dist.get("product_scale_types")),
                        "certifications": _jsonify(dist.get("certifications")),
                        "enrichment_confidence": _trunc(
                            dist.get("enrichment_confidence"), 10
                        ),
                        "data_sources": _jsonify(dist.get("data_sources")),
                        "business_units": _jsonify(dist.get("business_units")),
                        "business_unit_confidence": _jsonify(
                            dist.get("business_unit_confidence")
                        ),
                        "business_units_assigned_at": dist.get("business_units_assigned_at"),
                        "has_website": dist.get("has_website", False),
                        "enriched": dist.get("enriched", False),
                        "enriched_at": dist.get("enriched_at"),
                        "scrape_status": _trunc(
                            dist.get("scrape_status") or "pending", 30
                        ),
                        "scraped_at": dist.get("scraped_at"),
                        "classification_source": _trunc(
                            dist.get("classification_source"), 20
                        ),
                        "scraped_content": dist.get("scraped_content"),
                        "last_interaction": dist.get("last_interaction"),
                        "email_engagement_status": _trunc(
                            dist.get("email_engagement_status"), 50
                        ),
                        "total_emails_sent": dist.get("total_emails_sent", 0),
                        "total_emails_replied": dist.get("total_emails_replied", 0),
                        "source_id": mps_id,
                        "created_at_src": dist.get("created_at"),
                    },
                )
            # Only record in map AFTER the savepoint commits
            source_id_map[mps_id] = new_id
            stats["inserted"] += 1
        except Exception:
            logger.exception(
                "Failed to insert distributor %s: %s", mps_id, company_name
            )
            stats["errors"] += 1

    await target_db.commit()
    return stats, source_id_map


# ---------------------------------------------------------------------------
# Link contacts to their distributors
# ---------------------------------------------------------------------------

async def link_contacts_to_distributors(
    target_db: AsyncSession,
    source_id_map: dict[str, str],  # kept for API compatibility, not used
) -> int:
    """Link sales_contact.distributor_id using the legacy_distributor_id column.

    The contacts migration (010) populates sales_contact.legacy_distributor_id
    with the original MPS integer distributor id. Here we JOIN that against
    sales_distributor.source_id to resolve it to a UUID FK.
    """
    _ = source_id_map  # silence linter - param kept for API stability
    result = await target_db.execute(
        text("""
            UPDATE sales_contact sc
            SET distributor_id = sd.id,
                updated_at = NOW()
            FROM sales_distributor sd
            WHERE sc.legacy_distributor_id IS NOT NULL
              AND sc.distributor_id IS NULL
              AND sd.source_system = 'mps_catalyst'
              AND sd.source_id = sc.legacy_distributor_id
        """)
    )
    linked = result.rowcount
    await target_db.commit()
    logger.info("Linked %d contacts to their distributors", linked)
    return linked


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    mps_db_url = os.environ.get("MPS_DB_URL", "")
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    system_user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))

    logger.info("=== Sales Distributor Migration ===")

    if not mps_db_url:
        logger.error("MPS_DB_URL not set. Cannot migrate distributors.")
        return

    # Step 1: Extract
    distributors = await extract_mps_distributors(mps_db_url)
    if not distributors:
        logger.warning("No distributors to migrate. Exiting.")
        return

    # Step 2: Load
    engine = create_async_engine(target_db_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        stats, source_id_map = await load_distributors(
            session, distributors, org_node_id, system_user_id,
        )

        # Step 3: Link contacts
        linked = await link_contacts_to_distributors(session, source_id_map)

    await engine.dispose()

    # Step 4: Report
    logger.info("=== Migration Complete ===")
    logger.info("  Distributors inserted:       %d", stats["inserted"])
    logger.info("  Distributors already exist:  %d", stats.get("already_exists", 0))
    logger.info("  Distributors skipped:        %d", stats["skipped"])
    logger.info("  Distributors errors:         %d", stats["errors"])
    logger.info("  Contacts linked:             %d", linked)


if __name__ == "__main__":
    asyncio.run(main())
