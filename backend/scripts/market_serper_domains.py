"""
Serper (Google Search) domain backfill for US prospect manufacturers.

Complements Apollo org search — catches companies Apollo doesn't know.
Google's top result for a company name is almost always its website.
No LLM needed, just domain extraction from the first organic result.

Free: 2,500 queries per API key.

Usage:
    cd backend
    export PYTHONPATH=.
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
    export SERPER_API_KEY=<key>

    python3 scripts/market_serper_domains.py              # Run on all remaining
    python3 scripts/market_serper_domains.py --limit 5    # Test on 5
    python3 scripts/market_serper_domains.py --status     # Show progress
    python3 scripts/market_serper_domains.py --resume     # Resume from saved progress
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
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

SERPER_API_KEY = os.environ.get("SERPER_API_KEY", "")
PROGRESS_FILE = Path(__file__).parent / "market_serper_domains_progress.json"

# Domains to skip — aggregators, social, directories, not company homepages
SKIP_DOMAINS = {
    # Social media
    "linkedin.com", "facebook.com", "twitter.com", "x.com",
    "instagram.com", "youtube.com", "tiktok.com",
    # Reference/wiki
    "wikipedia.org", "wikidata.org",
    # Business directories & aggregators
    "yelp.com", "bbb.org", "glassdoor.com", "indeed.com",
    "crunchbase.com", "zoominfo.com", "dnb.com", "bloomberg.com",
    "opencorporates.com", "buzzfile.com", "owler.com",
    "pitchbook.com", "apollo.io", "lusha.com", "manta.com",
    "yellowpages.com", "mapquest.com",
    # Marketplaces
    "google.com", "amazon.com", "ebay.com", "walmart.com",
    # Pharma/chem directories (not company sites)
    "pharmacompass.com", "ulprospector.com", "bioprocessintl.com",
    "drugs.com", "goodrx.com", "webmd.com", "rxlist.com",
    "pharmacyfinder.rxlocal.com", "findacode.com",
    "emis.com", "turkishcosmetics.org",
    "cosmeticsandtoiletries.com", "cosmeticsdesign.com",
    "beautypackaging.com", "personalcarecouncil.org",
    # Government/regulatory
    "sec.gov", "fda.gov", "nih.gov", "pubmed.ncbi.nlm.nih.gov",
    "federalregister.gov", "clinicaltrials.gov", "govinfo.gov",
    # State registries
    "search.sunbiz.org", "sos.state.co.us",
    # Marketplaces / supplier directories
    "indiamart.com", "alibaba.com", "thomasnet.com",
    "wholekorea.com", "holekorea.com", "tradekorea.com",
    "made-in-china.com", "globalsources.com",
    # Trade shows / event sites
    "messefrankfurt.com", "beautyworldme.com",
    # Data providers / business info
    "dnb.com", "hoovers.com", "companiesmarketcap.com",
    "craft.co", "theorg.com", "rocketreach.co",
}

# TLD suffixes that are almost never company homepages
SKIP_TLDS = {".gov", ".edu", ".mil"}

# Legal suffixes for name normalization
_LEGAL_SUFFIXES = re.compile(
    r"\b(inc|incorporated|corp|corporation|llc|llp|ltd|limited|co|company|"
    r"plc|gmbh|sa|srl|bv|nv|pvt|pte)\b\.?",
    re.IGNORECASE,
)
_MULTI_SPACE = re.compile(r"\s+")


def _normalize_name(name: str) -> str:
    n = name.lower().strip()
    n = _LEGAL_SUFFIXES.sub("", n)
    n = n.replace(",", "").replace(".", "").replace("-", " ")
    n = _MULTI_SPACE.sub(" ", n).strip()
    return n


def _extract_domain(url: str) -> str | None:
    """Extract bare domain from URL."""
    if not url:
        return None
    try:
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower()
        if not domain:
            return None
        # Strip www. and common country/region subdomains (us., uk., fr., etc.)
        if domain.startswith("www."):
            domain = domain[4:]
        parts = domain.split(".")
        # Strip 1-2 char subdomains (us.caudalie.com → caudalie.com)
        while len(parts) > 2 and len(parts[0]) <= 2:
            parts = parts[1:]
        domain = ".".join(parts)
        if not domain or "." not in domain:
            return None
        # Check skip list
        for skip in SKIP_DOMAINS:
            if domain == skip or domain.endswith("." + skip):
                return None
        # Reject .gov, .edu, .mil TLDs — never company homepages
        for tld in SKIP_TLDS:
            if domain.endswith(tld):
                return None
        return domain
    except Exception:
        return None


def _is_searchable_name(name: str) -> bool:
    if not name or len(name.strip()) < 2:
        return False
    if re.match(r"^\d+$", name.strip()):
        return False
    return True


def _domain_matches_company(domain: str, company_name: str) -> bool:
    """Strict heuristic: does this domain plausibly belong to this company?

    Only matches when a DISTINCTIVE word (4+ chars) from the company name
    appears in the domain, or vice versa. Avoids false positives from
    generic words like "pharma", "health", "lab".
    """
    norm = _normalize_name(company_name)
    tokens = norm.split()
    domain_base = domain.split(".")[0].lower()

    # Generic words that match too broadly (pharma in stabiopharma, health in healthline)
    generic_words = {
        "pharma", "pharmaceutical", "pharmaceuticals", "pharm",
        "health", "healthcare", "medical", "med",
        "lab", "labs", "laboratory", "laboratories",
        "chemical", "chemicals", "chem",
        "cosmetic", "cosmetics", "beauty",
        "global", "international", "national", "american", "usa",
        "group", "solutions", "services", "products", "systems",
        "advanced", "quality", "natural", "bio", "life",
        "rx", "pharmacy",
    }

    # Get distinctive tokens (not generic, 4+ chars)
    distinctive_tokens = [t for t in tokens if len(t) >= 4 and t not in generic_words]

    # Also include short-but-unique tokens (company name abbreviations like "3m", "adp")
    if len(tokens) <= 2:
        distinctive_tokens = [t for t in tokens if t not in generic_words]

    # Check if any distinctive token from company name is in domain
    for token in distinctive_tokens:
        if token in domain_base:
            return True

    # Check if domain base is in company name (e.g. domain "alcami" in "Alcami Carolinas")
    if len(domain_base) >= 4 and domain_base in norm:
        return True

    # First word match (most distinctive part of company name)
    if tokens and len(tokens[0]) >= 3 and tokens[0] not in generic_words:
        if tokens[0] in domain_base or domain_base.startswith(tokens[0]):
            return True

    return False


def _load_progress() -> dict:
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE) as f:
            return json.load(f)
    return {"processed": {}, "stats": {"searched": 0, "matched": 0, "no_match": 0, "skipped": 0, "errors": 0}}


def _save_progress(progress: dict) -> None:
    with open(PROGRESS_FILE, "w") as f:
        json.dump(progress, f, indent=2)


async def _search_serper(client: httpx.AsyncClient, company_name: str) -> str | None:
    """Google search for company name, return best matching domain."""
    resp = await client.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
        json={"q": f"{company_name} company", "num": 5},
        timeout=10.0,
    )

    if resp.status_code == 429:
        logger.warning("Serper rate limit, backing off 30s")
        await asyncio.sleep(30)
        resp = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
            json={"q": f"{company_name} company", "num": 5},
            timeout=10.0,
        )

    if resp.status_code != 200:
        logger.error("Serper failed for '%s': %d %s", company_name, resp.status_code, resp.text[:200])
        return None

    data = resp.json()

    # Check knowledge graph first (Google's direct answer)
    kg = data.get("knowledgeGraph", {})
    kg_website = kg.get("website")
    if kg_website:
        domain = _extract_domain(kg_website)
        if domain:
            return domain

    # Check organic results — prefer name-matching domain
    organic = data.get("organic", [])
    for result in organic:
        link = result.get("link", "")
        domain = _extract_domain(link)
        if domain and _domain_matches_company(domain, company_name):
            return domain

    # Fallback: accept first non-directory company domain (catches acquirer/parent websites)
    for result in organic[:3]:
        domain = _extract_domain(result.get("link", ""))
        if domain:
            return domain

    return None


async def cmd_run(args: argparse.Namespace) -> None:
    """Run Serper domain backfill."""
    if not SERPER_API_KEY:
        raise ValueError("SERPER_API_KEY not set. Export it first.")

    progress = _load_progress()
    processed_ids = set(progress["processed"].keys())

    # Fetch companies still needing domains (after Apollo may have filled some)
    async with session_factory() as db:
        rows = (await db.execute(text(
            "SELECT id, name FROM market_company "
            "WHERE country='USA' AND relationship_type='prospect' "
            "AND (website IS NULL OR website = '') "
            "ORDER BY name"
        ))).fetchall()

    companies = [(str(r[0]), r[1]) for r in rows]
    logger.info("US prospects still without website: %d", len(companies))

    if args.resume:
        companies = [(cid, name) for cid, name in companies if cid not in processed_ids]
        logger.info("Resuming: %d remaining (already processed %d)", len(companies), len(processed_ids))

    if args.limit:
        companies = companies[:args.limit]
        logger.info("Limited to %d companies", len(companies))

    if not companies:
        logger.info("Nothing to process.")
        return

    serper_queries_used = len([v for v in progress["processed"].values() if v.get("status") != "skipped"])
    remaining_budget = 2500 - serper_queries_used
    logger.info("Serper queries budget remaining: ~%d of 2500", remaining_budget)
    logger.info("Starting Serper domain search for %d companies", len(companies))

    matched = 0
    no_match = 0
    skipped = 0
    errors = 0

    async with httpx.AsyncClient() as client:
        for i, (company_id, company_name) in enumerate(companies):
            if not _is_searchable_name(company_name):
                progress["processed"][company_id] = {"status": "skipped", "name": company_name}
                skipped += 1
                continue

            # Light rate limit — Serper is fast, 1s between calls is safe
            if i > 0:
                await asyncio.sleep(1.0)

            try:
                domain = await _search_serper(client, company_name)

                if domain:
                    async with session_factory() as db:
                        await db.execute(text(
                            "UPDATE market_company SET website = :website WHERE id = :id"
                        ), {"website": domain, "id": company_id})
                        await db.commit()

                    progress["processed"][company_id] = {
                        "status": "matched",
                        "name": company_name,
                        "domain": domain,
                    }
                    matched += 1
                    logger.info("[%d/%d] MATCH: '%s' -> %s", i + 1, len(companies), company_name, domain)
                else:
                    progress["processed"][company_id] = {"status": "no_match", "name": company_name}
                    no_match += 1
                    if (i + 1) % 100 == 0 or i < 5:
                        logger.info("[%d/%d] NO MATCH: '%s'", i + 1, len(companies), company_name)

            except Exception as exc:
                logger.error("[%d/%d] ERROR for '%s': %s", i + 1, len(companies), company_name, exc)
                progress["processed"][company_id] = {"status": "error", "name": company_name, "error": str(exc)}
                errors += 1

            if (i + 1) % 50 == 0:
                _save_progress(progress)
                total_matched = sum(1 for v in progress["processed"].values() if v["status"] == "matched")
                logger.info("Progress saved. Matched: %d, No match: %d, Errors: %d",
                            total_matched,
                            sum(1 for v in progress["processed"].values() if v["status"] == "no_match"),
                            sum(1 for v in progress["processed"].values() if v["status"] == "error"))

    # Final save
    stats = progress["stats"]
    stats["searched"] = len(progress["processed"])
    stats["matched"] = sum(1 for v in progress["processed"].values() if v["status"] == "matched")
    stats["no_match"] = sum(1 for v in progress["processed"].values() if v["status"] == "no_match")
    stats["skipped"] = sum(1 for v in progress["processed"].values() if v["status"] == "skipped")
    stats["errors"] = sum(1 for v in progress["processed"].values() if v["status"] == "error")
    _save_progress(progress)

    print("\n=== SERPER DOMAIN BACKFILL COMPLETE ===")
    print(f"  Searched:  {stats['searched']}")
    print(f"  Matched:   {stats['matched']} ({stats['matched'] / max(1, stats['searched']) * 100:.1f}%)")
    print(f"  No match:  {stats['no_match']}")
    print(f"  Skipped:   {stats['skipped']}")
    print(f"  Errors:    {stats['errors']}")
    print(f"  Serper queries used this key: ~{stats['matched'] + stats['no_match'] + stats['errors']}")


async def cmd_status(args: argparse.Namespace) -> None:
    progress = _load_progress()
    processed = progress.get("processed", {})
    matched = sum(1 for v in processed.values() if v.get("status") == "matched")
    no_match = sum(1 for v in processed.values() if v.get("status") == "no_match")
    skipped = sum(1 for v in processed.values() if v.get("status") == "skipped")
    errors = sum(1 for v in processed.values() if v.get("status") == "error")

    async with session_factory() as db:
        without = (await db.execute(text(
            "SELECT COUNT(*) FROM market_company "
            "WHERE country='USA' AND relationship_type='prospect' "
            "AND (website IS NULL OR website = '')"
        ))).scalar()
        with_website = (await db.execute(text(
            "SELECT COUNT(*) FROM market_company "
            "WHERE country='USA' AND relationship_type='prospect' "
            "AND website IS NOT NULL AND website != ''"
        ))).scalar()

    print("\n=== SERPER DOMAIN BACKFILL STATUS ===")
    print(f"  Processed:       {len(processed)}")
    print(f"  Matched:         {matched}")
    print(f"  No match:        {no_match}")
    print(f"  Skipped:         {skipped}")
    print(f"  Errors:          {errors}")
    print(f"\nDB state (US prospects):")
    print(f"  With website:    {with_website}")
    print(f"  Without website: {without}")


def main():
    parser = argparse.ArgumentParser(description="Serper domain backfill for US prospects")
    parser.add_argument("--limit", type=int, help="Process only N companies")
    parser.add_argument("--resume", action="store_true", help="Resume from saved progress")
    parser.add_argument("--status", action="store_true", help="Show progress")
    args = parser.parse_args()

    if args.status:
        asyncio.run(cmd_status(args))
    else:
        asyncio.run(cmd_run(args))


if __name__ == "__main__":
    main()
