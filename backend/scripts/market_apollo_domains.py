"""
Apollo org search: backfill website domains for US prospect manufacturers.

Searches Apollo by company name, picks best match, updates market_company.website.
Saves progress to a JSON file so it can resume after interruption.

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs

    python3 scripts/market_apollo_domains.py             # Run full backfill
    python3 scripts/market_apollo_domains.py --limit 5   # Test on 5 companies
    python3 scripts/market_apollo_domains.py --status     # Show progress
    python3 scripts/market_apollo_domains.py --resume     # Resume from saved progress
"""

import argparse
import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

import app.core.models  # noqa: F401

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

engine = create_async_engine(settings.DATABASE_URL)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

APOLLO_BASE_URL = "https://api.apollo.io/v1"
RATE_LIMIT_INTERVAL = 6.0  # 600 calls/hr = 1 per 6s
PROGRESS_FILE = Path(__file__).parent / "market_apollo_domains_progress.json"

# Legal suffixes to strip for comparison (lowercase)
_LEGAL_SUFFIXES = re.compile(
    r"\b(inc|incorporated|corp|corporation|llc|llp|ltd|limited|co|company|"
    r"plc|gmbh|ag|sa|s\.a\.|srl|bv|nv|pty|pvt|pte|oy|ab|as|a/s|"
    r"usa|u\.s\.a\.|us)\b\.?",
    re.IGNORECASE,
)
_PARENS = re.compile(r"\([^)]*\)")
_MULTI_SPACE = re.compile(r"\s+")


def _normalize_name(name: str) -> str:
    """Normalize company name for fuzzy matching."""
    n = name.lower().strip()
    n = _PARENS.sub("", n)
    n = _LEGAL_SUFFIXES.sub("", n)
    n = n.replace(",", "").replace(".", "").replace("-", " ")
    n = _MULTI_SPACE.sub(" ", n).strip()
    return n


def _name_match_score(query_name: str, result_name: str) -> float:
    """Score how well the Apollo result matches our query. 0.0 to 1.0."""
    q = _normalize_name(query_name)
    r = _normalize_name(result_name)

    if not q or not r:
        return 0.0

    # Exact match after normalization
    if q == r:
        return 1.0

    # One contains the other — penalize if lengths differ significantly
    if q in r or r in q:
        shorter, longer = (q, r) if len(q) <= len(r) else (r, q)
        length_ratio = len(shorter) / len(longer)
        # "Lonza" in "Lonza shoes" → ratio 0.45 → score 0.55
        # "Abbott" in "Abbott Laboratories" → ratio 0.33 → score 0.5
        # "Acadia Pharmaceuticals" in "Acadia Pharmaceuticals Inc" → ratio 0.85 → score 0.85
        return 0.5 + (length_ratio * 0.4)

    # Token overlap (Jaccard)
    q_tokens = set(q.split())
    r_tokens = set(r.split())
    if not q_tokens or not r_tokens:
        return 0.0
    intersection = q_tokens & r_tokens
    union = q_tokens | r_tokens
    jaccard = len(intersection) / len(union)

    # Boost if first word matches (usually the distinctive part)
    first_q = q.split()[0] if q.split() else ""
    first_r = r.split()[0] if r.split() else ""
    if first_q and first_r and first_q == first_r:
        jaccard = min(1.0, jaccard + 0.15)

    return jaccard


def _extract_domain(url: str | None) -> str | None:
    """Extract bare domain from a URL or domain string."""
    if not url:
        return None
    url = url.strip()
    if not url.startswith("http"):
        url = "https://" + url
    try:
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path.split("/")[0]
        domain = domain.lower().lstrip("www.")
        return domain if domain and "." in domain else None
    except Exception:
        return None


def _is_searchable_name(name: str) -> bool:
    """Filter out junk names that won't produce useful Apollo results."""
    if not name or len(name.strip()) < 2:
        return False
    # Purely numeric
    if re.match(r"^\d+$", name.strip()):
        return False
    # Single character repeated
    if len(set(name.strip().lower())) <= 1:
        return False
    return True


def _load_progress() -> dict:
    """Load saved progress (set of processed company IDs + results)."""
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE) as f:
            return json.load(f)
    return {"processed": {}, "stats": {"searched": 0, "matched": 0, "no_match": 0, "skipped": 0, "errors": 0}}


def _save_progress(progress: dict) -> None:
    """Save progress to disk."""
    with open(PROGRESS_FILE, "w") as f:
        json.dump(progress, f, indent=2)


async def _search_company_by_name(
    client: httpx.AsyncClient,
    api_key: str,
    company_name: str,
) -> list[dict]:
    """Search Apollo org by company name. Returns raw organization dicts."""
    payload = {
        "q_organization_name": company_name,
        "per_page": 5,
        "page": 1,
        "organization_locations": ["United States"],
    }

    resp = await client.post(
        f"{APOLLO_BASE_URL}/mixed_companies/search",
        json=payload,
        headers={
            "Content-Type": "application/json",
            "X-Api-Key": api_key,
        },
    )

    if resp.status_code == 429:
        logger.warning("Rate limit hit, backing off 60s")
        await asyncio.sleep(60)
        # Retry once
        resp = await client.post(
            f"{APOLLO_BASE_URL}/mixed_companies/search",
            json=payload,
            headers={
                "Content-Type": "application/json",
                "X-Api-Key": api_key,
            },
        )

    if resp.status_code != 200:
        logger.error("Apollo search failed for '%s': %d %s", company_name, resp.status_code, resp.text[:200])
        return []

    data = resp.json()
    return data.get("organizations") or data.get("accounts") or []


async def _find_best_match(
    client: httpx.AsyncClient,
    api_key: str,
    company_name: str,
) -> dict | None:
    """Search Apollo and return best matching org with domain, or None."""
    orgs = await _search_company_by_name(client, api_key, company_name)

    if not orgs:
        return None

    best_match = None
    best_score = 0.0

    for org in orgs:
        org_name = org.get("name", "")
        domain = org.get("primary_domain") or org.get("website_url")
        if not domain:
            continue

        score = _name_match_score(company_name, org_name)
        if score > best_score:
            best_score = score
            best_match = {
                "apollo_name": org_name,
                "domain": _extract_domain(domain) or domain,
                "website_url": org.get("website_url"),
                "score": score,
                "employee_count": org.get("estimated_num_employees"),
                "industry": org.get("industry"),
                "linkedin_url": org.get("linkedin_url"),
            }

    # Require at least 0.70 similarity to accept (avoids false containment like Lonza→Lonza shoes)
    if best_match and best_match["score"] >= 0.70:
        return best_match

    return None


async def cmd_run(args: argparse.Namespace) -> None:
    """Run the domain backfill."""
    api_key = settings.APOLLO_ORG_SEARCH_KEY
    if not api_key:
        raise ValueError(
            "APOLLO_ORG_SEARCH_KEY not configured. "
            "Set it in .env (key: uhMdp82IrmJWyFdE7LEx4g)"
        )

    progress = _load_progress() if args.resume else _load_progress()
    processed_ids = set(progress["processed"].keys())
    stats = progress["stats"]

    # Fetch companies needing domains
    async with session_factory() as db:
        rows = (await db.execute(text(
            "SELECT id, name FROM market_company "
            "WHERE country='USA' AND relationship_type='prospect' "
            "AND (website IS NULL OR website = '') "
            "ORDER BY name"
        ))).fetchall()

    companies = [(str(r[0]), r[1]) for r in rows]
    logger.info("Total US prospects without website: %d", len(companies))

    # Filter already processed
    if args.resume:
        companies = [(cid, name) for cid, name in companies if cid not in processed_ids]
        logger.info("Resuming: %d remaining (already processed %d)", len(companies), len(processed_ids))

    # Apply limit
    if args.limit:
        companies = companies[:args.limit]
        logger.info("Limited to %d companies", len(companies))

    if not companies:
        logger.info("Nothing to process.")
        return

    logger.info("Starting Apollo org search for %d companies (est. %d minutes at 6s/call)",
                len(companies), len(companies) * 6 // 60)

    matched = 0
    no_match = 0
    skipped = 0
    errors = 0

    async with httpx.AsyncClient(timeout=30.0) as client:
        for i, (company_id, company_name) in enumerate(companies):
            if not _is_searchable_name(company_name):
                logger.debug("Skipping junk name: '%s'", company_name)
                progress["processed"][company_id] = {"status": "skipped", "name": company_name}
                skipped += 1
                continue

            # Rate limit
            if i > 0:
                await asyncio.sleep(RATE_LIMIT_INTERVAL)

            try:
                result = await _find_best_match(client, api_key, company_name)

                if result:
                    # Update DB
                    async with session_factory() as db:
                        await db.execute(text(
                            "UPDATE market_company SET website = :website WHERE id = :id"
                        ), {"website": result["domain"], "id": company_id})
                        # Also update linkedin_url if we got one and don't have it
                        if result.get("linkedin_url"):
                            await db.execute(text(
                                "UPDATE market_company SET linkedin_url = :url "
                                "WHERE id = :id AND (linkedin_url IS NULL OR linkedin_url = '')"
                            ), {"url": result["linkedin_url"], "id": company_id})
                        await db.commit()

                    progress["processed"][company_id] = {
                        "status": "matched",
                        "name": company_name,
                        "domain": result["domain"],
                        "apollo_name": result["apollo_name"],
                        "score": result["score"],
                    }
                    matched += 1
                    logger.info(
                        "[%d/%d] MATCH: '%s' -> %s (apollo: '%s', score: %.2f)",
                        i + 1, len(companies), company_name,
                        result["domain"], result["apollo_name"], result["score"],
                    )
                else:
                    progress["processed"][company_id] = {"status": "no_match", "name": company_name}
                    no_match += 1
                    if (i + 1) % 50 == 0 or i < 10:
                        logger.info("[%d/%d] NO MATCH: '%s'", i + 1, len(companies), company_name)

            except Exception as exc:
                logger.error("[%d/%d] ERROR for '%s': %s", i + 1, len(companies), company_name, exc)
                progress["processed"][company_id] = {"status": "error", "name": company_name, "error": str(exc)}
                errors += 1

            # Save progress every 50 companies
            if (i + 1) % 50 == 0:
                stats["searched"] = stats.get("searched", 0) + 50
                stats["matched"] = sum(1 for v in progress["processed"].values() if v["status"] == "matched")
                stats["no_match"] = sum(1 for v in progress["processed"].values() if v["status"] == "no_match")
                stats["skipped"] = sum(1 for v in progress["processed"].values() if v["status"] == "skipped")
                stats["errors"] = sum(1 for v in progress["processed"].values() if v["status"] == "error")
                _save_progress(progress)
                logger.info("Progress saved. Matched: %d, No match: %d, Skipped: %d, Errors: %d",
                            stats["matched"], stats["no_match"], stats["skipped"], stats["errors"])

    # Final save
    stats["searched"] = len(progress["processed"])
    stats["matched"] = sum(1 for v in progress["processed"].values() if v["status"] == "matched")
    stats["no_match"] = sum(1 for v in progress["processed"].values() if v["status"] == "no_match")
    stats["skipped"] = sum(1 for v in progress["processed"].values() if v["status"] == "skipped")
    stats["errors"] = sum(1 for v in progress["processed"].values() if v["status"] == "error")
    _save_progress(progress)

    print("\n=== DOMAIN BACKFILL COMPLETE ===")
    print(f"  Searched:  {stats['searched']}")
    print(f"  Matched:   {stats['matched']} ({stats['matched'] / max(1, stats['searched']) * 100:.1f}%)")
    print(f"  No match:  {stats['no_match']}")
    print(f"  Skipped:   {stats['skipped']}")
    print(f"  Errors:    {stats['errors']}")


async def cmd_status(args: argparse.Namespace) -> None:
    """Show backfill progress."""
    progress = _load_progress()
    stats = progress["stats"]

    # Recount from processed entries
    processed = progress.get("processed", {})
    matched = sum(1 for v in processed.values() if v.get("status") == "matched")
    no_match = sum(1 for v in processed.values() if v.get("status") == "no_match")
    skipped = sum(1 for v in processed.values() if v.get("status") == "skipped")
    errors = sum(1 for v in processed.values() if v.get("status") == "error")

    # Current DB state
    async with session_factory() as db:
        total_no_website = (await db.execute(text(
            "SELECT COUNT(*) FROM market_company "
            "WHERE country='USA' AND relationship_type='prospect' "
            "AND (website IS NULL OR website = '')"
        ))).scalar()
        total_with_website = (await db.execute(text(
            "SELECT COUNT(*) FROM market_company "
            "WHERE country='USA' AND relationship_type='prospect' "
            "AND website IS NOT NULL AND website != ''"
        ))).scalar()

    print("\n=== APOLLO DOMAIN BACKFILL STATUS ===")
    print(f"\nProgress file: {PROGRESS_FILE}")
    print(f"  Total processed: {len(processed)}")
    print(f"  Matched:         {matched}")
    print(f"  No match:        {no_match}")
    print(f"  Skipped:         {skipped}")
    print(f"  Errors:          {errors}")
    print(f"\nDatabase state (US prospects):")
    print(f"  With website:    {total_with_website}")
    print(f"  Without website: {total_no_website}")
    remaining_time = total_no_website * 6 / 60
    print(f"  Est. time to complete remaining: {remaining_time:.0f} minutes")

    # Show some sample matches
    matches = [(k, v) for k, v in processed.items() if v.get("status") == "matched"]
    if matches:
        print(f"\nSample matches (showing {min(10, len(matches))}):")
        for _, v in matches[:10]:
            print(f"  '{v['name']}' -> {v['domain']} (score: {v.get('score', 0):.2f})")


def main():
    parser = argparse.ArgumentParser(description="Apollo domain backfill for US prospects")
    parser.add_argument("--limit", type=int, help="Process only N companies (for testing)")
    parser.add_argument("--resume", action="store_true", help="Resume from saved progress")
    parser.add_argument("--status", action="store_true", help="Show progress status")
    args = parser.parse_args()

    if args.status:
        asyncio.run(cmd_status(args))
    else:
        asyncio.run(cmd_run(args))


if __name__ == "__main__":
    main()
