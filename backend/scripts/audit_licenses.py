"""
License coverage audit -- answers "why are licenses missing for most data sources?".

Per data-source adapter, counts:
  - facilities the adapter touched
  - facilities with at least one MarketLicense row from that adapter
  - regulatory URLs that should have produced a license but didn't

Usage:
    cd backend
    PYTHONPATH=. python3 scripts/audit_licenses.py
"""
import asyncio
import logging

import app.core.models  # noqa

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger(__name__)

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

ADAPTERS = [
    "anvisa", "dailymed_spl", "ema_article57", "ema_spor", "fda_decrs",
    "fema_gras", "ifra", "openfda", "pharmacompass", "pharmexcil",
    "india_hpc", "us_hpc_manufacturers", "us_westcoast_hpc",
    "korea_companies", "japan_companies", "china_companies", "uk_companies",
]


async def main():
    async with sf() as db:
        # Total counts
        totals = (await db.execute(text("""
            SELECT
              (SELECT count(*) FROM market_facility) AS facilities,
              (SELECT count(*) FROM market_license) AS licenses,
              (SELECT count(distinct license_type) FROM market_license) AS license_types,
              (SELECT count(distinct source_type) FROM market_evidence) AS evidence_sources
        """))).fetchone()
        print(f"Facilities total       : {totals[0]}")
        print(f"Licenses total         : {totals[1]}")
        print(f"Distinct license_types : {totals[2]}")
        print(f"Distinct evidence src  : {totals[3]}")
        print()

        # Per-license-type counts
        rows = (await db.execute(text("""
            SELECT license_type, count(*) AS rows, count(distinct facility_id) AS facilities
            FROM market_license GROUP BY license_type ORDER BY rows DESC
        """))).fetchall()
        print("By license_type:")
        for r in rows:
            print(f"  {r[0]:<30s}  {r[1]:>8} rows   {r[2]:>6} facilities")
        print()

        # Per-source_type evidence counts (compare to licenses)
        rows = (await db.execute(text("""
            SELECT source_type, count(*) AS rows
            FROM market_evidence GROUP BY source_type ORDER BY rows DESC
        """))).fetchall()
        print("By evidence source_type:")
        for r in rows:
            print(f"  {r[0]:<30s}  {r[1]:>8} rows")
        print()

        # Facilities with zero licenses
        rows = (await db.execute(text("""
            SELECT count(*) FROM market_facility f
            LEFT JOIN market_license l ON l.facility_id = f.id
            WHERE l.id IS NULL
        """))).fetchall()
        print(f"Facilities with ZERO licenses: {rows[0][0]} of {totals[0]}")
        print()

        # Adapters that wrote evidence but NO licenses (suspect)
        print("Adapters in adapters/ folder vs license_types observed:")
        for a in ADAPTERS:
            ev_count = (await db.execute(text("""
                SELECT count(*) FROM market_evidence WHERE source_type LIKE :p
            """), {"p": f"%{a}%"})).scalar()
            lic_count = (await db.execute(text("""
                SELECT count(*) FROM market_license WHERE license_type LIKE :p
            """), {"p": f"%{a}%"})).scalar()
            print(f"  {a:<28s}  evidence={ev_count:>6}  licenses={lic_count:>6}")


if __name__ == "__main__":
    asyncio.run(main())
