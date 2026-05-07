"""
Gemini grounded search for manufacturing site locations.

Runs in batches of 500 companies, pauses for manual confirmation between batches.
Uses Gemini 3 Flash with Google Search grounding for real-time web data.

Usage:
    python3 scripts/market_gemini_sites.py                    # Start from batch 1
    python3 scripts/market_gemini_sites.py --resume 3         # Resume from batch 3
    python3 scripts/market_gemini_sites.py --dry-run          # Estimate cost only
    python3 scripts/market_gemini_sites.py --batch-size 200   # Smaller batches
    python3 scripts/market_gemini_sites.py --status            # Show progress

Requires:
    export GEMINI_API_KEY=<your key>
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
    export PYTHONPATH=.

Cost control:
    - Hard cap at 4,500 total queries (stays in Gemini 3 free grounding tier)
    - Pauses every 500 companies for manual confirmation
    - Tracks actual search query count from response metadata
    - Logs cost estimate after each batch
"""
import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone

import app.core.models  # noqa: F401

from sqlalchemy import select, text, func, update
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings
from app.modules.market.models import (
    MarketCompany, MarketFacility, MarketSourceRun,
)
from app.modules.market.services.normalize import NormalizeService

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# ---- Config ----
MODEL = "gemini-2.5-flash-lite"
HARD_CAP_QUERIES = 0  # no grounding, no search queries
DEFAULT_BATCH_SIZE = 500
RATE_LIMIT_DELAY = 0.3  # faster without grounding

# Token pricing (Gemini 2.5 Flash Lite)
INPUT_PRICE_PER_M = 0.10
OUTPUT_PRICE_PER_M = 0.40
GROUNDING_PRICE_PER_K = 0.0  # NO GROUNDING - training data only
USE_GROUNDING = False  # DO NOT USE GOOGLE SEARCH

PROMPT_TEMPLATE = """{company_name} manufacturing sites. City, State, Country per line. Only pharma/chemical/cosmetic plants. If unknown say NO_DATA."""

# State file to track progress across runs
STATE_FILE = "/tmp/market_gemini_sites_state.json"


def _load_state() -> dict:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {
        "total_prompts_sent": 0,
        "total_search_queries": 0,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "companies_processed": [],
        "batches_completed": 0,
        "estimated_cost_usd": 0.0,
    }


def _save_state(state: dict):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def _estimate_cost(state: dict) -> float:
    input_cost = state["total_input_tokens"] / 1_000_000 * INPUT_PRICE_PER_M
    output_cost = state["total_output_tokens"] / 1_000_000 * OUTPUT_PRICE_PER_M
    # Grounding: free for first 5000 prompts/month
    grounding_queries = max(0, state["total_search_queries"] - 5000)
    grounding_cost = (grounding_queries / 1000) * GROUNDING_PRICE_PER_K
    return input_cost + output_cost + grounding_cost


async def get_pending_companies(db: AsyncSession, already_done: list[str], batch_size: int) -> list[dict]:
    """Get next batch of prospect companies that need site enrichment."""
    done_ids = set(already_done)

    result = await db.execute(
        select(MarketCompany)
        .where(
            MarketCompany.relationship_type == "prospect",
            MarketCompany.id.notin_(done_ids) if done_ids else True,
        )
        .order_by(MarketCompany.name)
        .limit(batch_size)
    )
    companies = []
    for c in result.scalars().all():
        companies.append({
            "id": str(c.id),
            "name": c.name,
            "country": c.country,
        })
    return companies


def _parse_sites_response(text_response: str, company_country: str) -> list[dict]:
    """Parse Gemini response into list of site dicts."""
    if not text_response or "NO_DATA_FOUND" in text_response:
        return []

    sites = []
    for line in text_response.strip().split("\n"):
        line = line.strip().lstrip("- ").lstrip("* ").lstrip("0123456789.)").strip()
        if not line or len(line) < 3:
            continue
        if line.lower().startswith(("note:", "source:", "please", "i ", "the company", "based on")):
            continue

        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3:
            sites.append({
                "city": parts[0][:100],
                "state": parts[1][:100],
                "country": parts[2][:100],
            })
        elif len(parts) == 2:
            sites.append({
                "city": parts[0][:100],
                "state": "",
                "country": parts[1][:100],
            })

    return sites


async def enrich_company(db: AsyncSession, client, company: dict, state: dict) -> dict:
    """Call Gemini for one company, parse response, update DB."""
    from google.genai import types

    company_id = company["id"]
    company_name = company["name"]

    prompt = PROMPT_TEMPLATE.format(company_name=company_name)

    try:
        # Timeout: 15 seconds per call (no grounding = faster)
        config_kwargs = {"temperature": 0.1}
        if USE_GROUNDING:
            config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]

        response = await asyncio.wait_for(
            asyncio.to_thread(
                client.models.generate_content,
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            ),
            timeout=15.0,
        )

        # Track token usage
        usage = response.usage_metadata
        input_tokens = getattr(usage, "prompt_token_count", 0) or 0
        output_tokens = getattr(usage, "candidates_token_count", 0) or 0
        # Search queries from grounding metadata
        search_queries = 0
        if hasattr(response, "candidates") and response.candidates:
            for candidate in response.candidates:
                grounding = getattr(candidate, "grounding_metadata", None)
                if grounding:
                    chunks = getattr(grounding, "grounding_chunks", []) or []
                    search_queries = max(search_queries, len(chunks))
                    # Also check search_entry_point
                    if getattr(grounding, "search_entry_point", None):
                        search_queries = max(search_queries, 1)

        # Conservative: assume at least 1 search query per grounded prompt
        search_queries = max(search_queries, 1)

        state["total_input_tokens"] += input_tokens
        state["total_output_tokens"] += output_tokens
        state["total_search_queries"] += search_queries
        state["total_prompts_sent"] += 1

        # Parse sites from response
        text_response = response.text if response.text else ""
        sites = _parse_sites_response(text_response, company.get("country", ""))

        # Update DB with sites
        if sites:
            async with db.begin_nested():
                for site in sites:
                    country_iso = NormalizeService.country_to_iso3(site["country"]) or company.get("country")

                    # Check if facility already exists at this city
                    existing = await db.execute(
                        select(MarketFacility).where(
                            MarketFacility.company_id == company_id,
                            func.upper(MarketFacility.city) == (site["city"].upper() if site["city"] else ""),
                        ).limit(1)
                    )
                    facility = existing.scalar_one_or_none()

                    if facility:
                        # Update missing fields
                        if not facility.state_province and site["state"]:
                            facility.state_province = site["state"][:100]
                        if not facility.country and country_iso:
                            facility.country = country_iso
                    else:
                        # Create new facility
                        facility = MarketFacility(
                            company_id=company_id,
                            name=f"{company_name} ({site['city']})"[:255],
                            city=site["city"][:100] or None,
                            state_province=site["state"][:100] or None,
                            country=country_iso,
                            facility_type="manufacturing",
                        )
                        db.add(facility)

            await db.flush()

        return {
            "company": company_name,
            "sites_found": len(sites),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "search_queries": search_queries,
        }

    except Exception as e:
        return {
            "company": company_name,
            "sites_found": 0,
            "error": f"{type(e).__name__}: {str(e)[:200]}",
        }


async def run_batch(batch_num: int, batch_size: int, state: dict):
    """Run one batch of companies."""
    from google import genai

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: GEMINI_API_KEY environment variable not set")
        sys.exit(1)

    client = genai.Client(api_key=api_key)

    async with sf() as db:
        companies = await get_pending_companies(db, state["companies_processed"], batch_size)

        if not companies:
            print("No more companies to process.")
            return False

        print(f"\n{'='*60}")
        print(f"  BATCH {batch_num}: {len(companies)} companies")
        print(f"  Running total: {state['total_prompts_sent']} prompts, "
              f"{state['total_search_queries']} search queries")
        print(f"  Estimated cost so far: ${_estimate_cost(state):.4f}")
        print(f"{'='*60}\n")

        batch_sites = 0
        batch_errors = 0

        for i, company in enumerate(companies):
            # Hard cap check
            if state["total_search_queries"] >= HARD_CAP_QUERIES:
                print(f"\n  HARD CAP REACHED ({HARD_CAP_QUERIES} queries). Stopping.")
                _save_state(state)
                return False

            result = await enrich_company(db, client, company, state)
            state["companies_processed"].append(company["id"])

            if "error" in result:
                batch_errors += 1
                print(f"  [{i+1}/{len(companies)}] {result['company'][:40]:40s} ERROR: {result['error'][:50]}")
            else:
                batch_sites += result["sites_found"]
                marker = f"{result['sites_found']} sites" if result["sites_found"] > 0 else "no data"
                print(f"  [{i+1}/{len(companies)}] {result['company'][:40]:40s} {marker}")

            await asyncio.sleep(RATE_LIMIT_DELAY)

            # Save state every 50 companies
            if (i + 1) % 50 == 0:
                _save_state(state)
                await db.commit()

        await db.commit()
        state["batches_completed"] = batch_num
        _save_state(state)

        print(f"\n  Batch {batch_num} complete:")
        print(f"    Companies: {len(companies)}")
        print(f"    Sites found: {batch_sites}")
        print(f"    Errors: {batch_errors}")
        print(f"    Total prompts: {state['total_prompts_sent']}")
        print(f"    Total search queries: {state['total_search_queries']}")
        print(f"    Estimated cost: ${_estimate_cost(state):.4f}")

        return True


async def show_status():
    state = _load_state()
    print(f"\n=== GEMINI SITE ENRICHMENT STATUS ===")
    print(f"  Batches completed: {state['batches_completed']}")
    print(f"  Companies processed: {len(state['companies_processed'])}")
    print(f"  Total prompts sent: {state['total_prompts_sent']}")
    print(f"  Total search queries: {state['total_search_queries']}")
    print(f"  Total input tokens: {state['total_input_tokens']:,}")
    print(f"  Total output tokens: {state['total_output_tokens']:,}")
    print(f"  Estimated cost: ${_estimate_cost(state):.4f}")
    print(f"  Hard cap remaining: {HARD_CAP_QUERIES - state['total_search_queries']} queries")

    async with sf() as db:
        result = await db.execute(text(
            "SELECT COUNT(*) FROM market_facility WHERE city IS NOT NULL AND city != ''"
        ))
        print(f"  Sites with city data: {result.scalar()}")


async def dry_run():
    async with sf() as db:
        result = await db.execute(text(
            "SELECT COUNT(*) FROM market_company WHERE relationship_type = 'prospect'"
        ))
        total = result.scalar()

    batches = (total + DEFAULT_BATCH_SIZE - 1) // DEFAULT_BATCH_SIZE
    est_tokens = total * 250  # ~50 input + 200 output per company
    est_input_cost = (total * 50 / 1_000_000) * INPUT_PRICE_PER_M
    est_output_cost = (total * 200 / 1_000_000) * OUTPUT_PRICE_PER_M

    print(f"\n=== DRY RUN ESTIMATE ===")
    print(f"  Total prospects: {total}")
    print(f"  Batches of {DEFAULT_BATCH_SIZE}: {batches}")
    print(f"  Estimated tokens: ~{est_tokens:,}")
    print(f"  Estimated token cost: ${est_input_cost + est_output_cost:.4f}")
    print(f"  Grounding queries: {total} (FREE if under 5,000/month)")
    print(f"  Worst case (all queries billable): ${(total/1000)*GROUNDING_PRICE_PER_K:.2f}")
    print(f"  Expected cost with free tier: ${est_input_cost + est_output_cost:.4f}")
    print(f"\n  NOTE: Each batch of {DEFAULT_BATCH_SIZE} will pause for your confirmation.")
    print(f"  Hard cap: {HARD_CAP_QUERIES} total search queries.")


def main():
    parser = argparse.ArgumentParser(description="Gemini grounded search for manufacturing sites")
    parser.add_argument("--resume", type=int, help="Resume from batch N")
    parser.add_argument("--dry-run", action="store_true", help="Estimate cost only")
    parser.add_argument("--status", action="store_true", help="Show progress")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--reset", action="store_true", help="Reset state and start over")
    args = parser.parse_args()

    if args.status:
        asyncio.run(show_status())
        return

    if args.dry_run:
        asyncio.run(dry_run())
        return

    if args.reset:
        if os.path.exists(STATE_FILE):
            os.remove(STATE_FILE)
            print("State reset.")
        return

    state = _load_state()
    start_batch = args.resume or (state["batches_completed"] + 1)

    print(f"Starting from batch {start_batch} (batch size: {args.batch_size})")
    print(f"Hard cap: {HARD_CAP_QUERIES} total search queries")
    print(f"Model: {MODEL} with Google Search grounding")

    batch_num = start_batch
    while True:
        has_more = asyncio.run(run_batch(batch_num, args.batch_size, state))

        if not has_more:
            print("\nDone — no more companies or hard cap reached.")
            break

        # Manual confirmation
        print(f"\n{'='*60}")
        print(f"  Batch {batch_num} complete.")
        print(f"  Search queries used: {state['total_search_queries']} / {HARD_CAP_QUERIES}")
        print(f"  Estimated cost: ${_estimate_cost(state):.4f}")
        print(f"{'='*60}")

        try:
            answer = input("\n  Continue to next batch? (y/n): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nStopped by user.")
            break

        if answer != "y":
            print("Stopped. Run with --resume to continue later.")
            break

        batch_num += 1


if __name__ == "__main__":
    main()
