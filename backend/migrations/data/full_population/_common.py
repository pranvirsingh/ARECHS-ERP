"""Shared helpers for the full-population migration scripts.

All scripts in this folder share:
  - MSSQL connection factory to the local mssql-test container
  - Postgres async engine + sessionmaker to ARECHS
  - Cleanup / coerce helpers for strings, decimals, dates, bools
  - Org node UUID lookups
  - Admin user UUID lookup
"""
import asyncio
from datetime import date, datetime
from decimal import Decimal

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"


def mssql_conn(db: str):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def pg_engine():
    return create_async_engine(PG_URL)


def pg_sessionmaker(engine):
    return sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def ss(v, n: int | None = None):
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    return s[:n] if n else s


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str) and v:
        for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                pass
    return None


def sbool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, Decimal)):
        return bool(int(v))
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "t")
    return False


def sint(v):
    if v is None or v == "":
        return None
    try:
        return int(v)
    except Exception:
        return None


async def lookup_orgs(pg: AsyncSession) -> dict[str, str]:
    r = await pg.execute(text("SELECT code, id FROM org_node WHERE node_type='company'"))
    return {row[0]: str(row[1]) for row in r.fetchall()}


async def lookup_admin(pg: AsyncSession) -> str:
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    row = r.fetchone()
    if not row:
        raise RuntimeError("admin user not found")
    return str(row[0])


def fetch_legacy(db: str, sql: str, limit: int | None = None) -> list[dict]:
    """Run a read-only query against a legacy MSSQL DB and return dict rows."""
    conn = mssql_conn(db)
    try:
        cur = conn.cursor(as_dict=True)
        if limit and "TOP" not in sql.upper().split("FROM")[0]:
            # Auto-add TOP N if none present
            sql = sql.replace("SELECT ", f"SELECT TOP {limit} ", 1)
        cur.execute(sql)
        return list(cur.fetchall())
    finally:
        conn.close()
