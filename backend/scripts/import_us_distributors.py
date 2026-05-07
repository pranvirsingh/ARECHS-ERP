"""Merge and import US distributor research results into market_company / market_facility.

Reads tuples from 9 research agent outputs, deduplicates by normalized name,
merges verticals for duplicates, and inserts into ARECHS PostgreSQL.

Usage:
    cd backend && python scripts/import_us_distributors.py
"""

import asyncio
import json
import re
import sys
import uuid
from collections import defaultdict

# Ensure backend app is importable
sys.path.insert(0, "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/backend")

import app.core.models  # noqa: F401 — register all models before importing
from app.modules.market.services.normalize import NormalizeService


# ---------------------------------------------------------------------------
# Raw data from all 9 research outputs
# ---------------------------------------------------------------------------

# 1. Pharma West Coast
pharma_west_coast = [
    ("Brenntag Pacific", "Santa Fe Springs", "CA", "https://www.brenntag.com", ["pharma"], ""),
    ("Univar Solutions", "Redmond", "WA", "https://www.univarsolutions.com", ["pharma"], ""),
    ("IMCD US", "Westlake Village", "CA", "https://www.imcdus.com", ["pharma"], ""),
    ("Azelis Americas", "Westport", "CT", "https://www.azelis.com", ["pharma"], ""),
    ("Thermo Fisher Scientific", "Carlsbad", "CA", "https://www.thermofisher.com", ["pharma"], ""),
    ("Sigma-Aldrich", "Multiple locations", "CA", "https://www.sigmaaldrich.com", ["pharma"], ""),
    ("Spectrum Chemical Mfg. Corp.", "Gardena", "CA", "https://www.spectrumchemical.com", ["pharma"], ""),
    ("TCI America", "Portland", "OR", "https://www.tcichemicals.com", ["pharma"], ""),
    ("Aceto Corporation", "Port Washington", "NY", "https://www.aceto.com", ["pharma"], ""),
    ("Strem Chemicals", "Newburyport", "MA", "https://www.strem.com", ["pharma"], ""),
    ("Letco Medical", "Decatur", "AL", "https://www.letcomedical.com", ["pharma"], ""),
    ("PCCA", "Houston", "TX", "https://www.pccarx.com", ["pharma"], ""),
    ("Alfa Aesar", "Tewksbury", "MA", "https://www.alfa.com", ["pharma"], ""),
    ("Oakwood Chemical", "Estill", "SC", "https://www.oakwoodchemical.com", ["pharma"], ""),
    ("Parchem Fine & Specialty Chemicals", "New Rochelle", "NY", "https://www.parchem.com", ["pharma"], ""),
    ("Materion", "Milwaukee", "WI", "https://www.materion.com", ["pharma"], ""),
    ("Gelest Inc.", "Morrisville", "PA", "https://www.gelest.com", ["pharma"], ""),
    ("Jarchem Industries", "Newark", "NJ", "https://www.jarchem.com", ["pharma"], ""),
    ("Connection Chemical LP", "Valencia", "CA", "https://www.connectionchemical.com", ["pharma"], ""),
    ("Biosynth", "San Diego", "CA", "https://www.biosynth.com", ["pharma"], ""),
    ("VWR", "Multiple locations", "CA", "https://www.avantorsciences.com", ["pharma"], ""),
    ("Fisher Scientific", "Multiple locations", "CA", "https://www.fishersci.com", ["pharma"], ""),
    ("Medisca", "Plattsburgh", "NY", "https://www.medisca.com", ["pharma"], ""),
    ("BASF Pharma Solutions", "Florham Park", "NJ", "https://www.pharma.basf.com", ["pharma"], ""),
    ("Evonik Health Care", "Multiple locations", "CA", "https://www.evonik.com", ["pharma"], ""),
    ("Fitz Chem", "Irvine", "CA", "https://www.fitzchem.com", ["pharma"], ""),
    ("Coast Southwest", "Placentia", "CA", "https://www.coastsouthwest.com", ["pharma"], ""),
    ("AK Scientific", "Union City", "CA", "https://www.aksci.com", ["pharma"], ""),
    ("Frontier Scientific", "Logan", "UT", "https://www.frontiersci.com", ["pharma"], ""),
    ("AmeriChem Sales Corporation", "Schaumburg", "IL", "https://www.americheminc.com", ["pharma"], ""),
    ("Seqens", "Newburyport", "MA", "https://www.seqens.com", ["pharma"], ""),
    ("Mil-Spec Industries", "Roselle Park", "NJ", "https://www.milspecindustries.com", ["pharma"], ""),
    ("Chem-Impex International", "Wood Dale", "IL", "https://www.chemimpex.com", ["pharma"], ""),
    ("Sharp Packaging Solutions", "Allentown", "PA", "https://www.sharpservices.com", ["pharma"], ""),
    ("Catalent Pharma Solutions", "San Diego", "CA", "https://www.catalent.com", ["pharma"], ""),
    ("PCI Pharma Services", "Rockford", "IL", "https://www.pciservices.com", ["pharma"], ""),
    ("West Pharmaceutical Services", "Scottsdale", "AZ", "https://www.westpharma.com", ["pharma"], ""),
    ("AmerisourceBergen", "Multiple locations", "CA", "https://www.cencora.com", ["pharma"], ""),
    ("McKesson Pharmaceutical", "San Francisco", "CA", "https://www.mckesson.com", ["pharma"], ""),
    ("Combi-Blocks", "San Diego", "CA", "https://www.combi-blocks.com", ["pharma"], ""),
    ("Enamine", "Monmouth Junction", "NJ", "https://www.enamine.net", ["pharma"], ""),
    ("Matrix Scientific", "Columbia", "SC", "https://www.matrixscientific.com", ["pharma"], ""),
    ("Cayman Chemical", "Ann Arbor", "MI", "https://www.caymanchem.com", ["pharma"], ""),
    ("Haihang Industry", "Los Angeles area", "CA", "https://www.haihangchem.com", ["pharma"], ""),
    ("Ampac Fine Chemicals", "Rancho Cordova", "CA", "https://www.skbiotek.com", ["pharma"], ""),
    ("CordenPharma", "Multiple US sites", "CA", "https://www.cordenpharma.com", ["pharma"], ""),
    ("BeanTown Chemical", "Hudson", "NH", "https://www.beantownchemical.com", ["pharma"], ""),
    ("EMD Millipore", "Temecula", "CA", "https://www.emdmillipore.com", ["pharma"], ""),
]

# 2. Pharma Midwest+South
pharma_midwest_south = [
    ("Brenntag Great Lakes", "Wauwatosa", "WI", "https://www.brenntag.com", ["pharma"], ""),
    ("Brenntag Mid-South", "Houston", "TX", "https://www.brenntag.com", ["pharma"], ""),
    ("Brenntag Southeast", "Atlanta", "GA", "https://www.brenntag.com", ["pharma"], ""),
    ("Univar Solutions", "Downers Grove", "IL", "https://www.univarsolutions.com", ["pharma"], ""),
    ("IMCD US", "Westlake", "OH", "https://www.imcdus.com", ["pharma"], ""),
    ("Azelis Americas", "Westlake", "OH", "https://www.azelis.com", ["pharma"], ""),
    ("Spectrum Chemical", "New Brunswick", "NJ", "https://www.spectrumchemical.com", ["pharma"], ""),
    ("Thermo Fisher Scientific", "Waltham", "MA", "https://www.thermofisher.com", ["pharma"], ""),
    ("Avantor", "Radnor", "PA", "https://www.avantorsciences.com", ["pharma"], ""),
    ("Eastman Chemical Company", "Kingsport", "TN", "https://www.eastman.com", ["pharma"], ""),
    ("Dow Chemical", "Midland", "MI", "https://www.dow.com", ["pharma"], ""),
    ("Sea-Land Chemical Company", "Westlake", "OH", "https://www.sealandchem.com", ["pharma"], ""),
    ("Valtris Specialty Chemicals", "Independence", "OH", "https://www.vfrchemicals.com", ["pharma"], ""),
    ("Barton Solvents", "Des Moines", "IA", "https://www.bartonsolvents.com", ["pharma"], ""),
    ("Parchem Fine & Specialty Chemicals", "New Rochelle", "NY", "https://www.parchem.com", ["pharma"], ""),
    ("Aceto Corporation", "Port Washington", "NY", "https://www.aceto.com", ["pharma"], ""),
    ("MilliporeSigma", "St. Louis", "MO", "https://www.sigmaaldrich.com", ["pharma"], ""),
    ("Hawkins Inc.", "Roseville", "MN", "https://www.hawkinsinc.com", ["pharma"], ""),
    ("Hydrite Chemical Co.", "Brookfield", "WI", "https://www.hydrite.com", ["pharma"], ""),
    ("Fitz Chem", "Itasca", "IL", "https://www.fitzchem.com", ["pharma"], ""),
    ("Jarchem Industries", "Newark", "NJ", "https://www.jarchem.com", ["pharma"], ""),
    ("Charkit Chemical Company", "Norwalk", "CT", "https://www.charkit.com", ["pharma"], ""),
    ("Balchem Corporation", "Montvale", "NJ", "https://www.balchem.com", ["pharma"], ""),
    ("George Uhe Company", "Lockport", "IL", "https://www.georgeuhe.com", ["pharma"], ""),
    ("Serina Trading Company", "Houston", "TX", "https://www.serinatrading.com", ["pharma"], ""),
    ("Maroon Group", "Avon", "OH", "https://www.maroongrp.com", ["pharma"], ""),
    ("Koda Distribution Group", "Louisville", "KY", "https://www.azelis.com", ["pharma"], ""),
    ("TER Chemicals", "Houston", "TX", "https://www.tergroup.com", ["pharma"], ""),
    ("Barentz North America", "Avon", "OH", "https://www.barentz.com", ["pharma"], ""),
    ("Mutchler Inc.", "Indianapolis", "IN", "https://www.mutchlerinc.com", ["pharma"], ""),
    ("Superior Solvents & Chemicals", "Elkhart", "IN", "https://www.superiorsolvents.com", ["pharma"], ""),
    ("Wego Chemical & Mineral", "Great Neck", "NY", "https://www.wegochem.com", ["pharma"], ""),
    ("BeanTown Chemical", "Hudson", "NH", "https://www.beantownchemical.com", ["pharma"], ""),
    ("Research Products International", "Mt Prospect", "IL", "https://www.rpicorp.com", ["pharma"], ""),
    ("Strem Chemicals", "Newburyport", "MA", "https://www.strem.com", ["pharma"], ""),
    ("TCI America", "Portland", "OR", "https://www.tcichemicals.com", ["pharma"], ""),
    ("Columbus Chemical Industries", "Columbus", "WI", "https://www.columbuschemical.com", ["pharma"], ""),
    ("Palmer Holland", "Twinsburg", "OH", "https://www.palmerholland.com", ["pharma"], ""),
    ("Vivion Inc.", "Monroe", "OH", "https://www.vivioninc.com", ["pharma"], ""),
    ("Letco Medical", "Decatur", "AL", "https://www.letcomedical.com", ["pharma"], ""),
    ("Fagron US", "St. Paul", "MN", "https://www.fagron.us", ["pharma"], ""),
    ("PCCA", "Houston", "TX", "https://www.pccarx.com", ["pharma"], ""),
    ("Chem-Impex International", "Wood Dale", "IL", "https://www.chemimpex.com", ["pharma"], ""),
    ("Minerals Technologies", "New York", "NY", "https://www.mineralstech.com", ["pharma"], ""),
]

# 3. Pharma East Coast
pharma_east_coast = [
    ("Brenntag Northeast", "South Plainfield", "NJ", "https://www.brenntag.com", ["pharma"], ""),
    ("Univar Solutions", "Cherry Hill", "NJ", "https://www.univarsolutions.com", ["pharma"], ""),
    ("IMCD US", "Westlake", "NJ", "https://www.imcdus.com", ["pharma"], ""),
    ("Azelis Americas", "Paramus", "NJ", "https://www.azelis.com", ["pharma"], ""),
    ("Barentz North America", "Paramus", "NJ", "https://www.barentz-na.com", ["pharma"], ""),
    ("DKSH Performance Materials North America", "Totowa", "NJ", "https://www.dksh.com", ["pharma"], ""),
    ("Ravago Chemicals North America", "Orlando Park", "NJ", "https://na.ravagochemicals.com", ["pharma"], ""),
    ("Maroon Group", "Newark", "NJ", "https://www.seidlerchem.com", ["pharma"], ""),
    ("Aceto / Actylis", "Port Washington", "NY", "https://actylis.com", ["pharma"], ""),
    ("Vinchem Inc.", "Chatham", "NJ", "https://www.vinchem.com", ["pharma"], ""),
    ("Generichem Corporation", "Totowa", "NJ", "https://www.generichem.com", ["pharma"], ""),
    ("ICC Chemical Corporation", "New York", "NY", "https://www.iccchem.com", ["pharma"], ""),
    ("Cambrex Corporation", "East Rutherford", "NJ", "https://www.cambrex.com", ["pharma"], ""),
    ("Parchem Fine & Specialty Chemicals", "New Rochelle", "NY", "https://parchem.com", ["pharma"], ""),
    ("Indukern", "New York", "NY", "https://www.grupoindukern.com", ["pharma"], ""),
    ("Tilley Distribution", "Branchburg", "NJ", "https://www.tilleydistribution.com", ["pharma"], ""),
    ("Morre-Tec Industries", "Union", "NJ", "https://morretec.com", ["pharma"], ""),
    ("Spectrum Chemical Mfg. Corp.", "New Brunswick", "NJ", "https://www.spectrumchemical.com", ["pharma"], ""),
    ("Ashland Specialty Ingredients", "Wilmington", "DE", "https://www.ashland.com", ["pharma"], ""),
    ("Avantor", "Radnor", "PA", "https://www.avantorsciences.com", ["pharma"], ""),
    ("Nagase Specialty Materials", "Chester", "NY", "https://www.nsm-na.com", ["pharma"], ""),
    ("MTC Industries", "Hauppauge", "NY", "https://www.mtcindustries.com", ["pharma"], ""),
    ("Gelest Inc.", "Morrisville", "PA", "https://www.gelest.com", ["pharma"], ""),
    ("BioSpectra Inc.", "Bangor", "PA", "https://www.biospectra.us", ["pharma"], ""),
    ("LBB Specialties", "Norwalk", "CT", "https://www.lbbspecialties.com", ["pharma"], ""),
    ("Charkit Chemical Company", "Norwalk", "CT", "https://www.lbbspecialties.com", ["pharma"], ""),
    ("American International Chemical", "Framingham", "MA", "https://www.lbbspecialties.com", ["pharma"], ""),
    ("Allan Chemical Corporation", "Clifton", "NJ", "https://allanchem.com", ["pharma"], ""),
    ("Jarchem Industries", "Newark", "NJ", "https://www.jarchem.com", ["pharma"], ""),
    ("Bedoukian Research", "Danbury", "CT", "https://www.bedoukian.com", ["pharma"], ""),
    ("W.R. Grace Fine Chemicals", "Columbia", "MD", "https://grace.com", ["pharma"], ""),
    ("Phibro Animal Health", "Teaneck", "NJ", "https://www.pahc.com", ["pharma"], ""),
    ("Vivify Specialty Ingredients", "South Plainfield", "NJ", "https://www.vivifycompany.com", ["pharma"], ""),
    ("Alfa Aesar", "Ward Hill", "MA", "https://www.thermofisher.com", ["pharma"], ""),
    ("Pfaltz & Bauer", "Stamford", "CT", "https://www.pfaltzandbauer.com", ["pharma"], ""),
    ("Strem Chemicals", "Newburyport", "MA", "https://www.strem.com", ["pharma"], ""),
    ("TCI America", "Montgomeryville", "PA", "https://www.tcichemicals.com", ["pharma"], ""),
    ("Thermo Fisher Scientific Chemicals", "Waltham", "MA", "https://www.thermofisher.com", ["pharma"], ""),
    ("Evonik Health Care", "Parsippany", "NJ", "https://healthcare.evonik.com", ["pharma"], ""),
    ("Siegfried USA", "Pennsville", "NJ", "https://www.siegfried.ch", ["pharma"], ""),
    ("Lonza", "Morristown", "NJ", "https://www.lonza.com", ["pharma"], ""),
    ("Ascend Performance Materials", "Hopewell", "VA", "https://www.ascendmaterials.com", ["pharma"], ""),
    ("Phibro-Tech", "Ridgefield Park", "NJ", "https://www.pahc.com", ["pharma"], ""),
    ("Covalent Chemical", "Raleigh", "NC", "https://www.covalentchemical.com", ["pharma"], ""),
    ("Chemical Distributors Inc.", "Buffalo", "NY", "https://cdibuffalo.com", ["pharma"], ""),
    ("Centerchem Inc.", "Norwalk", "CT", "https://www.lbbspecialties.com", ["pharma"], ""),
    ("Frinton Laboratories", "Hainesport", "NJ", "https://frinton.com", ["pharma"], ""),
    ("Hawkins Pharmaceutical Group", "Roseland", "NJ", "https://www.hawkinsinc.com", ["pharma"], ""),
    ("Atul America", "Edison", "NJ", "", ["pharma"], ""),
    ("Mount Vernon Chemicals", "Mount Vernon", "NY", "https://www.mvmills.com", ["pharma"], ""),
    ("Anmol Chemicals", "Houston", "NJ", "https://www.anmol.org", ["pharma"], ""),
]

# 4. HPC West Coast (from adapter file)
hpc_west_coast = [
    ("Ross Organic", "Santa Fe Springs", "CA", "https://rossorg.com", ["hpc"], ""),
    ("Glenn Corp", "San Diego", "CA", "https://glenncorp.com", ["hpc"], ""),
    ("Deveraux Specialties", "Sylmar", "CA", "https://www.deverauxspecialties.com", ["hpc"], ""),
    ("Coast Southwest", "Placentia", "CA", "https://www.coastsouthwest.com", ["hpc"], ""),
    ("IMCD US", "Brea", "CA", "https://www.imcdus.com", ["hpc"], ""),
    ("American International Ingredients", "Commerce", "CA", "https://www.americaninternationalingredients.com", ["hpc"], ""),
    ("Westco Chemicals", "North Hollywood", "CA", "https://westcochemicals.com", ["hpc"], ""),
    ("Essential Materials", "Beaumont", "CA", "https://www.essentialmaterialsinc.com", ["hpc"], ""),
    ("Univar Solutions", "Los Angeles", "CA", "https://www.univarsolutions.com", ["hpc"], ""),
    ("Brenntag Specialties", "Santa Fe Springs", "CA", "https://www.brenntag.com", ["hpc"], ""),
    ("Croda", "Chino Hills", "CA", "https://www.crodabeauty.com", ["hpc"], ""),
    ("Hallstar Beauty", "Chicago", "IL", "https://www.hallstarbeauty.com", ["hpc"], ""),
    ("Grant Industries", "Elmwood Park", "NJ", "https://www.grantinc.com", ["hpc"], ""),
    ("Kobo Products", "South Plainfield", "NJ", "https://www.koboproductsinc.com", ["hpc"], ""),
    ("Jeen International", "Fairfield", "NJ", "https://www.jeen.com", ["hpc"], ""),
    ("Shin-Etsu Silicones of America", "Akron", "OH", "https://www.shinetsusilicones.com", ["hpc"], ""),
    ("Momentive Performance Materials", "Niskayuna", "NY", "https://www.momentive.com", ["hpc"], ""),
    ("Floratech", "Chandler", "AZ", "https://www.floratech.com", ["hpc"], ""),
    ("Sun Chemical", "Parsippany", "NJ", "https://www.sunchemical.com", ["hpc"], ""),
    ("Clariant", "Louisville", "KY", "https://www.clariant.com", ["hpc"], ""),
    ("Lotioncrafter", "Eastsound", "WA", "https://lotioncrafter.com", ["hpc"], ""),
    ("Shay and Company", "Portland", "OR", "https://shayandcompany.com", ["hpc"], ""),
    ("MakingCosmetics", "Redmond", "WA", "https://www.makingcosmetics.com", ["hpc"], ""),
    ("ChemPoint", "Bellevue", "WA", "https://www.chempoint.com", ["hpc"], ""),
    ("Sensient Cosmetic Technologies", "St. Louis", "MO", "https://sensient-beauty.com", ["hpc"], ""),
    ("Ashland Specialty Ingredients", "Wilmington", "DE", "https://www.ashland.com", ["hpc"], ""),
    ("Evonik", "Parsippany", "NJ", "https://personal-care.evonik.com", ["hpc"], ""),
    ("Lonza Consumer Product Ingredients", "Morristown", "NJ", "https://www.lonza.com", ["hpc"], ""),
    ("Cosmetix West", "Los Angeles", "CA", "https://www.cosmetixwest.com", ["hpc"], ""),
]

# 5. HPC Midwest+South
hpc_midwest_south = [
    ("Colonial Chemical", "South Pittsburgh", "TN", "https://www.colonialchemical.com", ["hpc"], ""),
    ("Coast Southwest", "Houston", "TX", "https://www.coastsouthwest.com", ["hpc"], ""),
    ("IMCD US", "Houston", "TX", "https://www.imcdus.com", ["hpc"], ""),
    ("Univar Solutions", "Houston", "TX", "https://www.univarsolutions.com", ["hpc"], ""),
    ("Brenntag Specialties", "Houston", "TX", "https://www.brenntag.com", ["hpc"], ""),
    ("Azelis Americas", "Houston", "TX", "https://www.azelis.com", ["hpc"], ""),
    ("Hallstar Company", "Chicago", "IL", "https://www.hallstar.com", ["hpc"], ""),
    ("Vantage Specialty Chemicals", "Deerfield", "IL", "https://www.vantagegrp.com", ["hpc"], ""),
    ("Ashland Specialty Ingredients", "Wilmington", "DE", "https://www.ashland.com", ["hpc"], ""),
    ("Evonik Care Solutions", "Hopewell", "VA", "https://www.evonik.com", ["hpc"], ""),
    ("DeWolf Chemical", "Cranston", "RI", "https://www.dewolfchem.com", ["hpc"], ""),
    ("McIntyre Group", "University Park", "IL", "https://www.mcintyregroup.com", ["hpc"], ""),
    ("Acme-Hardesty", "Blue Bell", "PA", "https://www.acme-hardesty.com", ["hpc"], ""),
    ("Essential Ingredients", "South Plainfield", "NJ", "https://www.essentialingredients.com", ["hpc"], ""),
    ("Charkit Chemical", "Norwalk", "CT", "https://www.charkit.com", ["hpc"], ""),
    ("Centerchem", "Norwalk", "CT", "https://www.centerchem.com", ["hpc"], ""),
    ("Grant Industries", "Elmwood Park", "NJ", "https://www.grantindustries.com", ["hpc"], ""),
    ("Kobo Products", "South Plainfield", "NJ", "https://www.koboproducts.com", ["hpc"], ""),
    ("Palmer Holland", "North Olmsted", "OH", "https://www.palmerholland.com", ["hpc"], ""),
    ("Koda Distribution Group", "Cincinnati", "OH", "https://www.kodadistribution.com", ["hpc"], ""),
    ("Barentz North America", "Chicago", "IL", "https://www.barentz.com", ["hpc"], ""),
    ("BRB International", "Chicago", "IL", "https://www.brb-international.com", ["hpc"], ""),
    ("Seppic Inc", "Fairfield", "NJ", "https://www.seppic.com", ["hpc"], ""),
    ("Protameen Chemicals", "Totowa", "NJ", "https://www.protameen.com", ["hpc"], ""),
    ("Tri-K Industries", "Denville", "NJ", "https://www.tri-k.com", ["hpc"], ""),
    ("Integrity Ingredients", "Memphis", "TN", "https://www.integrityingredients.com", ["hpc"], ""),
    ("Paradigm Science", "Dallas", "TX", "https://www.paradigmscience.com", ["hpc"], ""),
    ("H. Foster & Co.", "Atlanta", "GA", "https://www.hfoster.com", ["hpc"], ""),
    ("Jeen International", "Fairfield", "NJ", "https://www.jeen.com", ["hpc"], ""),
]

# 6. HPC East Coast
hpc_east_coast = [
    ("Jeen International", "Fairfield", "NJ", "https://www.jeen.com", ["hpc"], ""),
    ("Croda Inc.", "Edison", "NJ", "https://www.croda.com", ["hpc"], ""),
    ("BASF Care Chemicals", "Florham Park", "NJ", "https://www.personal-care.basf.com", ["hpc"], ""),
    ("Evonik Corporation", "Piscataway", "NJ", "https://personal-care.evonik.com", ["hpc"], ""),
    ("Gattefosse USA", "Paramus", "NJ", "https://www.gattefosse.com", ["hpc"], ""),
    ("Kobo Products", "South Plainfield", "NJ", "https://www.koboproductsinc.com", ["hpc"], ""),
    ("Grant Industries", "Elmwood Park", "NJ", "https://www.grantinc.com", ["hpc"], ""),
    ("Vantage Specialty Chemicals", "Warren", "NJ", "https://www.vantagegrp.com", ["hpc"], ""),
    ("Sandream Specialties", "Fairfield", "NJ", "https://www.vivifybeautycare.com", ["hpc"], ""),
    ("Applechem", "Parsippany", "NJ", "https://www.applechem.com", ["hpc"], ""),
    ("Jarchem Innovative Ingredients", "Newark", "NJ", "https://www.jarchem.com", ["hpc"], ""),
    ("Sunjin Beauty Science USA", "Princeton", "NJ", "https://sunjinus.com", ["hpc"], ""),
    ("Elementis Global", "East Windsor", "NJ", "https://www.elementis.com", ["hpc"], ""),
    ("Ashland Specialty Ingredients", "Bridgewater", "NJ", "https://www.ashland.com", ["hpc"], ""),
    ("Alzo International", "Sayreville", "NJ", "https://www.alzointernational.com", ["hpc"], ""),
    ("Sytheon Ltd.", "Boonton", "NJ", "https://sytheonltd.com", ["hpc"], ""),
    ("Lonza Personal Care", "Morristown", "NJ", "https://www.lonza.com", ["hpc"], ""),
    ("Arxada", "Morristown", "NJ", "https://www.arxada.com", ["hpc"], ""),
    ("Symrise USA", "Teterboro", "NJ", "https://www.symrise.com", ["hpc"], ""),
    ("Sun Chemical", "Parsippany", "NJ", "https://www.sunchemical.com", ["hpc"], ""),
    ("dsm-firmenich", "Parsippany", "NJ", "https://www.dsm-firmenich.com", ["hpc"], ""),
    ("Sensient Beauty", "Somerset", "NJ", "https://sensient-beauty.com", ["hpc"], ""),
    ("Brenntag Specialties", "South Plainfield", "NJ", "https://www.brenntag.com", ["hpc"], ""),
    ("Glenn Corp", "Kenilworth", "NJ", "https://glenncorp.com", ["hpc"], ""),
    ("Inolex", "Philadelphia", "PA", "https://www.inolex.com", ["hpc"], ""),
    ("Acme-Hardesty", "Blue Bell", "PA", "https://www.acme-hardesty.com", ["hpc"], ""),
    ("LBB Specialties", "Norwalk", "CT", "https://www.lbbspecialties.com", ["hpc"], ""),
    ("Koster Keunen", "Watertown", "CT", "https://www.kosterkeunen.com", ["hpc"], ""),
    ("Ikeda Corp. of America", "Island Park", "NY", "https://www.ikeda-corp.co.jp", ["hpc"], ""),
    ("Kensing LLC", "Hopewell", "VA", "https://kensingsolutions.com", ["hpc"], ""),
    ("Lubrizol", "Wickliffe", "OH", "https://www.lubrizol.com", ["hpc"], ""),
    ("Hallstar Beauty", "Chicago", "IL", "https://www.hallstarbeauty.com", ["hpc"], ""),
    ("Vivify Beauty Care", "Fairfield", "NJ", "https://www.vivifybeautycare.com", ["hpc"], ""),
    ("DeWolf Chemical", "Thomaston", "CT", "https://dewolfchem.com", ["hpc"], ""),
    ("Univar Solutions", "Iselin", "NJ", "https://www.univarsolutions.com", ["hpc"], ""),
    ("Campo Research", "South Plainfield", "NJ", "https://www.campo-research.com", ["hpc"], ""),
    ("Innospec Performance Chemicals", "South Plainfield", "NJ", "https://innospecpersonalcare.com", ["hpc"], ""),
]

# 7. F&F West Coast
ff_west_coast = [
    ("T. Hasegawa USA Inc.", "Cerritos", "CA", "https://www.thasegawa.com", ["ff"], ""),
    ("Flavor Producers LLC", "Valencia", "CA", "https://www.flavorproducers.com", ["ff"], ""),
    ("Aust & Hachmann", "Los Angeles", "CA", "https://www.austhachmann.com", ["ff"], ""),
    ("Ventos", "Los Angeles", "CA", "https://www.ventos.com", ["ff"], ""),
    ("Excellentia International", "Los Angeles", "CA", "https://www.excellentia-intl.com", ["ff"], ""),
    ("FREY+LAU", "Irvine", "CA", "https://www.freylau.com", ["ff"], ""),
    ("Polarome International Inc.", "Jersey City", "NJ", "https://www.polarome.com", ["ff"], ""),
    ("Vigon International", "East Stroudsburg", "PA", "https://www.vigon.com", ["ff"], ""),
    ("Berje Inc.", "Carteret", "NJ", "https://www.berje.com", ["ff"], ""),
    ("Penta International Corp.", "Livingston", "NJ", "https://www.pfrsite.com", ["ff"], ""),
    ("Indesso", "Los Angeles area", "CA", "https://www.indesso.com", ["ff"], ""),
    ("Now Health Group", "Sparks", "NV", "https://www.nowfoods.com", ["ff"], ""),
    ("Mountain Rose Herbs", "Eugene", "OR", "https://www.mountainroseherbs.com", ["ff"], ""),
    ("Eden Botanicals", "Petaluma", "CA", "https://www.edenbotanicals.com", ["ff"], ""),
    ("Liberty Natural Products", "Portland", "OR", "https://www.libertynatural.com", ["ff"], ""),
    ("Citrus and Allied Essences", "Lake Success", "NY", "https://www.citrusandallied.com", ["ff"], ""),
    ("Agilex Fragrances", "Rancho Santa Margarita", "CA", "https://www.agilexfragrances.com", ["ff"], ""),
    ("California Aromatics", "San Marcos", "CA", "", ["ff"], ""),
    ("Fleurchem Inc.", "Middletown", "NY", "https://www.fleurchem.com", ["ff"], ""),
]

# 8. F&F Midwest+South (file not found - empty)
ff_midwest_south = []

# 9. F&F East Coast
ff_east_coast = [
    ("Berje Inc.", "Carteret", "NJ", "https://www.berje.com", ["ff"], ""),
    ("Penta Manufacturing Co.", "Livingston", "NJ", "https://www.pentamfg.com", ["ff"], ""),
    ("Ungerer & Company", "Lincoln Park", "NJ", "https://www.ungererandcompany.com", ["ff"], ""),
    ("Agilex Fragrances", "Piscataway", "NJ", "https://www.agilexfragrances.com", ["ff"], ""),
    ("Citromax Flavors", "Carlstadt", "NJ", "https://www.citromaxgroup.com", ["ff"], ""),
    ("Excellentia International", "New York", "NY", "https://www.excellentia.com", ["ff"], ""),
    ("Virginia Dare Extract Co.", "Brooklyn", "NY", "https://www.virginiadare.com", ["ff"], ""),
    ("David Michael & Co.", "Philadelphia", "PA", "https://www.dmflavors.com", ["ff"], ""),
    ("Vigon International", "East Stroudsburg", "PA", "https://www.vigon.com", ["ff"], ""),
    ("Bedoukian Research", "Danbury", "CT", "https://www.bedoukian.com", ["ff"], ""),
    ("Polarome International", "Jersey City", "NJ", "https://www.polarome.com", ["ff"], ""),
    ("Moellhausen Inc.", "Mahwah", "NJ", "https://www.moellhausen.com", ["ff"], ""),
    ("Ernesto Ventos SA", "Newark", "NJ", "https://www.ventos.com", ["ff"], ""),
    ("Agan Aroma & Fine Chemicals", "Parsippany", "NJ", "https://www.aganaroma.com", ["ff"], ""),
    ("Robertet USA", "Oakland", "NJ", "https://www.robertet.com", ["ff"], ""),
    ("LLUCH ESSENCE", "Teaneck", "NJ", "https://www.lluch.com", ["ff"], ""),
    ("Advanced Biotech", "Paterson", "NJ", "https://www.adv-bio.com", ["ff"], ""),
    ("Charkit Chemical Company", "Norwalk", "CT", "https://www.charkit.com", ["ff"], ""),
    ("Comax Flavors", "Melville", "NY", "https://www.comaxflavors.com", ["ff"], ""),
    ("Abelei Flavors", "North Bergen", "NJ", "https://www.abeleiflavors.com", ["ff"], ""),
    ("Fleurchem Inc.", "Middletown", "NY", "https://www.fleurchem.com", ["ff"], ""),
    ("Brenntag Specialties", "South Plainfield", "NJ", "https://www.brenntag.com", ["ff"], ""),
    ("Univar Solutions", "Morristown", "NJ", "https://www.univarsolutions.com", ["ff"], ""),
    ("IMCD US", "Westwood", "NJ", "https://www.imcdgroup.com", ["ff"], ""),
    ("Treatt USA", "Lakeland", "NJ", "https://www.treatt.com", ["ff"], ""),
    ("Phoenix Aromas & Essential Oils", "San Marcos", "NJ", "https://www.phoenix-aromas.com", ["ff"], ""),
    ("Sozio Inc.", "South Hackensack", "NJ", "https://www.sozio.com", ["ff"], ""),
    ("Indukern F&F", "Clifton", "NJ", "https://www.indukern.com", ["ff"], ""),
    ("Bell Flavors & Fragrances", "Northbrook", "NJ", "https://www.bellff.com", ["ff"], ""),
    ("Frutarom USA", "North Bergen", "NJ", "https://www.iff.com", ["ff"], ""),
    ("Augustus Oils", "New York", "NY", "https://www.augustusoils.com", ["ff"], ""),
    ("M&U International", "New York", "NY", "https://www.mui-intl.com", ["ff"], ""),
    ("Trilogy Ingredients", "Washington", "NJ", "https://www.trilogyingredients.com", ["ff"], ""),
]


# ---------------------------------------------------------------------------
# Merge + dedup
# ---------------------------------------------------------------------------

ALL_LISTS = {
    "pharma_west_coast": pharma_west_coast,
    "pharma_midwest_south": pharma_midwest_south,
    "pharma_east_coast": pharma_east_coast,
    "hpc_west_coast": hpc_west_coast,
    "hpc_midwest_south": hpc_midwest_south,
    "hpc_east_coast": hpc_east_coast,
    "ff_west_coast": ff_west_coast,
    "ff_midwest_south": ff_midwest_south,
    "ff_east_coast": ff_east_coast,
}


def _trunc(val: str | None, maxlen: int) -> str | None:
    if val is None:
        return None
    return val[:maxlen] if len(val) > maxlen else val


def merge_and_dedup():
    """Merge all lists, dedup by normalized company name, merge verticals."""
    normalizer = NormalizeService()
    total_raw = 0

    # key = canonical name -> merged record
    merged: dict[str, dict] = {}

    for list_name, entries in ALL_LISTS.items():
        for entry in entries:
            total_raw += 1
            name, city, state, website, verticals, note = entry

            canonical = normalizer.normalize_company_name(name)
            if not canonical:
                continue

            display_name = normalizer.normalize_company_name_display(name)

            if canonical in merged:
                # Merge verticals
                existing_verticals = set(merged[canonical]["verticals"])
                for v in verticals:
                    existing_verticals.add(v)
                merged[canonical]["verticals"] = sorted(existing_verticals)
                # Prefer non-empty website
                if website and not merged[canonical]["website"]:
                    merged[canonical]["website"] = website
                # Track sources
                merged[canonical]["sources"].add(list_name)
            else:
                merged[canonical] = {
                    "canonical": canonical,
                    "display_name": _trunc(display_name, 255),
                    "city": city,
                    "state": state,
                    "website": _trunc(website, 500) if website else None,
                    "verticals": sorted(set(verticals)),
                    "note": note,
                    "sources": {list_name},
                }

    return total_raw, merged


async def main():
    total_raw, merged = merge_and_dedup()
    unique_count = len(merged)

    print(f"Total companies from all 9 lists (before dedup): {total_raw}")
    print(f"Unique companies (after dedup): {unique_count}")
    print()

    # Count by vertical
    vertical_counts = defaultdict(int)
    for rec in merged.values():
        for v in rec["verticals"]:
            vertical_counts[v] += 1

    # Now connect to DB and import
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    DATABASE_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as db:
        # Get existing market_company names
        result = await db.execute(text("SELECT name FROM market_company"))
        existing_names = set()
        for row in result.fetchall():
            canon = NormalizeService.normalize_company_name(row[0])
            existing_names.add(canon)

        skipped = 0
        imported = 0

        for canonical, rec in sorted(merged.items()):
            if canonical in existing_names:
                skipped += 1
                continue

            company_id = uuid.uuid4()
            facility_id = uuid.uuid4()

            verticals_json = json.dumps(rec["verticals"])

            await db.execute(
                text("""
                    INSERT INTO market_company
                        (id, name, country, website, verticals, company_type, tier, relationship_type, is_existing_customer)
                    VALUES
                        (:id, :name, 'USA', :website, cast(:verticals as jsonb), 'distributor', 'tier_1', 'distributor', false)
                """),
                {
                    "id": company_id,
                    "name": rec["display_name"],
                    "website": rec["website"],
                    "verticals": verticals_json,
                },
            )

            facility_name = f"{rec['display_name']} ({rec['city']}, {rec['state']})"
            await db.execute(
                text("""
                    INSERT INTO market_facility
                        (id, company_id, name, city, state_province, country, facility_type)
                    VALUES
                        (:id, :company_id, :name, :city, :state, 'USA', 'warehouse')
                """),
                {
                    "id": facility_id,
                    "company_id": company_id,
                    "name": _trunc(facility_name, 255),
                    "city": _trunc(rec["city"], 100),
                    "state": _trunc(rec["state"], 100),
                },
            )

            imported += 1

        await db.commit()

    await engine.dispose()

    print(f"Already existed in DB (skipped): {skipped}")
    print(f"New companies imported: {imported}")
    print()
    print("Breakdown by vertical:")
    for v in sorted(vertical_counts.keys()):
        print(f"  {v}: {vertical_counts[v]}")

    # Multi-vertical companies
    multi = sum(1 for rec in merged.values() if len(rec["verticals"]) > 1)
    print(f"\nCompanies in multiple verticals: {multi}")

    # Show some multi-vertical examples
    if multi > 0:
        print("Examples of multi-vertical companies:")
        count = 0
        for rec in sorted(merged.values(), key=lambda r: r["display_name"]):
            if len(rec["verticals"]) > 1:
                print(f"  {rec['display_name']}: {rec['verticals']}")
                count += 1
                if count >= 10:
                    break


if __name__ == "__main__":
    asyncio.run(main())
