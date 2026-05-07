"""
Market Map Pipeline -- single entry point for all market data operations.

Workflow:
  1. adapt        Run source adapters to discover companies (OpenFDA, EMA, etc.)
  2. domains      Backfill company websites via Apollo org search + Serper Google search
  3. sites        Enrich facility locations via Serper + Gemini Flash Lite
  4. cluster      K-means cluster US facilities into geographic regions
  5. distributors Import MPS distributor list (US, pharma/HPC/F&F)
  6. reps         Apollo people search for sales/procurement contacts
  7. export       Export structured data for Apify enrichment actor
  8. status       Show pipeline state across all stages

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs

    python3 scripts/market_pipeline.py status
    python3 scripts/market_pipeline.py domains --source apollo --limit 5
    python3 scripts/market_pipeline.py domains --source serper --limit 5
    python3 scripts/market_pipeline.py domains --source both
    python3 scripts/market_pipeline.py export --format csv --out /tmp/apify_input
    python3 scripts/market_pipeline.py export --format json --out /tmp/apify_input

Required env vars:
    DATABASE_URL                 Postgres connection string
    APOLLO_ORG_SEARCH_KEY        Apollo org search API key (free)
    APOLLO_PEOPLE_SEARCH_KEY     Apollo people search API key (free)
    SERPER_API_KEY               Serper Google Search API key (2500 free queries)
"""

import argparse
import asyncio
import csv
import json
import logging
import os
import sys
from pathlib import Path

import app.core.models  # noqa: F401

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
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

SCRIPTS_DIR = Path(__file__).parent


# ============================================================================
# STATUS
# ============================================================================

async def cmd_status(args: argparse.Namespace) -> None:
    """Show pipeline state across all stages."""
    async with sf() as db:
        rows = (await db.execute(text("""
            SELECT 'companies_total' as k, COUNT(*)::text as v FROM market_company WHERE country='USA' AND relationship_type='prospect'
            UNION ALL SELECT 'companies_with_domain', COUNT(*)::text FROM market_company WHERE country='USA' AND relationship_type='prospect' AND website IS NOT NULL AND website != ''
            UNION ALL SELECT 'companies_no_domain', COUNT(*)::text FROM market_company WHERE country='USA' AND relationship_type='prospect' AND (website IS NULL OR website = '')
            UNION ALL SELECT 'distributors', COUNT(*)::text FROM market_company WHERE country='USA' AND company_type='distributor'
            UNION ALL SELECT 'facilities_total', COUNT(*)::text FROM market_facility f JOIN market_company c ON f.company_id=c.id WHERE c.country='USA' AND c.relationship_type='prospect'
            UNION ALL SELECT 'facilities_geocoded', COUNT(*)::text FROM market_facility f JOIN market_company c ON f.company_id=c.id WHERE c.country='USA' AND c.relationship_type='prospect' AND f.latitude IS NOT NULL
            UNION ALL SELECT 'chem_edges', COUNT(*)::text FROM market_chemistry_edge e JOIN market_facility f ON e.facility_id=f.id JOIN market_company c ON f.company_id=c.id WHERE c.country='USA' AND c.relationship_type='prospect'
            UNION ALL SELECT 'reps_total', COUNT(*)::text FROM market_rep_candidate
            UNION ALL SELECT 'reps_with_domain', COUNT(*)::text FROM market_rep_candidate WHERE company_domain IS NOT NULL AND company_domain != ''
            UNION ALL SELECT 'rep_links', COUNT(*)::text FROM market_rep_company_link
        """))).fetchall()

        stats = {r[0]: int(r[1]) for r in rows}

        # Vertical breakdown
        vert_rows = (await db.execute(text("""
            SELECT v.vertical, COUNT(*) as cnt
            FROM market_company c, jsonb_array_elements_text(c.verticals) AS v(vertical)
            WHERE c.country='USA' AND c.relationship_type='prospect'
            GROUP BY 1 ORDER BY 2 DESC
        """))).fetchall()

    print("\n=== MARKET MAP PIPELINE STATUS ===\n")
    print("US Prospect Companies:")
    print(f"  Total:          {stats.get('companies_total', 0):,}")
    print(f"  With domain:    {stats.get('companies_with_domain', 0):,}")
    print(f"  Without domain: {stats.get('companies_no_domain', 0):,}")
    print(f"  Distributors:   {stats.get('distributors', 0):,}")
    print()
    print("Facilities:")
    print(f"  Total:          {stats.get('facilities_total', 0):,}")
    print(f"  Geocoded:       {stats.get('facilities_geocoded', 0):,}")
    print()
    print("Chemistry Edges:  {:,}".format(stats.get('chem_edges', 0)))
    print()
    print("Reps:")
    print(f"  Total:          {stats.get('reps_total', 0):,}")
    print(f"  With domain:    {stats.get('reps_with_domain', 0):,}")
    print(f"  Company links:  {stats.get('rep_links', 0):,}")
    print()
    print("By Vertical:")
    for row in vert_rows:
        label = {"pharma": "Pharma", "hpc": "HPC", "ff": "F&F"}.get(row[0], row[0])
        print(f"  {label:10s} {row[1]:,}")


# ============================================================================
# DOMAINS (Apollo + Serper)
# ============================================================================

async def cmd_domains(args: argparse.Namespace) -> None:
    """Backfill company websites using Apollo and/or Serper."""
    source = args.source
    limit = args.limit
    resume = args.resume

    if source in ("apollo", "both"):
        key = os.environ.get("APOLLO_ORG_SEARCH_KEY") or settings.APOLLO_ORG_SEARCH_KEY
        if not key:
            logger.error("APOLLO_ORG_SEARCH_KEY not set. Skipping Apollo.")
        else:
            logger.info("--- Running Apollo domain backfill ---")
            cmd = [sys.executable, str(SCRIPTS_DIR / "market_apollo_domains.py")]
            if limit:
                cmd += ["--limit", str(limit)]
            if resume:
                cmd += ["--resume"]
            env = {**os.environ, "PYTHONPATH": ".", "APOLLO_ORG_SEARCH_KEY": key}
            proc = await asyncio.create_subprocess_exec(*cmd, env=env)
            await proc.wait()

    if source in ("serper", "both"):
        key = os.environ.get("SERPER_API_KEY", "")
        if not key:
            logger.error("SERPER_API_KEY not set. Skipping Serper.")
        else:
            logger.info("--- Running Serper domain backfill ---")
            cmd = [sys.executable, str(SCRIPTS_DIR / "market_serper_domains.py")]
            if limit:
                cmd += ["--limit", str(limit)]
            if resume:
                cmd += ["--resume"]
            env = {**os.environ, "PYTHONPATH": ".", "SERPER_API_KEY": key}
            proc = await asyncio.create_subprocess_exec(*cmd, env=env)
            await proc.wait()


# ============================================================================
# EXPORT (structured data for Apify)
# ============================================================================

async def cmd_export(args: argparse.Namespace) -> None:
    """Export structured data for Apify leads-finder actor.

    Produces three files:
      1. companies.{csv|json}  -- company name, domain, vertical, tier, state
      2. facilities.{csv|json} -- facility with company domain, lat/lng, city/state
      3. titles.json           -- role title keywords per vertical + seniority filters
    """
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    fmt = args.format

    async with sf() as db:
        # --- Companies with domains ---
        company_rows = (await db.execute(text("""
            SELECT
                c.id, c.name, c.website, c.verticals, c.tier, c.company_type,
                c.country, c.employee_count_range, c.revenue_range,
                c.linkedin_url, c.is_existing_customer,
                COUNT(DISTINCT f.id) as facility_count,
                COUNT(DISTINCT e.id) as edge_count
            FROM market_company c
            LEFT JOIN market_facility f ON f.company_id = c.id
            LEFT JOIN market_chemistry_edge e ON e.facility_id = f.id
            WHERE c.country = 'USA' AND c.relationship_type = 'prospect'
              AND c.website IS NOT NULL AND c.website != ''
            GROUP BY c.id
            ORDER BY c.name
        """))).fetchall()

        # --- Facilities with geocodes ---
        facility_rows = (await db.execute(text("""
            SELECT
                f.id, f.name as facility_name, f.city, f.state_province, f.country,
                f.latitude, f.longitude, f.facility_type, f.gmp_status,
                c.id as company_id, c.name as company_name, c.website as company_domain,
                c.verticals, c.tier
            FROM market_facility f
            JOIN market_company c ON f.company_id = c.id
            WHERE c.country = 'USA' AND c.relationship_type = 'prospect'
              AND f.latitude IS NOT NULL AND f.longitude IS NOT NULL
            ORDER BY c.name, f.name
        """))).fetchall()

    # --- Title keywords (data-driven from Apollo people search) ---
    # Root keywords only — no seniority suffix. Apify does fuzzy matching,
    # so "procurement" catches Director, VP, Manager, Lead, etc.
    # Derived from 2,113 Apollo results: 14 keywords = 100% coverage.
    titles_data = {
        "description": "Root title keywords for Apify leads-finder actor. No seniority suffix — Apify fuzzy matches all levels.",
        "distributor_keywords": [
            "account",              # 488 people, 50 companies
            "sales",                # 397 people, 51 companies
            "business development", # 374 people, 64 companies
            "distribution",         # 166 people, 25 companies
            "territory",            # 129 people, 16 companies
            "commercial",           #  67 people, 27 companies
            "channel",              #  39 people, 11 companies
        ],
        "manufacturer_keywords": [
            "supply chain",         # 406 people, 18 companies
            "procurement",          # 201 people, 12 companies
            "materials",            #  94 people, 12 companies
            "sourcing",             #  76 people, 10 companies
            "purchasing",           #  41 people, 13 companies
            "buyer",                #  21 people,  7 companies
            "supply",               #  11 people,  6 companies (catches "Supply Manager" without "chain")
        ],
    }

    # --- Write files ---
    if fmt == "csv":
        # Companies CSV
        cpath = out_dir / "companies.csv"
        with open(cpath, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "name", "domain", "verticals", "tier", "company_type",
                         "country", "employees", "revenue", "linkedin_url",
                         "is_customer", "facility_count", "edge_count"])
            for r in company_rows:
                verticals = r[3] if r[3] else []
                w.writerow([
                    str(r[0]), r[1], r[2], "|".join(verticals) if verticals else "",
                    r[4], r[5], r[6], r[7] or "", r[8] or "", r[9] or "",
                    r[10], r[11], r[12],
                ])
        logger.info("Wrote %d companies to %s", len(company_rows), cpath)

        # Facilities CSV
        fpath = out_dir / "facilities.csv"
        with open(fpath, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "facility_name", "city", "state", "country",
                         "latitude", "longitude", "facility_type", "gmp_status",
                         "company_id", "company_name", "company_domain", "verticals", "tier"])
            for r in facility_rows:
                verticals = r[12] if r[12] else []
                w.writerow([
                    str(r[0]), r[1], r[2] or "", r[3] or "", r[4],
                    float(r[5]) if r[5] else "", float(r[6]) if r[6] else "",
                    r[7], r[8] or "",
                    str(r[9]), r[10], r[11] or "", "|".join(verticals) if verticals else "", r[13],
                ])
        logger.info("Wrote %d facilities to %s", len(facility_rows), fpath)

    elif fmt == "json":
        # Companies JSON
        cpath = out_dir / "companies.json"
        companies_out = []
        for r in company_rows:
            companies_out.append({
                "id": str(r[0]), "name": r[1], "domain": r[2],
                "verticals": r[3] or [], "tier": r[4], "company_type": r[5],
                "country": r[6], "employees": r[7], "revenue": r[8],
                "linkedin_url": r[9], "is_customer": r[10],
                "facility_count": r[11], "edge_count": r[12],
            })
        with open(cpath, "w") as f:
            json.dump(companies_out, f, indent=2)
        logger.info("Wrote %d companies to %s", len(companies_out), cpath)

        # Facilities JSON
        fpath = out_dir / "facilities.json"
        facilities_out = []
        for r in facility_rows:
            facilities_out.append({
                "id": str(r[0]), "facility_name": r[1],
                "city": r[2], "state": r[3], "country": r[4],
                "latitude": float(r[5]) if r[5] else None,
                "longitude": float(r[6]) if r[6] else None,
                "facility_type": r[7], "gmp_status": r[8],
                "company_id": str(r[9]), "company_name": r[10],
                "company_domain": r[11], "verticals": r[12] or [], "tier": r[13],
            })
        with open(fpath, "w") as f:
            json.dump(facilities_out, f, indent=2)
        logger.info("Wrote %d facilities to %s", len(facilities_out), fpath)

    # --- Apify input JSONs: manufacturers, distributors, competitors ---
    def _make_company_list(rows):
        return [
            {"name": r[0], "domain": r[1], "verticals": r[2] or [],
             "tier": r[3], "employees": r[4], "linkedin_url": r[5]}
            for r in rows
        ]

    async with sf() as db:
        mfr_rows = (await db.execute(text("""
            SELECT c.name, c.website, c.verticals, c.tier, c.employee_count_range, c.linkedin_url
            FROM market_company c
            WHERE c.country = 'USA' AND c.relationship_type = 'prospect'
              AND c.company_type IN ('manufacturer', 'brand_owner')
              AND c.website IS NOT NULL AND c.website != ''
            ORDER BY c.name
        """))).fetchall()

        dist_rows = (await db.execute(text("""
            SELECT c.name, c.website, c.verticals, c.tier, c.employee_count_range, c.linkedin_url
            FROM market_company c
            WHERE c.country = 'USA' AND c.company_type = 'distributor'
              AND c.website IS NOT NULL AND c.website != ''
            ORDER BY c.name
        """))).fetchall()

        comp_rows = (await db.execute(text("""
            SELECT c.name, c.website, c.verticals, c.tier, c.employee_count_range, c.linkedin_url
            FROM market_company c
            WHERE c.country = 'USA' AND c.relationship_type = 'competitor'
              AND c.website IS NOT NULL AND c.website != ''
            ORDER BY c.name
        """))).fetchall()

    # Manufacturers JSON
    mfr_out = {
        "description": "US prospect manufacturers/brand owners — search for procurement/supply chain people",
        "title_keywords": titles_data["manufacturer_keywords"],
        "companies": _make_company_list(mfr_rows),
        "domains": sorted(set(r[1] for r in mfr_rows if r[1])),
    }
    with open(out_dir / "manufacturers.json", "w") as f:
        json.dump(mfr_out, f, indent=2)
    logger.info("Wrote %d manufacturers (%d domains)", len(mfr_out["companies"]), len(mfr_out["domains"]))

    # Distributors JSON
    dist_out = {
        "description": "US distributors — search for sales/BD people",
        "title_keywords": titles_data["distributor_keywords"],
        "companies": _make_company_list(dist_rows),
        "domains": sorted(set(r[1] for r in dist_rows if r[1])),
    }
    with open(out_dir / "distributors.json", "w") as f:
        json.dump(dist_out, f, indent=2)
    logger.info("Wrote %d distributors (%d domains)", len(dist_out["companies"]), len(dist_out["domains"]))

    # Competitors JSON — same title keywords as distributors (find their sales people)
    comp_out = {
        "description": "US competitors — companies manufacturing same/similar chemicals as SCPL (pharma/HPC/F&F)",
        "title_keywords": titles_data["distributor_keywords"],
        "companies": _make_company_list(comp_rows),
        "domains": sorted(set(r[1] for r in comp_rows if r[1])),
    }
    with open(out_dir / "competitors.json", "w") as f:
        json.dump(comp_out, f, indent=2)
    logger.info("Wrote %d competitors (%d domains)", len(comp_out["companies"]), len(comp_out["domains"]))

    # Titles reference
    with open(out_dir / "titles.json", "w") as f:
        json.dump(titles_data, f, indent=2)

    print(f"\n=== EXPORT COMPLETE ({out_dir}) ===")
    print(f"  manufacturers.json: {len(mfr_out['companies']):,} companies, {len(mfr_out['domains']):,} domains")
    print(f"  distributors.json:  {len(dist_out['companies']):,} companies, {len(dist_out['domains']):,} domains")
    print(f"  competitors.json:   {len(comp_out['companies']):,} companies, {len(comp_out['domains']):,} domains")
    print(f"  companies.{fmt}:    {len(company_rows):,} all companies")
    print(f"  facilities.{fmt}:   {len(facility_rows):,} geocoded facilities")


# ============================================================================
# DELEGATE COMMANDS (wrap existing scripts)
# ============================================================================

async def cmd_adapt(args: argparse.Namespace) -> None:
    """Run source adapters to discover companies."""
    cmd = [sys.executable, str(SCRIPTS_DIR / "market_run_adapter.py")]
    if args.adapter:
        cmd.append(args.adapter)
    else:
        cmd.append("--all")
    if hasattr(args, "status") and args.adapter_status:
        cmd.append("--status")
    proc = await asyncio.create_subprocess_exec(*cmd, env={**os.environ, "PYTHONPATH": "."})
    await proc.wait()


async def cmd_cluster(args: argparse.Namespace) -> None:
    """Run K-means clustering on US facilities."""
    cmd = [sys.executable, str(SCRIPTS_DIR / "market_us_reps.py"), "cluster"]
    proc = await asyncio.create_subprocess_exec(*cmd, env={**os.environ, "PYTHONPATH": "."})
    await proc.wait()


async def cmd_distributors(args: argparse.Namespace) -> None:
    """Import MPS distributors."""
    cmd = [sys.executable, str(SCRIPTS_DIR / "import_us_distributors.py")]
    proc = await asyncio.create_subprocess_exec(*cmd, env={**os.environ, "PYTHONPATH": "."})
    await proc.wait()


async def cmd_reps(args: argparse.Namespace) -> None:
    """Run Apollo people search for reps."""
    cmd = [sys.executable, str(SCRIPTS_DIR / "market_us_reps.py"), "search"]
    proc = await asyncio.create_subprocess_exec(*cmd, env={**os.environ, "PYTHONPATH": "."})
    await proc.wait()


# ============================================================================
# CLI
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Market Map Pipeline -- unified entry point",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Typical workflow:
  1. python3 scripts/market_pipeline.py adapt              # Discover companies from regulators
  2. python3 scripts/market_pipeline.py domains --source both  # Backfill websites
  3. python3 scripts/market_pipeline.py cluster             # Cluster US regions
  4. python3 scripts/market_pipeline.py distributors        # Import MPS distributors
  5. python3 scripts/market_pipeline.py reps                # Apollo people search
  6. python3 scripts/market_pipeline.py export --out /tmp/apify_input  # Export for Apify
  7. python3 scripts/market_pipeline.py status              # Check state
        """,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # status
    sub.add_parser("status", help="Show pipeline state")

    # adapt
    p_adapt = sub.add_parser("adapt", help="Run source adapters")
    p_adapt.add_argument("adapter", nargs="?", help="Specific adapter name (default: --all)")
    p_adapt.add_argument("--adapter-status", action="store_true", help="Show adapter status")

    # domains
    p_dom = sub.add_parser("domains", help="Backfill company websites")
    p_dom.add_argument("--source", choices=["apollo", "serper", "both"], default="both",
                       help="Which source to use (default: both)")
    p_dom.add_argument("--limit", type=int, help="Process only N companies")
    p_dom.add_argument("--resume", action="store_true", help="Resume from saved progress")

    # cluster
    sub.add_parser("cluster", help="K-means cluster US facilities into regions")

    # distributors
    sub.add_parser("distributors", help="Import MPS distributor list")

    # reps
    sub.add_parser("reps", help="Apollo people search for sales/procurement contacts")

    # export
    p_exp = sub.add_parser("export", help="Export structured data for Apify")
    p_exp.add_argument("--format", choices=["csv", "json"], default="csv",
                       help="Output format (default: csv)")
    p_exp.add_argument("--out", default="./export/apify_input",
                       help="Output directory (default: ./export/apify_input)")

    args = parser.parse_args()
    handler = {
        "status": cmd_status,
        "adapt": cmd_adapt,
        "domains": cmd_domains,
        "cluster": cmd_cluster,
        "distributors": cmd_distributors,
        "reps": cmd_reps,
        "export": cmd_export,
    }[args.command]

    asyncio.run(handler(args))


if __name__ == "__main__":
    main()
