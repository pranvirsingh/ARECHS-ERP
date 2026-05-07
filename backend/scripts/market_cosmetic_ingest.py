"""
Open Beauty Facts cosmetic product ingestion into market_cosmetic_product staging table.

Fetches products containing SCPL molecules from the Open Beauty Facts API and inserts
them into the staging table for downstream market map analysis.

API: https://world.openbeautyfacts.org
Rate limit: 1 request/second (enforced here)
Unique index: (source_type, source_id) — duplicates skipped via ON CONFLICT DO NOTHING

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs

    python3 scripts/market_cosmetic_ingest.py                       # Run all molecules
    python3 scripts/market_cosmetic_ingest.py --molecule salicylic-acid  # Single molecule
    python3 scripts/market_cosmetic_ingest.py --status              # Show counts
"""

import argparse
import asyncio
import json
import logging
from decimal import Decimal, InvalidOperation

import httpx

import app.core.models  # noqa: F401 — must be imported before SQLAlchemy engine

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

engine = create_async_engine(settings.DATABASE_URL)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

OBF_BASE_URL = "https://world.openbeautyfacts.org"
RATE_LIMIT_SECONDS = 1.0  # 1 request per second
PAGE_SIZE = 100
SOURCE_TYPE = "open_beauty_facts"

# Fields to fetch from OBF — maps directly to staging table columns
OBF_FIELDS = ",".join([
    "code",
    "product_name",
    "brands",
    "categories",
    "categories_tags",
    "ingredients_text",
    "ingredients",
    "ingredients_tags",
    "countries",
    "countries_tags",
    "manufacturing_places",
    "labels",
    "labels_tags",
    "quantity",
    "packaging",
    "image_url",
    "image_ingredients_url",
    "completeness",
    "data_quality_tags",
    "ingredients_analysis_tags",
])

# SCPL salicylate / UV filter / preservative / active ingredient molecules
SCPL_MOLECULES = [
    "salicylic-acid", "methyl-salicylate", "homosalate", "octisalate",
    "benzyl-salicylate", "ethyl-salicylate",
    "octocrylene", "avobenzone", "oxybenzone",
    "phenoxyethanol", "methylparaben", "ethylparaben", "propylparaben",
    "butylparaben", "sodium-benzoate",
    "benzyl-alcohol", "benzaldehyde",
    "tocopheryl-acetate", "retinyl-palmitate",
    "zinc-pyrithione", "piroctone-olamine",
    "triacetin", "rose-oxide",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _trunc(value: str | None, maxlen: int) -> str | None:
    """Truncate string to column max length — prevents StringDataRightTruncation."""
    if value is None:
        return None
    return str(value)[:maxlen]


def _jsonb(value) -> str | None:
    """Serialize Python list/dict to JSON string for asyncpg JSONB binding."""
    if value is None:
        return None
    if isinstance(value, str):
        # Already a string — try to parse and re-dump for normalisation
        try:
            return json.dumps(json.loads(value))
        except (json.JSONDecodeError, ValueError):
            return json.dumps(value)
    return json.dumps(value)


def _parse_completeness(raw) -> Decimal | None:
    """Convert OBF completeness (0.0-1.0 float or None) to Decimal(4,2)."""
    if raw is None:
        return None
    try:
        # OBF returns values like 0.42 — store as-is, column is NUMERIC(4,2)
        d = Decimal(str(raw)).quantize(Decimal("0.01"))
        # Guard against out-of-range (column precision 4,2 → max 99.99)
        if d < 0:
            d = Decimal("0.00")
        elif d > Decimal("99.99"):
            d = Decimal("99.99")
        return d
    except (InvalidOperation, TypeError):
        return None


def _product_to_row(product: dict, molecule: str) -> dict | None:
    """
    Map an OBF product dict to a row dict for market_cosmetic_product.

    Returns None if the product has no barcode (source_id would be NULL,
    which violates the unique index).
    """
    code = product.get("code", "").strip()
    if not code:
        return None

    product_name = _trunc(product.get("product_name"), 500)
    brands_raw = product.get("brands", "")
    brand = _trunc(brands_raw.split(",")[0].strip() if brands_raw else None, 255)

    quantity = _trunc(product.get("quantity"), 100)
    packaging = _trunc(product.get("packaging"), 255)
    manufacturing_places = product.get("manufacturing_places") or None

    # categories: store tags list as JSONB, raw text separately
    categories_tags = product.get("categories_tags") or []
    categories_text = product.get("categories") or None

    # labels: store tags list as JSONB
    labels_tags = product.get("labels_tags") or []

    # countries: store tags list as JSONB
    countries_tags = product.get("countries_tags") or []

    # ingredients
    ingredients_text = product.get("ingredients_text") or None
    ingredients_parsed = product.get("ingredients") or []  # list of dicts
    ingredients_tags = product.get("ingredients_tags") or []
    ingredients_count = len(ingredients_parsed) if isinstance(ingredients_parsed, list) else None

    image_url = product.get("image_url") or None
    image_ingredients_url = product.get("image_ingredients_url") or None

    completeness = _parse_completeness(product.get("completeness"))

    data_quality_tags = product.get("data_quality_tags") or []
    ingredients_analysis_tags = product.get("ingredients_analysis_tags") or []

    # matched_molecules: track which molecule search found this product
    matched_molecules = [molecule]

    source_url = f"{OBF_BASE_URL}/product/{code}"

    return {
        "source_type": SOURCE_TYPE,
        "source_id": _trunc(code, 100),
        "source_url": source_url,
        "product_name": product_name,
        "brand": brand,
        "quantity": quantity,
        "categories": _jsonb(categories_tags),
        "categories_text": categories_text,
        "labels": _jsonb(labels_tags),
        "packaging": packaging,
        "countries": _jsonb(countries_tags),
        "manufacturing_places": manufacturing_places,
        "ingredients_text": ingredients_text,
        "ingredients_parsed": _jsonb(ingredients_parsed),
        "ingredients_count": ingredients_count,
        "ingredients_tags": _jsonb(ingredients_tags),
        "image_url": image_url,
        "image_ingredients_url": image_ingredients_url,
        "completeness": str(completeness) if completeness is not None else None,
        "data_quality_tags": _jsonb(data_quality_tags),
        "ingredients_analysis_tags": _jsonb(ingredients_analysis_tags),
        "matched_molecules": _jsonb(matched_molecules),
        "match_count": 1,
        "is_promoted": False,
    }


# ---------------------------------------------------------------------------
# OBF API
# ---------------------------------------------------------------------------

async def fetch_page(
    client: httpx.AsyncClient,
    molecule: str,
    page: int,
) -> tuple[list[dict], int]:
    """
    Fetch one page of products for a molecule from OBF.

    Returns (products_list, total_count).
    Follows redirects — OBF ingredient URLs redirect to normalised form.
    """
    url = f"{OBF_BASE_URL}/ingredient/{molecule}.json"
    params = {
        "page": page,
        "page_size": PAGE_SIZE,
        "fields": OBF_FIELDS,
    }

    try:
        resp = await client.get(url, params=params, timeout=30.0)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        logger.error("HTTP %d for molecule=%s page=%d: %s",
                     exc.response.status_code, molecule, page, exc.response.text[:200])
        return [], 0
    except httpx.RequestError as exc:
        logger.error("Request error for molecule=%s page=%d: %s", molecule, page, exc)
        return [], 0

    try:
        data = resp.json()
    except Exception as exc:
        logger.error("JSON parse error for molecule=%s page=%d: %s", molecule, page, exc)
        return [], 0

    products = data.get("products", [])
    total_count = data.get("count", 0)
    return products, total_count


async def fetch_all_products(
    client: httpx.AsyncClient,
    molecule: str,
) -> list[dict]:
    """Paginate through all pages for a molecule, respecting rate limit."""
    all_products: list[dict] = []
    page = 1

    # First page — also gets total count
    logger.info("Fetching molecule=%s page=%d ...", molecule, page)
    products, total = await fetch_page(client, molecule, page)

    if not products and total == 0:
        logger.info("  No products found for molecule=%s", molecule)
        return []

    all_products.extend(products)
    logger.info("  molecule=%s total=%d, page 1 returned %d products", molecule, total, len(products))

    total_pages = (total + PAGE_SIZE - 1) // PAGE_SIZE

    for page in range(2, total_pages + 1):
        await asyncio.sleep(RATE_LIMIT_SECONDS)
        logger.info("  Fetching molecule=%s page=%d/%d ...", molecule, page, total_pages)
        products, _ = await fetch_page(client, molecule, page)
        if not products:
            logger.warning("  Empty page=%d for molecule=%s — stopping early", page, molecule)
            break
        all_products.extend(products)

    logger.info("  Fetched %d total products for molecule=%s", len(all_products), molecule)
    return all_products


# ---------------------------------------------------------------------------
# DB insert
# ---------------------------------------------------------------------------

INSERT_SQL = text("""
    INSERT INTO market_cosmetic_product (
        id,
        source_type, source_id, source_url,
        product_name, brand, quantity,
        categories, categories_text,
        labels, packaging, countries, manufacturing_places,
        ingredients_text, ingredients_parsed, ingredients_count, ingredients_tags,
        image_url, image_ingredients_url,
        completeness, data_quality_tags, ingredients_analysis_tags,
        matched_molecules, match_count,
        is_promoted,
        created_at
    ) VALUES (
        gen_random_uuid(),
        :source_type, :source_id, :source_url,
        :product_name, :brand, :quantity,
        cast(:categories as jsonb), :categories_text,
        cast(:labels as jsonb), :packaging, cast(:countries as jsonb), :manufacturing_places,
        :ingredients_text, cast(:ingredients_parsed as jsonb), :ingredients_count, cast(:ingredients_tags as jsonb),
        :image_url, :image_ingredients_url,
        :completeness, cast(:data_quality_tags as jsonb), cast(:ingredients_analysis_tags as jsonb),
        cast(:matched_molecules as jsonb), :match_count,
        :is_promoted,
        now()
    )
    ON CONFLICT (source_type, source_id) DO NOTHING
""")

# When the same product appears in results for a later molecule, update matched_molecules
UPDATE_MOLECULE_SQL = text("""
    UPDATE market_cosmetic_product
    SET matched_molecules = (
        CASE
            WHEN matched_molecules IS NULL THEN cast(:mol_json as jsonb)
            WHEN matched_molecules @> cast(:mol_json as jsonb) THEN matched_molecules
            ELSE matched_molecules || cast(:mol_json as jsonb)
        END
    ),
    match_count = jsonb_array_length(
        CASE
            WHEN matched_molecules IS NULL THEN cast(:mol_json as jsonb)
            WHEN matched_molecules @> cast(:mol_json as jsonb) THEN matched_molecules
            ELSE matched_molecules || cast(:mol_json as jsonb)
        END
    ),
    updated_at = now()
    WHERE source_type = :source_type AND source_id = :source_id
""")


async def insert_products(
    db_session: AsyncSession,
    rows: list[dict],
    molecule: str,
) -> tuple[int, int]:
    """
    Bulk-insert rows into market_cosmetic_product.

    Returns (inserted, skipped_duplicates).
    For each row: try INSERT ON CONFLICT DO NOTHING, then if skipped (rowcount=0),
    update matched_molecules on the existing row.
    """
    inserted = 0
    skipped = 0

    for row in rows:
        try:
            async with db_session.begin_nested():
                result = await db_session.execute(INSERT_SQL, row)
                if result.rowcount == 0:
                    # Duplicate — update matched_molecules to include this molecule
                    await db_session.execute(UPDATE_MOLECULE_SQL, {
                        "mol_json": json.dumps([molecule]),
                        "source_type": SOURCE_TYPE,
                        "source_id": row["source_id"],
                    })
                    skipped += 1
                else:
                    inserted += 1
        except Exception as exc:
            logger.warning("Row error (source_id=%s): %s", row.get("source_id"), exc)

    await db_session.commit()
    return inserted, skipped


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

async def cmd_run(args: argparse.Namespace) -> None:
    """Main ingestion loop."""
    molecules = [args.molecule] if args.molecule else SCPL_MOLECULES

    total_inserted = 0
    total_skipped = 0
    total_errors = 0

    async with httpx.AsyncClient(follow_redirects=True) as client:
        for mol_idx, molecule in enumerate(molecules):
            logger.info("[%d/%d] Processing molecule: %s", mol_idx + 1, len(molecules), molecule)

            # Rate limit between molecules (not just pages)
            if mol_idx > 0:
                await asyncio.sleep(RATE_LIMIT_SECONDS)

            products = await fetch_all_products(client, molecule)

            if not products:
                logger.info("  Skipping molecule=%s (no products)", molecule)
                continue

            rows = []
            for p in products:
                row = _product_to_row(p, molecule)
                if row is not None:
                    rows.append(row)
                else:
                    total_errors += 1

            logger.info("  molecule=%s: %d valid rows (of %d fetched, %d skipped no-barcode)",
                        molecule, len(rows), len(products), len(products) - len(rows))

            if rows:
                async with session_factory() as db:
                    inserted, skipped = await insert_products(db, rows, molecule)

                total_inserted += inserted
                total_skipped += skipped
                logger.info("  molecule=%s: inserted=%d, duplicate_updated=%d",
                            molecule, inserted, skipped)

    print("\n=== OPEN BEAUTY FACTS INGEST COMPLETE ===")
    print(f"  Molecules processed: {len(molecules)}")
    print(f"  Products inserted:   {total_inserted}")
    print(f"  Duplicates updated:  {total_skipped}")
    print(f"  Rows dropped (no barcode): {total_errors}")


async def cmd_status(args: argparse.Namespace) -> None:
    """Show current counts in the staging table."""
    async with session_factory() as db:
        total = (await db.execute(text(
            "SELECT COUNT(*) FROM market_cosmetic_product WHERE source_type = 'open_beauty_facts'"
        ))).scalar()

        promoted = (await db.execute(text(
            "SELECT COUNT(*) FROM market_cosmetic_product "
            "WHERE source_type = 'open_beauty_facts' AND is_promoted = true"
        ))).scalar()

        molecule_rows = (await db.execute(text("""
            SELECT mol, COUNT(*) as cnt
            FROM market_cosmetic_product,
                 jsonb_array_elements_text(matched_molecules) AS mol
            WHERE source_type = 'open_beauty_facts'
            GROUP BY mol
            ORDER BY cnt DESC
        """))).fetchall()

        brand_rows = (await db.execute(text("""
            SELECT brand, COUNT(*) as cnt
            FROM market_cosmetic_product
            WHERE source_type = 'open_beauty_facts' AND brand IS NOT NULL
            GROUP BY brand
            ORDER BY cnt DESC
            LIMIT 10
        """))).fetchall()

    print("\n=== OPEN BEAUTY FACTS STAGING STATUS ===")
    print(f"  Total products:   {total}")
    print(f"  Promoted:         {promoted}")
    print(f"\nProducts per molecule (top matches):")
    for mol, cnt in molecule_rows:
        print(f"  {mol:<35} {cnt}")
    print(f"\nTop 10 brands:")
    for brand, cnt in brand_rows:
        print(f"  {brand:<40} {cnt}")


def main():
    parser = argparse.ArgumentParser(
        description="Ingest Open Beauty Facts products into market_cosmetic_product"
    )
    parser.add_argument(
        "--molecule", type=str,
        help="Process only a single molecule (OBF taxonomy ID, e.g. salicylic-acid)"
    )
    parser.add_argument(
        "--status", action="store_true",
        help="Show current staging table counts (no fetch)"
    )
    args = parser.parse_args()

    if args.status:
        asyncio.run(cmd_status(args))
    else:
        asyncio.run(cmd_run(args))


if __name__ == "__main__":
    main()
