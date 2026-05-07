"""
Unified Market Map adapter runner.

Usage:
    python3 scripts/market_run_adapter.py openfda              # Run single adapter
    python3 scripts/market_run_adapter.py openfda ema_article57 # Run multiple
    python3 scripts/market_run_adapter.py --all                 # Run all adapters
    python3 scripts/market_run_adapter.py --status              # Show run history
    python3 scripts/market_run_adapter.py --summary             # Show data summary

Requires:
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
    export PYTHONPATH=.
"""
import argparse
import asyncio
import sys
import time
from datetime import datetime, timezone

# Must import core models first to avoid circular imports
import app.core.models  # noqa: F401

from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# All available adapters in recommended run order
ADAPTER_ORDER = [
    "openfda",
    "ema_article57",
    "dailymed_spl",
    "pharmexcil",
    "pharmacompass",
    "ema_spor",
    "ifra",
    "fema_gras",
    "india_hpc",
    "japan_companies",
    "uk_companies",
    "china_companies",
    "korea_companies",
    "anvisa",
    # "fda_decrs",  # Disabled — URL broken
]

ADAPTER_MAP = {
    "openfda": ("app.modules.market.adapters.openfda", "OpenFDAAdapter"),
    "ema_article57": ("app.modules.market.adapters.ema_article57", "EMAArticle57Adapter"),
    "dailymed_spl": ("app.modules.market.adapters.dailymed_spl", "DailyMedSPLAdapter"),
    "pharmexcil": ("app.modules.market.adapters.pharmexcil", "PharmexcilAdapter"),
    "pharmacompass": ("app.modules.market.adapters.pharmacompass", "PharmaCompassAdapter"),
    "ema_spor": ("app.modules.market.adapters.ema_spor", "EMASPORAdapter"),
    "ifra": ("app.modules.market.adapters.ifra", "IFRAAdapter"),
    "fema_gras": ("app.modules.market.adapters.fema_gras", "FEMAGrasAdapter"),
    "india_hpc": ("app.modules.market.adapters.india_hpc", "IndiaHPCAdapter"),
    "japan_companies": ("app.modules.market.adapters.japan_companies", "JapanCompaniesAdapter"),
    "uk_companies": ("app.modules.market.adapters.uk_companies", "UKCompaniesAdapter"),
    "china_companies": ("app.modules.market.adapters.china_companies", "ChinaCompaniesAdapter"),
    "korea_companies": ("app.modules.market.adapters.korea_companies", "KoreaCompaniesAdapter"),
    "anvisa": ("app.modules.market.adapters.anvisa", "ANVISAAdapter"),
    "fda_decrs": ("app.modules.market.adapters.fda_decrs", "FDADecrsAdapter"),
}


def _load_adapter_class(source_type: str):
    """Dynamically import an adapter class."""
    module_path, class_name = ADAPTER_MAP[source_type]
    import importlib
    mod = importlib.import_module(module_path)
    return getattr(mod, class_name)


async def run_adapter(source_type: str):
    """Run a single adapter and print results."""
    print(f"\n{'='*60}")
    print(f"  Running: {source_type}")
    print(f"  Started: {datetime.now().strftime('%H:%M:%S')}")
    print(f"{'='*60}")

    adapter_cls = _load_adapter_class(source_type)
    start = time.monotonic()

    async with session_factory() as db:
        adapter = adapter_cls(db)
        try:
            run = await adapter.execute()
            elapsed = time.monotonic() - start
            print(f"  Status:  {run.status}")
            print(f"  Fetched: {run.rows_fetched}")
            print(f"  New:     {run.rows_new}")
            print(f"  Updated: {run.rows_updated}")
            print(f"  Time:    {elapsed:.1f}s")
            if run.error_message:
                print(f"  Error:   {run.error_message[:200]}")
            return True
        except Exception as e:
            elapsed = time.monotonic() - start
            print(f"  FAILED:  {type(e).__name__}: {e}")
            print(f"  Time:    {elapsed:.1f}s")
            return False


async def show_status():
    """Show run history for all adapters."""
    async with session_factory() as db:
        result = await db.execute(text("""
            SELECT source_type, status, rows_fetched, rows_new, rows_updated,
                   ROUND(EXTRACT(EPOCH FROM (completed_at - started_at)))::int as seconds,
                   started_at, LEFT(error_message, 80) as error
            FROM market_source_run
            ORDER BY started_at DESC
            LIMIT 30
        """))
        rows = result.fetchall()

        print(f"\n{'Source':<20} {'Status':<12} {'Fetched':>8} {'New':>6} {'Updated':>8} {'Time':>6} {'Started':<20} {'Error'}")
        print("-" * 110)
        for r in rows:
            started = r[6].strftime('%Y-%m-%d %H:%M') if r[6] else '?'
            duration = f"{r[5]}s" if r[5] is not None else '?'
            error = r[7] or ''
            print(f"{r[0]:<20} {r[1]:<12} {r[2]:>8} {r[3]:>6} {r[4]:>8} {duration:>6} {started:<20} {error[:30]}")


async def show_summary():
    """Show data summary."""
    async with session_factory() as db:
        queries = [
            ("Companies", "SELECT COUNT(*) FROM market_company"),
            ("Prospects", "SELECT COUNT(*) FROM market_company WHERE relationship_type='prospect'"),
            ("Competitors", "SELECT COUNT(*) FROM market_company WHERE relationship_type='competitor'"),
            ("Sites", "SELECT COUNT(*) FROM market_facility"),
            ("Sites w/ city", "SELECT COUNT(*) FROM market_facility WHERE city IS NOT NULL AND city != ''"),
            ("Chemistry edges", "SELECT COUNT(*) FROM market_chemistry_edge"),
            ("Confirmed edges", "SELECT COUNT(*) FROM market_chemistry_edge WHERE confidence='confirmed'"),
            ("Licenses", "SELECT COUNT(*) FROM market_license"),
            ("Countries", "SELECT COUNT(DISTINCT country) FROM market_company WHERE country IS NOT NULL"),
        ]
        print(f"\n{'Metric':<20} {'Value':>10}")
        print("-" * 32)
        for label, sql in queries:
            result = await db.execute(text(sql))
            val = result.scalar()
            print(f"{label:<20} {val:>10,}")

        # Country breakdown
        result = await db.execute(text("""
            SELECT c.country, COUNT(DISTINCT c.id) as cos, COUNT(DISTINCT e.id) as edges
            FROM market_company c
            LEFT JOIN market_facility f ON f.company_id = c.id
            LEFT JOIN market_chemistry_edge e ON e.facility_id = f.id
            WHERE c.relationship_type = 'prospect'
            GROUP BY c.country ORDER BY cos DESC LIMIT 15
        """))
        print(f"\n{'Country':<10} {'Prospects':>10} {'Edges':>10}")
        print("-" * 32)
        for r in result.fetchall():
            country = r[0] or '(null)'
            print(f"{country:<10} {r[1]:>10,} {r[2]:>10,}")


def main():
    parser = argparse.ArgumentParser(description="Market Map adapter runner")
    parser.add_argument("adapters", nargs="*", help="Adapter names to run")
    parser.add_argument("--all", action="store_true", help="Run all adapters in order")
    parser.add_argument("--status", action="store_true", help="Show run history")
    parser.add_argument("--summary", action="store_true", help="Show data summary")
    args = parser.parse_args()

    if args.status:
        asyncio.run(show_status())
        return

    if args.summary:
        asyncio.run(show_summary())
        return

    adapters_to_run = ADAPTER_ORDER if args.all else args.adapters

    if not adapters_to_run:
        print("Usage: python3 scripts/market_run_adapter.py <adapter_name> [adapter_name ...]")
        print("       python3 scripts/market_run_adapter.py --all")
        print("       python3 scripts/market_run_adapter.py --status")
        print("       python3 scripts/market_run_adapter.py --summary")
        print(f"\nAvailable adapters: {', '.join(ADAPTER_ORDER)}")
        return

    # Validate adapter names
    for name in adapters_to_run:
        if name not in ADAPTER_MAP:
            print(f"Unknown adapter: {name}")
            print(f"Available: {', '.join(ADAPTER_ORDER)}")
            sys.exit(1)

    async def run_all():
        success = 0
        failed = 0
        for name in adapters_to_run:
            ok = await run_adapter(name)
            if ok:
                success += 1
            else:
                failed += 1
        print(f"\n{'='*60}")
        print(f"  Done. {success} succeeded, {failed} failed.")
        print(f"{'='*60}")

    asyncio.run(run_all())


if __name__ == "__main__":
    main()
