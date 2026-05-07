"""
Retry failed site lookups with search query variants + website discovery.

Strategy per company:
1. Search: "{company}" manufacturing plant location
2. If no sites found → Search: "{company}" official website → extract URL
3. If website found → Search: site:{website} manufacturing OR plant OR facility

Uses Serper (free) + Gemini 2.5 Flash Lite (cheap, no grounding).

Usage:
    python3 scripts/market_serper_retry.py
    python3 scripts/market_serper_retry.py --status

Requires:
    export SERPER_API_KEY=<new key>
    export GEMINI_API_KEY=<key>
    export DATABASE_URL=postgresql+asyncpg://...
    export PYTHONPATH=.
"""
import asyncio
import json
import os
import re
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

STATE_FILE = "/tmp/market_serper_retry_state.json"

LLM_PROMPT = """From these search results about "{company}", extract manufacturing/production facility locations.

{search_results}

Return ONLY a JSON array. Each site: {{"city":"...","state":"...","country":"..."}}
If no sites found, return []"""


def _load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {"done_ids": [], "serper_queries": 0, "llm_tokens_in": 0, "llm_tokens_out": 0,
            "sites_added": 0, "recovered": 0, "still_failed": 0, "errors": 0}


def _save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


async def serper_search(client: httpx.AsyncClient, query: str) -> dict:
    """One Serper query. Returns raw response."""
    resp = await client.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
        json={"q": query, "num": 5},
        timeout=10.0,
    )
    resp.raise_for_status()
    return resp.json()


def extract_snippets(data: dict) -> str:
    """Extract text from Serper results."""
    parts = []
    for r in data.get("organic", [])[:5]:
        parts.append(f"{r.get('title', '')}: {r.get('snippet', '')}")
    kg = data.get("knowledgeGraph", {})
    if kg.get("description"):
        parts.append(f"About: {kg['description']}")
    if kg.get("address"):
        parts.append(f"Address: {kg['address']}")
    return "\n".join(parts)


def extract_website(data: dict, company_name: str) -> str | None:
    """Extract company website URL from search results."""
    company_lower = company_name.lower().replace(" ", "")

    # Check knowledge graph first
    kg = data.get("knowledgeGraph", {})
    if kg.get("website"):
        return kg["website"]

    # Check organic results — find official website
    for r in data.get("organic", [])[:5]:
        link = r.get("link", "")
        title = (r.get("title") or "").lower()
        # Skip social media, directories, wikipedia
        if any(skip in link for skip in ["linkedin.com", "facebook.com", "twitter.com",
                                          "wikipedia.org", "bloomberg.com", "crunchbase.com",
                                          "pharmacompass.com", "dnb.com", "zoominfo.com"]):
            continue
        # Check if domain looks like it belongs to the company
        domain = re.search(r'https?://(?:www\.)?([^/]+)', link)
        if domain:
            domain_str = domain.group(1).lower().replace(".", "")
            # Simple heuristic: first 5 chars of company name in domain
            company_prefix = re.sub(r'[^a-z]', '', company_lower)[:5]
            if company_prefix and company_prefix in domain_str:
                return link
        # Or if title says "official" or matches company name
        if "official" in title or company_name.lower()[:10] in title:
            return link

    return None


async def llm_extract(client: httpx.AsyncClient, company: str, search_text: str, state: dict) -> list[dict]:
    """Flash Lite: parse search results into sites."""
    prompt = LLM_PROMPT.format(company=company, search_results=search_text[:2000])

    resp = await client.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
        json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.0}},
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()

    usage = data.get("usageMetadata", {})
    state["llm_tokens_in"] += usage.get("promptTokenCount", 0)
    state["llm_tokens_out"] += usage.get("candidatesTokenCount", 0)

    text_out = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
    text_out = text_out.strip().strip("`").strip()
    if text_out.startswith("json"):
        text_out = text_out[4:].strip()

    try:
        sites = json.loads(text_out)
        if isinstance(sites, list):
            return [s for s in sites if s.get("city")]
    except json.JSONDecodeError:
        match = re.search(r'\[.*\]', text_out, re.DOTALL)
        if match:
            try:
                sites = json.loads(match.group())
                return [s for s in sites if s.get("city")]
            except json.JSONDecodeError:
                pass
    return []


async def process_company(serper_client, gemini_client, db, company, state) -> int:
    """Try multiple search variants. Returns sites added."""
    name = company.name

    # --- Variant 1: direct manufacturing search ---
    data1 = await serper_search(serper_client, f'"{name}" manufacturing plant location')
    state["serper_queries"] += 1
    snippets1 = extract_snippets(data1)

    if snippets1 and len(snippets1) > 30:
        sites = await llm_extract(gemini_client, name, snippets1, state)
        if sites:
            return await save_sites(db, company, sites)

    await asyncio.sleep(0.3)

    # --- Variant 2: find website ---
    data2 = await serper_search(serper_client, f'"{name}" official website')
    state["serper_queries"] += 1

    website = extract_website(data2, name)

    # Also try to extract sites from the website search results themselves
    snippets2 = extract_snippets(data2)
    if snippets2 and len(snippets2) > 30:
        sites = await llm_extract(gemini_client, name, snippets2, state)
        if sites:
            # Also save the website if found
            if website:
                await db.execute(
                    text("UPDATE market_company SET website = :w WHERE id = :id AND (website IS NULL OR website = '')"),
                    {"w": website[:500], "id": company.id},
                )
            return await save_sites(db, company, sites)

    if not website:
        return 0

    await asyncio.sleep(0.3)

    # --- Variant 3: search within the website ---
    domain = re.search(r'https?://(?:www\.)?([^/]+)', website)
    if not domain:
        return 0

    data3 = await serper_search(serper_client, f'site:{domain.group(1)} manufacturing OR plant OR facility OR location')
    state["serper_queries"] += 1
    snippets3 = extract_snippets(data3)

    if snippets3 and len(snippets3) > 30:
        sites = await llm_extract(gemini_client, name, snippets3, state)
        if sites:
            # Save website too
            await db.execute(
                text("UPDATE market_company SET website = :w WHERE id = :id AND (website IS NULL OR website = '')"),
                {"w": website[:500], "id": company.id},
            )
            return await save_sites(db, company, sites)

    # Even if no sites found, save the website
    if website:
        await db.execute(
            text("UPDATE market_company SET website = :w WHERE id = :id AND (website IS NULL OR website = '')"),
            {"w": website[:500], "id": company.id},
        )

    return 0


async def save_sites(db, company, sites) -> int:
    """Save extracted sites to DB. Returns count added."""
    added = 0
    for site in sites:
        city = (site.get("city") or "").strip()[:100]
        state_prov = (site.get("state") or "").strip()[:100]
        country_raw = (site.get("country") or "").strip()
        country_iso = NormalizeService.country_to_iso3(country_raw) or company.country

        if not city:
            continue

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


async def run():
    state = _load_state()
    done_set = set(state["done_ids"])

    # Load failed companies
    failed = json.load(open("/tmp/market_retry_companies.json"))
    pending = [c for c in failed if c["id"] not in done_set]

    print(f"Total failed: {len(failed)}", flush=True)
    print(f"Already retried: {len(done_set)}", flush=True)
    print(f"Pending: {len(pending)}", flush=True)
    print(f"Serper queries used: {state['serper_queries']}/2499\n", flush=True)

    async with sf() as db:
        async with httpx.AsyncClient() as serper_client, httpx.AsyncClient() as gemini_client:
            for i, comp in enumerate(pending):
                if state["serper_queries"] >= 2450:  # safety margin
                    print(f"\nSerper budget nearly exhausted. Stopping.", flush=True)
                    break

                company = await db.get(MarketCompany, comp["id"])
                if not company:
                    continue

                try:
                    sites_added = await process_company(serper_client, gemini_client, db, company, state)
                    state["done_ids"].append(comp["id"])

                    if sites_added > 0:
                        state["sites_added"] += sites_added
                        state["recovered"] += 1
                        print(f"  [{i+1}/{len(pending)}] {company.name[:40]:40s} RECOVERED {sites_added} sites", flush=True)
                    else:
                        state["still_failed"] += 1
                        print(f"  [{i+1}/{len(pending)}] {company.name[:40]:40s} still no data", flush=True)

                except Exception as e:
                    state["errors"] += 1
                    state["done_ids"].append(comp["id"])
                    print(f"  [{i+1}/{len(pending)}] {company.name[:40]:40s} ERROR: {str(e)[:50]}", flush=True)

                await asyncio.sleep(0.3)

                if (i + 1) % 50 == 0:
                    _save_state(state)
                    await db.commit()
                    llm_cost = (state["llm_tokens_in"] / 1e6) * 0.10 + (state["llm_tokens_out"] / 1e6) * 0.40
                    print(f"    --- {state['recovered']} recovered, {state['still_failed']} failed, "
                          f"serper: {state['serper_queries']}/2499, cost: ${llm_cost:.4f} ---", flush=True)

        await db.commit()

    _save_state(state)
    llm_cost = (state["llm_tokens_in"] / 1e6) * 0.10 + (state["llm_tokens_out"] / 1e6) * 0.40
    print(f"\nDone:", flush=True)
    print(f"  Recovered: {state['recovered']}", flush=True)
    print(f"  Still failed: {state['still_failed']}", flush=True)
    print(f"  Sites added: {state['sites_added']}", flush=True)
    print(f"  Serper queries: {state['serper_queries']}/2499", flush=True)
    print(f"  LLM cost: ${llm_cost:.4f}", flush=True)
    print(f"  Errors: {state['errors']}", flush=True)


async def show_status():
    state = _load_state()
    llm_cost = (state["llm_tokens_in"] / 1e6) * 0.10 + (state["llm_tokens_out"] / 1e6) * 0.40
    print(f"Recovered: {state['recovered']}")
    print(f"Still failed: {state['still_failed']}")
    print(f"Sites added: {state['sites_added']}")
    print(f"Serper: {state['serper_queries']}/2499")
    print(f"Cost: ${llm_cost:.4f}")

    async with sf() as db:
        r = await db.execute(text("SELECT COUNT(*) FROM market_facility WHERE city IS NOT NULL AND city != ''"))
        print(f"Total sites with city: {r.scalar()}")


if __name__ == "__main__":
    if "--status" in sys.argv:
        asyncio.run(show_status())
    else:
        asyncio.run(run())
