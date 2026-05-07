"""Full 32-table backfill from Tally bridge into tally_raw_* staging tables.

Iterates the 19 master + 13 transaction tables defined by
tally-bridge/tally_export_config.json (dhananjay1405 schema), pulls each
per (company, table) via bridge /pull/{name}, and writes rows to the
matching tally_raw_<name> staging table on .66 Postgres.

Idempotent: per (org_node_id, tally_company_key), DELETE all existing
rows in the target staging table, then INSERT the freshly-pulled rows.
Safe to re-run.

Usage:
  docker compose exec backend python scripts/tally_full_backfill.py \\
      --company RMCPL_2526 --months 13

  # Just one table (e.g., for debugging trn_accounting envelope shape):
  docker compose exec backend python scripts/tally_full_backfill.py \\
      --company RMCPL_2526 --months 13 --tables trn_accounting

  # Master tables only (no date filter applied):
  docker compose exec backend python scripts/tally_full_backfill.py \\
      --company RMCPL_2526 --section master

  # All companies, transaction tables, last 13 months:
  docker compose exec backend python scripts/tally_full_backfill.py \\
      --section transaction --months 13

Notes:
- Master tables ignore --months / from_date / to_date (full snapshot).
- Transaction tables respect the date window.
- The bridge serializes Tally calls (TALLY_CALL_LOCK), so this script does
  one company at a time, one table at a time. No concurrency concerns.
- Date strings from the bridge come as 'YYYY-MM-DD'; we normalise empty/sentinel
  values to None before INSERT so Postgres Date columns accept them.
"""
from __future__ import annotations

import argparse
import asyncio
import calendar
import json
import logging
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("full_backfill")

# Schema config. Written by tally-bridge/build_export_config_json.py to
# backend/tally_export_config.json so it lives inside the backend Docker
# container at /app/tally_export_config.json.
EXPORT_CONFIG = Path(__file__).resolve().parent.parent / "tally_export_config.json"

# Per-row INSERT batch size — smaller batches make pg-side parameter counts
# manageable for trn_accounting which can have 20K+ rows.
INSERT_BATCH = 500

# Date sentinel from $$StrByCharCode:241 — appears as 'ñ', '�', or chr(0xF1)
# in the bridge response. Bridge already strips these for some types but
# not for date (see tally_client._coerce_field_value); strip here defensively.
_DATE_SENTINELS = ("", "ñ", "�", chr(0xF1))

# Derived transaction tables that walk Voucher.{Sub}.{SubSub} and time out
# on wide date ranges — Tally Prime Gold caps individual queries at ~60s.
# Pull these per-month-window and accumulate.
DEEP_DERIVED_TABLES = {
    "trn_accounting",
    "trn_bill",
    "trn_bank",
    "trn_batch",
    "trn_inventory_additional_cost",
    "trn_employee",
    "trn_payhead",
    "trn_attendance",
}


def _month_chunks(from_d: date, to_d: date) -> list[tuple[date, date]]:
    """Split a date range into per-calendar-month windows (inclusive both ends)."""
    if from_d > to_d:
        return []
    chunks: list[tuple[date, date]] = []
    cur = from_d
    while cur <= to_d:
        last_day = calendar.monthrange(cur.year, cur.month)[1]
        end_of_month = date(cur.year, cur.month, last_day)
        chunks.append((cur, min(end_of_month, to_d)))
        if end_of_month >= to_d:
            break
        cur = end_of_month + timedelta(days=1)
    return chunks


def _load_field_schema() -> dict:
    """Returns {table_name: {section, collection, nature, fields: [{name, type}, ...]}}."""
    cfg = json.loads(EXPORT_CONFIG.read_text())
    index: dict = {}
    for section in ("master", "transaction"):
        for tbl in cfg[section]:
            index[tbl["name"]] = {
                "section": section,
                "collection": tbl["collection"],
                "nature": tbl["nature"],
                "fields": tbl["fields"],
            }
    return index


def _normalize_value(val: Any, type_: str) -> Any:
    """Coerce a row value from the bridge JSON into something Postgres accepts.

    The bridge's parse_export_rows_yaml already coerces logical/number/amount/rate
    to Python types. This handles the residual cases: date strings → date or None,
    empty text strings preserved, etc.
    """
    if type_ == "date":
        if val in _DATE_SENTINELS or val is None:
            return None
        if isinstance(val, str):
            try:
                return datetime.strptime(val, "%Y-%m-%d").date()
            except ValueError:
                # Tally sometimes emits 'd-MMM-yy' for some date fields
                try:
                    return datetime.strptime(val, "%d-%b-%y").date()
                except ValueError:
                    return None
        return val
    if type_ in ("amount", "rate"):
        # Bridge already returns float; convert to Decimal for Numeric column accuracy
        if isinstance(val, (int, float)):
            return Decimal(str(val))
        return val
    if type_ == "number":
        # Bridge returns int; pass through
        return val
    if type_ == "logical":
        return bool(val) if val is not None else False
    # text and quantity → leave as-is (string)
    return val


async def backfill_one(
    session_factory,
    bridge,
    org_node_id: str,
    company_key: str,
    table_name: str,
    schema: dict,
    from_date: str | None,
    to_date: str | None,
    table_timeout: float,
) -> dict:
    """Pull one (company, table) and replace the staging-table contents.

    Opens its own DB session so each (company, table) is an isolated
    transaction — one failure can't poison subsequent inserts.

    Returns {table, pulled, inserted, error}. Exceptions are caught and surfaced
    in the result so the outer loop continues with other tables.
    """
    section = schema["section"]
    nature = schema["nature"]
    fields = schema["fields"]

    # Master tables typically ignore date filter (full snapshot).
    fd = from_date if section == "transaction" else None
    td = to_date if section == "transaction" else None

    # Deep-Derived transaction tables (walking 2-3 levels into voucher
    # sub-collections) time out at Tally's ~60s per-call cap on wide date
    # ranges. Pull these per-calendar-month and accumulate in memory.
    use_chunks = (
        section == "transaction"
        and nature == "Derived"
        and table_name in DEEP_DERIVED_TABLES
        and fd and td
    )

    rows: list[dict] = []
    chunk_errors: list[str] = []
    if use_chunks:
        from_d = datetime.strptime(fd, "%Y-%m-%d").date()
        to_d = datetime.strptime(td, "%Y-%m-%d").date()
        chunks = _month_chunks(from_d, to_d)
        log.info("    chunking %s into %d month windows", table_name, len(chunks))
        for chunk_idx, (c_from, c_to) in enumerate(chunks, start=1):
            try:
                resp = await bridge.pull_table(
                    table_name, company_key,
                    from_date=c_from.strftime("%Y-%m-%d"),
                    to_date=c_to.strftime("%Y-%m-%d"),
                    timeout=table_timeout,
                )
                chunk_rows = resp.get("rows", [])
                rows.extend(chunk_rows)
                log.info("      chunk %d/%d %s..%s: +%d rows (running total %d)",
                         chunk_idx, len(chunks), c_from, c_to, len(chunk_rows), len(rows))
            except Exception as e:
                msg = f"chunk_{c_from}_{c_to}_failed: {type(e).__name__}: {e}"
                log.warning("      chunk %d/%d FAILED: %s", chunk_idx, len(chunks), msg)
                chunk_errors.append(msg)
    else:
        try:
            resp = await bridge.pull_table(
                table_name, company_key, from_date=fd, to_date=td, timeout=table_timeout,
            )
            rows = resp.get("rows", [])
        except Exception as e:
            return {
                "table": table_name, "section": section, "nature": nature,
                "pulled": 0, "inserted": 0,
                "error": f"bridge_call_failed: {type(e).__name__}: {e}",
            }

    pulled = len(rows)

    table_full = f"tally_raw_{table_name}"
    col_names = ["org_node_id", "tally_company_key"] + [f["name"] for f in fields]
    placeholders = ", ".join(f":{c}" for c in col_names)
    insert_sql = f'INSERT INTO {table_full} ({", ".join(col_names)}) VALUES ({placeholders})'
    delete_sql = f"DELETE FROM {table_full} WHERE org_node_id = :n AND tally_company_key = :k"

    from sqlalchemy import text

    inserted = 0
    try:
        async with session_factory() as db:
            await db.execute(text(delete_sql), {"n": org_node_id, "k": company_key})
            for i in range(0, pulled, INSERT_BATCH):
                batch = rows[i:i + INSERT_BATCH]
                params = []
                for row in batch:
                    rec = {"org_node_id": org_node_id, "tally_company_key": company_key}
                    for f in fields:
                        rec[f["name"]] = _normalize_value(row.get(f["name"]), f["type"])
                    params.append(rec)
                await db.execute(text(insert_sql), params)
                inserted += len(batch)
            await db.commit()
    except Exception as e:
        return {
            "table": table_name, "section": section, "nature": nature,
            "pulled": pulled, "inserted": inserted,
            "error": f"db_write_failed: {type(e).__name__}: {e}",
        }

    err: str | None = None
    if chunk_errors:
        err = f"{len(chunk_errors)} chunk(s) failed: {'; '.join(chunk_errors[:2])}" + (
            "..." if len(chunk_errors) > 2 else ""
        )
    return {
        "table": table_name, "section": section, "nature": nature,
        "pulled": pulled, "inserted": inserted, "error": err,
    }


def _select_tables(
    schema_index: dict, only_tables: list[str] | None, section: str | None
) -> list[str]:
    """Return the ordered list of table names to back up.

    Order: masters first (so referential integrity holds at the operational-mapper
    layer), then transactions. Within each, iterate in YAML declaration order.
    """
    if only_tables:
        unknown = [t for t in only_tables if t not in schema_index]
        if unknown:
            raise SystemExit(f"Unknown tables: {unknown}. Available: {sorted(schema_index)[:10]}...")
        return only_tables

    masters = [n for n, s in schema_index.items() if s["section"] == "master"]
    txns = [n for n, s in schema_index.items() if s["section"] == "transaction"]
    if section == "master":
        return masters
    if section == "transaction":
        return txns
    return masters + txns


async def run(
    only_company: str | None,
    only_tables: list[str] | None,
    section: str | None,
    months: int,
    table_timeout: float,
) -> None:
    from sqlalchemy import select

    from app.core.database import async_session
    from app.core.models.org import OrgNode
    from app.modules.tally_sync.bridge_client import BridgeClient

    schema_index = _load_field_schema()
    target_tables = _select_tables(schema_index, only_tables, section)

    bridge = BridgeClient()
    try:
        h = await bridge.health()
        log.info("Bridge healthy: tally=%s:%s latency_ms=%s",
                 h.get("host"), h.get("port"), h.get("latency_ms"))
    except Exception as e:
        log.error("Bridge unreachable: %s", e)
        sys.exit(1)

    cutoff = date.today() - timedelta(days=months * 31)
    today = date.today()
    from_date_str = cutoff.strftime("%Y-%m-%d")
    to_date_str = today.strftime("%Y-%m-%d")

    log.info("Tables to pull (%d): %s", len(target_tables), ", ".join(target_tables[:8])
             + ("..." if len(target_tables) > 8 else ""))
    log.info("Date window for transaction tables: %s to %s (~%d months)", from_date_str, to_date_str, months)

    # Initial read-only query: collect (org_node, tally_company_key) pairs.
    # Use a separate short-lived session so it doesn't leave an open
    # transaction that would conflict with backfill_one's per-call sessions.
    async with async_session() as setup_db:
        nodes = (await setup_db.execute(select(OrgNode))).scalars().all()

    pairs: list[tuple] = []
    for node in nodes:
        keys = list(node.tally_company_keys or [])
        if not keys and node.tally_company_key:
            keys = [node.tally_company_key]
        for k in keys:
            if only_company and k != only_company:
                continue
            pairs.append((node, k))

    if not pairs:
        log.error("No (org_node, tally_company_key) pairs%s",
                  f" matching {only_company!r}" if only_company else "")
        sys.exit(2)

    for node, key in pairs:
        log.info("=== %s on %s (%s) ===", key, node.name, node.id)
        results: list[dict] = []
        for tname in target_tables:
            schema = schema_index[tname]
            log.info("  pulling %s (%s/%s)…", tname, schema["section"], schema["nature"])
            # backfill_one opens its own session per call — isolation per
            # (company, table) so one failure doesn't poison the rest.
            r = await backfill_one(
                async_session, bridge,
                org_node_id=str(node.id),
                company_key=key,
                table_name=tname,
                schema=schema,
                from_date=from_date_str,
                to_date=to_date_str,
                table_timeout=table_timeout,
            )
            results.append(r)
            if r["error"]:
                log.warning("    ERROR %s: %s", tname, r["error"])
            else:
                log.info("    %s: pulled=%d inserted=%d", tname, r["pulled"], r["inserted"])

        # Summary
        total_pulled = sum(r["pulled"] for r in results)
        total_inserted = sum(r["inserted"] for r in results)
        n_errors = sum(1 for r in results if r["error"])
        log.info(
            "  SUMMARY %s: tables=%d pulled=%d inserted=%d errors=%d",
            key, len(results), total_pulled, total_inserted, n_errors,
        )
        if n_errors:
            log.info("  Failed tables: %s",
                     ", ".join(r["table"] for r in results if r["error"]))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--company", help="restrict to one tally_company_key (e.g., RMCPL_2526)")
    p.add_argument("--tables", help="comma-separated list of table names (e.g., trn_accounting,trn_inventory)")
    p.add_argument("--section", choices=("master", "transaction"), help="restrict to one YAML section")
    p.add_argument("--months", type=int, default=13, help="months back for transaction date filter (default 13)")
    p.add_argument("--timeout", type=float, default=180.0, help="per-table HTTP timeout seconds (default 180)")
    args = p.parse_args()
    only_tables = [t.strip() for t in args.tables.split(",")] if args.tables else None
    asyncio.run(run(args.company, only_tables, args.section, args.months, args.timeout))


if __name__ == "__main__":
    main()
