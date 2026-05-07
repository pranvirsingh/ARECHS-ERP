"""
Tighten BU pills — recompute MarketCompany.verticals from MarketBusinessUnit joins,
and MarketRepCandidate.vertical_fit from companies the rep covers.

Companies / reps with no business_units / company_links keep their existing values.

Usage:
    cd backend
    DATABASE_URL="postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs" \
      PYTHONPATH=. python3 scripts/fix_company_verticals.py
"""
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

import app.core.models  # noqa
from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def main():
    async with sf() as db:
        r1 = await db.execute(text("""
            UPDATE market_company c
            SET verticals = (
              SELECT COALESCE(jsonb_agg(DISTINCT bu.vertical), '[]'::jsonb)
              FROM market_business_unit bu
              WHERE bu.company_id = c.id AND bu.vertical IS NOT NULL
            )
            WHERE EXISTS (SELECT 1 FROM market_business_unit bu WHERE bu.company_id = c.id);
        """))
        r2 = await db.execute(text("""
            UPDATE market_rep_candidate r
            SET vertical_fit = (
              SELECT COALESCE(jsonb_agg(DISTINCT v), '[]'::jsonb)
              FROM (
                SELECT jsonb_array_elements_text(c.verticals) AS v
                FROM market_rep_company_link l
                JOIN market_company c ON c.id = l.company_id
                WHERE l.rep_id = r.id AND c.verticals IS NOT NULL
              ) sub
            )
            WHERE EXISTS (SELECT 1 FROM market_rep_company_link l WHERE l.rep_id = r.id);
        """))
        await db.commit()
        print(f"market_company verticals updated: {r1.rowcount}")
        print(f"market_rep_candidate vertical_fit updated: {r2.rowcount}")


if __name__ == "__main__":
    asyncio.run(main())
