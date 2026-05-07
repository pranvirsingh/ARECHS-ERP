"""
Seed chemistry families and molecules for the market map.
Idempotent: skips if market_chemistry_family is non-empty.

Run: cd backend && python seed_market_chemistry.py
"""
import asyncio

from sqlalchemy import select
from app.core.database import async_session
from app.modules.market.models import MarketChemistryFamily, MarketChemistryMolecule


FAMILIES = [
    {
        "name": "Salicylates",
        "description": "Salicylic acid and its esters/salts",
        "molecules": [
            {"cas": "69-72-7", "iupac": "2-hydroxybenzoic acid", "names": ["salicylic acid"]},
            {"cas": "119-36-8", "iupac": "methyl 2-hydroxybenzoate", "names": ["methyl salicylate", "oil of wintergreen"]},
            {"cas": "118-58-1", "iupac": "benzyl 2-hydroxybenzoate", "names": ["benzyl salicylate"]},
            {"cas": "6064-83-1", "iupac": "hexyl 2-hydroxybenzoate", "names": ["hexyl salicylate"]},
            {"cas": "118-56-9", "iupac": "3,3,5-trimethylcyclohexyl 2-hydroxybenzoate", "names": ["homosalate", "HMS"]},
            {"cas": "118-60-5", "iupac": "2-ethylhexyl 2-hydroxybenzoate", "names": ["octisalate", "ethylhexyl salicylate"]},
            {"cas": "54-21-7", "iupac": "sodium 2-hydroxybenzoate", "names": ["sodium salicylate"]},
            {"cas": "50-78-2", "iupac": "2-acetoxybenzoic acid", "names": ["aspirin", "acetylsalicylic acid"]},
        ],
    },
    {
        "name": "UV Filters",
        "description": "Organic UV absorbers for sun care and personal care",
        "molecules": [
            {"cas": "5466-77-3", "iupac": "2-ethylhexyl (2E)-3-(4-methoxyphenyl)prop-2-enoate", "names": ["octyl methoxycinnamate", "OMC", "octinoxate"]},
            {"cas": "6197-30-4", "iupac": "2-ethylhexyl 2-cyano-3,3-diphenylacrylate", "names": ["octocrylene", "OCR"]},
            {"cas": "131-57-7", "iupac": "2-hydroxy-4-methoxybenzophenone", "names": ["oxybenzone", "benzophenone-3", "BP3"]},
            {"cas": "4065-45-6", "iupac": "5-benzoyl-4-hydroxy-2-methoxybenzenesulfonic acid", "names": ["sulisobenzone", "benzophenone-4", "BP4"]},
        ],
    },
    {
        "name": "Vitamin E Esters",
        "description": "Tocopherol esters used in pharma and cosmetics",
        "molecules": [
            {"cas": "7695-91-2", "iupac": "dl-alpha-tocopheryl acetate", "names": ["tocopheryl acetate", "vitamin E acetate"]},
            {"cas": "58-95-7", "iupac": "d-alpha-tocopheryl acetate", "names": ["d-alpha tocopheryl acetate"]},
        ],
    },
    {
        "name": "Vitamin A Esters",
        "description": "Retinol esters for pharma and cosmetics",
        "molecules": [
            {"cas": "127-47-9", "iupac": "retinyl acetate", "names": ["retinyl acetate", "vitamin A acetate"]},
            {"cas": "79-81-2", "iupac": "retinyl palmitate", "names": ["retinyl palmitate", "vitamin A palmitate"]},
        ],
    },
    {
        "name": "Acetates",
        "description": "Acetic acid esters and salts",
        "molecules": [
            {"cas": "64-19-7", "iupac": "acetic acid", "names": ["acetic acid", "glacial acetic acid"]},
            {"cas": "141-78-6", "iupac": "ethyl acetate", "names": ["ethyl acetate"]},
            {"cas": "127-09-3", "iupac": "sodium acetate", "names": ["sodium acetate"]},
            {"cas": "71-50-1", "iupac": "potassium acetate", "names": ["potassium acetate"]},
        ],
    },
    {
        "name": "Anti-Dandruff Actives",
        "description": "Actives for anti-dandruff and anti-fungal personal care",
        "molecules": [
            {"cas": "13463-41-7", "iupac": "bis(1-hydroxy-2(1H)-pyridinethionato)zinc", "names": ["zinc pyrithione", "ZPTO", "ZPT"]},
            {"cas": "68890-66-4", "iupac": "1-hydroxy-4-methyl-6-(2,4,4-trimethylpentyl)-2(1H)-pyridinone", "names": ["piroctone olamine"]},
        ],
    },
    {
        "name": "Fragrance Compounds",
        "description": "Aroma chemicals for flavor and fragrance",
        "molecules": [
            {"cas": "119-36-8", "iupac": "methyl 2-hydroxybenzoate", "names": ["methyl salicylate (fragrance grade)"]},
            {"cas": "100-52-7", "iupac": "benzaldehyde", "names": ["benzaldehyde"]},
        ],
    },
    {
        "name": "Pharma Intermediates",
        "description": "Active pharmaceutical intermediates",
        "molecules": [
            {"cas": "137-58-6", "iupac": "2-(diethylamino)-N-(2,6-dimethylphenyl)acetamide", "names": ["lidocaine"]},
            {"cas": "93-14-1", "iupac": "3-(2-methoxyphenoxy)-1,2-propanediol", "names": ["guaifenesin", "guaiphenesin"]},
            {"cas": "100-51-6", "iupac": "phenylmethanol", "names": ["benzyl alcohol"]},
        ],
    },
    {
        "name": "Polyquaternium",
        "description": "Conditioning polymers for personal care",
        "molecules": [
            {"cas": "26006-22-4", "iupac": "polyquaternium-7", "names": ["polyquaternium-7"]},
            {"cas": "26062-79-3", "iupac": "poly(diallyldimethylammonium chloride)", "names": ["polyDADMAC", "polyquaternium-6"]},
        ],
    },
]


async def seed():
    async with async_session() as db:
        # Idempotent check
        result = await db.execute(select(MarketChemistryFamily).limit(1))
        if result.scalar_one_or_none():
            print("Chemistry families already seeded. Skipping.")
            return

        print("Seeding chemistry families and molecules...")
        seen_cas = set()  # handle molecules appearing in multiple families

        for fam_data in FAMILIES:
            family = MarketChemistryFamily(
                name=fam_data["name"],
                description=fam_data["description"],
            )
            db.add(family)
            await db.flush()

            for mol_data in fam_data["molecules"]:
                cas = mol_data["cas"]
                if cas in seen_cas:
                    # Molecule already created under another family, skip duplicate
                    print(f"  Skipping duplicate CAS {cas} ({mol_data['names'][0]})")
                    continue
                seen_cas.add(cas)

                molecule = MarketChemistryMolecule(
                    family_id=family.id,
                    cas_number=cas,
                    iupac_name=mol_data["iupac"],
                    common_names=mol_data["names"],
                )
                db.add(molecule)

            print(f"  {fam_data['name']}: {len(fam_data['molecules'])} molecules")

        await db.commit()
        print(f"Done. Seeded {len(FAMILIES)} families.")


if __name__ == "__main__":
    asyncio.run(seed())
