"""Nightly existing-customer matcher.

Joins market_company records against sales_contact to identify which
market companies are already our customers. Two matching strategies:

1. Domain match: extract domain from market_company.website and match
   against domain extracted from sales_contact.email
2. Fuzzy name match: market_company.name against sales_contact.company
   (case-insensitive, stripped of common suffixes)

Sets market_company.is_existing_customer = True for matches.
Runs as a nightly background task or manually via endpoint.
"""

import logging
import re
from urllib.parse import urlparse

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import MarketCompany

logger = logging.getLogger(__name__)

# Common company name suffixes to strip for fuzzy matching
STRIP_SUFFIXES = [
    " pvt. ltd.", " pvt ltd", " pvt. ltd", " private limited",
    " limited", " ltd.", " ltd", " llc", " inc.", " inc",
    " corp.", " corp", " co.", " co", " gmbh", " s.a.",
    " ag", " se", " plc", " nv", " bv", " s.r.l.", " srl",
    " sa", " sas", " sarl", " pty",
]


def _extract_domain(url_or_email: str | None) -> str | None:
    """Extract bare domain from a URL or email address.

    Examples:
        "https://www.acme.com/about" -> "acme.com"
        "jane@acme.com" -> "acme.com"
        "acme.com" -> "acme.com"
    """
    if not url_or_email:
        return None

    val = url_or_email.strip().lower()

    # Email
    if "@" in val:
        domain = val.split("@")[-1]
    else:
        # URL
        if not val.startswith("http"):
            val = "https://" + val
        try:
            parsed = urlparse(val)
            domain = parsed.hostname or ""
        except Exception:
            return None

    # Strip www. prefix
    if domain.startswith("www."):
        domain = domain[4:]

    # Skip generic email providers
    generic = {
        "gmail.com", "yahoo.com", "hotmail.com", "outlook.com",
        "aol.com", "icloud.com", "mail.com", "protonmail.com",
        "yandex.com", "live.com", "msn.com", "rediffmail.com",
    }
    if domain in generic:
        return None

    return domain if domain else None


def _normalize_company_name(name: str | None) -> str | None:
    """Normalize a company name for fuzzy matching."""
    if not name:
        return None
    norm = name.strip().lower()
    for suffix in STRIP_SUFFIXES:
        if norm.endswith(suffix):
            norm = norm[: -len(suffix)].strip()
            break
    # Remove extra whitespace and punctuation
    norm = re.sub(r"[^\w\s]", "", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm if norm else None


async def run_customer_match(db: AsyncSession) -> dict:
    """Run the full existing-customer matching cycle.

    Returns stats dict with matched_by_domain, matched_by_name, total_flagged.
    """
    # Reset all flags first so stale matches get cleared
    # (e.g., if a sales_contact was deleted)
    await db.execute(
        update(MarketCompany).where(
            MarketCompany.is_existing_customer.is_(True)
        ).values(is_existing_customer=False)
    )
    await db.flush()

    # --- Strategy 1: Domain match ---
    # Build a set of domains from sales_contact emails
    contact_domains_result = await db.execute(text("""
        SELECT DISTINCT
            LOWER(SPLIT_PART(email, '@', 2)) AS domain
        FROM sales_contact
        WHERE email IS NOT NULL
          AND email LIKE '%@%'
          AND is_active = true
          AND LOWER(SPLIT_PART(email, '@', 2)) NOT IN (
            'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com',
            'aol.com', 'icloud.com', 'mail.com', 'protonmail.com',
            'yandex.com', 'live.com', 'msn.com', 'rediffmail.com'
          )
    """))
    contact_domains = {row[0] for row in contact_domains_result.fetchall() if row[0]}

    matched_by_domain = 0
    if contact_domains:
        # Find market companies whose website domain matches a contact email domain
        companies_result = await db.execute(
            select(MarketCompany).where(
                MarketCompany.website.isnot(None),
                MarketCompany.is_existing_customer.is_(False),
            )
        )
        for company in companies_result.scalars().all():
            domain = _extract_domain(company.website)
            if domain and domain in contact_domains:
                company.is_existing_customer = True
                matched_by_domain += 1

        await db.flush()

    # --- Strategy 2: Fuzzy name match ---
    # Build a set of normalized company names from sales_contact
    contact_names_result = await db.execute(text("""
        SELECT DISTINCT LOWER(TRIM(company)) AS company_name
        FROM sales_contact
        WHERE company IS NOT NULL
          AND TRIM(company) != ''
          AND is_active = true
    """))
    contact_names_raw = {row[0] for row in contact_names_result.fetchall() if row[0]}
    contact_names_normalized = {
        _normalize_company_name(n) for n in contact_names_raw
    }
    contact_names_normalized.discard(None)

    matched_by_name = 0
    if contact_names_normalized:
        unmatched_result = await db.execute(
            select(MarketCompany).where(
                MarketCompany.is_existing_customer.is_(False),
            )
        )
        for company in unmatched_result.scalars().all():
            norm_name = _normalize_company_name(company.name)
            if norm_name and norm_name in contact_names_normalized:
                company.is_existing_customer = True
                matched_by_name += 1

        await db.flush()

    total_flagged = matched_by_domain + matched_by_name
    await db.commit()

    logger.info(
        "Customer matcher complete: %d by domain, %d by name, %d total flagged",
        matched_by_domain, matched_by_name, total_flagged,
    )
    return {
        "matched_by_domain": matched_by_domain,
        "matched_by_name": matched_by_name,
        "total_flagged": total_flagged,
        "contact_domains_count": len(contact_domains),
        "contact_names_count": len(contact_names_normalized),
    }
