"""
Match cosmetic product brands to market_company and create chemistry edges.

Reads market_cosmetic_product staging table, resolves brands to existing or new
market_company rows, then creates market_chemistry_edge + market_evidence rows
linking those companies to the SCPL molecules found in their products.

Products are evidence, not the point -- the goal is discovering which companies
use SCPL's chemicals.

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs

    python3 scripts/market_cosmetic_match.py                    # Match + promote all
    python3 scripts/market_cosmetic_match.py --dry-run          # Show what would happen
    python3 scripts/market_cosmetic_match.py --status           # Show match stats
"""

import argparse
import asyncio
import json
import logging
import re
import unicodedata
import uuid
from datetime import datetime, timezone

import app.core.models  # noqa: F401 -- register all models before engine use

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings
from app.modules.market.services.normalize import NormalizeService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

engine = create_async_engine(settings.DATABASE_URL)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# ---------------------------------------------------------------------------
# OBF taxonomy ID -> CAS number mapping
# ---------------------------------------------------------------------------
OBF_TO_CAS: dict[str, str] = {
    "salicylic-acid": "69-72-7",
    "methyl-salicylate": "119-36-8",
    "homosalate": "118-56-9",
    "octisalate": "118-60-5",
    "benzyl-salicylate": "118-58-1",
    "ethyl-salicylate": "118-61-6",
    "octocrylene": "6197-30-4",
    "avobenzone": "70356-09-1",
    "oxybenzone": "131-57-7",
    "phenoxyethanol": "122-99-6",
    "methylparaben": "99-76-3",
    "ethylparaben": "120-47-8",
    "propylparaben": "94-13-3",
    "butylparaben": "94-26-8",
    "sodium-benzoate": "532-32-1",
    "benzyl-alcohol": "100-51-6",
    "benzaldehyde": "100-52-7",
    "tocopheryl-acetate": "7695-91-2",
    "retinyl-palmitate": "79-81-2",
    "zinc-pyrithione": "13463-41-7",
    "piroctone-olamine": "68890-66-4",
    "triacetin": "102-76-1",
}

# Brand -> known parent company mapping for sub-brands
BRAND_TO_PARENT: dict[str, str] = {
    # L'Oreal group
    "garnier": "L'Oreal",
    "maybelline": "L'Oreal",
    "la roche-posay": "L'Oreal",
    "vichy": "L'Oreal",
    "cerave": "L'Oreal",
    "kiehl's": "L'Oreal",
    "lancome": "L'Oreal",
    "lancôme": "L'Oreal",
    "nyx": "L'Oreal",
    "l'oreal": "L'Oreal",
    "l'oréal": "L'Oreal",
    "l'oreal paris": "L'Oreal",
    "l'oréal paris": "L'Oreal",
    "loreal": "L'Oreal",
    # Unilever group
    "dove": "Unilever",
    "axe": "Unilever",
    "tresemme": "Unilever",
    "tresemmé": "Unilever",
    "sunsilk": "Unilever",
    "vaseline": "Unilever",
    "lux": "Unilever",
    "clear": "Unilever",
    "rexona": "Unilever",
    "degree": "Unilever",
    "suave": "Unilever",
    "st. ives": "Unilever",
    "simple": "Unilever",
    "pond's": "Unilever",
    # P&G
    "pantene": "Procter & Gamble",
    "head & shoulders": "Procter & Gamble",
    "olay": "Procter & Gamble",
    "herbal essences": "Procter & Gamble",
    "old spice": "Procter & Gamble",
    "gillette": "Procter & Gamble",
    # J&J
    "neutrogena": "Johnson & Johnson",
    "aveeno": "Johnson & Johnson",
    "johnson's": "Johnson & Johnson",
    "clean & clear": "Johnson & Johnson",
    # Beiersdorf
    "nivea": "Beiersdorf",
    "eucerin": "Beiersdorf",
    "la prairie": "Beiersdorf",
    "hansaplast": "Beiersdorf",
    # Retail private labels
    "balea": "dm-drogerie markt",
    "cien": "Lidl",
    "deliplus": "Mercadona",
    "cosmia": "Auchan",
    # Colgate-Palmolive
    "colgate": "Colgate-Palmolive",
    "palmolive": "Colgate-Palmolive",
    # Estee Lauder
    "clinique": "Estee Lauder",
    "mac": "Estee Lauder",
    "bobbi brown": "Estee Lauder",
    # Shiseido
    "shiseido": "Shiseido",
    "nars": "Shiseido",
    # Revlon
    "revlon": "Revlon",
    # Kao
    "bioré": "Kao",
    "biore": "Kao",
    "jergens": "Kao",
    "john frieda": "Kao",
    # Hawaiian Tropic / Energizer (Edgewell)
    "hawaiian tropic": "Edgewell Personal Care",
    "banana boat": "Edgewell Personal Care",
    "coppertone": "Beiersdorf",
    # Nivea sub-brands
    "nivea sun": "Beiersdorf",
    "nivea men": "Beiersdorf",
    "nivea baby": "Beiersdorf",
    # J&J / Kenvue
    "listerine": "Johnson & Johnson",
    "ogx": "Johnson & Johnson",
    # Henkel
    "schwarzkopf": "Henkel",
    "fa": "Henkel",
    "dial": "Henkel",
    "persil": "Henkel",
    # Church & Dwight
    "batiste": "Church & Dwight",
    "nair": "Church & Dwight",
}


def _strip_accents(s: str) -> str:
    """Remove diacritics/accents from a string for fuzzy matching."""
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(c for c in nfkd if not unicodedata.combining(c))

# OBF country tag -> country name for NormalizeService
_OBF_COUNTRY_TAG_RE = re.compile(r"^en:(.+)$")

def _extract_country_from_tags(countries_json: list | None) -> str | None:
    """Extract primary country from OBF countries_tags like ["en:france"]."""
    if not countries_json or not isinstance(countries_json, list):
        return None
    for tag in countries_json:
        if not isinstance(tag, str):
            continue
        m = _OBF_COUNTRY_TAG_RE.match(tag)
        if m:
            country_name = m.group(1).replace("-", " ")
            iso3 = NormalizeService.country_to_iso3(country_name)
            if iso3:
                return iso3
    return None


def _categories_to_vertical(categories_json: list | None) -> str:
    """Map OBF category tags to SCPL vertical. Default is 'hpc'."""
    # All cosmetic products map to HPC vertical
    return "hpc"


# ---------------------------------------------------------------------------
# Step 1: Extract brand -> molecule pairs from staging
# ---------------------------------------------------------------------------

async def extract_brand_molecule_pairs(db: AsyncSession) -> list[dict]:
    """
    Get unique (brand, molecule) pairs from staged products.
    Returns list of dicts with brand, molecule, product_count, sample_product info.
    """
    rows = (await db.execute(text("""
        SELECT
            p.brand,
            mol.molecule,
            COUNT(*) AS product_count,
            (array_agg(p.source_url))[1] AS sample_url,
            (array_agg(p.product_name))[1] AS sample_product_name,
            (array_agg(p.countries::text))[1] AS sample_countries,
            (array_agg(p.categories::text))[1] AS sample_categories
        FROM market_cosmetic_product p,
             jsonb_array_elements_text(p.matched_molecules) AS mol(molecule)
        WHERE p.brand IS NOT NULL
          AND p.brand != ''
          AND p.match_count > 0
          AND p.is_promoted = false
        GROUP BY p.brand, mol.molecule
        ORDER BY product_count DESC
    """))).fetchall()

    results = []
    for row in rows:
        countries_raw = row.sample_countries
        countries = None
        if countries_raw:
            try:
                countries = json.loads(countries_raw)
            except (json.JSONDecodeError, TypeError):
                pass

        categories_raw = row.sample_categories
        categories = None
        if categories_raw:
            try:
                categories = json.loads(categories_raw)
            except (json.JSONDecodeError, TypeError):
                pass

        results.append({
            "brand": row.brand,
            "molecule": row.molecule,
            "product_count": row.product_count,
            "sample_url": row.sample_url,
            "sample_product_name": row.sample_product_name,
            "countries": countries,
            "categories": categories,
        })

    return results


# ---------------------------------------------------------------------------
# Step 2: Match brands to existing market_company
# ---------------------------------------------------------------------------

async def load_company_index(db: AsyncSession) -> dict[str, uuid.UUID]:
    """
    Build a normalized-name -> company_id lookup from market_company.
    Returns dict mapping UPPER normalized name -> company id.
    Also indexes accent-stripped variants for matching brands like "L'Oreal".
    """
    rows = (await db.execute(text(
        "SELECT id, name FROM market_company"
    ))).fetchall()

    index: dict[str, uuid.UUID] = {}
    for row in rows:
        normalized = NormalizeService.normalize_company_name(row.name)
        if normalized:
            index[normalized] = row.id
            # Also add accent-stripped version
            stripped = _strip_accents(normalized)
            if stripped != normalized:
                index[stripped] = row.id
    return index


def resolve_brand_to_company(
    brand: str,
    company_index: dict[str, uuid.UUID],
) -> tuple[uuid.UUID | None, str | None]:
    """
    Try to match a brand name to an existing market_company.
    Returns (company_id, match_method) or (None, None).

    Match strategies:
    1. Check BRAND_TO_PARENT for known sub-brands, then match parent
    2. Exact normalized match
    3. First-word match (for "L'OREAL NORGE AS" -> "LOREAL")
    4. Contains match (brand name contained in company name or vice versa)
    """
    if not brand or not brand.strip():
        return None, None

    # Strategy 0: known parent mapping
    brand_lower = brand.strip().lower()
    parent = BRAND_TO_PARENT.get(brand_lower)
    if parent:
        parent_norm = NormalizeService.normalize_company_name(parent)
        if parent_norm in company_index:
            return company_index[parent_norm], "parent_brand"
        # Try accent-stripped parent
        parent_stripped = _strip_accents(parent_norm)
        if parent_stripped in company_index:
            return company_index[parent_stripped], "parent_brand"
        # Try first-word or contains match on parent name
        if len(parent_stripped) >= 4:
            for comp_name, comp_id in company_index.items():
                comp_stripped = _strip_accents(comp_name)
                # First word match (e.g. L'OREAL -> L'OREAL INDIA)
                parent_words = parent_stripped.split()
                comp_words = comp_stripped.split()
                if (parent_words and comp_words
                        and len(parent_words[0]) >= 3
                        and comp_words[0] == parent_words[0]):
                    return comp_id, "parent_brand"
                # Contains match
                if len(comp_stripped) >= 4:
                    if parent_stripped in comp_stripped or comp_stripped in parent_stripped:
                        return comp_id, "parent_brand"

    # Strategy 1: exact normalized match
    brand_norm = NormalizeService.normalize_company_name(brand)
    if not brand_norm:
        return None, None

    if brand_norm in company_index:
        return company_index[brand_norm], "exact_normalized"

    # Strategy 1b: exact match with accents stripped
    brand_stripped = _strip_accents(brand_norm)
    if brand_stripped != brand_norm and brand_stripped in company_index:
        return company_index[brand_stripped], "exact_normalized"

    # Strategy 2: first word match (e.g. "L'OREAL NORGE AS" -> try "L'OREAL")
    # Extract first significant word (3+ chars) from brand
    words = brand_stripped.split()
    if len(words) > 1:
        first_word = words[0]
        if len(first_word) >= 3:
            for comp_name, comp_id in company_index.items():
                comp_words = comp_name.split()
                if comp_words and comp_words[0] == first_word:
                    return comp_id, "first_word"
                # Also try accent-stripped version of company
                comp_stripped = _strip_accents(comp_name)
                comp_stripped_words = comp_stripped.split()
                if comp_stripped_words and comp_stripped_words[0] == first_word:
                    return comp_id, "first_word"

    # Strategy 3: contains match (brand in company or company in brand)
    if len(brand_stripped) >= 4:
        for comp_name, comp_id in company_index.items():
            comp_stripped = _strip_accents(comp_name)
            if len(comp_stripped) >= 4:
                if brand_stripped in comp_stripped or comp_stripped in brand_stripped:
                    return comp_id, "contains"

    return None, None


# ---------------------------------------------------------------------------
# Step 3: Create new market_company for unmatched brands
# ---------------------------------------------------------------------------

CREATE_COMPANY_SQL = text("""
    INSERT INTO market_company (
        id, name, company_type, relationship_type, verticals, country, tier,
        is_existing_customer, created_at
    ) VALUES (
        :id, :name, :company_type, :relationship_type,
        cast(:verticals as jsonb), :country, :tier,
        false, now()
    )
    RETURNING id
""")

CREATE_FACILITY_SQL = text("""
    INSERT INTO market_facility (
        id, company_id, name, country, facility_type, created_at
    ) VALUES (
        :id, :company_id, :name, :country, :facility_type, now()
    )
    RETURNING id
""")


async def create_company_for_brand(
    db: AsyncSession,
    brand: str,
    country_iso3: str | None,
    vertical: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    """
    Create a new market_company + generic HQ facility for an unmatched brand.
    Returns (company_id, facility_id).
    """
    company_id = uuid.uuid4()
    facility_id = uuid.uuid4()

    display_name = NormalizeService.normalize_company_name_display(brand)
    if not display_name:
        display_name = brand.strip()

    tier = NormalizeService.classify_tier(country_iso3)

    await db.execute(CREATE_COMPANY_SQL, {
        "id": str(company_id),
        "name": display_name,
        "company_type": "brand_owner",
        "relationship_type": "prospect",
        "verticals": json.dumps([vertical]),
        "country": country_iso3,
        "tier": tier,
    })

    await db.execute(CREATE_FACILITY_SQL, {
        "id": str(facility_id),
        "company_id": str(company_id),
        "name": f"{display_name} HQ",
        "country": country_iso3,
        "facility_type": "office",
    })

    return company_id, facility_id


# ---------------------------------------------------------------------------
# Step 4: Create chemistry edges + evidence
# ---------------------------------------------------------------------------

FIND_MOLECULE_SQL = text("""
    SELECT id, family_id FROM market_chemistry_molecule WHERE cas_number = :cas
""")

FIND_EDGE_SQL = text("""
    SELECT id FROM market_chemistry_edge
    WHERE facility_id = :facility_id AND molecule_id = :molecule_id
    LIMIT 1
""")

CREATE_EDGE_SQL = text("""
    INSERT INTO market_chemistry_edge (
        id, facility_id, molecule_id, family_id,
        confidence, usage_context,
        first_seen_at, last_confirmed_at, created_at
    ) VALUES (
        :id, :facility_id, :molecule_id, :family_id,
        :confidence, :usage_context,
        :now, :now, now()
    )
    RETURNING id
""")

CREATE_EVIDENCE_SQL = text("""
    INSERT INTO market_evidence (
        id, chemistry_edge_id,
        source_type, source_url, excerpt,
        extracted_at, extractor_version, created_at
    ) VALUES (
        :id, :chemistry_edge_id,
        :source_type, :source_url, :excerpt,
        :extracted_at, :extractor_version, now()
    )
""")

FIND_FACILITY_SQL = text("""
    SELECT id FROM market_facility WHERE company_id = :company_id LIMIT 1
""")


async def get_or_create_facility(
    db: AsyncSession,
    company_id: uuid.UUID,
    company_name: str,
    country_iso3: str | None,
) -> uuid.UUID:
    """Get first existing facility for a company, or create a generic HQ."""
    row = (await db.execute(FIND_FACILITY_SQL, {
        "company_id": str(company_id),
    })).fetchone()

    if row:
        return row.id

    facility_id = uuid.uuid4()
    await db.execute(CREATE_FACILITY_SQL, {
        "id": str(facility_id),
        "company_id": str(company_id),
        "name": f"{company_name} HQ",
        "country": country_iso3,
        "facility_type": "office",
    })
    return facility_id


async def create_chemistry_edge(
    db: AsyncSession,
    facility_id: uuid.UUID,
    molecule_id: uuid.UUID,
    family_id: uuid.UUID,
    source_url: str | None,
    product_name: str | None,
    brand: str,
) -> bool:
    """
    Create a chemistry edge + evidence if it doesn't exist yet.
    Returns True if a new edge was created, False if it already existed.
    """
    # Check dedup
    existing = (await db.execute(FIND_EDGE_SQL, {
        "facility_id": str(facility_id),
        "molecule_id": str(molecule_id),
    })).fetchone()

    if existing:
        return False

    now = datetime.now(timezone.utc)
    edge_id = uuid.uuid4()

    await db.execute(CREATE_EDGE_SQL, {
        "id": str(edge_id),
        "facility_id": str(facility_id),
        "molecule_id": str(molecule_id),
        "family_id": str(family_id),
        "confidence": "probable",
        "usage_context": "cosmetic_ingredient",
        "now": now,
    })

    excerpt = f"Found in INCI list of {product_name or 'product'} by {brand}"
    await db.execute(CREATE_EVIDENCE_SQL, {
        "id": str(uuid.uuid4()),
        "chemistry_edge_id": str(edge_id),
        "source_type": "cosmetic_inci",
        "source_url": source_url,
        "excerpt": excerpt[:500] if excerpt else None,
        "extracted_at": now,
        "extractor_version": "cosmetic_match_1.0",
    })

    return True


# ---------------------------------------------------------------------------
# Step 5: Update staging table
# ---------------------------------------------------------------------------

UPDATE_PROMOTED_SQL = text("""
    UPDATE market_cosmetic_product
    SET is_promoted = true,
        promoted_at = now(),
        resolved_company_id = :company_id,
        resolution_method = :method,
        updated_at = now()
    WHERE brand = :brand
      AND is_promoted = false
      AND match_count > 0
""")


# ---------------------------------------------------------------------------
# Main orchestration
# ---------------------------------------------------------------------------

async def cmd_run(args: argparse.Namespace) -> None:
    """Match brands to companies, create edges, promote products."""
    dry_run = args.dry_run

    async with session_factory() as db:
        # Step 1: extract pairs
        logger.info("Step 1: Extracting brand-molecule pairs from staging table...")
        pairs = await extract_brand_molecule_pairs(db)
        logger.info("  Found %d brand-molecule pairs", len(pairs))

        if not pairs:
            print("No un-promoted products with brands and matches found.")
            return

        # Collect unique brands
        brands: dict[str, dict] = {}
        for pair in pairs:
            b = pair["brand"]
            if b not in brands:
                brands[b] = {
                    "molecules": [],
                    "product_count": 0,
                    "sample_url": pair["sample_url"],
                    "sample_product_name": pair["sample_product_name"],
                    "countries": pair["countries"],
                    "categories": pair["categories"],
                }
            brands[b]["molecules"].append(pair["molecule"])
            brands[b]["product_count"] += pair["product_count"]

        logger.info("  %d unique brands across %d pairs", len(brands), len(pairs))

        # Step 2: load company index and match brands
        logger.info("Step 2: Loading company index and matching brands...")
        company_index = await load_company_index(db)
        logger.info("  %d companies in index", len(company_index))

        # Load molecule CAS -> (molecule_id, family_id)
        cas_to_molecule: dict[str, tuple[uuid.UUID, uuid.UUID]] = {}
        for obf_id, cas in OBF_TO_CAS.items():
            row = (await db.execute(FIND_MOLECULE_SQL, {"cas": cas})).fetchone()
            if row:
                cas_to_molecule[obf_id] = (row.id, row.family_id)
            else:
                logger.warning("  CAS %s (%s) not found in market_chemistry_molecule", cas, obf_id)

        logger.info("  %d/%d OBF molecules mapped to DB", len(cas_to_molecule), len(OBF_TO_CAS))

        matched_brands: dict[str, tuple[uuid.UUID, str]] = {}  # brand -> (company_id, method)
        unmatched_brands: list[str] = []

        for brand_name in brands:
            company_id, method = resolve_brand_to_company(brand_name, company_index)
            if company_id:
                matched_brands[brand_name] = (company_id, method)
            else:
                unmatched_brands.append(brand_name)

        logger.info("  Matched: %d brands, Unmatched: %d brands",
                     len(matched_brands), len(unmatched_brands))

        # Show match method breakdown
        method_counts: dict[str, int] = {}
        for _, (_, method) in matched_brands.items():
            method_counts[method] = method_counts.get(method, 0) + 1
        for method, count in sorted(method_counts.items()):
            logger.info("    %s: %d", method, count)

        if dry_run:
            # Count how many edges would be created
            would_create_edges = 0
            would_create_companies = len(unmatched_brands)
            for brand_name, info in brands.items():
                for mol in info["molecules"]:
                    if mol in cas_to_molecule:
                        would_create_edges += 1

            print("\n=== DRY RUN RESULTS ===")
            print(f"  Total brands:          {len(brands)}")
            print(f"  Matched to existing:   {len(matched_brands)}")
            for method, count in sorted(method_counts.items()):
                print(f"    - {method}: {count}")
            print(f"  New companies needed:  {would_create_companies}")
            print(f"  Potential edges:       {would_create_edges}")
            print(f"  Products to promote:   {sum(i['product_count'] for i in brands.values())}")
            print("\nTop 10 matched brands:")
            sorted_matched = sorted(matched_brands.items(),
                                     key=lambda x: brands[x[0]]["product_count"],
                                     reverse=True)[:10]
            for b, (cid, method) in sorted_matched:
                print(f"  {b:<35} ({method}, {brands[b]['product_count']} products)")
            print("\nTop 10 unmatched brands (will create new companies):")
            sorted_unmatched = sorted(unmatched_brands,
                                       key=lambda x: brands[x]["product_count"],
                                       reverse=True)[:10]
            for b in sorted_unmatched:
                print(f"  {b:<35} ({brands[b]['product_count']} products)")
            return

        # Step 3: Create companies for unmatched brands
        logger.info("Step 3: Creating %d new companies for unmatched brands...", len(unmatched_brands))
        new_company_count = 0
        brand_to_facility: dict[str, uuid.UUID] = {}

        for brand_name in unmatched_brands:
            info = brands[brand_name]
            country_iso3 = _extract_country_from_tags(info["countries"])
            vertical = _categories_to_vertical(info["categories"])

            try:
                async with db.begin_nested():
                    company_id, facility_id = await create_company_for_brand(
                        db, brand_name, country_iso3, vertical
                    )
                    matched_brands[brand_name] = (company_id, "new_company")
                    brand_to_facility[brand_name] = facility_id
                    new_company_count += 1

                    # Add to index so subsequent brands don't get duplicated
                    norm = NormalizeService.normalize_company_name(brand_name)
                    if norm:
                        company_index[norm] = company_id
            except Exception as exc:
                logger.warning("  Failed to create company for brand %r: %s", brand_name, exc)

        logger.info("  Created %d new companies", new_company_count)

        # Step 4: Create chemistry edges
        logger.info("Step 4: Creating chemistry edges...")
        edges_created = 0
        edges_skipped = 0
        errors = 0

        # Pre-fetch facility IDs for matched brands that already existed
        for brand_name, (company_id, method) in matched_brands.items():
            if brand_name in brand_to_facility:
                continue  # Already have facility from step 3
            try:
                info = brands[brand_name]
                country_iso3 = _extract_country_from_tags(info["countries"])
                # Get company display name for facility creation
                norm_display = NormalizeService.normalize_company_name_display(brand_name)
                facility_id = await get_or_create_facility(
                    db, company_id, norm_display or brand_name, country_iso3
                )
                brand_to_facility[brand_name] = facility_id
            except Exception as exc:
                logger.warning("  Failed to get/create facility for %r: %s", brand_name, exc)

        # Create edges for each brand-molecule pair
        for pair in pairs:
            brand_name = pair["brand"]
            molecule = pair["molecule"]

            if brand_name not in matched_brands:
                continue
            if molecule not in cas_to_molecule:
                continue
            if brand_name not in brand_to_facility:
                continue

            company_id, _ = matched_brands[brand_name]
            facility_id = brand_to_facility[brand_name]
            molecule_id, family_id = cas_to_molecule[molecule]

            try:
                async with db.begin_nested():
                    created = await create_chemistry_edge(
                        db, facility_id, molecule_id, family_id,
                        pair["sample_url"], pair["sample_product_name"], brand_name
                    )
                    if created:
                        edges_created += 1
                    else:
                        edges_skipped += 1
            except Exception as exc:
                logger.warning("  Edge error brand=%s mol=%s: %s", brand_name, molecule, exc)
                errors += 1

        logger.info("  Edges created: %d, skipped (dedup): %d, errors: %d",
                     edges_created, edges_skipped, errors)

        # Step 5: Update staging table
        logger.info("Step 5: Promoting products in staging table...")
        promoted_count = 0
        for brand_name, (company_id, method) in matched_brands.items():
            try:
                async with db.begin_nested():
                    result = await db.execute(UPDATE_PROMOTED_SQL, {
                        "company_id": str(company_id),
                        "method": method,
                        "brand": brand_name,
                    })
                    promoted_count += result.rowcount
            except Exception as exc:
                logger.warning("  Promote error for brand %r: %s", brand_name, exc)

        await db.commit()
        logger.info("  Promoted %d product rows", promoted_count)

    print("\n=== COSMETIC BRAND MATCH COMPLETE ===")
    print(f"  Brands processed:     {len(brands)}")
    print(f"  Matched to existing:  {len(matched_brands) - new_company_count}")
    print(f"  New companies:        {new_company_count}")
    print(f"  Edges created:        {edges_created}")
    print(f"  Edges dedup-skipped:  {edges_skipped}")
    print(f"  Products promoted:    {promoted_count}")
    print(f"  Errors:               {errors}")


async def cmd_status(args: argparse.Namespace) -> None:
    """Show current matching stats."""
    async with session_factory() as db:
        total = (await db.execute(text(
            "SELECT COUNT(*) FROM market_cosmetic_product WHERE match_count > 0"
        ))).scalar()

        with_brand = (await db.execute(text(
            "SELECT COUNT(*) FROM market_cosmetic_product "
            "WHERE brand IS NOT NULL AND brand != '' AND match_count > 0"
        ))).scalar()

        promoted = (await db.execute(text(
            "SELECT COUNT(*) FROM market_cosmetic_product WHERE is_promoted = true"
        ))).scalar()

        unpromoted = (await db.execute(text(
            "SELECT COUNT(*) FROM market_cosmetic_product "
            "WHERE brand IS NOT NULL AND brand != '' AND match_count > 0 AND is_promoted = false"
        ))).scalar()

        # Resolution method breakdown
        method_rows = (await db.execute(text("""
            SELECT resolution_method, COUNT(*) as cnt
            FROM market_cosmetic_product
            WHERE is_promoted = true AND resolution_method IS NOT NULL
            GROUP BY resolution_method
            ORDER BY cnt DESC
        """))).fetchall()

        # Brand -> company matches
        brand_company_rows = (await db.execute(text("""
            SELECT p.brand, c.name AS company_name, p.resolution_method, COUNT(*) AS cnt
            FROM market_cosmetic_product p
            JOIN market_company c ON c.id = p.resolved_company_id
            WHERE p.is_promoted = true
            GROUP BY p.brand, c.name, p.resolution_method
            ORDER BY cnt DESC
            LIMIT 20
        """))).fetchall()

        # Chemistry edges from cosmetic INCI
        edge_count = (await db.execute(text(
            "SELECT COUNT(*) FROM market_chemistry_edge WHERE usage_context = 'cosmetic_ingredient'"
        ))).scalar()

        evidence_count = (await db.execute(text(
            "SELECT COUNT(*) FROM market_evidence WHERE source_type = 'cosmetic_inci'"
        ))).scalar()

    print("\n=== COSMETIC MATCH STATUS ===")
    print(f"  Total products (with matches): {total}")
    print(f"  With brand:                    {with_brand}")
    print(f"  Promoted:                      {promoted}")
    print(f"  Remaining (unpromoted):        {unpromoted}")
    print(f"  Chemistry edges (cosmetic):    {edge_count}")
    print(f"  Evidence rows (cosmetic):      {evidence_count}")

    if method_rows:
        print("\nResolution method breakdown:")
        for method, cnt in method_rows:
            print(f"  {method:<25} {cnt}")

    if brand_company_rows:
        print("\nTop 20 brand -> company matches:")
        for row in brand_company_rows:
            print(f"  {row.brand:<30} -> {row.company_name:<35} ({row.resolution_method}, {row.cnt} products)")


def main():
    parser = argparse.ArgumentParser(
        description="Match cosmetic brands to market_company and create chemistry edges"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Show what would happen without making changes"
    )
    parser.add_argument(
        "--status", action="store_true",
        help="Show current match stats"
    )
    args = parser.parse_args()

    if args.status:
        asyncio.run(cmd_status(args))
    else:
        asyncio.run(cmd_run(args))


if __name__ == "__main__":
    main()
