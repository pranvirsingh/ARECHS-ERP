"""
Load H&PC consolidated site verification data into market_* tables.

Reads:
  - backend/export/site_verification/CONSOLIDATED.json (400 cos, 643+ sites)
  - backend/export/brand_parent_all.csv (955 brand -> parent mappings)

Writes:
  - market_company (parent companies, vertical=hpc, relationship_type=prospect)
  - market_business_unit (brands under each parent, vertical=hpc, inferred_from=manual_hpc_load)
  - market_facility (manufacturing sites with lat/long)
  - market_chemistry_edge (facility <-> chemistry family, optionally <-> brand)
  - market_evidence (provenance URLs)

Idempotency:
  - Re-running this script must not duplicate rows.
  - We key on (domain) for company, (company_id, brand_name) for brand,
    (company_id, name, city) for facility, (facility_id, family_id) for edge,
    (chemistry_edge_id, source_url) for evidence.
  - Existing rows are UPDATED (latest research_notes, latest confidence) -- never deleted.

Note on website storage: existing market_company rows store bare domain (no https:// prefix).
This script matches on bare domain and stores bare domain for consistency.

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
    python3 scripts/load_hpc_consolidated.py status    # show counts
    python3 scripts/load_hpc_consolidated.py dry-run   # preview
    python3 scripts/load_hpc_consolidated.py apply     # apply
"""
import argparse
import asyncio
import csv
import json
import logging
from pathlib import Path

import app.core.models  # noqa: F401  -- register all models

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings
from app.modules.market.services.normalize import NormalizeService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
CONSOLIDATED_PATH = ROOT / "export" / "site_verification" / "CONSOLIDATED.json"
BRAND_PARENT_PATH = ROOT / "export" / "brand_parent_all.csv"

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def cmd_status(_args) -> None:
    async with sf() as db:
        row = (await db.execute(text("""
            SELECT
              (SELECT count(*) FROM market_company WHERE verticals @> '["hpc"]') AS hpc_companies,
              (SELECT count(*) FROM market_business_unit WHERE vertical='hpc') AS hpc_brands,
              (SELECT count(*) FROM market_facility WHERE company_id IN
                 (SELECT id FROM market_company WHERE verticals @> '["hpc"]')) AS hpc_facilities,
              (SELECT count(*) FROM market_chemistry_edge WHERE facility_id IN
                 (SELECT id FROM market_facility WHERE company_id IN
                    (SELECT id FROM market_company WHERE verticals @> '["hpc"]'))) AS hpc_edges
        """))).fetchone()
    print(f"H&PC companies   : {row[0]}")
    print(f"H&PC brands      : {row[1]}")
    print(f"H&PC facilities  : {row[2]}")
    print(f"H&PC edges       : {row[3]}")


async def _load_brand_parent_csv() -> dict[str, list[str]]:
    """Return {parent_name: [brand_name, ...]}. Includes all brands (independent/self included)."""
    parent_to_brands: dict[str, list[str]] = {}
    with open(BRAND_PARENT_PATH, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            brand = (row.get("brand") or "").strip()
            parent = (row.get("parent_company") or "").strip()
            if not brand or not parent:
                continue
            parent_to_brands.setdefault(parent, []).append(brand)
    return parent_to_brands


async def cmd_apply_companies(args) -> dict[str, str]:
    """Step 1 of apply: upsert market_company rows. Returns {domain: company_id (str)}."""
    with open(CONSOLIDATED_PATH) as f:
        data = json.load(f)

    await _load_brand_parent_csv()

    inserted = 0
    updated = 0
    skipped = 0
    domain_to_id: dict[str, str] = {}

    async with sf() as db:
        for entry in data:
            # CONSOLIDATED.json has two formats: 386 entries use 'parent_company',
            # 14 entries (sonnet7 batches) use 'company'. Handle both.
            parent_name = (entry.get("parent_company") or entry.get("company") or "").strip()
            domain = (entry.get("domain") or "").lower().strip()
            research_notes = entry.get("research_notes") or ""

            if not domain:
                logger.warning("skipping %s -- no domain", parent_name)
                skipped += 1
                continue

            # Existing rows use bare domain (no https:// prefix).
            # Match exactly on bare domain; fall back to substring for safety.
            existing = (await db.execute(text("""
                SELECT id FROM market_company
                WHERE website = :domain
                   OR website ILIKE :pfx
                LIMIT 1
            """), {"domain": domain, "pfx": f"%{domain}%"})).fetchone()

            if existing:
                cid = existing[0]
                # Ensure 'hpc' is present in verticals without duplicating.
                await db.execute(text("""
                    UPDATE market_company
                    SET description = :desc,
                        verticals = (
                            SELECT jsonb_agg(DISTINCT v ORDER BY v)
                            FROM (
                                SELECT jsonb_array_elements_text(COALESCE(verticals, '[]'::jsonb)) v
                                UNION SELECT 'hpc'
                            ) sub
                        ),
                        relationship_type = COALESCE(relationship_type, 'prospect'),
                        updated_at = now()
                    WHERE id = :id
                """), {"id": cid, "desc": research_notes[:2000]})
                updated += 1
            else:
                row = (await db.execute(text("""
                    INSERT INTO market_company (
                        id, name, website, verticals, company_type, relationship_type,
                        description, is_existing_customer, created_at, updated_at
                    ) VALUES (
                        gen_random_uuid(), :name, :website, '["hpc"]'::jsonb,
                        'brand_owner', 'prospect', :desc, false, now(), now()
                    ) RETURNING id
                """), {
                    "name": parent_name,
                    "website": domain,
                    "desc": research_notes[:2000],
                })).fetchone()
                cid = row[0]
                inserted += 1

            domain_to_id[domain] = str(cid)

        await db.commit()

    logger.info("companies: %d inserted, %d updated, %d skipped, %d total mapped",
                inserted, updated, skipped, len(domain_to_id))
    return domain_to_id


async def cmd_apply_brands(domain_to_id: dict[str, str]) -> dict[tuple[str, str], str]:
    """Upsert MarketBusinessUnit rows for each (parent, brand) pair.
    Returns {(company_id, brand_name_lower): bu_id}."""
    parent_to_brands = await _load_brand_parent_csv()

    # Need parent_name → company_id; we have domain → company_id.
    # Re-read CONSOLIDATED to map parent_name → domain → company_id.
    with open(CONSOLIDATED_PATH) as f:
        data = json.load(f)
    name_to_cid: dict[str, str] = {}
    for entry in data:
        # Handle both 'parent_company' and 'company' key variants (14 sonnet7-batch entries use 'company').
        parent_name = (entry.get("parent_company") or entry.get("company") or "").strip()
        d = (entry.get("domain") or "").lower().strip()
        if d in domain_to_id and parent_name:
            name_to_cid[parent_name] = domain_to_id[d]

    inserted = 0
    skipped = 0
    bu_index: dict[tuple[str, str], str] = {}

    async with sf() as db:
        for parent_name, brands in parent_to_brands.items():
            cid = name_to_cid.get(parent_name)
            if not cid:
                skipped += len(brands)
                continue
            for brand in brands:
                key = (cid, brand.lower().strip())
                if key in bu_index:
                    continue

                existing = (await db.execute(text("""
                    SELECT id FROM market_business_unit
                    WHERE company_id = :cid AND lower(name) = :n
                    LIMIT 1
                """), {"cid": cid, "n": brand.lower().strip()})).fetchone()

                if existing:
                    bu_index[key] = str(existing[0])
                    continue

                row = (await db.execute(text("""
                    INSERT INTO market_business_unit (
                        id, company_id, name, vertical, inferred_from, created_at, updated_at
                    ) VALUES (
                        gen_random_uuid(), :cid, :name, 'hpc', 'manual_hpc_load', now(), now()
                    ) RETURNING id
                """), {"cid": cid, "name": brand})).fetchone()
                bu_index[key] = str(row[0])
                inserted += 1
        await db.commit()

    logger.info("brands: %d inserted, %d skipped (parent not loaded)", inserted, skipped)
    return bu_index


async def cmd_apply_facilities(domain_to_id: dict[str, str]) -> dict[tuple[str, str], str]:
    """Upsert MarketFacility rows. Returns {(company_id, site_key): facility_id} where
    site_key = normalised name + city."""
    with open(CONSOLIDATED_PATH) as f:
        data = json.load(f)

    inserted = 0
    updated = 0
    geocoded = 0
    facility_index: dict[tuple[str, str], str] = {}

    async with sf() as db:
        for entry in data:
            domain = (entry.get("domain") or "").lower().strip()
            cid = domain_to_id.get(domain)
            if not cid:
                continue

            for site in entry.get("manufacturing_sites", []):
                # Prefer reverified version of site if present (Phase 0 pre-work)
                effective = site.get("reverified", {}).get("site") or site

                name = (effective.get("site_name") or "").strip()[:255] or "(unnamed)"
                # market_facility.city and .state_province are varchar(100) — truncate
                city = (effective.get("city") or "").strip()[:100] or None
                state = (effective.get("state_province") or "").strip()[:100] or None
                country_full = (effective.get("country") or None)
                address = (effective.get("address") or None)

                # Convert country to ISO-3 using NormalizeService (handles all name variants).
                # Pass country_full directly to geocode() as fallback — geocode() resolves
                # country names internally via _ISO3_TO_NAME / _ISO3_TO_ISO2.
                country_iso3 = NormalizeService.country_to_iso3(country_full) if country_full else None

                site_key = f"{name.lower()}|{(city or '').lower()}"
                key = (cid, site_key)

                existing = (await db.execute(text("""
                    SELECT id, latitude, longitude FROM market_facility
                    WHERE company_id = :cid AND lower(name) = :n AND COALESCE(lower(city),'') = :c
                    LIMIT 1
                """), {"cid": cid, "n": name.lower(), "c": (city or "").lower()})).fetchone()

                lat, lng = None, None
                if existing and existing[1] is not None:
                    lat, lng = existing[1], existing[2]
                else:
                    coords = await NormalizeService.geocode(
                        city=city,
                        state=state,
                        country=country_iso3 or country_full,
                        address=address,
                    )
                    if coords:
                        lat, lng = coords
                        geocoded += 1

                if existing:
                    fid = existing[0]
                    await db.execute(text("""
                        UPDATE market_facility
                        SET address = COALESCE(:addr, address),
                            state_province = COALESCE(:sp, state_province),
                            latitude = COALESCE(latitude, :lat),
                            longitude = COALESCE(longitude, :lng),
                            facility_type = COALESCE(facility_type, 'manufacturing'),
                            updated_at = now()
                        WHERE id = :id
                    """), {"id": fid, "addr": address, "sp": state, "lat": lat, "lng": lng})
                    updated += 1
                else:
                    row = (await db.execute(text("""
                        INSERT INTO market_facility (
                            id, company_id, name, address, city, state_province, country,
                            latitude, longitude, facility_type, created_at, updated_at
                        ) VALUES (
                            gen_random_uuid(), :cid, :name, :addr, :city, :sp, :country,
                            :lat, :lng, 'manufacturing', now(), now()
                        ) RETURNING id
                    """), {
                        "cid": cid, "name": name, "addr": address, "city": city,
                        "sp": state, "country": country_iso3 or (country_full or "")[:3],
                        "lat": lat, "lng": lng,
                    })).fetchone()
                    fid = row[0]
                    inserted += 1

                facility_index[key] = str(fid)

            # Commit per-company so we don't lose progress on a slow geocode batch
            await db.commit()

    logger.info("facilities: %d inserted, %d updated, %d geocoded", inserted, updated, geocoded)
    return facility_index


# Map agent's chemistry family slugs to MarketChemistryFamily.name
FAMILY_SLUG_TO_NAME = {
    "uv_filters": "UV Filters",
    "salicylates": "Salicylates",
    "preservatives": "Preservatives",
    "vitamin_esters": "Vitamin Esters",
    "anti_dandruff": "Anti-Dandruff Actives",
    "aromatic_alcohols": "Aromatic Alcohols",
    "acetates": "Acetates",
}


async def _ensure_chemistry_families(db: AsyncSession) -> dict[str, str]:
    """Returns {slug: family_id}. Creates families that don't exist yet."""
    slug_to_id: dict[str, str] = {}
    for slug, name in FAMILY_SLUG_TO_NAME.items():
        existing = (await db.execute(text("""
            SELECT id FROM market_chemistry_family WHERE name = :n LIMIT 1
        """), {"n": name})).fetchone()
        if existing:
            slug_to_id[slug] = str(existing[0])
        else:
            row = (await db.execute(text("""
                INSERT INTO market_chemistry_family (id, name, created_at, updated_at)
                VALUES (gen_random_uuid(), :n, now(), now()) RETURNING id
            """), {"n": name})).fetchone()
            slug_to_id[slug] = str(row[0])
    return slug_to_id


async def cmd_apply_edges_and_evidence(
    domain_to_id: dict[str, str],
    facility_index: dict[tuple[str, str], str],
) -> None:
    with open(CONSOLIDATED_PATH) as f:
        data = json.load(f)

    confidence_map = {"high": "confirmed", "medium": "probable", "low": "possible"}
    edges_inserted = 0
    evidence_inserted = 0

    async with sf() as db:
        slug_to_family = await _ensure_chemistry_families(db)

        for entry in data:
            domain = (entry.get("domain") or "").lower().strip()
            cid = domain_to_id.get(domain)
            if not cid:
                continue

            for site in entry.get("manufacturing_sites", []):
                effective = site.get("reverified", {}).get("site") or site
                name = (effective.get("site_name") or "").strip()[:255] or "(unnamed)"
                city = (effective.get("city") or "").strip()[:100]
                site_key = f"{name.lower()}|{city.lower()}"
                fid = facility_index.get((cid, site_key))
                if not fid:
                    continue

                conf = confidence_map.get(effective.get("confidence", "low"), "possible")
                urls = effective.get("evidence_urls") or []

                for slug in (effective.get("likely_scpl_chemistry") or []):
                    family_id = slug_to_family.get(slug)
                    if not family_id:
                        continue

                    existing_edge = (await db.execute(text("""
                        SELECT id FROM market_chemistry_edge
                        WHERE facility_id = :fid AND family_id = :famid
                          AND molecule_id IS NULL AND business_unit_id IS NULL
                        LIMIT 1
                    """), {"fid": fid, "famid": family_id})).fetchone()

                    if existing_edge:
                        eid = existing_edge[0]
                        await db.execute(text("""
                            UPDATE market_chemistry_edge
                            SET confidence = :conf, last_confirmed_at = now(), updated_at = now()
                            WHERE id = :id
                        """), {"id": eid, "conf": conf})
                    else:
                        row = (await db.execute(text("""
                            INSERT INTO market_chemistry_edge (
                                id, facility_id, family_id, confidence,
                                first_seen_at, last_confirmed_at, created_at, updated_at
                            ) VALUES (
                                gen_random_uuid(), :fid, :famid, :conf, now(), now(), now(), now()
                            ) RETURNING id
                        """), {"fid": fid, "famid": family_id, "conf": conf})).fetchone()
                        eid = row[0]
                        edges_inserted += 1

                    for url in urls:
                        existing_ev = (await db.execute(text("""
                            SELECT 1 FROM market_evidence
                            WHERE chemistry_edge_id = :eid AND source_url = :url
                            LIMIT 1
                        """), {"eid": eid, "url": url})).fetchone()
                        if existing_ev:
                            continue
                        await db.execute(text("""
                            INSERT INTO market_evidence (
                                id, chemistry_edge_id, source_type, source_url,
                                excerpt, extracted_at, created_at, updated_at
                            ) VALUES (
                                gen_random_uuid(), :eid, 'inci_disclosure', :url,
                                :ex, now(), now(), now()
                            )
                        """), {
                            "eid": eid,
                            "url": url,
                            "ex": (effective.get("site_purpose") or "")[:1000],
                        })
                        evidence_inserted += 1

            await db.commit()

    logger.info("edges: %d inserted, evidence: %d inserted", edges_inserted, evidence_inserted)


INCI_TAG_TO_SLUG = {
    "en:salicylic-acid": "salicylates",
    "en:methyl-salicylate": "salicylates",
    "en:homosalate": "salicylates",
    "en:octisalate": "salicylates",
    "en:benzyl-salicylate": "salicylates",
    "en:ethyl-salicylate": "salicylates",
    "en:octocrylene": "uv_filters",
    "en:avobenzone": "uv_filters",
    "en:oxybenzone": "uv_filters",
    "en:phenoxyethanol": "preservatives",
    "en:methylparaben": "preservatives",
    "en:ethylparaben": "preservatives",
    "en:propylparaben": "preservatives",
    "en:butylparaben": "preservatives",
    "en:sodium-benzoate": "preservatives",
    "en:benzyl-alcohol": "aromatic_alcohols",
    "en:benzaldehyde": "aromatic_alcohols",
    "en:tocopheryl-acetate": "vitamin_esters",
    "en:retinyl-palmitate": "vitamin_esters",
    "en:zinc-pyrithione": "anti_dandruff",
    "en:piroctone-olamine": "anti_dandruff",
    "en:triacetin": "acetates",
}


async def cmd_apply_brand_edges() -> None:
    """For each cosmetic_product with a resolved_company_id and brand,
    create chemistry edges per matched SCPL family, tagged with business_unit_id.

    Skips products that have no brand or no matched_molecules. Idempotent."""
    edges_inserted = 0
    async with sf() as db:
        slug_to_family = await _ensure_chemistry_families(db)

        # Iterate brands that have at least one cosmetic product with a resolved company
        brands = (await db.execute(text("""
            SELECT DISTINCT cp.brand, cp.resolved_company_id
            FROM market_cosmetic_product cp
            WHERE cp.brand IS NOT NULL AND cp.brand <> ''
              AND cp.resolved_company_id IS NOT NULL
        """))).fetchall()

        for brand_name, cid in brands:
            # Find or create the matching business_unit (brand) row
            bu = (await db.execute(text("""
                SELECT id FROM market_business_unit
                WHERE company_id = :cid AND lower(name) = :n LIMIT 1
            """), {"cid": cid, "n": brand_name.lower().strip()})).fetchone()
            if not bu:
                bu_row = (await db.execute(text("""
                    INSERT INTO market_business_unit (id, company_id, name, vertical, inferred_from, created_at, updated_at)
                    VALUES (gen_random_uuid(), :cid, :name, 'hpc', 'cosmetic_product_match', now(), now())
                    RETURNING id
                """), {"cid": cid, "name": brand_name})).fetchone()
                bu_id = bu_row[0]
            else:
                bu_id = bu[0]

            # Aggregate ingredient tags across all of this brand's products
            tag_rows = (await db.execute(text("""
                SELECT DISTINCT jsonb_array_elements_text(ingredients_tags) AS tag
                FROM market_cosmetic_product
                WHERE brand = :b AND resolved_company_id = :cid
                  AND ingredients_tags IS NOT NULL
            """), {"b": brand_name, "cid": cid})).fetchall()

            slugs = set()
            for (tag,) in tag_rows:
                slug = INCI_TAG_TO_SLUG.get(tag)
                if slug:
                    slugs.add(slug)

            # Pick a "representative facility" for this brand (first internal site of the company)
            fac = (await db.execute(text("""
                SELECT id FROM market_facility
                WHERE company_id = :cid ORDER BY created_at LIMIT 1
            """), {"cid": cid})).fetchone()
            if not fac:
                continue
            facility_id = fac[0]

            for slug in slugs:
                family_id = slug_to_family.get(slug)
                if not family_id:
                    continue

                existing = (await db.execute(text("""
                    SELECT id FROM market_chemistry_edge
                    WHERE facility_id = :f AND family_id = :fam AND business_unit_id = :bu
                    LIMIT 1
                """), {"f": facility_id, "fam": family_id, "bu": bu_id})).fetchone()
                if existing:
                    continue

                await db.execute(text("""
                    INSERT INTO market_chemistry_edge (
                        id, facility_id, family_id, business_unit_id, confidence,
                        usage_context, first_seen_at, last_confirmed_at, created_at, updated_at
                    ) VALUES (
                        gen_random_uuid(), :f, :fam, :bu, 'probable',
                        'inci_disclosure', now(), now(), now(), now()
                    )
                """), {"f": facility_id, "fam": family_id, "bu": bu_id})
                edges_inserted += 1

        await db.commit()

    logger.info("brand-level edges inserted: %d", edges_inserted)


async def _apply_all(args):
    domain_to_id = await cmd_apply_companies(args)
    logger.info("phase 1 done -- %d company mappings", len(domain_to_id))
    bu_index = await cmd_apply_brands(domain_to_id)
    logger.info("phase 2 done -- %d brand mappings", len(bu_index))
    facility_index = await cmd_apply_facilities(domain_to_id)
    logger.info("phase 3 done -- %d facilities mapped", len(facility_index))
    await cmd_apply_edges_and_evidence(domain_to_id, facility_index)
    await cmd_apply_brand_edges()
    logger.info("ALL DONE")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("status")
    sub.add_parser("dry-run")
    sub.add_parser("apply")
    args = parser.parse_args()

    if args.cmd == "status":
        asyncio.run(cmd_status(args))
    elif args.cmd == "dry-run":
        # later steps fill this in
        raise SystemExit("dry-run not yet wired")
    elif args.cmd == "apply":
        asyncio.run(_apply_all(args))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
