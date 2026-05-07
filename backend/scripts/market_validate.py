"""
Market Map data validation.

Cross-references ARECHS market data against known-good sources:
1. MPS RA/SP tracker (873 companies, 2,197 sites with geocoding)
2. Internal consistency checks
3. Coverage gap analysis

Usage:
    python3 scripts/market_validate.py              # Full validation
    python3 scripts/market_validate.py --mps        # MPS cross-reference only
    python3 scripts/market_validate.py --gaps       # Coverage gaps only
    python3 scripts/market_validate.py --quality    # Data quality checks only

Requires:
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
    export PYTHONPATH=.
"""
import argparse
import asyncio
import csv
import os
from pathlib import Path

import app.core.models  # noqa: F401

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

MPS_CSV = Path(__file__).parent.parent.parent / "_other_projects" / "MPS Commercial" / "scripts" / "ra_sp_tracker" / "data" / "out" / "establishments_global.csv"


async def validate_mps_crossref():
    """Cross-reference against MPS RA/SP tracker data."""
    print("\n=== MPS RA/SP TRACKER CROSS-REFERENCE ===\n")

    if not MPS_CSV.exists():
        print(f"  MPS CSV not found at: {MPS_CSV}")
        print("  Skipping cross-reference.")
        return

    # Load MPS canonicals
    mps_companies = {}
    with open(MPS_CSV) as f:
        reader = csv.DictReader(f)
        for row in reader:
            canonical = (row.get("canonical") or "").strip().strip('"')
            if canonical:
                country = (row.get("country_iso") or row.get("country") or "").strip().strip('"')
                city = (row.get("city") or "").strip().strip('"')
                chemistries = (row.get("chemistries") or "").strip().strip('"')
                website = (row.get("website") or "").strip().strip('"')
                if canonical.upper() not in mps_companies:
                    mps_companies[canonical.upper()] = {
                        "name": canonical,
                        "country": country,
                        "cities": set(),
                        "chemistries": chemistries,
                        "website": website,
                    }
                if city:
                    mps_companies[canonical.upper()]["cities"].add(city)

    print(f"  MPS companies loaded: {len(mps_companies)}")

    # Load ARECHS companies
    async with sf() as db:
        result = await db.execute(text("""
            SELECT UPPER(name) as name_upper, name, country,
                   (SELECT COUNT(*) FROM market_facility f WHERE f.company_id = c.id) as sites,
                   (SELECT COUNT(*) FROM market_chemistry_edge e
                    JOIN market_facility f2 ON f2.id = e.facility_id
                    WHERE f2.company_id = c.id) as edges
            FROM market_company c
            WHERE relationship_type = 'prospect'
        """))
        arechs = {}
        for row in result.fetchall():
            arechs[row[0]] = {
                "name": row[1],
                "country": row[2],
                "sites": row[3],
                "edges": row[4],
            }

    print(f"  ARECHS prospects loaded: {len(arechs)}")

    # Compare
    mps_set = set(mps_companies.keys())
    arechs_set = set(arechs.keys())

    both = mps_set & arechs_set
    mps_only = mps_set - arechs_set
    arechs_only = arechs_set - mps_set

    print(f"\n  Overlap:      {len(both)} companies in BOTH")
    print(f"  MPS only:     {len(mps_only)} in MPS but MISSING from ARECHS")
    print(f"  ARECHS only:  {len(arechs_only)} in ARECHS but not in MPS")
    print(f"  Match rate:   {len(both)/len(mps_set)*100:.1f}% of MPS covered")

    # Show some MPS-only companies (what we're missing)
    if mps_only:
        print(f"\n  Top MPS-only companies (missing from ARECHS):")
        for name_upper in sorted(mps_only)[:20]:
            mps = mps_companies[name_upper]
            cities = ", ".join(sorted(mps["cities"])[:3])
            print(f"    {mps['name']:<40} | {mps['country']:<5} | cities: {cities}")

    # Check data quality for matched companies
    print(f"\n  Data quality for matched companies:")
    matched_with_edges = sum(1 for k in both if arechs[k]["edges"] > 0)
    matched_with_sites = sum(1 for k in both if arechs[k]["sites"] > 1)
    print(f"    With chemistry edges: {matched_with_edges}/{len(both)} ({matched_with_edges/max(len(both),1)*100:.0f}%)")
    print(f"    With >1 sites:        {matched_with_sites}/{len(both)} ({matched_with_sites/max(len(both),1)*100:.0f}%)")


async def validate_quality():
    """Internal data quality checks."""
    print("\n=== DATA QUALITY CHECKS ===\n")

    async with sf() as db:
        checks = [
            ("Duplicate company names",
             "SELECT COUNT(*) FROM (SELECT name FROM market_company GROUP BY name HAVING COUNT(*) > 1) x"),
            ("Companies with NULL country",
             "SELECT COUNT(*) FROM market_company WHERE country IS NULL"),
            ("Companies with empty name",
             "SELECT COUNT(*) FROM market_company WHERE name IS NULL OR TRIM(name) = ''"),
            ("Facilities with no company",
             "SELECT COUNT(*) FROM market_facility f WHERE NOT EXISTS (SELECT 1 FROM market_company c WHERE c.id = f.company_id)"),
            ("Chemistry edges with no facility",
             "SELECT COUNT(*) FROM market_chemistry_edge e WHERE NOT EXISTS (SELECT 1 FROM market_facility f WHERE f.id = e.facility_id)"),
            ("Companies with no facilities",
             "SELECT COUNT(*) FROM market_company c WHERE NOT EXISTS (SELECT 1 FROM market_facility f WHERE f.company_id = c.id)"),
            ("Prospects with no chemistry edges",
             """SELECT COUNT(*) FROM market_company c
                WHERE c.relationship_type = 'prospect'
                AND NOT EXISTS (
                    SELECT 1 FROM market_facility f
                    JOIN market_chemistry_edge e ON e.facility_id = f.id
                    WHERE f.company_id = c.id
                )"""),
            ("Sites with city data",
             "SELECT COUNT(*) FROM market_facility WHERE city IS NOT NULL AND city != ''"),
            ("Sites without city data",
             "SELECT COUNT(*) FROM market_facility WHERE city IS NULL OR city = ''"),
        ]

        for label, sql in checks:
            result = await db.execute(text(sql))
            val = result.scalar()
            status = "OK" if val == 0 else ("WARN" if val < 100 else "CHECK")
            if "with city" in label.lower() or "sites" == label.lower():
                status = "INFO"
            print(f"  [{status:5}] {label}: {val:,}")


async def validate_gaps():
    """Coverage gap analysis."""
    print("\n=== COVERAGE GAP ANALYSIS ===\n")

    async with sf() as db:
        # Chemistry families without edges
        result = await db.execute(text("""
            SELECT f.name,
                   (SELECT COUNT(*) FROM market_chemistry_edge e WHERE e.family_id = f.id) as edges
            FROM market_chemistry_family f
            ORDER BY edges ASC
        """))
        print("  Chemistry families (by edge count):")
        for row in result.fetchall():
            bar = "#" * min(int(row[1] / 100), 50)
            print(f"    {row[0]:<25} {row[1]:>6} edges  {bar}")

        # Countries with low prospect coverage
        result = await db.execute(text("""
            SELECT country, COUNT(*) as cos
            FROM market_company
            WHERE relationship_type = 'prospect' AND country IS NOT NULL
            GROUP BY country ORDER BY cos ASC
            LIMIT 15
        """))
        print(f"\n  Countries with fewest prospects:")
        for row in result.fetchall():
            print(f"    {row[0]:<5} {row[1]:>5} prospects")

        # BU coverage
        result = await db.execute(text("""
            SELECT
              CASE WHEN verticals::text LIKE '%hpc%' THEN 'has_hpc' ELSE 'no_hpc' END,
              CASE WHEN verticals::text LIKE '%ff%' THEN 'has_ff' ELSE 'no_ff' END,
              COUNT(*)
            FROM market_company WHERE relationship_type = 'prospect'
            GROUP BY 1, 2 ORDER BY 3 DESC
        """))
        print(f"\n  BU coverage (prospects only):")
        for row in result.fetchall():
            print(f"    {row[0]:<10} {row[1]:<10} {row[2]:>6} companies")


async def run_all():
    await validate_quality()
    await validate_mps_crossref()
    await validate_gaps()


def main():
    parser = argparse.ArgumentParser(description="Market Map data validation")
    parser.add_argument("--mps", action="store_true", help="MPS cross-reference only")
    parser.add_argument("--gaps", action="store_true", help="Coverage gaps only")
    parser.add_argument("--quality", action="store_true", help="Quality checks only")
    args = parser.parse_args()

    if args.mps:
        asyncio.run(validate_mps_crossref())
    elif args.gaps:
        asyncio.run(validate_gaps())
    elif args.quality:
        asyncio.run(validate_quality())
    else:
        asyncio.run(run_all())


if __name__ == "__main__":
    main()
