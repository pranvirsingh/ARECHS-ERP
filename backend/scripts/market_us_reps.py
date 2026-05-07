"""
US Rep Finder pipeline -- cluster, import distributors, Apollo people search.

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs

    python3 scripts/market_us_reps.py cluster    # Step 1: K-means cluster US regions
    python3 scripts/market_us_reps.py import     # Step 2: import MPS distributors
    python3 scripts/market_us_reps.py search     # Step 3: Apollo people search
    python3 scripts/market_us_reps.py status     # Show current state
"""

import argparse
import asyncio
import csv
import json
import logging
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import numpy as np
from sklearn.cluster import KMeans

# Must import core models first to avoid circular imports
import app.core.models  # noqa: F401

from sqlalchemy import select, text, and_
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings
from app.modules.market.models import (
    MarketCompany,
    MarketFacility,
)
from app.modules.market.services.rep_finder import ingest_rep_batch
from app.modules.market.services.normalize import NormalizeService
from app.modules.market.clients.apollo import (
    ApolloPersonResult,
    APOLLO_BASE_URL,
    RESULTS_PER_PAGE,
    RATE_LIMIT_INTERVAL,
    _parse_person,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

engine = create_async_engine(settings.DATABASE_URL)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

CLUSTERS_FILE = "/tmp/market_us_clusters.json"

# MPS distributor CSV path
DISTRIBUTOR_CSV = (
    "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/"
    "_other_projects/MPS Commercial/scripts/org_research/output/distributor_profiles.csv"
)

# Keywords for pharma/HPC/F&F relevance filtering
RELEVANCE_KEYWORDS = [
    "pharma", "chemical", "cosmetic", "personal care", "flavor", "fragrance",
    "ingredient", "surfactant", "essential oil", "additive", "specialty chemical",
    "fine chemical", "aroma", "oleochemical", "excipient", "nutraceutical",
    "dietary supplement", "food ingredient",
]

# Critical distributors missing from MPS CSV (known major players)
CRITICAL_DISTRIBUTORS = [
    {"name": "IMCD US LLC", "website": "imcdus.com", "state": "NJ", "city": "Morristown",
     "verticals": ["pharma", "hpc", "ff"]},
    {"name": "Solvay SA", "website": "solvay.com", "state": "NJ", "city": "Princeton",
     "verticals": ["pharma", "hpc"]},
    {"name": "Thermo Fisher Scientific Inc", "website": "thermofisher.com", "state": "MA", "city": "Waltham",
     "verticals": ["pharma"]},
    {"name": "Lonza Group AG", "website": "lonza.com", "state": "NJ", "city": "Morristown",
     "verticals": ["pharma"]},
    {"name": "Croda International Plc", "website": "croda.com", "state": "NJ", "city": "Edison",
     "verticals": ["pharma", "hpc"]},
    {"name": "Clariant AG", "website": "clariant.com", "state": "NC", "city": "Charlotte",
     "verticals": ["pharma", "hpc"]},
    {"name": "BASF Corporation", "website": "basf.com", "state": "NJ", "city": "Florham Park",
     "verticals": ["pharma", "hpc", "ff"]},
]

# US state name -> abbreviation mapping
US_STATE_ABBREVS = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
    "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
    "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
    "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
    "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC",
}
US_STATE_ABBREV_TO_NAME = {v: k.title() for k, v in US_STATE_ABBREVS.items()}


# ============================================================================
# STEP 1: Cluster US regions
# ============================================================================

async def cmd_cluster(args: argparse.Namespace) -> None:
    """K-means clustering of US prospect facilities."""
    k = args.k
    logger.info("Step 1: Clustering US facilities with k=%d", k)

    async with session_factory() as db:
        result = await db.execute(text("""
            SELECT f.latitude, f.longitude, f.state_province, c.id::text as company_id
            FROM market_facility f
            JOIN market_company c ON c.id = f.company_id
            WHERE c.country = 'USA' AND c.relationship_type = 'prospect'
              AND f.country = 'USA'
              AND f.latitude IS NOT NULL AND f.longitude IS NOT NULL
              AND f.latitude BETWEEN 24 AND 50
              AND f.longitude BETWEEN -130 AND -65
        """))
        rows = result.fetchall()

    if not rows:
        logger.error("No US prospect facilities with coordinates found.")
        return

    logger.info("Found %d geocoded US prospect facilities", len(rows))

    # Build arrays
    lats = np.array([float(r[0]) for r in rows])
    lngs = np.array([float(r[1]) for r in rows])
    states = [r[2] or "Unknown" for r in rows]
    company_ids = [r[3] for r in rows]

    coords = np.column_stack([lats, lngs])

    # Run K-means
    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels = kmeans.fit_predict(coords)
    centers = kmeans.cluster_centers_

    # Build cluster summaries
    clusters = []
    for i in range(k):
        mask = labels == i
        cluster_states = [states[j] for j in range(len(states)) if mask[j]]
        cluster_companies = set(company_ids[j] for j in range(len(company_ids)) if mask[j])

        # Name by most common state
        state_counts = Counter(cluster_states)
        top_state = state_counts.most_common(1)[0][0] if state_counts else "Unknown"
        # Get top 3 states for the name
        top_states = [s for s, _ in state_counts.most_common(3)]
        cluster_name = f"{top_state} Region" if top_state != "Unknown" else f"Cluster {i+1}"

        all_cluster_states = sorted(set(cluster_states))

        cluster = {
            "id": i,
            "name": cluster_name,
            "center_lat": round(float(centers[i][0]), 4),
            "center_lng": round(float(centers[i][1]), 4),
            "states": all_cluster_states,
            "top_states": top_states,
            "facility_count": int(mask.sum()),
            "company_count": len(cluster_companies),
        }
        clusters.append(cluster)

    # Sort by facility count descending
    clusters.sort(key=lambda c: c["facility_count"], reverse=True)

    # Print table
    print()
    print(f"{'Cluster':<25} {'Center':>20} {'States':>8} {'Companies':>10} {'Facilities':>11}")
    print("-" * 78)
    for c in clusters:
        center_str = f"({c['center_lat']:.2f}, {c['center_lng']:.2f})"
        print(f"{c['name']:<25} {center_str:>20} {len(c['states']):>8} {c['company_count']:>10} {c['facility_count']:>11}")
    print()

    # Print detailed state breakdown
    for c in clusters:
        state_list = ", ".join(c["states"][:10])
        if len(c["states"]) > 10:
            state_list += f" (+{len(c['states']) - 10} more)"
        print(f"  {c['name']}: {state_list}")
    print()

    # Save to file
    with open(CLUSTERS_FILE, "w") as f:
        json.dump(clusters, f, indent=2)
    logger.info("Clusters saved to %s", CLUSTERS_FILE)

    total_companies = sum(c["company_count"] for c in clusters)
    total_facilities = sum(c["facility_count"] for c in clusters)
    print(f"Total: {total_companies} companies, {total_facilities} facilities across {k} clusters")


# ============================================================================
# STEP 2: Import MPS distributors
# ============================================================================

def _is_relevant_distributor(row: dict) -> bool:
    """Check if a distributor row is relevant to pharma/HPC/F&F."""
    text_to_check = " ".join([
        row.get("industries", ""),
        row.get("specialization", ""),
        row.get("key_products", ""),
    ]).lower()

    for kw in RELEVANCE_KEYWORDS:
        if kw in text_to_check:
            return True
    return False


def _extract_domain(website: str) -> str | None:
    """Extract bare domain from website string."""
    if not website:
        return None
    website = website.strip()
    if not website.startswith("http"):
        website = "https://" + website
    try:
        parsed = urlparse(website)
        domain = parsed.netloc or parsed.path.split("/")[0]
        domain = domain.lower().lstrip("www.")
        return domain if domain else None
    except Exception:
        return None


def _infer_verticals(row: dict) -> list[str]:
    """Infer verticals from industry/product keywords."""
    text_to_check = " ".join([
        row.get("industries", ""),
        row.get("specialization", ""),
        row.get("key_products", ""),
    ]).lower()

    verticals = []
    pharma_kw = ["pharma", "drug", "excipient", "api ", "active pharmaceutical",
                 "nutraceutical", "dietary supplement", "medical"]
    hpc_kw = ["cosmetic", "personal care", "beauty", "skin", "hair",
              "soap", "detergent", "surfactant", "oleochemical"]
    ff_kw = ["flavor", "fragrance", "aroma", "essential oil", "perfume",
             "food ingredient", "food additive"]

    if any(k in text_to_check for k in pharma_kw):
        verticals.append("pharma")
    if any(k in text_to_check for k in hpc_kw):
        verticals.append("hpc")
    if any(k in text_to_check for k in ff_kw):
        verticals.append("ff")

    # Default to general chemical if nothing specific matched
    if not verticals:
        verticals.append("pharma")  # conservative default for chemical distributors

    return verticals


def _load_clusters() -> list[dict]:
    """Load clusters from JSON file."""
    if not os.path.exists(CLUSTERS_FILE):
        return []
    with open(CLUSTERS_FILE) as f:
        return json.load(f)


async def cmd_import(args: argparse.Namespace) -> None:
    """Import MPS distributors (US only, pharma/HPC/F&F relevant)."""
    logger.info("Step 2: Importing MPS distributors")

    # Load clusters for state matching
    clusters = _load_clusters()
    if not clusters:
        logger.warning("No clusters found. Run 'cluster' first for state-region matching.")
        cluster_states: set[str] = set()
    else:
        cluster_states = set()
        for c in clusters:
            cluster_states.update(c["states"])
        logger.info("Cluster states: %s", sorted(cluster_states))

    # Read CSV
    csv_path = Path(DISTRIBUTOR_CSV)
    if not csv_path.exists():
        logger.error("Distributor CSV not found: %s", csv_path)
        return

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        all_rows = list(reader)

    logger.info("Total CSV rows: %d", len(all_rows))

    # Filter: US only (state populated)
    us_rows = [r for r in all_rows if r.get("state", "").strip()]
    logger.info("US rows (with state): %d", len(us_rows))

    # Filter: pharma/HPC/F&F relevant
    relevant_rows = [r for r in us_rows if _is_relevant_distributor(r)]
    logger.info("Relevant (pharma/HPC/F&F): %d", len(relevant_rows))

    # Check cluster overlap
    if cluster_states:
        in_cluster = [r for r in relevant_rows if r["state"].strip() in cluster_states]
        logger.info("Overlapping with cluster regions: %d", len(in_cluster))
    else:
        in_cluster = relevant_rows  # no cluster filter if clusters not run

    async with session_factory() as db:
        # Get existing company names for dedup
        result = await db.execute(
            select(MarketCompany.name).where(MarketCompany.company_type == "distributor")
        )
        existing_names = {r[0].lower() for r in result.fetchall()}
        logger.info("Existing distributor companies: %d", len(existing_names))

        created = 0
        skipped_dup = 0

        # Import CSV distributors
        for row in in_cluster:
            name = row["company_name"].strip()
            if name.lower() in existing_names:
                skipped_dup += 1
                continue

            domain = _extract_domain(row.get("website", ""))
            website = row.get("website", "").strip() or None
            if website and not website.startswith("http"):
                website = "https://" + website

            verticals = _infer_verticals(row)
            state = row["state"].strip()

            company = MarketCompany(
                name=name,
                country="USA",
                website=website,
                verticals=verticals,
                company_type="distributor",
                relationship_type="distributor",
                description=row.get("specialization", "").strip() or None,
                tags={"source": "mps_csv", "mps_id": row.get("distributor_id", "")},
            )
            db.add(company)
            existing_names.add(name.lower())
            created += 1

        # Import critical missing distributors
        critical_created = 0
        for dist in CRITICAL_DISTRIBUTORS:
            if dist["name"].lower() in existing_names:
                skipped_dup += 1
                continue

            company = MarketCompany(
                name=dist["name"],
                country="USA",
                website=f"https://{dist['website']}",
                verticals=dist["verticals"],
                company_type="distributor",
                relationship_type="distributor",
                tags={"source": "critical_audit"},
            )
            db.add(company)
            existing_names.add(dist["name"].lower())
            critical_created += 1
            created += 1

        await db.commit()

    print()
    print(f"Import complete:")
    print(f"  Created:       {created} ({critical_created} critical)")
    print(f"  Skipped (dup): {skipped_dup}")
    print(f"  Source CSV:    {len(all_rows)} total -> {len(us_rows)} US -> {len(relevant_rows)} relevant -> {len(in_cluster)} in-cluster")


# ============================================================================
# STEP 3: Apollo people search
# ============================================================================

async def _apollo_search_people(
    *,
    titles: list[str],
    seniorities: list[str],
    locations: list[str],
    domains: list[str] | None = None,
    max_results: int = 500,
    include_similar_titles: bool = True,
) -> tuple[list[ApolloPersonResult], int]:
    """
    Apollo people search with include_similar_titles support.

    The existing client doesn't support include_similar_titles, so we call
    the API directly here.
    """
    api_key = settings.APOLLO_PEOPLE_SEARCH_KEY
    if not api_key:
        raise ValueError("APOLLO_PEOPLE_SEARCH_KEY not configured in .env")

    results: list[ApolloPersonResult] = []
    page = 1
    pages_fetched = 0
    last_call_time = 0.0

    async with httpx.AsyncClient(timeout=30.0) as client:
        while len(results) < max_results and page <= 5:  # max 5 pages per search
            # Rate limit
            now = time.monotonic()
            elapsed = now - last_call_time
            if elapsed < RATE_LIMIT_INTERVAL:
                await asyncio.sleep(RATE_LIMIT_INTERVAL - elapsed)
            last_call_time = time.monotonic()

            payload: dict[str, Any] = {
                "page": page,
                "per_page": min(RESULTS_PER_PAGE, max_results - len(results)),
                "person_seniorities": seniorities,
                "person_titles": titles,
                "include_similar_titles": include_similar_titles,
            }
            if domains:
                # Apollo limit: 100 domains per request, but docs allow up to 1000
                # for q_organization_domains_list. We batch in chunks of 100.
                payload["q_organization_domains_list"] = domains[:1000]
            if locations:
                payload["person_locations"] = locations

            try:
                resp = await client.post(
                    f"{APOLLO_BASE_URL}/mixed_people/api_search",
                    json=payload,
                    headers={"Content-Type": "application/json", "X-Api-Key": api_key},
                )
            except httpx.RequestError as exc:
                logger.error("Apollo HTTP error: %s", exc)
                break

            if resp.status_code == 429:
                logger.warning("Apollo rate limit hit, backing off 60s")
                await asyncio.sleep(60)
                continue

            if resp.status_code != 200:
                logger.error("Apollo search failed: %d %s", resp.status_code, resp.text[:300])
                break

            data = resp.json()
            people = data.get("people", [])
            pagination = data.get("pagination", {})
            total_entries = pagination.get("total_entries", 0)
            total_pages = pagination.get("total_pages", 1)
            pages_fetched += 1

            for person_data in people:
                results.append(_parse_person(person_data))

            logger.info(
                "  Apollo page %d/%d: %d people (total collected: %d, universe: %d)",
                page, total_pages, len(people), len(results), total_entries,
            )

            # api_search doesn't return pagination metadata reliably
            # Stop when: no results, fewer than requested (end of data), or max pages
            if not people or len(people) < min(RESULTS_PER_PAGE, max_results - len(results) + len(people)):
                break
            page += 1

    return results, pages_fetched


def _apollo_person_to_raw(person: ApolloPersonResult, source_type: str) -> dict:
    """Convert ApolloPersonResult to raw dict for ingest_rep_batch."""
    return {
        "apollo_person_id": person.apollo_person_id,
        "full_name": person.name or f"{person.first_name or ''} {person.last_name or ''}".strip() or "Unknown",
        "first_name": person.first_name,
        "last_name": person.last_name,
        "job_title": person.title or "",
        "headline": person.headline or "",
        "company_name": person.company_name,
        "company_domain": person.company_domain,
        "company_website": person.company_website,
        "seniority_level": person.seniority,
        "city": person.city,
        "state_province": person.state,
        "country": NormalizeService.country_to_iso3(person.country or "United States") or "USA",
        "source_type": source_type,
        # No email/LinkedIn/phone from free Apollo search
        "email": None,
        "linkedin_url": None,
        "mobile_number": None,
        "latitude": None,
        "longitude": None,
        "vertical_fit": None,
    }


async def _get_domains_for_companies(
    db: AsyncSession,
    company_type: str,
    relationship_type: str,
    states: list[str],
) -> list[str]:
    """Get unique domains for companies matching type/relationship/state filters."""
    # For distributors, match directly on market_company
    if company_type == "distributor":
        result = await db.execute(
            select(MarketCompany.website).where(
                and_(
                    MarketCompany.company_type == company_type,
                    MarketCompany.relationship_type == relationship_type,
                    MarketCompany.country == "USA",
                    MarketCompany.website.is_not(None),
                )
            )
        )
    else:
        # For manufacturers/prospects, match via facilities in those states
        result = await db.execute(
            select(MarketCompany.website)
            .join(MarketFacility, MarketFacility.company_id == MarketCompany.id)
            .where(
                and_(
                    MarketCompany.relationship_type == relationship_type,
                    MarketCompany.country == "USA",
                    MarketCompany.website.is_not(None),
                    MarketFacility.state_province.in_(states),
                )
            )
            .distinct()
        )

    websites = [r[0] for r in result.fetchall() if r[0]]

    # Extract domains
    domains = set()
    for w in websites:
        d = _extract_domain(w)
        if d:
            domains.add(d)

    return sorted(domains)


async def cmd_search(args: argparse.Namespace) -> None:
    """Apollo people search per region."""
    clusters = _load_clusters()
    if not clusters:
        logger.error("No clusters found. Run 'cluster' first.")
        return

    logger.info("Step 3: Apollo people search across %d clusters", len(clusters))

    # Apollo cost: FREE for search-only keys (no credits consumed)
    # Rate limit: 600 calls/hr = 1 call per 6 seconds
    # Estimated calls: ~4 per cluster (2 distributor + 2 manufacturer) x 6 clusters = ~24 calls
    print()
    print("Apollo people search (FREE -- no credits consumed)")
    print(f"Rate limit: 600 calls/hr ({RATE_LIMIT_INTERVAL:.1f}s between calls)")
    print(f"Clusters: {len(clusters)}")
    print(f"Estimated calls: ~{len(clusters) * 4} (2 search types x ~2 pages each)")
    print()

    # Distributor search config
    distributor_titles = [
        "sales", "business development", "account", "territory",
        "commercial", "channel", "distribution",
    ]
    distributor_seniorities = ["director", "vp", "manager", "head", "owner", "c_suite"]

    # Manufacturer search config
    manufacturer_titles = [
        "procurement", "purchasing", "sourcing", "supply chain",
        "raw materials", "buyer", "materials",
    ]
    manufacturer_seniorities = ["director", "vp", "manager", "head", "senior"]

    total_stats = {
        "total": 0, "excluded": 0, "duplicated": 0,
        "created": 0, "qualified": 0, "linked": 0,
        "api_calls": 0,
    }
    cluster_summaries = []

    for cluster in clusters:
        cluster_name = cluster["name"]
        states = cluster["states"]
        logger.info("--- Processing cluster: %s (%d states, %d companies) ---",
                     cluster_name, len(states), cluster["company_count"])

        # Use state abbreviations for Apollo location filter
        # Apollo accepts state names, so convert abbreviations to full names
        location_names = []
        for s in states:
            full_name = US_STATE_ABBREV_TO_NAME.get(s)
            if full_name:
                location_names.append(f"{full_name}, United States")
            else:
                location_names.append(f"{s}, United States")

        async with session_factory() as db:
            # A. Search distributor people
            logger.info("[%s] Searching distributor sales/BD people...", cluster_name)
            dist_domains = await _get_domains_for_companies(
                db, "distributor", "distributor", states
            )
            logger.info("[%s] Found %d distributor domains", cluster_name, len(dist_domains))

            dist_people: list[ApolloPersonResult] = []
            dist_pages = 0
            if dist_domains:
                # Batch domains in chunks of 1000
                for chunk_start in range(0, len(dist_domains), 1000):
                    chunk = dist_domains[chunk_start:chunk_start + 1000]
                    people, pages = await _apollo_search_people(
                        titles=distributor_titles,
                        seniorities=distributor_seniorities,
                        locations=location_names,
                        domains=chunk,
                        max_results=500,
                    )
                    dist_people.extend(people)
                    dist_pages += pages
                    total_stats["api_calls"] += pages
            else:
                # No domains -- search by location + title only (broader)
                people, pages = await _apollo_search_people(
                    titles=distributor_titles,
                    seniorities=distributor_seniorities,
                    locations=location_names,
                    max_results=200,
                )
                dist_people.extend(people)
                dist_pages += pages
                total_stats["api_calls"] += pages

            logger.info("[%s] Found %d distributor people (%d pages)",
                        cluster_name, len(dist_people), dist_pages)

            # B. Search manufacturer people
            logger.info("[%s] Searching manufacturer procurement/supply chain people...", cluster_name)
            mfr_domains = await _get_domains_for_companies(
                db, "manufacturer", "prospect", states
            )
            logger.info("[%s] Found %d manufacturer domains", cluster_name, len(mfr_domains))

            mfr_people: list[ApolloPersonResult] = []
            mfr_pages = 0
            if mfr_domains:
                for chunk_start in range(0, len(mfr_domains), 1000):
                    chunk = mfr_domains[chunk_start:chunk_start + 1000]
                    people, pages = await _apollo_search_people(
                        titles=manufacturer_titles,
                        seniorities=manufacturer_seniorities,
                        locations=location_names,
                        domains=chunk,
                        max_results=500,
                    )
                    mfr_people.extend(people)
                    mfr_pages += pages
                    total_stats["api_calls"] += pages
            else:
                people, pages = await _apollo_search_people(
                    titles=manufacturer_titles,
                    seniorities=manufacturer_seniorities,
                    locations=location_names,
                    max_results=200,
                )
                mfr_people.extend(people)
                mfr_pages += pages
                total_stats["api_calls"] += pages

            logger.info("[%s] Found %d manufacturer people (%d pages)",
                        cluster_name, len(mfr_people), mfr_pages)

            # Convert to raw dicts and ingest
            raw_candidates = []
            for p in dist_people:
                raw_candidates.append(_apollo_person_to_raw(p, "distributor"))
            for p in mfr_people:
                raw_candidates.append(_apollo_person_to_raw(p, "manufacturer"))

            if raw_candidates:
                stats = await ingest_rep_batch(
                    db,
                    raw_candidates,
                    source_type=f"apollo_us_{cluster['id']}",
                    run_linkage=True,
                    radius_km=321.869,
                )
                await db.commit()

                for key in ["total", "excluded", "duplicated", "created", "qualified", "linked"]:
                    total_stats[key] += stats[key]

                cluster_summaries.append({
                    "cluster": cluster_name,
                    "dist_people": len(dist_people),
                    "mfr_people": len(mfr_people),
                    "created": stats["created"],
                    "qualified": stats["qualified"],
                    "linked": stats["linked"],
                })

                logger.info("[%s] Ingested: %d total, %d created, %d qualified, %d links",
                            cluster_name, stats["total"], stats["created"],
                            stats["qualified"], stats["linked"])
            else:
                cluster_summaries.append({
                    "cluster": cluster_name,
                    "dist_people": 0,
                    "mfr_people": 0,
                    "created": 0,
                    "qualified": 0,
                    "linked": 0,
                })
                logger.info("[%s] No candidates found", cluster_name)

        print()

    # Print summary
    print()
    print("=" * 80)
    print("APOLLO SEARCH RESULTS SUMMARY")
    print("=" * 80)
    print()
    print(f"{'Cluster':<25} {'Dist':>6} {'Mfr':>6} {'Created':>8} {'Qualified':>10} {'Links':>7}")
    print("-" * 66)
    for s in cluster_summaries:
        print(f"{s['cluster']:<25} {s['dist_people']:>6} {s['mfr_people']:>6} "
              f"{s['created']:>8} {s['qualified']:>10} {s['linked']:>7}")
    print("-" * 66)
    print(f"{'TOTAL':<25} "
          f"{sum(s['dist_people'] for s in cluster_summaries):>6} "
          f"{sum(s['mfr_people'] for s in cluster_summaries):>6} "
          f"{total_stats['created']:>8} {total_stats['qualified']:>10} {total_stats['linked']:>7}")
    print()
    print(f"API calls made: {total_stats['api_calls']}")
    print(f"Excluded (bad title): {total_stats['excluded']}")
    print(f"Duplicated (existing): {total_stats['duplicated']}")
    print()

    # Coverage analysis
    await _print_coverage()


async def _print_coverage() -> None:
    """Print coverage stats: what % of US prospects have linked reps."""
    async with session_factory() as db:
        # Total US prospect companies
        result = await db.execute(text("""
            SELECT COUNT(DISTINCT c.id)
            FROM market_company c
            WHERE c.country = 'USA' AND c.relationship_type = 'prospect'
        """))
        total_prospects = result.scalar() or 0

        # US prospect companies with at least one rep link
        result = await db.execute(text("""
            SELECT COUNT(DISTINCT rcl.company_id)
            FROM market_rep_company_link rcl
            JOIN market_company c ON c.id = rcl.company_id
            WHERE c.country = 'USA' AND c.relationship_type = 'prospect'
        """))
        covered_prospects = result.scalar() or 0

        # Total reps
        result = await db.execute(text("""
            SELECT COUNT(*) FROM market_rep_candidate
        """))
        total_reps = result.scalar() or 0

        # Qualified reps
        result = await db.execute(text("""
            SELECT COUNT(*) FROM market_rep_candidate WHERE final_score >= 40
        """))
        qualified_reps = result.scalar() or 0

    coverage_pct = (covered_prospects / total_prospects * 100) if total_prospects > 0 else 0.0

    print("COVERAGE ANALYSIS")
    print("-" * 40)
    print(f"  US prospect companies:   {total_prospects}")
    print(f"  Companies with rep link: {covered_prospects}")
    print(f"  Coverage:                {coverage_pct:.1f}%")
    print(f"  Total reps:              {total_reps}")
    print(f"  Qualified (score>=40):   {qualified_reps}")
    print()


# ============================================================================
# STATUS command
# ============================================================================

async def cmd_status(args: argparse.Namespace) -> None:
    """Show current pipeline state."""
    print()
    print("US REP FINDER STATUS")
    print("=" * 60)

    # Clusters
    clusters = _load_clusters()
    if clusters:
        print(f"\nClusters: {len(clusters)} (from {CLUSTERS_FILE})")
        for c in clusters:
            print(f"  {c['name']}: {c['company_count']} companies, "
                  f"{c['facility_count']} facilities, {len(c['states'])} states")
    else:
        print("\nClusters: NOT RUN (run 'cluster' first)")

    async with session_factory() as db:
        # Distributor companies
        result = await db.execute(text("""
            SELECT COUNT(*) FROM market_company
            WHERE company_type = 'distributor' AND country = 'USA'
        """))
        dist_count = result.scalar() or 0
        print(f"\nUS Distributors in DB: {dist_count}")

        # By source
        result = await db.execute(text("""
            SELECT tags->>'source' as src, COUNT(*)
            FROM market_company
            WHERE company_type = 'distributor' AND country = 'USA'
            GROUP BY tags->>'source'
            ORDER BY count DESC
        """))
        for src, cnt in result.fetchall():
            print(f"  {src or 'no-source'}: {cnt}")

        # Rep candidates
        result = await db.execute(text("""
            SELECT source_type, COUNT(*), AVG(final_score)::int
            FROM market_rep_candidate
            GROUP BY source_type
        """))
        rows = result.fetchall()
        if rows:
            print(f"\nRep candidates:")
            for src, cnt, avg_score in rows:
                print(f"  {src or 'unknown'}: {cnt} (avg score: {avg_score})")
        else:
            print(f"\nRep candidates: 0")

        # Links
        result = await db.execute(text("SELECT COUNT(*) FROM market_rep_company_link"))
        link_count = result.scalar() or 0
        print(f"\nRep-company links: {link_count}")

        # Source runs
        result = await db.execute(text("""
            SELECT source_type, status, rows_fetched, rows_new, started_at
            FROM market_source_run
            WHERE source_type LIKE 'apollo_us_%'
            ORDER BY started_at DESC
            LIMIT 10
        """))
        runs = result.fetchall()
        if runs:
            print(f"\nRecent Apollo runs:")
            for src, status, fetched, new, started in runs:
                started_str = started.strftime("%Y-%m-%d %H:%M") if started else "?"
                print(f"  {started_str} | {src}: {status} | fetched={fetched}, new={new}")

    # Coverage
    print()
    await _print_coverage()


# ============================================================================
# CLI entry point
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="US Rep Finder pipeline: cluster, import, search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  cluster    K-means cluster US prospect facilities into regions
  import     Import MPS distributors (US, pharma/HPC/F&F)
  search     Apollo people search per cluster region
  status     Show current pipeline state
        """,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # cluster
    p_cluster = subparsers.add_parser("cluster", help="K-means cluster US facilities")
    p_cluster.add_argument("-k", type=int, default=6, help="Number of clusters (default 6)")
    p_cluster.set_defaults(func=cmd_cluster)

    # import
    p_import = subparsers.add_parser("import", help="Import MPS distributors")
    p_import.set_defaults(func=cmd_import)

    # search
    p_search = subparsers.add_parser("search", help="Apollo people search")
    p_search.set_defaults(func=cmd_search)

    # status
    p_status = subparsers.add_parser("status", help="Show pipeline state")
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    asyncio.run(args.func(args))


if __name__ == "__main__":
    main()
