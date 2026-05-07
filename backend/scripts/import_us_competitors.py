"""Import US competitor research results into market_company.

Competitors = companies that manufacture the same/similar chemicals as SCPL
across pharma, HPC, and F&F segments.

Usage:
    cd backend && PYTHONPATH=. DATABASE_URL=postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs \
    python3 scripts/import_us_competitors.py
"""

import asyncio
import json
import re
import sys
import uuid

sys.path.insert(0, "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend")

import app.core.models  # noqa: F401
from app.modules.market.services.normalize import NormalizeService

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL)
sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# ---------------------------------------------------------------------------
# Raw data from 3 research agents (pharma, HPC, F&F)
# Format: (name, city, state, website, verticals, size_tier)
# ---------------------------------------------------------------------------

PHARMA_COMPETITORS = [
    ("Spectrum Chemical Mfg. Corp.", "New Brunswick", "NJ", "https://www.spectrumchemical.com/", ["pharma"], "medium"),
    ("Solvay USA Inc.", "Princeton", "NJ", "https://www.solvay.com/", ["pharma"], "large"),
    ("VanDeMark Chemical Inc.", "Lockport", "NY", "https://vandemark.com/", ["pharma"], "small"),
    ("Niacet Corporation", "Niagara Falls", "NY", "https://www.niacet.com/", ["pharma"], "medium"),
    ("SI Group Inc.", "Schenectady", "NY", "https://siigroup.com/", ["pharma"], "large"),
    ("Croda Inc.", "Mill Hall", "PA", "https://www.croda.com/", ["pharma"], "large"),
    ("W. R. Grace & Co.", "Columbia", "MD", "https://grace.com/", ["pharma"], "large"),
    ("Evonik Industries", "Birmingham", "AL", "https://www.evonik.com/", ["pharma"], "large"),
    ("Chattem Chemicals Inc.", "Chattanooga", "TN", "https://www.chattemchemicals.com/", ["pharma"], "medium"),
    ("Lonza", "Greenwood", "SC", "https://www.lonza.com/", ["pharma"], "large"),
    ("Cambrex Corporation", "East Rutherford", "NJ", "https://www.cambrex.com/", ["pharma"], "large"),
    ("Thermo Fisher Scientific", "Florence", "SC", "https://www.thermofisher.com/", ["pharma"], "large"),
    ("Milliken & Company", "Spartanburg", "SC", "https://www.milliken.com/", ["pharma"], "large"),
    ("Albemarle Corporation", "Charlotte", "NC", "https://www.albemarle.com/", ["pharma"], "large"),
    ("Aurorium", "Indianapolis", "IN", "https://www.aurorium.com/", ["pharma"], "large"),
    ("MilliporeSigma", "St. Louis", "MO", "https://www.sigmaaldrich.com/", ["pharma"], "large"),
    ("Vantage Specialty Chemicals", "Chicago", "IL", "https://www.vantagegrp.com/", ["pharma"], "large"),
    ("Ashland Inc.", "Covington", "KY", "https://www.ashland.com/", ["pharma"], "large"),
    ("Lacamas Laboratories", "Portland", "OR", "https://lacamaslabs.com/", ["pharma"], "small"),
    ("LANXESS Corporation", "Kalama", "WA", "https://lanxess.com/", ["pharma"], "large"),
    ("American Elements", "Los Angeles", "CA", "https://www.americanelements.com/", ["pharma"], "medium"),
    ("Innospec Inc.", "Englewood", "CO", "https://innospec.com/", ["pharma"], "large"),
    ("BASF", "Geismar", "LA", "https://www.basf.com/us/", ["pharma"], "large"),
    ("ALTIVIA Specialty Chemicals", "La Porte", "TX", "https://www.altivia.com/", ["pharma"], "medium"),
    ("Gattefosse USA", "Lufkin", "TX", "https://www.gattefosse.com/", ["pharma"], "medium"),
    ("SEQENS Pharmaceutical Solutions", "Devens", "MA", "https://pharmaceuticals.seqens.com/", ["pharma"], "large"),
    ("Actylis", "Centerville", "UT", "https://actylis.com/", ["pharma"], "medium"),
    ("Agno Pharma", "Eugene", "OR", "https://agnopharma.com/", ["pharma"], "small"),
    ("Symrise Inc.", "Teterboro", "NJ", "https://www.symrise.com/", ["pharma"], "large"),
]

HPC_COMPETITORS = [
    ("Hallstar Beauty", "Chicago", "IL", "https://www.hallstar.com/", ["hpc"], "medium"),
    ("Elementis Specialties", "East Windsor", "NJ", "https://www.elementis.com/", ["hpc"], "large"),
    ("Inolex Inc.", "Philadelphia", "PA", "https://www.inolex.com/", ["hpc"], "medium"),
    ("Pilot Chemical Company", "Cincinnati", "OH", "https://www.pilotchemical.com/", ["hpc"], "medium"),
    ("Stepan Company", "Northfield", "IL", "https://www.stepan.com/", ["hpc"], "large"),
    ("Nouryon", "Houston", "TX", "https://www.nouryon.com/", ["hpc"], "large"),
    ("Lubrizol Corporation", "Wickliffe", "OH", "https://www.lubrizol.com/", ["hpc"], "large"),
    ("Emery Oleochemicals", "Cincinnati", "OH", "https://www.emeryoleo.com/", ["hpc"], "large"),
    ("Sabinsa Corporation", "East Windsor", "NJ", "https://www.sabinsa.com/", ["hpc"], "medium"),
    ("Arch Personal Care Products", "South Plainfield", "NJ", "https://www.archpersonalcareproducts.com/", ["hpc"], "medium"),
    ("Sharon Laboratories", "Ashdod", "NJ", "https://www.sharonlab.com/", ["hpc"], "small"),
    ("Kobo Products Inc.", "South Plainfield", "NJ", "https://www.koboproductsinc.com/", ["hpc"], "small"),
    ("Hampford Research Inc.", "Stratford", "CT", "https://www.hampfordresearch.com/", ["hpc"], "small"),
    ("P2 Science Inc.", "Woodbridge", "CT", "https://www.p2science.com/", ["hpc"], "small"),
    ("Mohawk Labs", "Sinking Spring", "PA", "https://www.mohawklabs.com/", ["hpc"], "small"),
    ("Rita Corporation", "Crystal Lake", "IL", "https://www.ritacorp.com/", ["hpc"], "small"),
    ("Alzo International", "Sayreville", "NJ", "https://www.alzointernational.com/", ["hpc"], "small"),
    ("Penta Manufacturing Co.", "Livingston", "NJ", "https://www.pentamfg.com/", ["hpc"], "small"),
    ("Eastman Chemical Company", "Kingsport", "TN", "https://www.eastman.com/", ["hpc"], "large"),
    ("Dow Inc.", "Midland", "MI", "https://www.dow.com/", ["hpc"], "large"),
    ("DSM-Firmenich", "Parsippany", "NJ", "https://www.dsm-firmenich.com/", ["hpc"], "large"),
    ("Seppic Inc.", "Fairfield", "NJ", "https://www.seppic.com/", ["hpc"], "medium"),
    ("Italmatch Chemicals", "Spotsylvania", "VA", "https://www.italmatch.com/", ["hpc"], "medium"),
    ("McIntyre Group", "University Park", "IL", "https://www.mcintyregroup.com/", ["hpc"], "small"),
    ("Floratech", "Gilbert", "AZ", "https://www.floratech.com/", ["hpc"], "small"),
    ("P&G Chemicals", "Cincinnati", "OH", "https://www.pgchemicals.com/", ["hpc"], "large"),
    ("American Vanguard Corporation", "Newport Beach", "CA", "https://www.amvac.com/", ["hpc"], "medium"),
]

FF_COMPETITORS = [
    ("LANXESS Kalama", "Kalama", "WA", "https://lanxess.com/", ["ff"], "large"),
    ("Symrise Renessenz", "Jacksonville", "FL", "https://www.symrise.com/", ["ff"], "large"),
    ("Treatt USA", "Lakeland", "FL", "https://www.treatt.com/", ["ff"], "medium"),
    ("Bell Flavors & Fragrances", "Middletown", "NY", "https://bellff.com/", ["ff"], "medium"),
    ("Bedoukian Research Inc.", "Danbury", "CT", "https://bedoukian.com/", ["ff"], "medium"),
    ("Florachem Corporation", "Jacksonville", "FL", "https://florachem.com/", ["ff"], "small"),
    ("Advanced Biotech", "Totowa", "NJ", "https://adv-bio.com/", ["ff"], "small"),
    ("Citrus and Allied Essences", "Floral Park", "NY", "https://citrusandallied.com/", ["ff"], "small"),
    ("Berje Inc.", "Carteret", "NJ", "https://berjeinc.com/", ["ff"], "small"),
    ("Synerzine Inc.", "Ellenwood", "GA", "https://www.synerzine.com/", ["ff"], "small"),
    ("Axxence Corporation", "Oakdale", "LA", "https://www.axxence.de/", ["ff"], "small"),
    ("Vigon International", "East Stroudsburg", "PA", "https://www.vigon.com/", ["ff"], "small"),
    ("Excellentia International", "Fairfield", "NJ", "https://excellentiainternational.com/", ["ff"], "small"),
    ("Takasago International USA", "Rockleigh", "NJ", "https://www.takasago.com/", ["ff"], "small"),
    ("Kao Specialties Americas", "High Point", "NC", "https://chemical.kao.com/", ["ff"], "small"),
]

# Round 2: product-specific competitors from targeted research
PHARMA_PRODUCT_COMPETITORS = [
    ("JOST Chemical Co.", "St. Louis", "MO", "https://www.jostchemical.com/", ["pharma"], "medium"),
    ("BioSpectra Inc.", "Bangor", "PA", "https://www.biospectra.us/", ["pharma"], "medium"),
    ("Pfizer CentreOne", "Kalamazoo", "MI", "https://www.pfizercentreone.com/", ["pharma"], "large"),
    ("Neugen Labs LLC", "Tampa", "FL", "https://www.neugenlabs.com/", ["pharma"], "small"),
    ("FAR Chemical", "Palm Bay", "FL", "https://www.far-chemical.com/", ["pharma"], "small"),
    ("Frontier Specialty Chemicals", "Logan", "UT", "https://frontierspecialtychemicals.com/", ["pharma"], "small"),
    ("Graham Chemical Corp.", "Barrington", "IL", "https://www.grahamchemical.com/", ["pharma"], "small"),
    ("Catalent Inc.", "Tampa", "FL", "https://www.catalent.com/", ["pharma"], "large"),
]

HPC_PRODUCT_COMPETITORS = [
    ("Clariant Corporation", "Milford", "DE", "https://www.clariant.com/", ["hpc"], "large"),
]

FF_PRODUCT_COMPETITORS = [
    ("Prinova Aroma Chemicals", "South Plainfield", "NJ", "https://www.prinovaglobal.com/", ["ff"], "medium"),
    ("Alpha Aromatics", "Pittsburgh", "PA", "https://www.alphaaromatics.com/", ["ff"], "small"),
    ("Elan Chemical", "Newark", "NJ", "https://www.elan-chemical.com/", ["ff"], "small"),
    ("The John D. Walsh Company", "Ringwood", "NJ", "https://johndwalsh.com/", ["ff"], "small"),
]

ALL_COMPETITORS = (
    PHARMA_COMPETITORS + HPC_COMPETITORS + FF_COMPETITORS +
    PHARMA_PRODUCT_COMPETITORS + HPC_PRODUCT_COMPETITORS + FF_PRODUCT_COMPETITORS
)

TIER_MAP = {"large": "tier_1", "medium": "tier_2", "small": "tier_3"}

normalizer = NormalizeService()


def _extract_domain(url: str) -> str | None:
    if not url:
        return None
    from urllib.parse import urlparse
    try:
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().lstrip("www.")
        return domain if domain and "." in domain else None
    except Exception:
        return None


async def main():
    # Deduplicate by normalized name, merge verticals
    merged: dict[str, dict] = {}
    for name, city, state, website, verticals, size_tier in ALL_COMPETITORS:
        canonical = NormalizeService.normalize_company_name(name)
        if canonical in merged:
            for v in verticals:
                if v not in merged[canonical]["verticals"]:
                    merged[canonical]["verticals"].append(v)
            # Keep larger tier
            if TIER_MAP.get(size_tier, "tier_3") < merged[canonical]["tier"]:
                merged[canonical]["tier"] = TIER_MAP[size_tier]
        else:
            merged[canonical] = {
                "name": name,
                "city": city,
                "state": state,
                "website": website,
                "verticals": list(verticals),
                "tier": TIER_MAP.get(size_tier, "tier_3"),
            }

    print(f"Unique competitors after dedup: {len(merged)}")

    async with sf() as db:
        # Check which already exist
        existing = (await db.execute(text(
            "SELECT name, id, verticals, relationship_type FROM market_company WHERE country='USA'"
        ))).fetchall()

        existing_by_canonical: dict[str, dict] = {}
        for row in existing:
            cn = NormalizeService.normalize_company_name(row[0])
            existing_by_canonical[cn] = {
                "id": str(row[1]), "name": row[0],
                "verticals": row[2] or [], "relationship_type": row[3],
            }

        inserted = 0
        updated = 0
        skipped = 0

        for canonical, comp in merged.items():
            if canonical in existing_by_canonical:
                ex = existing_by_canonical[canonical]
                # Update: add verticals + set relationship_type to 'competitor' if it's a prospect
                new_verticals = list(set((ex["verticals"] or []) + comp["verticals"]))
                needs_update = (
                    set(new_verticals) != set(ex["verticals"] or [])
                    or ex["relationship_type"] != "competitor"
                )
                if needs_update:
                    await db.execute(text(
                        "UPDATE market_company SET verticals = :v, relationship_type = 'competitor' WHERE id = :id"
                    ), {"v": json.dumps(new_verticals), "id": ex["id"]})
                    updated += 1
                    print(f"  UPDATED: {comp['name']} -> verticals={new_verticals}, relationship=competitor")
                else:
                    skipped += 1
            else:
                # Insert new competitor
                comp_id = str(uuid.uuid4())
                domain = _extract_domain(comp["website"])
                await db.execute(text("""
                    INSERT INTO market_company (
                        id, name, country, website, verticals, company_type,
                        tier, relationship_type, is_existing_customer
                    ) VALUES (
                        :id, :name, 'USA', :website, :verticals, 'manufacturer',
                        :tier, 'competitor', false
                    )
                """), {
                    "id": comp_id,
                    "name": comp["name"],
                    "website": domain or comp["website"],
                    "verticals": json.dumps(comp["verticals"]),
                    "tier": comp["tier"],
                })
                inserted += 1
                print(f"  INSERT: {comp['name']} ({comp['city']}, {comp['state']}) [{', '.join(comp['verticals'])}]")

        await db.commit()

    print(f"\nDone: {inserted} inserted, {updated} updated, {skipped} already correct")


if __name__ == "__main__":
    asyncio.run(main())
