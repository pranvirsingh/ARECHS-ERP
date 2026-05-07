"""
Site enrichment via Serper (free Google Search API) + Gemini 2.5 Flash Lite (cheapest LLM).

Two-step process per company:
1. Serper: Google search for "{company} manufacturing sites" → raw search results
2. Flash Lite: Parse search results → extract city, state, country per site

Cost: ~$0.16 total for 2,487 companies (free Serper + cheap LLM tokens)

Usage:
    python3 scripts/market_serper_sites.py                 # Run all pending
    python3 scripts/market_serper_sites.py --dry-run       # Estimate only
    python3 scripts/market_serper_sites.py --status        # Show progress
    python3 scripts/market_serper_sites.py --batch-size 100

Requires:
    export SERPER_API_KEY=<key>
    export GEMINI_API_KEY=<key>
    export DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs
    export PYTHONPATH=.
"""
import argparse
import asyncio
import json
import os
import sys
import time

import httpx

import app.core.models  # noqa

from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings
from app.modules.market.models import MarketCompany, MarketFacility
from app.modules.market.services.normalize import NormalizeService

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

SERPER_API_KEY = os.environ.get("SERPER_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-2.5-flash-lite"

STATE_FILE = "/tmp/market_serper_sites_state.json"

LLM_PROMPT = """From these Google search results about "{company}", extract manufacturing/production facility locations.

Search results:
{search_results}

Return ONLY a JSON array of sites. Each site: {{"city":"...","state":"...","country":"..."}}
If no manufacturing sites found, return []
No explanation, just the JSON array."""


def _load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {"done_ids": [], "serper_queries": 0, "llm_tokens_in": 0, "llm_tokens_out": 0, "sites_added": 0, "errors": 0}


def _save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


async def search_serper(client: httpx.AsyncClient, company_name: str) -> str:
    """One Serper query → return concatenated snippet text."""
    resp = await client.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
        json={"q": f"{company_name} manufacturing plant site locations", "num": 5},
        timeout=10.0,
    )
    resp.raise_for_status()
    data = resp.json()

    snippets = []
    for r in data.get("organic", [])[:5]:
        title = r.get("title", "")
        snippet = r.get("snippet", "")
        snippets.append(f"{title}: {snippet}")

    # Also check knowledge graph
    kg = data.get("knowledgeGraph", {})
    if kg.get("description"):
        snippets.append(f"About: {kg['description']}")

    return "\n".join(snippets)


async def extract_sites_llm(client: httpx.AsyncClient, company_name: str, search_text: str, state: dict) -> list[dict]:
    """Call Gemini Flash Lite (no grounding) to parse search results into sites."""
    prompt = LLM_PROMPT.format(company=company_name, search_results=search_text[:2000])

    resp = await client.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.0},
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()

    # Track tokens
    usage = data.get("usageMetadata", {})
    state["llm_tokens_in"] += usage.get("promptTokenCount", 0)
    state["llm_tokens_out"] += usage.get("candidatesTokenCount", 0)

    # Parse response
    text_out = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")

    # Extract JSON array from response
    text_out = text_out.strip().strip("`").strip()
    if text_out.startswith("json"):
        text_out = text_out[4:].strip()

    try:
        sites = json.loads(text_out)
        if isinstance(sites, list):
            return sites
    except json.JSONDecodeError:
        # Try to find JSON array in response
        import re
        match = re.search(r'\[.*\]', text_out, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return []


async def process_company(serper_client: httpx.AsyncClient, gemini_client: httpx.AsyncClient,
                          db: AsyncSession, company: MarketCompany, state: dict) -> int:
    """Process one company: Serper search → LLM extract → DB update. Returns sites added."""

    # Step 1: Serper search
    search_text = await search_serper(serper_client, company.name)
    state["serper_queries"] += 1

    if not search_text or len(search_text) < 20:
        return 0

    # Step 2: LLM extract
    sites = await extract_sites_llm(gemini_client, company.name, search_text, state)

    if not sites:
        return 0

    # Step 3: Update DB
    added = 0
    for site in sites:
        city = (site.get("city") or "").strip()[:100]
        state_prov = (site.get("state") or "").strip()[:100]
        country_raw = (site.get("country") or "").strip()
        country_iso = NormalizeService.country_to_iso3(country_raw) or company.country

        if not city:
            continue

        # Check if facility exists at this city
        existing = await db.execute(
            select(MarketFacility).where(
                MarketFacility.company_id == company.id,
                func.upper(MarketFacility.city) == city.upper(),
            ).limit(1)
        )
        if existing.scalar_one_or_none():
            continue

        facility = MarketFacility(
            company_id=company.id,
            name=f"{company.name} ({city})"[:255],
            city=city,
            state_province=state_prov or None,
            country=country_iso,
            facility_type="manufacturing",
        )
        db.add(facility)
        added += 1

    if added:
        await db.flush()
    return added


async def run(batch_size: int):
    state = _load_state()
    done_set = set(state["done_ids"])

    print(f"Already done: {len(done_set)} companies", flush=True)
    print(f"Serper queries used: {state['serper_queries']}/2499", flush=True)

    async with sf() as db:
        # Get pending companies (skip already done + skip those from batch 1 gemini run)
        result = await db.execute(
            select(MarketCompany)
            .where(
                MarketCompany.relationship_type == "prospect",
                MarketCompany.id.notin_(done_set) if done_set else True,
            )
            .order_by(MarketCompany.name)
            .limit(batch_size)
        )
        companies = list(result.scalars().all())

        if not companies:
            print("No more companies to process.", flush=True)
            return

        print(f"Processing {len(companies)} companies...\n", flush=True)

        async with httpx.AsyncClient() as serper_client, httpx.AsyncClient() as gemini_client:
            for i, company in enumerate(companies):
                # Check serper budget
                if state["serper_queries"] >= 2499:
                    print(f"\nSerper free tier exhausted ({state['serper_queries']} queries). Stopping.", flush=True)
                    break

                try:
                    sites_added = await process_company(serper_client, gemini_client, db, company, state)
                    state["done_ids"].append(str(company.id))
                    state["sites_added"] += sites_added

                    marker = f"{sites_added} sites" if sites_added > 0 else "no data"
                    print(f"  [{i+1}/{len(companies)}] {company.name[:40]:40s} {marker}", flush=True)

                except Exception as e:
                    state["errors"] += 1
                    state["done_ids"].append(str(company.id))
                    print(f"  [{i+1}/{len(companies)}] {company.name[:40]:40s} ERROR: {str(e)[:60]}", flush=True)

                # Rate limit: ~3 per second (serper is fast)
                await asyncio.sleep(0.3)

                # Save state + commit every 100
                if (i + 1) % 100 == 0:
                    _save_state(state)
                    await db.commit()
                    llm_cost = (state["llm_tokens_in"] / 1e6) * 0.10 + (state["llm_tokens_out"] / 1e6) * 0.40
                    print(f"    --- checkpoint: {len(state['done_ids'])} done, {state['sites_added']} sites, "
                          f"serper: {state['serper_queries']}/2499, LLM cost: ${llm_cost:.4f} ---", flush=True)

        await db.commit()
        _save_state(state)

    llm_cost = (state["llm_tokens_in"] / 1e6) * 0.10 + (state["llm_tokens_out"] / 1e6) * 0.40
    print(f"\nDone:", flush=True)
    print(f"  Companies processed: {len(state['done_ids'])}", flush=True)
    print(f"  Sites added: {state['sites_added']}", flush=True)
    print(f"  Serper queries: {state['serper_queries']}/2499", flush=True)
    print(f"  LLM tokens: in={state['llm_tokens_in']:,} out={state['llm_tokens_out']:,}", flush=True)
    print(f"  LLM cost: ${llm_cost:.4f}", flush=True)
    print(f"  Errors: {state['errors']}", flush=True)


async def show_status():
    state = _load_state()
    llm_cost = (state["llm_tokens_in"] / 1e6) * 0.10 + (state["llm_tokens_out"] / 1e6) * 0.40
    print(f"Companies done: {len(state['done_ids'])}")
    print(f"Sites added: {state['sites_added']}")
    print(f"Serper queries: {state['serper_queries']}/2499")
    print(f"LLM cost: ${llm_cost:.4f}")
    print(f"Errors: {state['errors']}")

    async with sf() as db:
        r = await db.execute(text("SELECT COUNT(*) FROM market_facility WHERE city IS NOT NULL AND city != ''"))
        print(f"Total sites with city: {r.scalar()}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--batch-size", type=int, default=2500)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    if args.status:
        asyncio.run(show_status())
        return
    if args.reset:
        if os.path.exists(STATE_FILE):
            os.remove(STATE_FILE)
        print("State reset.")
        return
    if args.dry_run:
        state = _load_state()
        remaining = 2987 - len(state["done_ids"])
        print(f"Remaining: {remaining} companies")
        print(f"Serper: {remaining} queries (free tier: 2499 remaining)")
        print(f"LLM: ~{remaining * 300:,} tokens = ${(remaining * 100 / 1e6) * 0.10 + (remaining * 200 / 1e6) * 0.40:.4f}")
        print(f"Total estimated: ${(remaining * 100 / 1e6) * 0.10 + (remaining * 200 / 1e6) * 0.40:.4f}")
        return

    if not SERPER_API_KEY:
        print("ERROR: SERPER_API_KEY not set")
        sys.exit(1)
    if not GEMINI_API_KEY:
        print("ERROR: GEMINI_API_KEY not set")
        sys.exit(1)

    asyncio.run(run(args.batch_size))


if __name__ == "__main__":
    main()
