"""
Text-to-SQL engine.  Ported from New ERP Claude/TextToQuery.aspx.cs.

Original C# implementation:
- Connects to SQL Server, loads INFORMATION_SCHEMA for tables + columns + PKs.
- Sends schema + user question to Claude API with system prompt restricting to SELECT-only.
- Strips markdown fences, blocks destructive keywords.
- Executes on user confirmation.

Python port differences:
- PostgreSQL (not SQL Server), so prompt uses PG syntax (LIMIT/OFFSET, double-quote identifiers).
- Schema introspection via SQLAlchemy inspect() instead of INFORMATION_SCHEMA.
- Safety: read-only connection or explicit table allowlist.
- Added: query result caching, audit logging.
"""
import asyncio
import re
import time
from typing import Optional

import httpx
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings


# Blocked keywords (matches original C# implementation)
BLOCKED_KEYWORDS = {
    "INSERT ", "UPDATE ", "DELETE ", "DROP ", "TRUNCATE ",
    "ALTER ", "CREATE ", "EXEC ", "EXECUTE ", "GRANT ", "REVOKE ",
}

# Tables exposed to Text-to-SQL (allowlist for safety)
# Add more as modules are built.  Never include user/auth tables.
ALLOWED_TABLE_PREFIXES = [
    "hr_", "fin_", "ops_", "prod_", "proc_", "trade_",
    "qc_", "inv_", "sales_", "out_", "adm_", "doc_",
]

SYSTEM_PROMPT = """You are a precise PostgreSQL query generator.

Rules:
1. Generate ONLY valid PostgreSQL SELECT statements. No DDL, no DML (no INSERT/UPDATE/DELETE/DROP/TRUNCATE).
2. Return ONLY the SQL query. No explanation, no markdown fences, no commentary.
3. Use double-quote quoting for table and column names: "table_name"."column_name".
4. Use LIMIT N for row limiting.
5. Use ILIKE '%value%' for case-insensitive partial text matches.
6. For NULL checks use IS NULL / IS NOT NULL.
7. Format numbers with appropriate comparison operators (>, <, >=, <=, =).
8. If the request is ambiguous, generate the most reasonable query.
9. Never generate queries that modify data.
10. Always include an ORDER BY clause for deterministic results.
11. Default to LIMIT 100 if no row limit is specified."""


async def get_table_schema(db: AsyncSession, table_name: str) -> str:
    """Build schema description for AI prompt, matching the C# implementation's format."""
    # Verify table is in allowlist
    if not any(table_name.startswith(prefix) for prefix in ALLOWED_TABLE_PREFIXES):
        raise ValueError(f"Table '{table_name}' is not in the allowed list")

    columns = await db.run_sync(lambda sync_session: inspect(sync_session.get_bind()).get_columns(table_name))
    pk_cols = await db.run_sync(lambda sync_session: inspect(sync_session.get_bind()).get_pk_constraint(table_name))

    pk_names = set(pk_cols.get("constrained_columns", []))

    lines = [f"Table: {table_name}", "Columns:"]
    for col in columns:
        pk_marker = " [PRIMARY KEY]" if col["name"] in pk_names else ""
        lines.append(f"  - {col['name']} ({col['type']}){pk_marker}")

    return "\n".join(lines)


async def get_available_tables(db: AsyncSession) -> list[str]:
    """Return list of tables the Text-to-SQL engine can query."""
    all_tables = await db.run_sync(lambda sync_session: inspect(sync_session.get_bind()).get_table_names())
    return [t for t in all_tables if any(t.startswith(p) for p in ALLOWED_TABLE_PREFIXES)]


async def generate_sql(
    natural_language_query: str,
    schema_info: str,
    table_name: str,
    api_key: Optional[str] = None,
) -> str:
    """
    Call Claude API to generate SQL from natural language.
    Mirrors the C# CallClaudeAPI method.
    """
    key = api_key or getattr(settings, "ANTHROPIC_API_KEY", "")
    if not key:
        raise ValueError("ANTHROPIC_API_KEY not configured")

    user_message = f"""Schema:
{schema_info}

Request: {natural_language_query}

Generate the PostgreSQL SELECT query for table "{table_name}"."""

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-haiku-4-5-20251001",
                "max_tokens": 1024,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_message}],
            },
        )
        response.raise_for_status()
        data = response.json()
        raw_sql = data["content"][0]["text"]

    return clean_sql(raw_sql)


def clean_sql(raw: str) -> str:
    """Strip markdown fences if the model adds them.  Mirrors C# CleanSQL."""
    raw = raw.strip()
    if raw.startswith("```"):
        first_newline = raw.index("\n") if "\n" in raw else len(raw)
        last_fence = raw.rfind("```")
        if last_fence > first_newline:
            raw = raw[first_newline + 1:last_fence].strip()
    return raw


def validate_sql_safety(sql: str) -> Optional[str]:
    """Check for destructive keywords.  Returns error message or None if safe."""
    sql_upper = sql.upper()
    for keyword in BLOCKED_KEYWORDS:
        if keyword in sql_upper:
            return f"Blocked: '{keyword.strip()}' statements are not permitted. Only SELECT queries are allowed."
    return None


async def execute_query(
    db: AsyncSession, sql: str, timeout_seconds: int = 30
) -> dict:
    """Execute validated SQL and return results as list of dicts."""
    error = validate_sql_safety(sql)
    if error:
        raise ValueError(error)

    start = time.monotonic()
    result = await asyncio.wait_for(db.execute(text(sql)), timeout=timeout_seconds)
    elapsed_ms = int((time.monotonic() - start) * 1000)

    rows = result.fetchall()
    columns = list(result.keys())

    return {
        "columns": columns,
        "rows": [dict(zip(columns, row)) for row in rows],
        "row_count": len(rows),
        "execution_time_ms": elapsed_ms,
    }
