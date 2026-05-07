"""
Batch geocode rep candidates by unique city+state using Nominatim.

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
    python3 scripts/market_geocode_reps.py
    python3 scripts/market_geocode_reps.py --status
"""

import argparse
import asyncio
import json
import logging
import time

import httpx

import app.core.models  # noqa: F401

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger(__name__)

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "ARECHS-MarketMap/1.0 (admin@rmc.in)"}

# US state abbreviation to full name for better Nominatim results
STATE_ABBREVS = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
}


async def geocode_location(client: httpx.AsyncClient, city: str, state: str) -> tuple[float, float] | None:
    """Geocode a city+state to lat/lng using Nominatim structured query."""
    state_full = STATE_ABBREVS.get(state.strip().upper(), state) if len(state.strip()) <= 2 else state

    params = {
        "city": city,
        "state": state_full,
        "countrycodes": "us",
        "format": "json",
        "limit": 1,
    }

    try:
        resp = await client.get(NOMINATIM_URL, params=params, headers=HEADERS)
        if resp.status_code != 200:
            return None
        results = resp.json()
        if results:
            return float(results[0]["lat"]), float(results[0]["lon"])
    except Exception as e:
        logger.warning("Geocode error for %s, %s: %s", city, state, e)
    return None


async def cmd_run(args):
    async with sf() as db:
        # Get unique city+state combos
        rows = (await db.execute(text("""
            SELECT DISTINCT city, state_province
            FROM market_rep_candidate
            WHERE company_domain IS NOT NULL
            AND city IS NOT NULL AND city != ''
            AND latitude IS NULL
            AND country = 'USA'
        """))).fetchall()

    locations = [(r[0], r[1] or "") for r in rows]
    logger.info("Unique locations to geocode: %d", len(locations))

    # Geocode each unique location
    cache = {}
    failed = 0

    async with httpx.AsyncClient(timeout=10.0) as client:
        for i, (city, state) in enumerate(locations):
            key = f"{city}|{state}"

            await asyncio.sleep(1.05)  # Nominatim: 1 req/sec

            result = await geocode_location(client, city, state)
            if result:
                cache[key] = result
            else:
                failed += 1

            if (i + 1) % 100 == 0:
                logger.info("Progress: %d/%d geocoded, %d failed", i + 1 - failed, i + 1, failed)

    logger.info("Geocoded: %d / %d (failed: %d)", len(cache), len(locations), failed)

    # Apply to DB
    updated = 0
    async with sf() as db:
        for key, (lat, lng) in cache.items():
            city, state = key.split("|", 1)
            result = await db.execute(text("""
                UPDATE market_rep_candidate
                SET latitude = :lat, longitude = :lng
                WHERE city = :city AND COALESCE(state_province, '') = :state
                AND latitude IS NULL AND company_domain IS NOT NULL
            """), {"lat": lat, "lng": lng, "city": city, "state": state})
            updated += result.rowcount
        await db.commit()

    print(f"\n=== GEOCODE COMPLETE ===")
    print(f"  Unique locations: {len(locations)}")
    print(f"  Geocoded: {len(cache)}")
    print(f"  Failed: {failed}")
    print(f"  Reps updated: {updated}")


async def cmd_status(args):
    async with sf() as db:
        row = (await db.execute(text("""
            SELECT
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE latitude IS NOT NULL) as geocoded,
                COUNT(*) FILTER (WHERE city IS NOT NULL AND latitude IS NULL) as pending,
                COUNT(*) FILTER (WHERE city IS NULL) as no_city
            FROM market_rep_candidate WHERE company_domain IS NOT NULL
        """))).fetchone()

    print(f"Total reps: {row[0]}")
    print(f"Geocoded:   {row[1]}")
    print(f"Pending:    {row[2]} (have city, no lat/lng)")
    print(f"No city:    {row[3]}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()

    if args.status:
        asyncio.run(cmd_status(args))
    else:
        asyncio.run(cmd_run(args))


if __name__ == "__main__":
    main()
