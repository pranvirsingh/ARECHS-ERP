"""US HPC chemical manufacturers — SCPL competitor list.

These are US-based companies that MANUFACTURE the same or similar
chemicals as SCPL (Shivam Chemicals Pvt Ltd):
  - UV filters / sunscreen actives (octisalate, homosalate, avobenzone,
    octocrylene, oxybenzone, ensulizole, bemotrizinol)
  - Salicylates (salicylic acid, methyl/ethyl/amyl/benzyl salicylate)
  - Acetates and specialty esters for cosmetics
  - Cosmetic preservatives (parabens, phenoxyethanol, caprylyl glycol,
    chlorphenesin, IPBC)
  - Oleochemicals and fatty acid esters (emollients, emulsifiers)
  - Surfactants for personal care (sulfates, sulfonates, amphoterics,
    non-ionics)
  - Personal care active ingredients (AHAs, BHAs, vitamins, retinoids)

All companies are tagged:
  company_type = "manufacturer"
  relationship_type = "competitor"
  verticals = ["hpc"]

Data format: list of tuples —
  (name, city, state, website, verticals, size_tier, note)

size_tier values:
  "large"  — >1 000 employees OR >$500M revenue
  "medium" — 100–1 000 employees
  "small"  — <100 employees
"""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.models import (
    MarketCandidate,
    MarketChemistryEdge,
    MarketChemistryFamily,
    MarketCompany,
    MarketEvidence,
    MarketFacility,
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# US HPC Chemical Manufacturers — SCPL competitors
# Format: (name, city, state, website, verticals, size_tier, note)
# ---------------------------------------------------------------------------

_US_HPC_MANUFACTURERS: list[tuple[str, str, str, str, list[str], str, str]] = [

    # =========================================================================
    # TIER 1 — Global multi-business specialty chemical conglomerates
    # with significant US HPC manufacturing footprint
    # =========================================================================

    (
        "BASF Care Chemicals",
        "Florham Park", "NJ",
        "https://www.care.basf.com",
        ["hpc"], "large",
        "US arm of BASF's ~$2B global care chemicals division.  "
        "Manufactures UV filters (Tinosorb, Uvinul series: octocrylene, "
        "homosalate, oxybenzone, octisalate), salicylate esters, C12-C15 "
        "alkyl benzoate, emollients, surfactants (Texapon, Plantacare, "
        "Dehyton), conditioning polymers, and preservatives at plants in "
        "Savannah GA, Freeport TX, and Beaumont TX.  Direct competitor "
        "to SCPL across UV filters and salicylate chemistry.",
    ),
    (
        "Ashland Specialty Ingredients",
        "Wilmington", "DE",
        "https://www.ashland.com",
        ["hpc"], "large",
        "~$2.2B revenue specialty chemicals; manufacturing in Hopewell VA, "
        "Calvert City KY, and Dublin OH.  Personal care actives: salicylic "
        "acid (Salicylic Acid USP), hydroxyethyl cellulose, PVP/VA copolymers, "
        "Styleze film formers, Natrosol rheology modifiers, Benecel "
        "methylcellulose, preservatives (Nipaguard, Microcide), and "
        "conditioning polymers.  Salicylic acid OTC drug manufacture "
        "competes directly with SCPL.",
    ),
    (
        "Evonik Care Solutions",
        "Piscataway", "NJ",
        "https://personal-care.evonik.com",
        ["hpc"], "large",
        "Evonik's personal care division (~$1B revenue); US manufacturing "
        "in Piscataway NJ and Mobile AL.  Portfolio: silicones (DC-5225C, "
        "Abil), ceramides, rhamnolipid biosurfactants, amino acid surfactants "
        "(Tego Betain, Amphotensid), C12-15 alkyl benzoate, octyl palmitate, "
        "isopropyl myristate, phenoxyethanol-based preservative blends, "
        "and rheology modifiers.  Ester chemistry overlaps with SCPL.",
    ),
    (
        "Croda International (US Operations)",
        "Edison", "NJ",
        "https://www.crodabeauty.com",
        ["hpc"], "large",
        "UK-listed specialty chemical manufacturer; US manufacturing in "
        "Edison NJ, Gouda (via Sipo) and Atlas Point DE.  Personal care: "
        "PEG-free emulsifiers (Sinnowax, Arlatone), fatty esters, "
        "lanolin derivatives, lecithins, glycerides, jojoba esters, "
        "quats, proteins, UV dispersions, and sustainable emollients.  "
        "Ester and emulsifier manufacturing competes with SCPL's "
        "acetate and ester lines.",
    ),
    (
        "Clariant Care Chemicals",
        "Charlotte", "NC",
        "https://www.clariant.com/en/Business-Units/Care-Chemicals",
        ["hpc"], "large",
        "Swiss specialty chemical company; US care chemicals manufacturing "
        "in Gendorf (via EU imports) and warehouse/blending in Charlotte NC "
        "and Houston TX.  Surfactants (Hostapon, Genagen), emollients, "
        "emulsifiers (Emulgade, Mulsifan), preservatives (Velsan SC, "
        "Euxyl), conditioning agents, and foam boosters for HPC.",
    ),
    (
        "Lonza Specialty Ingredients",
        "Morristown", "NJ",
        "https://www.lonza.com/personal-care",
        ["hpc"], "large",
        "~$5B revenue Swiss company; US manufacturing in Greenwood SC "
        "and Conroe TX.  Personal care preservatives (Benzalkonium Cl, "
        "DMDM Hydantoin, Phenoxyethanol/Ethylhexylglycerin — Euxyl PE 9010, "
        "Kathon CG/ICP, Methylisothiazolinone, Methylparaben, Propylparaben), "
        "antimicrobial actives, and conditioning agents.  Paraben and "
        "phenoxyethanol manufacture directly overlaps with SCPL.",
    ),
    (
        "Eastman Chemical Company",
        "Kingsport", "TN",
        "https://www.eastman.com",
        ["hpc"], "large",
        "~$9B revenue US chemical manufacturer.  Personal care esters "
        "and solvents: isopropyl myristate, isopropyl palmitate, C12-C15 "
        "alkyl benzoate (Finsolv TN), diethylene glycol monoethyl ether, "
        "propylene carbonate, methyl salicylate (Eastman Salicylate) and "
        "other salicylate esters, triacetyl glycerol, acetate esters, "
        "and biodegradable solvents.  Salicylate and acetate ester capacity "
        "overlaps directly with SCPL's chemistry.",
    ),
    (
        "Dow Personal Care",
        "Midland", "MI",
        "https://www.dow.com/personal-care",
        ["hpc"], "large",
        "~$55B revenue; largest US chemical company.  Personal care: "
        "silicones (DOW CORNING), polyether polyols, Carbowax PEGs, "
        "glycols, Triton X surfactants, UCON fluids, Dowanol solvents, "
        "polyethylene glycol esters, ethyl cellulose, and Cellosize "
        "hydroxyethyl cellulose.  Manufacturing in Midland MI, Stade DE "
        "(imports), and Tarragona Spain (imports).  Broad ester overlap.",
    ),
    (
        "International Flavors & Fragrances (IFF) Cosmetic Actives",
        "New York", "NY",
        "https://www.iff.com/care-ingredients",
        ["hpc"], "large",
        "~$12B revenue; post-merger entity includes Lucas Meyer Cosmetics, "
        "Botanicals, Nourish (Frutarom).  US manufacturing in Hazlet NJ, "
        "South Brunswick NJ, Memphis TN, and Beachwood OH (Lucas Meyer).  "
        "Cosmetic actives: peptides, plant extracts, UV-care actives, "
        "AHA/BHA actives, micro- and nano-encapsulated ingredients, "
        "sensory modifiers, and biosurfactants.",
    ),
    (
        "Givaudan Active Beauty",
        "Vernier", "CH",
        "https://www.givaudan.com/fragrance-beauty/active-beauty",
        ["hpc"], "large",
        "Swiss fragrance/flavor giant; US manufacturing in Cincinnati OH "
        "and East Hanover NJ (Naturex/Soliance R&D).  Active beauty: "
        "marine-sourced actives, peptide complexes, phytoactives, "
        "UV photo-protection molecules, film formers, and biomimetic "
        "ingredients.  US campus competes with SCPL active ingredient lines.",
    ),
    (
        "Solvay Novecare",
        "Cranbury", "NJ",
        "https://www.solvay.com/en/markets/consumer-goods-and-healthcare",
        ["hpc"], "large",
        "Belgian specialty chemical company; US personal care manufacturing "
        "in Baton Rouge LA (Alkyl polyglucoside surfactants, Rhodapon SB), "
        "Greenville SC (sodium lauryl sulfate, SLES), and Houston TX "
        "(specialty surfactants).  Surfactant, emulsifier, and "
        "solubilizer chemistry competes with SCPL specialty ester lines.",
    ),

    # =========================================================================
    # TIER 2 — Focused specialty chemical / active ingredient manufacturers
    # =========================================================================

    (
        "Hallstar Beauty",
        "Chicago", "IL",
        "https://www.hallstarbeauty.com",
        ["hpc"], "medium",
        "~400 employees; specializes in UV filter formulation and "
        "photostability optimization.  US manufacturing in Chicago IL "
        "and Conroe TX.  Key products: homosalate, octisalate (octyl "
        "salicylate), octyl methoxycinnamate (octinoxate), bemotrizinol "
        "(Tinosorb S analog), avobenzone photostabilizers, and lipid "
        "emollients.  One of SCPL's most direct US competitors in "
        "UV filter salicylate esters.",
    ),
    (
        "SOLVAY USA (Specialty Polymers & HPC)",
        "Alpharetta", "GA",
        "https://www.solvay.com",
        ["hpc"], "large",
        "Specialty polymers and HPC ingredients arm; US mfg in Augusta GA.  "
        "Carbopol/Ultrez polyacrylate rheology modifiers, Aculyn acrylates "
        "copolymers, Salcare SC 96 conditioning polymers, and guar "
        "derivatives for personal care.",
    ),
    (
        "Elementis Specialties",
        "Hightstown", "NJ",
        "https://www.elementis.com/personal-care",
        ["hpc"], "medium",
        "~1 200 employees; UK-listed specialty chemicals; US manufacturing "
        "in Highstown NJ and Newberry SC.  Personal care: rheology modifiers "
        "(Bentone, Laponite), wax emulsions, castor oil derivatives, "
        "oxidized polyethylene, and speciality esters.  Ester and wax "
        "chemistry overlaps with SCPL.",
    ),
    (
        "Vantage Specialty Chemicals",
        "Gurnee", "IL",
        "https://www.vantagespecialtychemicals.com",
        ["hpc"], "medium",
        "~600 employees; private equity-owned specialty oleochemical "
        "manufacturer.  US manufacturing in Gurnee IL, Mauldin SC, and "
        "Port Newark NJ.  Products: glycerine, fatty acid esters (isopropyl "
        "palmitate, octyl palmitate, cetyl esters), wax blends, fatty "
        "alcohols, cosmetic actives, and the Jeen International personal care "
        "portfolio (acquired 2022).  Ester and oleochemical lines "
        "directly compete with SCPL.",
    ),
    (
        "Lubrizol Life Science — Beauty",
        "Wickliffe", "OH",
        "https://www.lubrizol.com/Life-Science/Beauty",
        ["hpc"], "large",
        "Berkshire Hathaway subsidiary; ~$6.8B revenue; personal care "
        "division at Wickliffe OH and Brecksville OH.  Carbopol, "
        "Pemulen, Noveon, Tego polymers, Soluvita vitamin esters, "
        "Schercemol esters (isopropyl myristate, octyl palmitate, "
        "cetyl lactate, propylene glycol dicaprylate), Schercoquat "
        "quats, and preservative blends.  Ester portfolio overlaps with SCPL.",
    ),
    (
        "Innospec Performance Chemicals",
        "Englewood", "CO",
        "https://www.innospecinc.com/our-markets/personal-care",
        ["hpc"], "medium",
        "~1 700 employees; US manufacturing in Ellesmere Port UK (imports) "
        "and Ellsmere UK; US HQ in Englewood CO.  Personal care surfactants: "
        "INCI Iselux, Amphionic XL, amine oxides, betaines, fatty acid "
        "alkanolamides, and specialty hair care actives (Mackernium, "
        "Mackam surfactants).",
    ),
    (
        "Nouryon (US HPC operations)",
        "Chicago", "IL",
        "https://www.nouryon.com/personal-care",
        ["hpc"], "large",
        "Former AkzoNobel Specialty Chemicals; ~$5B revenue; US manufacturing "
        "in Marietta PA, Brodhead WI, and Memphis TN.  Personal care: "
        "Ethomeen/Ethomid ethoxylates, Armeen amines, Amidex fatty acid "
        "amides, Armoslip slip additives, Arquad quats, sodium stearoyl "
        "glutamate, Dissolvine chelating agents, and Bermocoll EHEC.",
    ),
    (
        "Stepan Company",
        "Northfield", "IL",
        "https://www.stepan.com/personal-care",
        ["hpc"], "large",
        "~$2.5B revenue US-listed public company; manufacturing in Maywood NJ, "
        "Elwood IL, Millsdale IL, Winder GA, Wessington Springs SD, and "
        "Longview TX.  Personal care surfactants: sodium lauryl sulfate, "
        "SLES, ammonium lauryl sulfate, cocamidopropyl betaine, cocoamide DEA, "
        "MEA, cocamide MIPA, amphoacetates, and sulfosuccinates.  "
        "Broad US surfactant manufacturer competing with SCPL surfactant lines.",
    ),
    (
        "Galaxy Surfactants USA",
        "Parsippany", "NJ",
        "https://www.galaxysurfactants.com",
        ["hpc"], "large",
        "India-based but with US sales and distribution HQ in Parsippany NJ; "
        "manufacturing in India with US customer base.  Mild surfactants: "
        "sodium methyl cocoyl taurate, sodium lauroyl sarcosinate, "
        "cocamidopropyl betaine, glucosides (Tego SML, Caprylyl/Capryl Glucoside), "
        "fatty acid esters, and specialty emulsifiers.",
    ),
    (
        "Inolex Chemical Company",
        "Philadelphia", "PA",
        "https://www.inolex.com",
        ["hpc"], "medium",
        "~150 employees; US manufacturer in Philadelphia PA since 1896.  "
        "Specialty cosmetic esters and emollients: Lexol isopropyl "
        "palmitate, Lexemul T glyceryl stearate, Lanol C phenyl trimethicone "
        "replacements, Lexest fatty esters, Lexamine conditioning agents, "
        "LexFeel silicone alternatives, and LexFilm biopolymer emulsifiers.  "
        "Direct competitor in ester chemistry.",
    ),
    (
        "Calumet Specialty Products (Personal Care)",
        "Indianapolis", "IN",
        "https://www.calumetspecialty.com",
        ["hpc"], "large",
        "~$3.5B revenue US-listed specialty hydrocarbon company; personal care "
        "manufacturing at Princeton LA and San Antonio TX.  Products: "
        "cosmetic white mineral oils (Drakeol), petrolatum USP/NF grades, "
        "microcrystalline waxes (Multiwax), paraffin waxes, and specialty "
        "naphthenics for personal care.",
    ),
    (
        "Berje Inc.",
        "Bloomfield", "NJ",
        "https://www.berje.com",
        ["hpc"], "small",
        "~50 employees; specialty aroma chemical and cosmetic ingredient "
        "manufacturer/importer in Bloomfield NJ.  Products: methyl salicylate, "
        "amyl salicylate, benzyl salicylate, isoamyl salicylate, hexyl "
        "salicylate, and other salicylate esters for fragrance and cosmetics.  "
        "One of SCPL's most direct US competitors in salicylate ester chemistry.",
    ),
    (
        "Bedoukian Research",
        "Danbury", "CT",
        "https://www.bedoukian.com",
        ["hpc"], "small",
        "~80 employees; specialty aroma chemicals manufacturer in Danbury CT.  "
        "Produces methyl salicylate, benzyl salicylate, and other salicylate "
        "esters used in cosmetics and personal care fragrance formulations.  "
        "ISO 9001 certified.",
    ),
    (
        "Penta Manufacturing Company",
        "Livingston", "NJ",
        "https://www.pentamfg.com",
        ["hpc"], "small",
        "~50 employees; specialty chemical manufacturer in Livingston NJ.  "
        "Broad cosmetic ingredient portfolio: salicylic acid USP/NF, "
        "methyl salicylate, benzyl salicylate, methyl and ethyl paraben, "
        "phenoxyethanol, glycolic acid, lactic acid, citric acid, "
        "panthenol, biotin, and several hundred personal care raw materials.  "
        "Broad overlap with SCPL across salicylates and preservatives.",
    ),
    (
        "Spectrum Chemical Mfg. Corp.",
        "New Brunswick", "NJ",
        "https://www.spectrumchemical.com",
        ["hpc"], "medium",
        "~300 employees; US manufacturer and distributor of fine "
        "chemicals including personal care actives.  USP/NF grades: "
        "salicylic acid, sodium salicylate, methyl paraben, propyl paraben, "
        "benzyl alcohol, phenoxyethanol, glycerin USP, and specialty "
        "organic acids.  Manufacturing in Gardena CA and New Brunswick NJ.",
    ),
    (
        "Acme-Hardesty Company (Jacob Stern & Sons)",
        "Blue Bell", "PA",
        "https://www.acme-hardesty.com",
        ["hpc"], "medium",
        "~200 employees; US oleochemical manufacturer and distributor in "
        "Blue Bell PA.  Fatty acids, fatty acid esters, glycerine, "
        "stearic acid, oleic acid, lauric acid, castor oil and derivatives "
        "(ricinoleic acid, 12-hydroxystearic acid), and specialty waxes.  "
        "Oleochemical ester lines compete with SCPL.",
    ),
    (
        "Emery Oleochemicals",
        "Cincinnati", "OH",
        "https://www.emeryoleo.com",
        ["hpc"], "large",
        "~800 employees; US oleochemical and ester manufacturer at Cincinnati "
        "OH.  Fatty acid esters: isopropyl palmitate, myristyl myristate, "
        "cetyl palmitate, glyceryl stearate, PEG glyceryl fatty esters, "
        "polyol esters, and specialty lubricant esters.  Cosmetic ester "
        "portfolio overlaps with SCPL.",
    ),
    (
        "Brenntag North America (as UV filter manufacturer via Schulke)",
        "Ewing Township", "NJ",
        "https://www.schulke-mayr.com",
        ["hpc"], "medium",
        "Schulke USA (subsidiary of German Schulke & Mayr); US operations "
        "in Ewing Township NJ.  Manufactures and distributes cosmetic "
        "preservative systems: euxyl K 400 (phenoxyethanol + methylparaben), "
        "euxyl PE 9010, Nipaguard BCB, and antimicrobial actives.  "
        "Preservative chemistry directly competes with SCPL.",
    ),
    (
        "Arch Personal Care (ITW)",
        "South Charleston", "WV",
        "https://www.archpersonalcare.com",
        ["hpc"], "medium",
        "~500 employees; specialty personal care actives manufacturer in "
        "South Charleston WV.  Products: IPBC (Iodopropynyl "
        "butylcarbamate — Proxel), DMDM hydantoin, imidazolidinyl urea, "
        "DMDM, chlorphenesin, MIT/CMIT preservatives, and specialty "
        "actives including sunscreen actives.  Preservative manufacturing "
        "competes directly with SCPL.",
    ),
    (
        "Galaxy Chemical Corporation",
        "Plainsboro", "NJ",
        "https://www.galaxychems.com",
        ["hpc"], "small",
        "~40 employees; fine chemical and cosmetic raw material "
        "manufacturer/supplier in Plainsboro NJ.  Specialty esters, "
        "glycols, preservatives, and surfactants for personal care.  "
        "Carries salicylic acid, salicylate esters, and glycol ethers.",
    ),
    (
        "Pilot Chemical Company",
        "Cincinnati", "OH",
        "https://www.pilotchemical.com",
        ["hpc"], "medium",
        "~300 employees; US specialty surfactant manufacturer in "
        "Cincinnati OH and Santa Fe Springs CA.  Amphoteric surfactants "
        "(Amphotergent, Comperlan), amine oxides, phosphate esters, "
        "sulfosuccinates, betaines, and custom surfactant synthesis.  "
        "Surfactant lines overlap with SCPL specialty chemistry.",
    ),
    (
        "Italmatch Chemicals (US HPC)",
        "Greenville", "SC",
        "https://www.italmatch.com/personal-care",
        ["hpc"], "medium",
        "Italian-origin specialty chemical company; US operations in "
        "Greenville SC.  Personal care actives: zinc pyrithione (anti-dandruff), "
        "sodium pyrithione, climbazole, ciclopirox olamine, piroctone olamine "
        "(Octopirox), selenium disulfide.  Anti-dandruff actives compete "
        "with SCPL chemistry for scalp care OTC drug actives.",
    ),
    (
        "Cosphatec GmbH (US operations via Centerchem)",
        "Norwalk", "CT",
        "https://www.centerchem.com",
        ["hpc"], "small",
        "Centerchem (Norwalk CT) US distribution arm for Cosphatec Germany.  "
        "Preservatives: Cosgard (benzyl alcohol + DHA), Geogard ECT, "
        "Ecocert-approved preservation systems, and phenylpropanol-based "
        "preservatives.  Natural preservative chemistry competes with SCPL.",
    ),
    (
        "Univar Solutions (as manufacturer via custom blending)",
        "Downers Grove", "IL",
        "https://www.univarsolutions.com",
        ["hpc"], "large",
        "~$10B revenue; world's largest chemical distributor with US "
        "blending/manufacturing operations.  Manufactures preservative "
        "blends and surfactant concentrates at Solution Centers nationwide.  "
        "Not a SCPL-direct competitor in synthesis, but competes in "
        "formulated preservative and UV filter blends at the commercial level.",
    ),

    # =========================================================================
    # TIER 3 — UV filter specialists and salicylate pure-plays
    # =========================================================================

    (
        "SUNCROS (DSM Nutritional Products Personal Care)",
        "Parsippany", "NJ",
        "https://www.dsm.com/personal-care",
        ["hpc"], "large",
        "DSM (now Firmenich-DSM) personal care division; US operations in "
        "Parsippany NJ.  Sunscreen actives: Parsol 1789 (avobenzone), "
        "Parsol SLX (polysilicone-15), Parsol TX (bis-ethylhexyloxyphenol "
        "methoxyphenyl triazine), Tinosorb M analog actives; vitamins "
        "(Ester-C, Niacinamide), Pepha-Tight, and cosmetic bioactives.  "
        "UV filter synthesis directly competes with SCPL.",
    ),
    (
        "Symrise (US HPC operations)",
        "Teterboro", "NJ",
        "https://www.symrise.com/cosmetic-ingredients",
        ["hpc"], "large",
        "German flavor/fragrance/cosmetic ingredient company; US manufacturing "
        "at Teterboro NJ and Holzminden DE (imports).  Cosmetic actives: "
        "SymHair Force, SymSave H (preservatives), SymOcide PS, "
        "Dragosantol (salicylate-class actives), UV boosters, "
        "encapsulated actives, and skin tone actives.  Salicylate and "
        "preservative chemistry competes with SCPL.",
    ),
    (
        "Thor Personal Care (Actives)",
        "Spartanburg", "SC",
        "https://www.thor.com/personal-care",
        ["hpc"], "medium",
        "~900 employees; UK-origin specialty chemical company; US "
        "manufacturing in Spartanburg SC.  Cosmetic preservatives: "
        "Acticide MBS (CMIT/MIT), Acticide SPX (phenoxyethanol), "
        "Acticide DP (DMDM hydantoin), Microcare PE, and IPBC actives.  "
        "Preservative manufacturing directly competes with SCPL.",
    ),
    (
        "Sharon Laboratories USA",
        "Islandia", "NY",
        "https://www.sharon-labs.com",
        ["hpc"], "medium",
        "Israeli-origin; US operations in Islandia NY.  Specialty "
        "preservative systems: Sharon-RX (caprylyl glycol + phenoxyethanol), "
        "Sharomix (multi-component preservation blends), Geogard Ultra, "
        "and Optiphen series.  Broad preservation chemistry competes "
        "with SCPL paraben alternatives.",
    ),
    (
        "Kobo Products",
        "South Plainfield", "NJ",
        "https://www.koboproductsinc.com",
        ["hpc"], "medium",
        "~200 employees; US manufacturer of cosmetic pigments and "
        "sunscreen dispersions in South Plainfield NJ.  Products: "
        "surface-treated titanium dioxide, zinc oxide UV dispersions, "
        "organic UV filter dispersions (avobenzone, octinoxate), "
        "boron nitride powders, and UV-boosting dispersant systems.  "
        "UV filter dispersion manufacturing overlaps with SCPL.",
    ),
    (
        "Alzo International",
        "Matawan", "NJ",
        "https://www.alzo.com",
        ["hpc"], "small",
        "~60 employees; US specialty cosmetic ester manufacturer in "
        "Matawan NJ since 1960.  Products: Acetulan (acetylated lanolin), "
        "Dermol 105 (octyl palmitate), Dermol 200 (isopropyl myristate), "
        "Ceraphyl 50 (isostearyl neopentanoate), Dermol 108 (C12-15 alkyl "
        "benzoate), specialty acetates, and PEG esters.  Acetate and "
        "benzoate ester chemistry directly competes with SCPL.",
    ),
    (
        "Brooks Industries",
        "South Plainfield", "NJ",
        "https://www.brooksindustries.com",
        ["hpc"], "small",
        "~70 employees; US manufacturer of protein hydrolysates and "
        "specialty cosmetic actives in South Plainfield NJ.  "
        "Hydrolyzed proteins (collagen, silk, keratin, wheat), "
        "amino acid derivatives, panthenol, biotin, and specialty "
        "quaternized proteins for hair and skin care.",
    ),
    (
        "Hampford Research (HRI)",
        "Stratford", "CT",
        "https://www.hampfordresearch.com",
        ["hpc"], "small",
        "~50 employees; specialty UV filter and photoprotection chemical "
        "manufacturer in Stratford CT.  Manufactures: Mexoryl SX "
        "(ecamsule), Mexoryl XL (drometrizole trisiloxane), photo-stable "
        "UV filter combinations, and custom UV filter chemistry.  "
        "Direct UV filter competitor to SCPL.",
    ),
    (
        "Floratech (Cargill Beauty)",
        "Chandler", "AZ",
        "https://www.floratech.com",
        ["hpc"], "medium",
        "~150 employees; jojoba and botanical ester manufacturer in "
        "Chandler AZ; acquired by Cargill.  Products: jojoba esters "
        "(hydrogenated jojoba oil), jojoba beads, simmondsia chinensis "
        "seed oil, macadamia oil derivatives, oleyl/cetyl esters, and "
        "water-dispersible emollients.  Ester manufacturing competes with SCPL.",
    ),
    (
        "Seppic Inc. (US operations)",
        "Fairfield", "NJ",
        "https://www.seppic.com/en",
        ["hpc"], "medium",
        "French specialty chemical company (Air Liquide subsidiary); "
        "US operations in Fairfield NJ and manufacturing in France (imports).  "
        "Emulsifiers: Montanov series (C14-22 alcohol + C12-20 alkyl glucoside), "
        "Simulgel and Sepifilm polymers, Sepitonic actives, and "
        "specialty surfactants.  Emulsifier and ester chemistry "
        "overlaps with SCPL.",
    ),
    (
        "Sabinsa Corporation",
        "East Windsor", "NJ",
        "https://www.sabinsa.com",
        ["hpc"], "medium",
        "~400 employees; US manufacturer of cosmetic and nutraceutical "
        "actives in East Windsor NJ and Payson UT.  Products: LactoSpore "
        "probiotic, CoQ10, ferulic acid, kojic acid, salicylic acid USP, "
        "niacinamide, L-ascorbic acid, and specialty botanical extracts.  "
        "Salicylic acid and cosmetic active manufacturing competes with SCPL.",
    ),
    (
        "Lucas Meyer Cosmetics (IFF subsidiary)",
        "Maywood", "NJ",
        "https://cosmetics.iff.com",
        ["hpc"], "medium",
        "~200 employees; specialty cosmetic active manufacturer; now part "
        "of IFF.  US manufacturing in Maywood NJ.  Products: Easyliance "
        "film former, Hyalurosmooth HA derivative, Lys'lastin elastin "
        "booster, Syn-Ake peptide, and UV photostabilization boosters.  "
        "Active ingredient manufacturing overlaps with SCPL HPC actives.",
    ),
    (
        "Southern Chemical Corporation",
        "Atlanta", "GA",
        "https://www.southernchemical.com",
        ["hpc"], "medium",
        "~150 employees; US specialty chemical manufacturer in Atlanta GA.  "
        "Personal care surfactants, fatty alcohols, and ester intermediates "
        "for cosmetics.  Sodium lauryl sulfate, cetyl alcohol, stearyl "
        "alcohol, and glycol esters.",
    ),
    (
        "Kirk-Othmer (now INEOS Joliet)",
        "Joliet", "IL",
        "https://www.ineosenterprises.com",
        ["hpc"], "large",
        "INEOS Enterprises USA; manufacturing in Joliet IL.  "
        "Acetic acid and acetate esters (ethyl acetate, butyl acetate, "
        "isopropyl acetate, glycol diacetate) that feed into cosmetic "
        "nail care and fragrance.  Acetate chemistry overlaps with SCPL.",
    ),
    (
        "The Innovation Company (TIC)",
        "Totowa", "NJ",
        "https://www.theinnovationcompany.com",
        ["hpc"], "small",
        "~60 employees; US specialty cosmetic ingredient blender in "
        "Totowa NJ.  Pre-dispersed UV filters, encapsulated actives, "
        "sunscreen booster blends, and ready-to-formulate active "
        "ingredient systems including octinoxate, avobenzone, and "
        "octisalate dispersions.",
    ),
    (
        "McIntyre Group",
        "University Park", "IL",
        "https://www.mcintyregroup.com",
        ["hpc"], "medium",
        "~200 employees; US specialty surfactant and cosmetic chemical "
        "manufacturer in University Park IL.  Products: McIntyre Polymers "
        "(conditioning polymers), Mackam betaines, Mackernium cationic "
        "conditioners, Mackine amine oxides, Mackol fatty alcohols, and "
        "specialty esters.  Conditioning agent and ester manufacturing "
        "overlaps with SCPL.",
    ),
    (
        "Rita Corporation",
        "Crystal Lake", "IL",
        "https://www.ritacorp.com",
        ["hpc"], "small",
        "~80 employees; US specialty cosmetic ester manufacturer in "
        "Crystal Lake IL.  Products: RITA IPM (isopropyl myristate), "
        "RITA IPP (isopropyl palmitate), RITA EGMS (glycol stearate), "
        "RITA GMS (glyceryl stearate), RITA CA (cetyl acetate), "
        "RITA OCTYL SALICYLATE (octisalate), and benzyl benzoate.  "
        "One of the most direct US competitors to SCPL in ester and "
        "UV filter salicylate chemistry.",
    ),
    (
        "ChemRite Copak",
        "Wheeling", "IL",
        "https://www.chemrite.com",
        ["hpc"], "small",
        "~40 employees; US cosmetic chemical contract manufacturer and "
        "ingredient supplier in Wheeling IL.  Salicylates, preservatives, "
        "specialty esters, and custom blend manufacturing for personal care.",
    ),
    (
        "Lubgard / Esterchem (Ethox Chemicals)",
        "Greenville", "SC",
        "https://www.ethox.com",
        ["hpc"], "medium",
        "~150 employees; US specialty chemical manufacturer in Greenville SC.  "
        "Ethoxylated fatty esters, polyol esters, sorbitan esters (Span/Tween "
        "equivalents), oleochemical derivatives, and specialty emulsifiers "
        "for personal care.  Ester and emulsifier chemistry overlaps with SCPL.",
    ),
    (
        "Mohawk Laboratories",
        "Cherry Hill", "NJ",
        "https://www.mohawklabs.com",
        ["hpc"], "small",
        "~30 employees; specialty cosmetic chemical manufacturer and "
        "distributor in Cherry Hill NJ.  Salicylic acid and BHA-based "
        "actives, AHA blends, glycolic acid, lactic acid, mandelic acid, "
        "and specialty personal care acids.",
    ),
    (
        "American Vanguard Corporation (AMVAC)",
        "Newport Beach", "CA",
        "https://www.amvac.com",
        ["hpc"], "medium",
        "US specialty chemical manufacturer.  Produces active pharmaceutical "
        "and cosmetic-grade zinc pyrithione (anti-dandruff active), "
        "sodium pyrithione, and zinc omadine for OTC shampoos and "
        "personal care.  Anti-dandruff active competes with SCPL.",
    ),
    (
        "Aceto Corporation",
        "Lake Success", "NY",
        "https://www.aceto.com",
        ["hpc"], "medium",
        "~250 employees; US specialty chemical sourcing and distribution "
        "company.  Sources and distributes salicylic acid, salicylate "
        "esters, parabens, and specialty cosmetic actives in the US market.  "
        "Intermediary competitor to SCPL on pricing for salicylates.",
    ),
    (
        "Solvents & Intermediates (TCI America)",
        "Portland", "OR",
        "https://www.tcichemicals.com",
        ["hpc"], "medium",
        "Japanese-origin specialty chemical manufacturer; US manufacturing "
        "and distribution in Portland OR.  Fine chemical production including "
        "salicylate esters, amino acid derivatives, glycol esters, "
        "and specialty actives for cosmetics R&D and scale-up.",
    ),
    (
        "Acros Organics (Thermo Fisher)",
        "Fair Lawn", "NJ",
        "https://www.thermofisher.com/acros",
        ["hpc"], "large",
        "Thermo Fisher subsidiary; manufactures and distributes research "
        "and industrial-grade cosmetic actives including salicylic acid, "
        "methyl/ethyl/benzyl/amyl salicylate, parabens, and phenoxyethanol.  "
        "US distribution center in Fair Lawn NJ.  Primarily R&D scale "
        "but competes for small-batch orders.",
    ),
    (
        "P2 Science",
        "Woodbridge", "CT",
        "https://www.p2science.com",
        ["hpc"], "small",
        "~40 employees; green chemistry startup in Woodbridge CT.  "
        "Manufactures sustainable terpene-derived esters, emollients, "
        "and surfactant building blocks for personal care using "
        "terpene ozonolysis.  Specialty emollient ester chemistry "
        "competing with SCPL acetate and ester lines.",
    ),

    # =========================================================================
    # TIER 4 — Large oleochemical / surfactant players with personal care arms
    # =========================================================================

    (
        "P&G Chemicals",
        "Cincinnati", "OH",
        "https://www.pgchemicals.com",
        ["hpc"], "large",
        "Procter & Gamble's chemicals division; US manufacturing in "
        "Cincinnati OH and Bayport TX.  Fatty alcohol C12-C18, fatty acids, "
        "glycerin, methyl esters, and specialty oleochemicals.  Supplies "
        "the broader HPC industry with oleochemical building blocks "
        "that compete with SCPL's acetate precursor supply chain.",
    ),
    (
        "Wilmar International (Americas) / IOI Oleochemicals",
        "Savannah", "GA",
        "https://www.ioioleo.com",
        ["hpc"], "large",
        "Malaysian-origin oleochemical manufacturer; US operations via "
        "IOI Oleo GmbH imports and Savannah GA distribution.  Fatty acids, "
        "glycerin USP, stearic acid, palmitic acid, lauric acid, and "
        "their methyl esters — feedstock for cosmetic ester synthesis "
        "competing with SCPL.",
    ),
    (
        "Procter & Gamble Chemicals — Methyl Esters",
        "Cincinnati", "OH",
        "https://www.pgchemicals.com/methyl-esters",
        ["hpc"], "large",
        "P&G Chemicals unit producing methyl esters (C8-C18) from "
        "renewable fatty acids in Cincinnati OH.  These are direct "
        "precursors to cosmetic esters including acetate intermediates "
        "that SCPL manufactures downstream.",
    ),
    (
        "Godrej Agrovet (US distribution via Godrej N America)",
        "New York", "NY",
        "https://www.godrejagrovet.com",
        ["hpc"], "large",
        "Indian conglomerate with US office; distributes oleochemicals "
        "including fatty alcohols and glycerine from Indian manufacturing "
        "into the US HPC market — competing with SCPL on oleochemical "
        "derivatives.",
    ),
    (
        "Twin Rivers Technologies",
        "Quincy", "MA",
        "https://www.twinriverstechnologies.com",
        ["hpc"], "medium",
        "~300 employees; US manufacturer of industrial and personal care "
        "fatty acids, tall oil, and pine chemicals at Quincy MA and "
        "Panama City FL.  Tall oil fatty acids, rosin derivatives, "
        "and specialty esters overlap with cosmetic ester chemistry.",
    ),
    (
        "Arizona Chemical (now Kraton)",
        "Jacksonville", "FL",
        "https://www.kraton.com",
        ["hpc"], "large",
        "Kraton Polymers; US manufacturing in Jacksonville FL and "
        "Savannah GA.  Tall oil rosins, abietic acid, dihydroabietic acid, "
        "hydrogenated rosin esters (glycerol ester of rosin) used in "
        "cosmetics; dehydroabietic acid-based UV filter precursors; "
        "and fatty acids for ester synthesis.",
    ),

]


# Chemistry families relevant to SCPL competitor analysis
_COMPETITOR_FAMILY_PATTERNS = [
    "uv filter",
    "salicylat",
    "preservat",
    "surfactant",
    "ester",
    "emulsif",
    "oleochem",
    "acetate",
    "anti-dandruff",
    "paraben",
    "phenoxyethanol",
]


class USHPCManufacturersAdapter(BaseAdapter):
    """Adapter for US-based HPC chemical manufacturers competing with SCPL.

    Loads a curated list of US manufacturers of UV filters, salicylates,
    preservatives, esters, surfactants, and oleochemicals for the HPC industry.
    All companies are tagged company_type='manufacturer',
    relationship_type='competitor'.
    """

    source_type = "us_hpc_manufacturers"

    def __init__(self, db: AsyncSession):
        super().__init__(db)
        self._normalizer = NormalizeService()
        self._target_families: list[MarketChemistryFamily] = []

    async def _load_target_families(self) -> None:
        """Load chemistry families matching HPC/competitor patterns from DB."""
        result = await self.db.execute(select(MarketChemistryFamily))
        all_families = result.scalars().all()

        for fam in all_families:
            fam_lower = fam.name.lower()
            for pattern in _COMPETITOR_FAMILY_PATTERNS:
                if pattern in fam_lower:
                    self._target_families.append(fam)
                    break

        if self._target_families:
            names = [f.name for f in self._target_families]
            logger.info(
                "US HPC Manufacturers: loaded %d target families: %s",
                len(names), names,
            )
        else:
            logger.warning(
                "US HPC Manufacturers: no matching chemistry families in DB. "
                "Chemistry edges will be skipped."
            )

    async def fetch(self) -> list[dict[str, Any]]:
        """Return the curated list of US HPC manufacturer competitors."""
        rows = []
        for name, city, state, website, verticals, size_tier, note in _US_HPC_MANUFACTURERS:
            rows.append({
                "name": name,
                "city": city,
                "state": state,
                "country": "USA",
                "website": website,
                "verticals": verticals,
                "size_tier": size_tier,
                "description": note,
            })
        logger.info(
            "US HPC Manufacturers: returning %d curated competitors",
            len(rows),
        )
        return rows

    async def stage(self, raw_rows: list[dict[str, Any]]) -> list[MarketCandidate]:
        """Create one candidate per manufacturer, dedup by canonical name."""
        seen: dict[str, bool] = {}
        candidates = []

        for row in raw_rows:
            raw_name = row.get("name", "").strip()
            if not raw_name:
                continue

            canonical = self._normalizer.normalize_company_name(raw_name)
            display_name = self._normalizer.normalize_company_name_display(raw_name)
            if not canonical or canonical in seen:
                continue
            seen[canonical] = True

            candidate = MarketCandidate(
                source_run_id=self.run.id,
                source_type=self.source_type,
                raw_name=display_name,
                raw_country="USA",
                raw_payload={
                    "canonical": canonical,
                    "display_name": display_name,
                    "original_name": raw_name,
                    "city": row.get("city", ""),
                    "state": row.get("state", ""),
                    "country": "USA",
                    "website": row.get("website"),
                    "description": row.get("description", ""),
                    "verticals": row.get("verticals", ["hpc"]),
                    "size_tier": row.get("size_tier", "medium"),
                    "source_list": "us_hpc_manufacturers",
                },
            )
            self.db.add(candidate)
            candidates.append(candidate)

        await self.db.flush()
        self._rows_new = len(candidates)
        logger.info("US HPC Manufacturers: staged %d candidates", len(candidates))
        return candidates

    async def resolve(self, candidates: list[MarketCandidate]) -> None:
        """Resolve candidates to companies, facilities, and chemistry edges."""
        await self._load_target_families()

        for candidate in candidates:
            payload = candidate.raw_payload or {}
            display_name = payload.get("display_name", candidate.raw_name or "")
            if not display_name:
                continue

            country_iso = "USA"
            website = payload.get("website")
            description = payload.get("description", "")
            city = payload.get("city", "")
            state = payload.get("state", "")
            size_tier = payload.get("size_tier", "medium")

            # Map size_tier to employee_count_range
            size_to_range = {
                "large": "1000+",
                "medium": "100-1000",
                "small": "1-100",
            }
            emp_range = size_to_range.get(size_tier, "100-1000")

            # Check for existing company by display name
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == display_name
                ).limit(1)
            )
            company = result.scalar_one_or_none()

            if company:
                existing_verticals = set(company.verticals or [])
                existing_verticals.add("hpc")
                company.verticals = list(existing_verticals)
                if not company.company_type:
                    company.company_type = "manufacturer"
                company.relationship_type = "competitor"
                if website and not company.website:
                    company.website = website
                if not company.employee_count_range:
                    company.employee_count_range = emp_range
                if description and not company.description:
                    company.description = description
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "exact_canonical"
                candidate.resolution_score = 100
                self._rows_updated += 1
            else:
                company = MarketCompany(
                    name=display_name,
                    country=country_iso,
                    verticals=payload.get("verticals", ["hpc"]),
                    company_type="manufacturer",
                    relationship_type="competitor",
                    tier="tier_1",
                    website=website,
                    description=description or None,
                    employee_count_range=emp_range,
                    tags={"source": "us_hpc_manufacturers", "size_tier": size_tier},
                )
                self.db.add(company)
                await self.db.flush()
                candidate.resolved_company_id = company.id
                candidate.resolution_method = "new_entity"
                candidate.resolution_score = 100

            # Create facility
            fac_result = await self.db.execute(
                select(MarketFacility).where(
                    MarketFacility.company_id == company.id,
                    MarketFacility.country == country_iso,
                    MarketFacility.city == city,
                ).limit(1)
            )
            facility = fac_result.scalar_one_or_none()
            if not facility:
                facility = MarketFacility(
                    company_id=company.id,
                    name=f"{display_name} ({city}, {state})",
                    city=city or None,
                    state_province=state or None,
                    country=country_iso,
                    facility_type="manufacturing",
                )
                self.db.add(facility)
                await self.db.flush()

            candidate.resolved_facility_id = facility.id

            # Create chemistry edges to each target family
            for family in self._target_families:
                edge_result = await self.db.execute(
                    select(MarketChemistryEdge).where(
                        MarketChemistryEdge.facility_id == facility.id,
                        MarketChemistryEdge.family_id == family.id,
                    ).limit(1)
                )
                existing_edge = edge_result.scalar_one_or_none()

                if not existing_edge:
                    edge = MarketChemistryEdge(
                        facility_id=facility.id,
                        molecule_id=None,
                        family_id=family.id,
                        confidence="probable",
                        usage_context="manufacturer",
                    )
                    self.db.add(edge)
                    await self.db.flush()

                    evidence = MarketEvidence(
                        chemistry_edge_id=edge.id,
                        source_type="industry_directory",
                        source_id=(
                            f"us_hpc_manufacturers:"
                            f"{display_name.lower().replace(' ', '_')}"
                        ),
                        source_url=website or "",
                        excerpt=(
                            f"US HPC chemical manufacturer (SCPL competitor): "
                            f"{display_name} ({city}, {state}).  "
                            f"Manufactures {family.name} for personal care."
                        ),
                        extractor_version="us_hpc_manufacturers_v1",
                    )
                    self.db.add(evidence)

        await self.db.flush()
