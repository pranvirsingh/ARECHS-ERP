"""
Migrate contacts from 4 source systems into sales_contact with dedup.

Source 1: Old ERP (RMCPL_CUSTOMER_MASTER via pyodbc)
Source 2: New ERP (Tbl_Contact, Tbl_Account_Head via pyodbc)
Source 3: MPS Commercial (contacts via PostgreSQL Cloud SQL)
Source 4: ContactSwift (contactswift_contacts via PostgreSQL Neon)

Dedup strategy:
  normalize(company_name) + "|" + normalize(email) -> SHA-256[:40]

Merge priority (highest wins):
  1. Old ERP RMCPL_CUSTOMER_MASTER (customer code, Tally ledger link)
  2. New ERP Tbl_Contact / Tbl_Account_Head (enquiry/BU data)
  3. MPS contacts + distributors (enrichment, email engagement)
  4. ContactSwift contactswift_contacts (field capture, cards, tags)

When two records collide on dedupe_key:
  - Keep the record from the highest-priority source
  - Merge non-null fields from lower-priority sources (fill gaps, no overwrite)
  - Preserve source_system and source_id for audit trail
  - Log every merge for admin review

Run: python -m backend.migrations.data.010_sales_contacts_migration
"""

import asyncio
import hashlib
import json
import logging
import os
import uuid
from datetime import datetime
from typing import Any

import pyodbc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)

# Source priority: lower number = higher priority
SOURCE_PRIORITY = {
    "old_erp": 1,
    "new_erp": 2,
    "mps_catalyst": 3,
    "mps_generated_leads": 4,
    "mps_cosmetics_leads": 5,
    "contactswift": 6,
}

# Apollo and other enrichment providers use placeholder emails when the
# real address hasn't been unlocked yet. These should be treated as
# "no email" for dedup purposes.
PLACEHOLDER_EMAIL_MARKERS = (
    "email_not_unlocked",
    "not_unlocked",
    "domain.com",  # Apollo placeholder
    "no-reply@",
    "noreply@",
    "example.com",
)


def sanitize_email(email: str | None) -> str | None:
    """Return None for known placeholder / junk emails."""
    if not email:
        return None
    low = email.lower().strip()
    for marker in PLACEHOLDER_EMAIL_MARKERS:
        if marker in low:
            return None
    return low

# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------

COMPANY_SUFFIXES = [
    " pvt. ltd.", " pvt ltd", " pvt. ltd", " private limited",
    " limited", " ltd.", " ltd", " llc", " inc.", " inc",
    " corp.", " corp", " co.", " co", " gmbh", " s.a.",
]


def normalize_company(name: str | None) -> str:
    if not name or not name.strip():
        return ""
    norm = name.strip().lower()
    for suffix in COMPANY_SUFFIXES:
        if norm.endswith(suffix):
            norm = norm[: -len(suffix)]
            break
    return norm.strip()


def normalize_email(email: str | None) -> str:
    if not email or not email.strip():
        return ""
    return email.strip().lower()


def make_dedupe_key(company: str | None, email: str | None) -> str | None:
    parts: list[str] = []
    c = normalize_company(company)
    e = normalize_email(email)
    if c:
        parts.append(c)
    if e:
        parts.append(e)
    if not parts:
        return None
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


def split_full_name(full_name: str | None) -> tuple[str, str | None]:
    """Split a full name into (first_name, last_name)."""
    if not full_name or not full_name.strip():
        return ("Unknown", None)
    parts = full_name.strip().split(None, 1)
    first = parts[0]
    last = parts[1] if len(parts) > 1 else None
    return (first, last)


# ---------------------------------------------------------------------------
# Contact staging record
# ---------------------------------------------------------------------------

class StagedContact:
    """Intermediate representation of a contact before insertion."""

    def __init__(
        self,
        source_system: str,
        source_id: str,
        *,
        first_name: str = "Unknown",
        last_name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        title: str | None = None,
        company: str | None = None,
        website: str | None = None,
        linkedin_url: str | None = None,
        contact_type: str = "lead",
        address: str | None = None,
        city: str | None = None,
        state: str | None = None,
        country: str | None = None,
        postal_code: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        tags: list[str] | None = None,
        priority: str = "normal",
        notes: str | None = None,
        card_image_path: str | None = None,
        voice_note_path: str | None = None,
        transcript: str | None = None,
        alternate_emails: list[str] | None = None,
        alternate_phones: list[str] | None = None,
        follow_up_at: datetime | None = None,
        tally_ledger_name: str | None = None,
        email_status: str | None = None,
        email_engagement_score: int = 0,
        distributor_source_id: str | None = None,
    ):
        self.source_system = source_system
        self.source_id = source_id
        self.first_name = first_name
        self.last_name = last_name
        self.email = email
        self.phone = phone
        self.title = title
        self.company = company
        self.website = website
        self.linkedin_url = linkedin_url
        self.contact_type = contact_type
        self.address = address
        self.city = city
        self.state = state
        self.country = country
        self.postal_code = postal_code
        self.latitude = latitude
        self.longitude = longitude
        self.tags = tags
        self.priority = priority
        self.notes = notes
        self.card_image_path = card_image_path
        self.voice_note_path = voice_note_path
        self.transcript = transcript
        self.alternate_emails = alternate_emails
        self.alternate_phones = alternate_phones
        self.follow_up_at = follow_up_at
        self.tally_ledger_name = tally_ledger_name
        self.email_status = email_status
        self.email_engagement_score = email_engagement_score
        self.distributor_source_id = distributor_source_id

        self.full_name = f"{first_name} {last_name or ''}".strip()
        self.dedupe_key = make_dedupe_key(company, email)

    @property
    def priority_rank(self) -> int:
        return SOURCE_PRIORITY.get(self.source_system, 99)


# ---------------------------------------------------------------------------
# Source 1: Old ERP RMCPL_CUSTOMER_MASTER
# ---------------------------------------------------------------------------

async def extract_old_erp_customers(old_erp_conn_str: str) -> list[StagedContact]:
    """Read customers from Old ERP SQL Server via pyodbc.

    SELECT cm.RMCPL_CUST_CD, cm.RMCPL_CUSTOMER_NAME, cm.RMCPL_FACT_CITY,
           cm.RMCPL_OFF_CITY, cm.inserteddate,
           rm.RMCPL_REGION_NAME, dm.RMCPL_DIVISION_NAME
    FROM RMCPL_CUSTOMER_MASTER cm
    LEFT JOIN RMCPL_CUSTOMER_DIV cd ON cm.RMCPL_CUST_CD = cd.CUST_CD
    LEFT JOIN RMCPL_REGION_MASTER rm ON cm.RMCPL_REGION_CD = rm.RMCPL_REGION_CD
    LEFT JOIN RMCPL_DIVISION_MASTER dm ON cd.DIV_CD = dm.RMCPL_DIVISION_CD
    """
    contacts: list[StagedContact] = []
    logger.info("Extracting Old ERP customers...")

    conn = pyodbc.connect(old_erp_conn_str)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT cm.RMCPL_CUST_CD, cm.RMCPL_CUSTOMER_NAME, cm.RMCPL_FACT_CITY,
               cm.RMCPL_OFF_CITY, cm.inserteddate,
               rm.RMCPL_REGION_NAME, dm.RMCPL_DIVISION_NAME
        FROM RMCPL_CUSTOMER_MASTER cm
        LEFT JOIN RMCPL_CUSTOMER_DIV cd ON cm.RMCPL_CUST_CD = cd.CUST_CD
        LEFT JOIN RMCPL_REGION_MASTER rm ON cm.RMCPL_REGION_CD = rm.RMCPL_REGION_CD
        LEFT JOIN RMCPL_DIVISION_MASTER dm ON cd.DIV_CD = dm.RMCPL_DIVISION_CD
    """)

    seen_cust_cds: set[str] = set()
    for row in cursor.fetchall():
        cust_cd = str(row.RMCPL_CUST_CD).strip()
        if cust_cd in seen_cust_cds:
            continue
        seen_cust_cds.add(cust_cd)

        customer_name = (row.RMCPL_CUSTOMER_NAME or "").strip()
        if not customer_name:
            continue

        city = (row.RMCPL_FACT_CITY or row.RMCPL_OFF_CITY or "").strip() or None
        region = (row.RMCPL_REGION_NAME or "").strip() or None
        division = (row.RMCPL_DIVISION_NAME or "").strip() or None
        tags = [division] if division else None

        first_name, last_name = split_full_name(customer_name)
        contacts.append(StagedContact(
            source_system="old_erp",
            source_id=cust_cd,
            first_name=first_name,
            last_name=last_name,
            company=customer_name,
            contact_type="customer",
            city=city,
            state=region,
            country="India",
            tags=tags,
            tally_ledger_name=customer_name,
        ))

    cursor.close()
    conn.close()
    logger.info("Extracted %d Old ERP customers", len(contacts))
    return contacts


# ---------------------------------------------------------------------------
# Source 2: New ERP Tbl_Contact, Tbl_Account_Head
# ---------------------------------------------------------------------------

async def extract_new_erp_contacts(new_erp_conn_str: str) -> list[StagedContact]:
    """Read contacts from New ERP SQL Server via pyodbc."""
    contacts: list[StagedContact] = []
    logger.info("Extracting New ERP contacts...")

    conn = pyodbc.connect(new_erp_conn_str)
    cursor = conn.cursor()

    # Tbl_Contact: name, company, email, phone, designation, city, country
    cursor.execute("""
        SELECT ContactID, ContactName, CompanyName, Email, Phone,
               Designation, City, Country, State
        FROM Tbl_Contact
        WHERE ISNULL(ContactName, '') <> ''
    """)
    for row in cursor.fetchall():
        first_name, last_name = split_full_name(row.ContactName)
        contacts.append(StagedContact(
            source_system="new_erp",
            source_id=f"contact_{row.ContactID}",
            first_name=first_name,
            last_name=last_name,
            email=(row.Email or "").strip() or None,
            phone=(row.Phone or "").strip() or None,
            title=(row.Designation or "").strip() or None,
            company=(row.CompanyName or "").strip() or None,
            contact_type="lead",
            city=(row.City or "").strip() or None,
            state=(row.State or "").strip() or None,
            country=(row.Country or "").strip() or None,
        ))

    # Tbl_Account_Head: company account records
    cursor.execute("""
        SELECT AccountID, AccountName, Email, Phone, City, Country, State
        FROM Tbl_Account_Head
        WHERE ISNULL(AccountName, '') <> ''
    """)
    for row in cursor.fetchall():
        first_name, last_name = split_full_name(row.AccountName)
        contacts.append(StagedContact(
            source_system="new_erp",
            source_id=f"account_{row.AccountID}",
            first_name=first_name,
            last_name=last_name,
            email=(row.Email or "").strip() or None,
            phone=(row.Phone or "").strip() or None,
            company=(row.AccountName or "").strip() or None,
            contact_type="customer",
            city=(row.City or "").strip() or None,
            state=(row.State or "").strip() or None,
            country=(row.Country or "").strip() or None,
        ))

    # Tbl_Employee_Company_Contacts: employee-entered company contacts
    cursor.execute("""
        SELECT EmpContactID, ContactPerson, CompanyName, Email, Mobile,
               Designation, City, Country
        FROM Tbl_Employee_Company_Contacts
        WHERE ISNULL(ContactPerson, '') <> ''
    """)
    for row in cursor.fetchall():
        first_name, last_name = split_full_name(row.ContactPerson)
        contacts.append(StagedContact(
            source_system="new_erp",
            source_id=f"emp_contact_{row.EmpContactID}",
            first_name=first_name,
            last_name=last_name,
            email=(row.Email or "").strip() or None,
            phone=(row.Mobile or "").strip() or None,
            title=(row.Designation or "").strip() or None,
            company=(row.CompanyName or "").strip() or None,
            contact_type="lead",
            city=(row.City or "").strip() or None,
            country=(row.Country or "").strip() or None,
        ))

    cursor.close()
    conn.close()
    logger.info("Extracted %d New ERP contacts", len(contacts))
    return contacts


# ---------------------------------------------------------------------------
# Source 3: MPS Commercial contacts
# ---------------------------------------------------------------------------

async def extract_mps_contacts(mps_db_url: str) -> list[StagedContact]:
    """Read contacts from MPS Commercial PostgreSQL."""
    contacts: list[StagedContact] = []
    logger.info("Extracting MPS Commercial contacts...")

    engine = create_async_engine(mps_db_url)
    async with engine.connect() as conn:
        # NOTE: mps_db contacts table has no c.company column;
        # company is derived from the joined distributor.
        result = await conn.execute(text("""
            SELECT c.id, c.first_name, c.last_name, c.email, c.phone,
                   c.title, c.linkedin_url,
                   c.email_status, c.email_engagement_score,
                   c.distributor_id, d.company_name as distributor_name
            FROM contacts c
            LEFT JOIN distributors d ON c.distributor_id = d.id
        """))
        for row in result.mappings():
            contacts.append(StagedContact(
                source_system="mps_catalyst",
                source_id=str(row["id"]),
                first_name=row["first_name"] or "Unknown",
                last_name=row["last_name"],
                email=row["email"],
                phone=row["phone"],
                title=row["title"],
                company=row["distributor_name"],
                linkedin_url=row["linkedin_url"],
                contact_type="distributor_contact",
                email_status=row["email_status"],
                email_engagement_score=row["email_engagement_score"] or 0,
                distributor_source_id=str(row["distributor_id"]) if row["distributor_id"] else None,
            ))

    await engine.dispose()
    logger.info("Extracted %d MPS contacts", len(contacts))
    return contacts


# ---------------------------------------------------------------------------
# Source 3b: MPS Commercial generated_leads
# ---------------------------------------------------------------------------

async def extract_mps_generated_leads(mps_db_url: str) -> list[StagedContact]:
    """Read lead-generation records from MPS Commercial generated_leads table.

    This is where the bulk of MPS contact data actually lives
    (contacts table only holds 1 row; generated_leads has ~37k rows).
    """
    contacts: list[StagedContact] = []
    logger.info("Extracting MPS generated_leads...")

    engine = create_async_engine(mps_db_url)
    async with engine.connect() as conn:
        result = await conn.execute(text("""
            SELECT
                gl.id, gl.first_name, gl.last_name, gl.full_name,
                gl.email, gl.phone, gl.mobile_phone,
                gl.title, gl.seniority_level, gl.department,
                gl.company_name, gl.company_domain,
                gl.city, gl.state, gl.country,
                gl.linkedin_url, gl.twitter_url,
                gl.lead_source, gl.confidence_score,
                gl.distributor_id, d.company_name AS distributor_name
            FROM generated_leads gl
            LEFT JOIN distributors d ON gl.distributor_id = d.id
        """))
        for row in result.mappings():
            first = row["first_name"]
            last = row["last_name"]
            if not first and row["full_name"]:
                first, last = split_full_name(row["full_name"])

            tags: list[str] = []
            if row["lead_source"]:
                tags.append(f"source:{row['lead_source']}")
            if row["seniority_level"]:
                tags.append(f"seniority:{row['seniority_level']}")
            if row["department"]:
                tags.append(f"dept:{row['department']}")

            contacts.append(StagedContact(
                source_system="mps_generated_leads",
                source_id=str(row["id"]),
                first_name=first or "Unknown",
                last_name=last,
                email=sanitize_email(row["email"]),
                phone=row["phone"] or row["mobile_phone"],
                title=row["title"],
                company=row["company_name"] or row["distributor_name"],
                website=row["company_domain"],
                linkedin_url=row["linkedin_url"],
                contact_type="lead",
                city=row["city"],
                state=row["state"],
                country=row["country"],
                tags=tags or None,
                email_engagement_score=row["confidence_score"] or 0,
                distributor_source_id=(
                    str(row["distributor_id"]) if row["distributor_id"] else None
                ),
            ))

    await engine.dispose()
    logger.info("Extracted %d MPS generated leads", len(contacts))
    return contacts


# ---------------------------------------------------------------------------
# Source 3c: MPS Commercial cosmetics_leads
# ---------------------------------------------------------------------------

async def extract_mps_cosmetics_leads(mps_db_url: str) -> list[StagedContact]:
    """Read the cosmetics_leads table (6k+ enriched cosmetics industry leads).

    Field set is pragmatically introspected — only the columns that
    exist are read. Fields we care about: brand/company, email, phone,
    contact name, title, city, state, country.
    """
    contacts: list[StagedContact] = []
    logger.info("Extracting MPS cosmetics_leads...")

    engine = create_async_engine(mps_db_url)
    async with engine.connect() as conn:
        # Introspect columns once so we tolerate schema drift
        col_result = await conn.execute(text("""
            SELECT column_name FROM information_schema.columns
            WHERE table_schema='public' AND table_name='cosmetics_leads'
        """))
        available = {r[0] for r in col_result.fetchall()}

        def pick(*names: str) -> str | None:
            for n in names:
                if n in available:
                    return n
            return None

        id_col = pick("id")
        brand_col = pick("brand", "brand_name", "company", "company_name")
        email_col = pick("email", "contact_email")
        phone_col = pick("phone", "contact_phone")
        name_col = pick("contact_name", "full_name", "name")
        title_col = pick("title", "contact_title", "role")
        city_col = pick("city")
        state_col = pick("state")
        country_col = pick("country")
        website_col = pick("website", "domain")

        select_cols = [c for c in [
            id_col, brand_col, email_col, phone_col, name_col,
            title_col, city_col, state_col, country_col, website_col,
        ] if c]
        if id_col is None or brand_col is None:
            logger.warning("cosmetics_leads missing id/brand columns, skipping")
            await engine.dispose()
            return contacts

        query = f"SELECT {', '.join(select_cols)} FROM cosmetics_leads"
        result = await conn.execute(text(query))
        for row in result.mappings():
            name_raw = row.get(name_col) if name_col else None
            first, last = split_full_name(name_raw or "")
            contacts.append(StagedContact(
                source_system="mps_cosmetics_leads",
                source_id=str(row[id_col]),
                first_name=first or "Unknown",
                last_name=last,
                email=sanitize_email(row.get(email_col) if email_col else None),
                phone=row.get(phone_col) if phone_col else None,
                title=row.get(title_col) if title_col else None,
                company=row[brand_col],
                website=row.get(website_col) if website_col else None,
                contact_type="lead",
                city=row.get(city_col) if city_col else None,
                state=row.get(state_col) if state_col else None,
                country=row.get(country_col) if country_col else None,
                tags=["industry:cosmetics"],
            ))

    await engine.dispose()
    logger.info("Extracted %d MPS cosmetics leads", len(contacts))
    return contacts


# ---------------------------------------------------------------------------
# Source 4: ContactSwift contacts
# ---------------------------------------------------------------------------

async def extract_contactswift_contacts(cs_db_url: str) -> list[StagedContact]:
    """Read contacts from ContactSwift PostgreSQL (Neon)."""
    contacts: list[StagedContact] = []
    logger.info("Extracting ContactSwift contacts...")

    engine = create_async_engine(cs_db_url)
    async with engine.connect() as conn:
        result = await conn.execute(text("""
            SELECT id, "fullName", company, email, phone, title, website,
                   linkedin, "alternateEmails", "alternatePhones",
                   "cardImage", "voiceNote", transcript,
                   tags, priority, "followUpAt", "textNotes",
                   "locationLat", "locationLng"
            FROM contactswift_contacts
        """))
        for row in result.mappings():
            full_name = row["fullName"] or ""
            first_name, last_name = split_full_name(full_name)

            contacts.append(StagedContact(
                source_system="contactswift",
                source_id=str(row["id"]),
                first_name=first_name,
                last_name=last_name,
                email=row["email"],
                phone=row["phone"],
                title=row["title"],
                company=row["company"],
                website=row["website"],
                linkedin_url=row["linkedin"],
                contact_type="field_contact",
                alternate_emails=row["alternateEmails"],
                alternate_phones=row["alternatePhones"],
                card_image_path=row["cardImage"],
                voice_note_path=row["voiceNote"],
                transcript=row["transcript"],
                tags=row["tags"],
                priority=row["priority"] or "normal",
                follow_up_at=row["followUpAt"],
                notes=row["textNotes"],
                latitude=row["locationLat"],
                longitude=row["locationLng"],
            ))

    await engine.dispose()
    logger.info("Extracted %d ContactSwift contacts", len(contacts))
    return contacts


# ---------------------------------------------------------------------------
# Dedup merge logic
# ---------------------------------------------------------------------------

def merge_staged_contacts(all_contacts: list[StagedContact]) -> list[StagedContact]:
    """Deduplicate contacts across all sources using dedupe_key.

    For records sharing the same dedupe_key:
    1. Sort by source priority (old_erp > new_erp > mps_catalyst > contactswift)
    2. The highest-priority record becomes the canonical entry
    3. Non-null fields from lower-priority records fill gaps in the canonical entry
    4. All merges are logged for admin review

    Returns the list of canonical (merged) contacts.
    """
    buckets: dict[str | None, list[StagedContact]] = {}
    no_key_contacts: list[StagedContact] = []

    for contact in all_contacts:
        if contact.dedupe_key is None:
            no_key_contacts.append(contact)
        else:
            buckets.setdefault(contact.dedupe_key, []).append(contact)

    merged: list[StagedContact] = []
    merge_log: list[dict[str, Any]] = []

    for dedupe_key, group in buckets.items():
        group.sort(key=lambda c: c.priority_rank)
        canonical = group[0]

        if len(group) > 1:
            for lower in group[1:]:
                _fill_gaps(canonical, lower)
                merge_log.append({
                    "dedupe_key": dedupe_key,
                    "canonical_source": canonical.source_system,
                    "canonical_id": canonical.source_id,
                    "merged_source": lower.source_system,
                    "merged_id": lower.source_id,
                    "company": canonical.company,
                    "email": canonical.email,
                })

        merged.append(canonical)

    merged.extend(no_key_contacts)

    if merge_log:
        logger.info(
            "Dedup merge completed: %d canonical records, %d merges performed",
            len(merged) - len(no_key_contacts),
            len(merge_log),
        )
        for entry in merge_log[:20]:
            logger.info(
                "  Merged %s:%s into %s:%s (company=%s, email=%s)",
                entry["merged_source"], entry["merged_id"],
                entry["canonical_source"], entry["canonical_id"],
                entry["company"], entry["email"],
            )
        if len(merge_log) > 20:
            logger.info("  ... and %d more merges", len(merge_log) - 20)

    logger.info(
        "Total contacts after dedup: %d (%d with key, %d without key)",
        len(merged), len(merged) - len(no_key_contacts), len(no_key_contacts),
    )
    return merged


MERGEABLE_FIELDS = [
    "email", "phone", "title", "company", "website", "linkedin_url",
    "address", "city", "state", "country", "postal_code",
    "latitude", "longitude", "tags", "notes", "card_image_path",
    "voice_note_path", "transcript", "alternate_emails", "alternate_phones",
    "tally_ledger_name",
]


def _fill_gaps(canonical: StagedContact, lower: StagedContact) -> None:
    """Fill null fields in canonical with non-null values from lower-priority record."""
    for field in MERGEABLE_FIELDS:
        current = getattr(canonical, field, None)
        incoming = getattr(lower, field, None)
        if current is None and incoming is not None:
            setattr(canonical, field, incoming)

    # Merge tags lists (combine unique)
    if canonical.tags and lower.tags:
        combined = list(set(canonical.tags) | set(lower.tags))
        canonical.tags = combined

    # Merge alternate emails
    if lower.alternate_emails:
        existing = set(canonical.alternate_emails or [])
        existing.update(lower.alternate_emails)
        if canonical.email:
            existing.discard(canonical.email)
        canonical.alternate_emails = list(existing) if existing else None

    # Merge alternate phones
    if lower.alternate_phones:
        existing = set(canonical.alternate_phones or [])
        existing.update(lower.alternate_phones)
        if canonical.phone:
            existing.discard(canonical.phone)
        canonical.alternate_phones = list(existing) if existing else None


# ---------------------------------------------------------------------------
# Load into target database
# ---------------------------------------------------------------------------

async def load_contacts(
    target_db: AsyncSession,
    contacts: list[StagedContact],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, Any]:
    """Insert merged contacts into the sales_contact table.

    Returns migration stats.
    """
    stats = {"inserted": 0, "skipped_no_name": 0, "errors": 0}

    for contact in contacts:
        if not contact.first_name or contact.first_name == "Unknown":
            if not contact.company:
                stats["skipped_no_name"] += 1
                continue

        try:
            await target_db.execute(
                text("""
                    INSERT INTO sales_contact (
                        id, org_node_id, created_by, owner_id,
                        first_name, last_name, full_name, email, phone,
                        title, company, website, linkedin_url,
                        contact_type, address, city, state, country, postal_code,
                        latitude, longitude,
                        alternate_emails, alternate_phones,
                        card_image_path, voice_note_path, transcript,
                        tags, priority, notes,
                        follow_up_at, tally_ledger_name,
                        email_status, email_engagement_score,
                        source_system, source_id, dedupe_key,
                        legacy_distributor_id,
                        is_active, created_at, updated_at
                    ) VALUES (
                        :id, :org_node_id, :created_by, :owner_id,
                        :first_name, :last_name, :full_name, :email, :phone,
                        :title, :company, :website, :linkedin_url,
                        :contact_type, :address, :city, :state, :country, :postal_code,
                        :latitude, :longitude,
                        :alternate_emails, :alternate_phones,
                        :card_image_path, :voice_note_path, :transcript,
                        :tags, :priority, :notes,
                        :follow_up_at, :tally_ledger_name,
                        :email_status, :email_engagement_score,
                        :source_system, :source_id, :dedupe_key,
                        :legacy_distributor_id,
                        true, NOW(), NOW()
                    )
                    ON CONFLICT (dedupe_key) DO UPDATE
                      SET legacy_distributor_id = COALESCE(
                          sales_contact.legacy_distributor_id,
                          EXCLUDED.legacy_distributor_id
                      )
                """),
                {
                    "id": str(uuid.uuid4()),
                    "org_node_id": str(org_node_id),
                    "created_by": str(system_user_id),
                    "owner_id": str(system_user_id),
                    "first_name": contact.first_name,
                    "last_name": contact.last_name,
                    "full_name": contact.full_name,
                    "email": contact.email,
                    "phone": contact.phone,
                    "title": contact.title,
                    "company": contact.company,
                    "website": contact.website,
                    "linkedin_url": contact.linkedin_url,
                    "contact_type": contact.contact_type,
                    "address": contact.address,
                    "city": contact.city,
                    "state": contact.state,
                    "country": contact.country,
                    "postal_code": contact.postal_code,
                    "latitude": contact.latitude,
                    "longitude": contact.longitude,
                    "alternate_emails": (
                        json.dumps(contact.alternate_emails)
                        if contact.alternate_emails else None
                    ),
                    "alternate_phones": (
                        json.dumps(contact.alternate_phones)
                        if contact.alternate_phones else None
                    ),
                    "card_image_path": contact.card_image_path,
                    "voice_note_path": contact.voice_note_path,
                    "transcript": contact.transcript,
                    "tags": (
                        json.dumps(contact.tags) if contact.tags else None
                    ),
                    "priority": contact.priority,
                    "notes": contact.notes,
                    "follow_up_at": contact.follow_up_at,
                    "tally_ledger_name": contact.tally_ledger_name,
                    "email_status": contact.email_status,
                    "email_engagement_score": contact.email_engagement_score,
                    "source_system": contact.source_system,
                    "source_id": contact.source_id,
                    "dedupe_key": contact.dedupe_key,
                    "legacy_distributor_id": contact.distributor_source_id,
                },
            )
            stats["inserted"] += 1
        except Exception:
            logger.exception(
                "Failed to insert contact %s:%s", contact.source_system, contact.source_id,
            )
            stats["errors"] += 1

    await target_db.commit()
    return stats


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    # Connection strings from environment
    old_erp_conn_str = os.environ.get("OLD_ERP_CONN_STR", "")
    new_erp_conn_str = os.environ.get("NEW_ERP_CONN_STR", "")
    mps_db_url = os.environ.get("MPS_DB_URL", "")
    cs_db_url = os.environ.get("CONTACTSWIFT_DB_URL", "")
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001"))
    system_user_id = uuid.UUID(os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001"))

    logger.info("=== Sales Contact Migration ===")
    logger.info("Target DB: %s", target_db_url[:50] + "...")

    # Step 1: Extract from all sources
    all_contacts: list[StagedContact] = []

    if old_erp_conn_str:
        all_contacts.extend(await extract_old_erp_customers(old_erp_conn_str))
    else:
        logger.warning("OLD_ERP_CONN_STR not set, skipping Old ERP extraction")

    if new_erp_conn_str:
        all_contacts.extend(await extract_new_erp_contacts(new_erp_conn_str))
    else:
        logger.warning("NEW_ERP_CONN_STR not set, skipping New ERP extraction")

    if mps_db_url:
        all_contacts.extend(await extract_mps_contacts(mps_db_url))
        all_contacts.extend(await extract_mps_generated_leads(mps_db_url))
        all_contacts.extend(await extract_mps_cosmetics_leads(mps_db_url))
    else:
        logger.warning("MPS_DB_URL not set, skipping MPS extraction")

    if cs_db_url:
        all_contacts.extend(await extract_contactswift_contacts(cs_db_url))
    else:
        logger.warning("CONTACTSWIFT_DB_URL not set, skipping ContactSwift extraction")

    logger.info("Total contacts extracted from all sources: %d", len(all_contacts))

    if not all_contacts:
        logger.warning("No contacts to migrate. Exiting.")
        return

    # Step 2: Dedup merge
    merged = merge_staged_contacts(all_contacts)

    # Step 3: Load into target
    engine = create_async_engine(target_db_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        stats = await load_contacts(session, merged, org_node_id, system_user_id)

    await engine.dispose()

    # Step 4: Report
    logger.info("=== Migration Complete ===")
    logger.info("  Inserted:    %d", stats["inserted"])
    logger.info("  Skipped:     %d", stats["skipped_no_name"])
    logger.info("  Errors:      %d", stats["errors"])


if __name__ == "__main__":
    asyncio.run(main())
