"""EMA SPOR/OMS adapter: enriches EU companies with site-level facility data.

This is the EU equivalent of the DailyMed SPL adapter. It upgrades EU companies
(from the EMA Article 57 adapter) from country-level data to real manufacturing
site details: street address, city, facility type, GMP status.

Data sources (tried in order):
1. EMA SPOR OMS REST API (https://spor.ema.europa.eu/v1/) -- requires guest
   session token obtained from the OMSWI portal. Returns organisations and
   their locations (manufacturing sites, MAH offices, importers, etc.).
2. Curated EU manufacturing sites database -- hardcoded list of major EU pharma
   companies and their known production sites, R&D centers, and distribution
   facilities. Compiled from public EudraGMDP records, company websites, and
   EMA assessment reports.
3. Nominatim geocoding -- resolves city/country to lat/lng for all facilities.

EMA SPOR/OMS API notes:
- REST API lives at https://spor.ema.europa.eu/v1/{locations,organisations,...}
- Returns 401 without a Bearer token
- Guest access is available via the OMSWI Angular portal (cookie + token flow)
- The portal has an export feature (requires OMS_EXPORT permission)
- Organisation types use controlled term codes (e.g. 100000167449 = DUNS ID)

EudraGMDP notes:
- https://eudragmdp.ema.europa.eu/ -- now requires SAML auth via Microsoft SSO
- Contains EU GMP-certified manufacturing sites with inspection dates
- Was publicly searchable until ~2025; now gated behind EMA account login

This adapter does NOT inherit from BaseAdapter. Like DailyMedSPLAdapter, it is
a multi-step enrichment pipeline that manages its own MarketSourceRun lifecycle.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.market.models import (
    MarketCandidate,
    MarketChemistryFamily,
    MarketChemistryMolecule,
    MarketCompany,
    MarketFacility,
    MarketLicense,
    MarketSourceRun,
)
from app.modules.market.services.normalize import NormalizeService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SPOR_BASE_URL = "https://spor.ema.europa.eu"
SPOR_API_V1 = f"{SPOR_BASE_URL}/v1"
SPOR_OMSWI = f"{SPOR_BASE_URL}/omswi"
SPOR_GUEST_PERMISSIONS = f"{SPOR_API_V1}/permissions/sporguest"
SPOR_LOCATIONS_URL = f"{SPOR_API_V1}/locations"
SPOR_ORGANISATIONS_URL = f"{SPOR_API_V1}/organisations"

USER_AGENT = "ARECHS-MarketMap/1.0 (Pharmaceutical Research)"

# Rate limiting
REQUEST_DELAY_SECS = 1.0  # 1 req/sec
MAX_ORGS_PER_COUNTRY = 500  # Cap per country search
SEARCH_PAGE_SIZE = 100

# EU/EEA country codes (ISO alpha-2 for SPOR queries, alpha-3 for our DB)
EU_COUNTRIES_ISO2_TO_ISO3 = {
    "AT": "AUT", "BE": "BEL", "BG": "BGR", "HR": "HRV", "CY": "CYP",
    "CZ": "CZE", "DK": "DNK", "EE": "EST", "FI": "FIN", "FR": "FRA",
    "DE": "DEU", "GR": "GRC", "HU": "HUN", "IE": "IRL", "IT": "ITA",
    "LV": "LVA", "LT": "LTU", "LU": "LUX", "MT": "MLT", "NL": "NLD",
    "PL": "POL", "PT": "PRT", "RO": "ROU", "SK": "SVK", "SI": "SVN",
    "ES": "ESP", "SE": "SWE",
    # EEA (non-EU)
    "IS": "ISL", "LI": "LIE", "NO": "NOR",
    # Switzerland (mutual recognition)
    "CH": "CHE",
}

# Organization role codes from SPOR OMS controlled vocabulary
ORG_ROLE_MANUFACTURING = "manufacturing_site"
ORG_ROLE_MAH = "marketing_authorisation_holder"
ORG_ROLE_IMPORTER = "importer"
ORG_ROLE_BATCH_RELEASE = "batch_release_site"

# Facility type inference from OMS organization roles
OMS_ROLE_TO_FACILITY_TYPE = {
    "manufacturer": "manufacturing",
    "manufacturing site": "manufacturing",
    "active substance manufacturer": "manufacturing",
    "finished product manufacturer": "manufacturing",
    "api manufacturer": "manufacturing",
    "batch release site": "manufacturing",
    "importation site": "warehouse",
    "importer": "warehouse",
    "quality control testing site": "r_and_d",
    "control laboratory": "r_and_d",
    "secondary packaging site": "warehouse",
    "marketing authorisation holder": "office",
    "parallel distributor": "warehouse",
}


# ---------------------------------------------------------------------------
# Curated EU Manufacturing Sites Database
# ---------------------------------------------------------------------------
# Major EU pharma companies and their known manufacturing/R&D facilities.
# Sources: public annual reports, EudraGMDP cached records, EMA EPAR
# assessment reports, and company investor presentations.
#
# Structure: list of dicts, each representing one facility.
# company_name must match the canonical name from EMA Article 57 adapter.
# ---------------------------------------------------------------------------
_EU_MANUFACTURING_SITES: list[dict[str, Any]] = [
    # -- Germany --
    {"company_name": "Bayer", "country": "DEU", "city": "Leverkusen",
     "address": "Kaiser-Wilhelm-Allee, 51373 Leverkusen", "postal_code": "51373",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Bayer AG Leverkusen Plant"},
    {"company_name": "Bayer", "country": "DEU", "city": "Wuppertal",
     "address": "Friedrich-Ebert-Str., 42096 Wuppertal", "postal_code": "42096",
     "facility_type": "r_and_d", "gmp_status": "EU-GMP",
     "site_name": "Bayer Pharma Research Center Wuppertal"},
    {"company_name": "Bayer", "country": "DEU", "city": "Berlin",
     "address": "Mullerstr. 178, 13353 Berlin", "postal_code": "13353",
     "facility_type": "r_and_d", "gmp_status": "EU-GMP",
     "site_name": "Bayer Pharma Research Center Berlin"},
    {"company_name": "Boehringer Ingelheim", "country": "DEU", "city": "Ingelheim am Rhein",
     "address": "Binger Str. 173, 55216 Ingelheim am Rhein", "postal_code": "55216",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Boehringer Ingelheim Pharma HQ & Plant"},
    {"company_name": "Merck", "country": "DEU", "city": "Darmstadt",
     "address": "Frankfurter Str. 250, 64293 Darmstadt", "postal_code": "64293",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Merck KGaA Headquarters & Production"},
    {"company_name": "BASF", "country": "DEU", "city": "Ludwigshafen",
     "address": "Carl-Bosch-Str. 38, 67056 Ludwigshafen", "postal_code": "67056",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "BASF Pharma Solutions Ludwigshafen"},
    {"company_name": "Stada Arzneimittel", "country": "DEU", "city": "Bad Vilbel",
     "address": "Stadastr. 2-18, 61118 Bad Vilbel", "postal_code": "61118",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "STADA Production Site Bad Vilbel"},
    {"company_name": "Fresenius Kabi", "country": "DEU", "city": "Bad Homburg",
     "address": "Else-Kroener-Str. 1, 61352 Bad Homburg", "postal_code": "61352",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Fresenius Kabi HQ & Infusion Plant"},
    {"company_name": "Hexal", "country": "DEU", "city": "Holzkirchen",
     "address": "Industriestr. 25, 83607 Holzkirchen", "postal_code": "83607",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Hexal AG Production Site"},

    # -- France --
    {"company_name": "Sanofi", "country": "FRA", "city": "Paris",
     "address": "54 Rue La Boetie, 75008 Paris", "postal_code": "75008",
     "facility_type": "office", "gmp_status": None,
     "site_name": "Sanofi Global Headquarters"},
    {"company_name": "Sanofi", "country": "FRA", "city": "Vitry-sur-Seine",
     "address": "13 Quai Jules Guesde, 94400 Vitry-sur-Seine", "postal_code": "94400",
     "facility_type": "r_and_d", "gmp_status": "EU-GMP",
     "site_name": "Sanofi R&D Campus Vitry"},
    {"company_name": "Sanofi", "country": "FRA", "city": "Maisons-Alfort",
     "address": "1-13 Boulevard Romain Rolland, 94700 Maisons-Alfort",
     "postal_code": "94700",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Sanofi Pasteur Vaccine Production"},
    {"company_name": "Servier", "country": "FRA", "city": "Suresnes",
     "address": "50 Rue Carnot, 92284 Suresnes", "postal_code": "92284",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Servier Laboratories Suresnes"},
    {"company_name": "Pierre Fabre", "country": "FRA", "city": "Castres",
     "address": "45 Place Abel Gance, 81100 Castres", "postal_code": "81100",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Pierre Fabre Dermo-Cosmetique Production"},
    {"company_name": "Ipsen", "country": "FRA", "city": "Boulogne-Billancourt",
     "address": "65 Quai Georges Gorse, 92100 Boulogne-Billancourt",
     "postal_code": "92100",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Ipsen Group Production Site"},
    {"company_name": "Biogaran", "country": "FRA", "city": "Colombes",
     "address": "15 Boulevard Charles de Gaulle, 92700 Colombes",
     "postal_code": "92700",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Biogaran Generics Production"},

    # -- Switzerland --
    {"company_name": "Novartis", "country": "CHE", "city": "Basel",
     "address": "Lichtstrasse 35, 4056 Basel", "postal_code": "4056",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Novartis Campus Basel"},
    {"company_name": "Novartis", "country": "CHE", "city": "Stein",
     "address": "Schaffhauserstrasse, 4332 Stein", "postal_code": "4332",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Novartis Sterile Manufacturing Stein"},
    {"company_name": "Roche", "country": "CHE", "city": "Basel",
     "address": "Grenzacherstrasse 124, 4070 Basel", "postal_code": "4070",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Roche Headquarters & Diagnostics"},
    {"company_name": "Roche", "country": "CHE", "city": "Kaiseraugst",
     "address": "Wurmisweg, 4303 Kaiseraugst", "postal_code": "4303",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Roche Pharma Production Kaiseraugst"},
    {"company_name": "Sandoz", "country": "CHE", "city": "Basel",
     "address": "Lichtstrasse 35, 4056 Basel", "postal_code": "4056",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Sandoz AG Headquarters"},
    {"company_name": "Lonza", "country": "CHE", "city": "Visp",
     "address": "Lonzastrasse, 3930 Visp", "postal_code": "3930",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Lonza Biologics Production Visp"},

    # -- Italy --
    {"company_name": "Menarini", "country": "ITA", "city": "Florence",
     "address": "Via dei Sette Santi 3, 50131 Firenze", "postal_code": "50131",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "A. Menarini Manufacturing Florence"},
    {"company_name": "Chiesi Farmaceutici", "country": "ITA", "city": "Parma",
     "address": "Via Palermo 26/a, 43122 Parma", "postal_code": "43122",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Chiesi Farmaceutici Production Parma"},
    {"company_name": "Recordati", "country": "ITA", "city": "Milan",
     "address": "Via Matteo Civitali 1, 20148 Milano", "postal_code": "20148",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Recordati SpA Milan Plant"},
    {"company_name": "Angelini Pharma", "country": "ITA", "city": "Rome",
     "address": "Viale Amelia 70, 00181 Roma", "postal_code": "00181",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Angelini Pharma Rome Production"},
    {"company_name": "Zambon", "country": "ITA", "city": "Bresso",
     "address": "Via Lillo del Duca 10, 20091 Bresso", "postal_code": "20091",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Zambon SpA Bresso Plant"},

    # -- Spain --
    {"company_name": "Grifols", "country": "ESP", "city": "Barcelona",
     "address": "Avinguda de la Generalitat 152, 08174 Sant Cugat del Valles",
     "postal_code": "08174",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Grifols Production Barcelona"},
    {"company_name": "Almirall", "country": "ESP", "city": "Barcelona",
     "address": "Ronda del General Mitre 151, 08022 Barcelona",
     "postal_code": "08022",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Almirall SA Barcelona"},
    {"company_name": "Esteve", "country": "ESP", "city": "Barcelona",
     "address": "Av. Mare de Deu de Montserrat 221, 08041 Barcelona",
     "postal_code": "08041",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Laboratorios Esteve Barcelona"},

    # -- Netherlands --
    {"company_name": "Organon", "country": "NLD", "city": "Oss",
     "address": "Kloosterstraat 6, 5349 AB Oss", "postal_code": "5349 AB",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Organon Manufacturing Oss"},
    {"company_name": "Aspen Pharma Trading", "country": "NLD",
     "city": "Dublin", "address": "LaVie Building, Esperantolaan 169, 3584 SB Utrecht",
     "postal_code": "3584 SB",
     "facility_type": "warehouse", "gmp_status": "EU-GMP",
     "site_name": "Aspen Pharma EU Distribution Utrecht"},

    # -- Denmark --
    {"company_name": "Novo Nordisk", "country": "DNK", "city": "Bagsvaerd",
     "address": "Novo Alle 1, 2880 Bagsvaerd", "postal_code": "2880",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Novo Nordisk Headquarters & Production"},
    {"company_name": "Novo Nordisk", "country": "DNK", "city": "Hillerod",
     "address": "Hallas Alle 1, 3400 Hillerod", "postal_code": "3400",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Novo Nordisk Fill-Finish Hillerod"},
    {"company_name": "Novo Nordisk", "country": "DNK", "city": "Kalundborg",
     "address": "Novo Nordisk Vej, 4400 Kalundborg", "postal_code": "4400",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Novo Nordisk API Production Kalundborg"},
    {"company_name": "Lundbeck", "country": "DNK", "city": "Valby",
     "address": "Ottiliavej 9, 2500 Valby", "postal_code": "2500",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "H. Lundbeck A/S Production"},
    {"company_name": "Leo Pharma", "country": "DNK", "city": "Ballerup",
     "address": "Industriparken 55, 2750 Ballerup", "postal_code": "2750",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "LEO Pharma Production Ballerup"},

    # -- Sweden --
    {"company_name": "Astrazeneca", "country": "SWE", "city": "Sodertalje",
     "address": "Forskargatan 18, 151 85 Sodertalje", "postal_code": "151 85",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "AstraZeneca Production Sodertalje"},
    {"company_name": "Astrazeneca", "country": "SWE", "city": "Gothenburg",
     "address": "Pepparedsleden 1, 431 83 Molndal", "postal_code": "431 83",
     "facility_type": "r_and_d", "gmp_status": "EU-GMP",
     "site_name": "AstraZeneca R&D Gothenburg"},
    {"company_name": "Recipharm", "country": "SWE", "city": "Stockholm",
     "address": "Lagerv. 7, 136 50 Jordbro", "postal_code": "136 50",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Recipharm CDMO Jordbro"},

    # -- Belgium --
    {"company_name": "UCB", "country": "BEL", "city": "Brussels",
     "address": "Allee de la Recherche 60, 1070 Brussels", "postal_code": "1070",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "UCB Pharma Brussels HQ & Production"},
    {"company_name": "Janssen Pharmaceutica", "country": "BEL", "city": "Beerse",
     "address": "Turnhoutseweg 30, 2340 Beerse", "postal_code": "2340",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Janssen Pharmaceutica Production Beerse"},
    {"company_name": "Janssen Pharmaceutica", "country": "BEL", "city": "Geel",
     "address": "Turnhoutseweg 30, 2440 Geel", "postal_code": "2440",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Janssen Pharmaceutica Chemical Production Geel"},

    # -- Ireland --
    {"company_name": "Pfizer", "country": "IRL", "city": "Cork",
     "address": "Ringaskiddy, Co. Cork, T12 X296", "postal_code": "T12 X296",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Pfizer Ireland Pharmaceuticals Ringaskiddy"},
    {"company_name": "Pfizer", "country": "IRL", "city": "Dublin",
     "address": "Grange Castle Business Park, Clondalkin, Dublin 22",
     "postal_code": "D22",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Pfizer Biotech Ireland Grange Castle"},
    {"company_name": "Eli Lilly", "country": "IRL", "city": "Cork",
     "address": "Dunderrow, Kinsale, Co. Cork", "postal_code": "P17",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Eli Lilly Kinsale Biotech"},
    {"company_name": "Abbott", "country": "IRL", "city": "Sligo",
     "address": "Ballytivnan, Sligo", "postal_code": "F91",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Abbott Ireland Diagnostics Sligo"},
    {"company_name": "Alexion", "country": "IRL", "city": "Dublin",
     "address": "College Business & Technology Park, Blanchardstown, Dublin 15",
     "postal_code": "D15",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Alexion Dublin Manufacturing"},

    # -- Austria --
    {"company_name": "Sandoz", "country": "AUT", "city": "Kundl",
     "address": "Biochemiestrasse 10, 6250 Kundl", "postal_code": "6250",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Sandoz GmbH Kundl Antibiotics Plant"},
    {"company_name": "Takeda", "country": "AUT", "city": "Vienna",
     "address": "Industriestrasse 67, 1221 Wien", "postal_code": "1221",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Takeda Austria GmbH Wien Production"},

    # -- Finland --
    {"company_name": "Orion", "country": "FIN", "city": "Espoo",
     "address": "Orionintie 1, 02200 Espoo", "postal_code": "02200",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Orion Corporation Espoo Plant"},
    {"company_name": "Orion", "country": "FIN", "city": "Turku",
     "address": "Tengstrominkatu 8, 20360 Turku", "postal_code": "20360",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Orion Corporation Turku Production"},

    # -- Poland --
    {"company_name": "Polpharma", "country": "POL", "city": "Starogard Gdanski",
     "address": "ul. Pelplinska 19, 83-200 Starogard Gdanski",
     "postal_code": "83-200",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Polpharma SA Production Plant"},
    {"company_name": "Adamed Pharma", "country": "POL", "city": "Pabianice",
     "address": "ul. Marszalka J. Pilsudskiego 5, 95-200 Pabianice",
     "postal_code": "95-200",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Adamed Pharma Production Pabianice"},

    # -- Hungary --
    {"company_name": "Gedeon Richter", "country": "HUN", "city": "Budapest",
     "address": "Gyomroi ut 19-21, 1103 Budapest", "postal_code": "1103",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Gedeon Richter Plc Budapest Plant"},
    {"company_name": "Egis Pharmaceuticals", "country": "HUN", "city": "Budapest",
     "address": "Kereszturi ut 30-38, 1106 Budapest", "postal_code": "1106",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Egis Pharmaceuticals Budapest"},

    # -- Czech Republic --
    {"company_name": "Zentiva", "country": "CZE", "city": "Prague",
     "address": "U Kabelovny 130, 10237 Praha 10", "postal_code": "10237",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Zentiva Production Prague"},
    {"company_name": "Teva Czech Industries", "country": "CZE", "city": "Opava",
     "address": "Ostravska 29, 74770 Opava-Komarov", "postal_code": "74770",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Teva Czech Industries Opava"},

    # -- Portugal --
    {"company_name": "Bial", "country": "PRT", "city": "Porto",
     "address": "A Av. da Siderurgia Nacional, 4745-457 S. Mamede do Coronado",
     "postal_code": "4745-457",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Bial Portela & Ca Production"},
    {"company_name": "Hovione", "country": "PRT", "city": "Loures",
     "address": "Sete Casas, 2674-506 Loures", "postal_code": "2674-506",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Hovione API Manufacturing Loures"},

    # -- Slovenia --
    {"company_name": "Krka", "country": "SVN", "city": "Novo Mesto",
     "address": "Smarjeska cesta 6, 8501 Novo mesto", "postal_code": "8501",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Krka d.d. Production Novo Mesto"},
    {"company_name": "Lek", "country": "SVN", "city": "Ljubljana",
     "address": "Verovskova ulica 57, 1526 Ljubljana", "postal_code": "1526",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Lek Pharmaceuticals Ljubljana"},

    # -- Greece --
    {"company_name": "Pharmathen", "country": "GRC", "city": "Athens",
     "address": "6 Dervenakion, 15351 Pallini, Attica", "postal_code": "15351",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Pharmathen SA Athens Production"},
    {"company_name": "Elpen Pharmaceutical", "country": "GRC", "city": "Athens",
     "address": "Lefkippou 2, 14564 Kifissia, Attica", "postal_code": "14564",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Elpen SA Production Kifissia"},

    # -- Romania --
    {"company_name": "Antibiotice", "country": "ROU", "city": "Iasi",
     "address": "Str. Valea Lupului 1, 707410 Iasi", "postal_code": "707410",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Antibiotice SA Iasi Plant"},

    # -- Norway --
    {"company_name": "Curida", "country": "NOR", "city": "Elverum",
     "address": "Solaveien 5, 2408 Elverum", "postal_code": "2408",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Curida AS Sterile Manufacturing"},

    # -- Multi-national EU CDMO / CMOs --
    {"company_name": "Catalent", "country": "ITA", "city": "Aprilia",
     "address": "Via Nettunense km 20.100, 04011 Aprilia", "postal_code": "04011",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Catalent Anagni Biologics"},
    {"company_name": "Catalent", "country": "BEL", "city": "Brussels",
     "address": "Boulevard Industriel 51, 7700 Mouscron", "postal_code": "7700",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Catalent Belgium Softgel Production"},
    {"company_name": "Siegfried", "country": "CHE", "city": "Zofingen",
     "address": "Untere Bruehlstr. 4, 4800 Zofingen", "postal_code": "4800",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Siegfried AG Drug Substance Zofingen"},
    {"company_name": "Siegfried", "country": "DEU", "city": "Hameln",
     "address": "Sundstr. 1, 31785 Hameln", "postal_code": "31785",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Siegfried PharmaChemikalien Hameln"},
    {"company_name": "Fareva", "country": "FRA", "city": "Amboise",
     "address": "Zone Industrielle, 37400 Amboise", "postal_code": "37400",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Fareva Amboise CDMO Site"},
    {"company_name": "Corden Pharma", "country": "ITA", "city": "Latina",
     "address": "Via del Murillo km 2.800, 04013 Sermoneta", "postal_code": "04013",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Corden Pharma Latina API Production"},
    {"company_name": "Corden Pharma", "country": "FRA", "city": "Chenove",
     "address": "7 Rue de Longvic, 21300 Chenove", "postal_code": "21300",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Corden Pharma Chenove Peptide Manufacturing"},
    {"company_name": "Thermo Fisher Scientific", "country": "ITA",
     "city": "Monza", "address": "Via Mantegna 20, 20900 Monza",
     "postal_code": "20900",
     "facility_type": "manufacturing", "gmp_status": "EU-GMP",
     "site_name": "Thermo Fisher Monza Pharma Services"},
]


# ---------------------------------------------------------------------------
# SPOR OMS API Client
# ---------------------------------------------------------------------------
class _SPORClient:
    """Low-level async client for the EMA SPOR OMS REST API.

    Handles guest session acquisition and paginated queries.
    The SPOR API at /v1/ requires a Bearer token. The guest token
    is obtained by loading the OMSWI portal page, which sets session
    cookies, and then calling the sporguest permissions endpoint.

    If guest auth fails (as it often does from non-browser clients),
    the client falls back gracefully and reports the failure.
    """

    def __init__(self):
        self._token: str | None = None
        self._client: httpx.AsyncClient | None = None
        self._authenticated = False

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=False,  # We handle redirects manually
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        return self

    async def __aexit__(self, *args):
        if self._client:
            await self._client.aclose()

    async def try_guest_auth(self) -> bool:
        """Attempt to obtain a guest session token from the SPOR portal.

        The OMSWI Angular app's auth flow:
        1. Load /omswi/ (gets session cookie ema-adc-cookie)
        2. GET /v1/permissions/sporguest (returns permissions + token)

        Returns True if authentication succeeded.
        """
        if not self._client:
            return False

        try:
            # Step 1: Load the OMSWI page to get session cookie
            logger.info("SPOR: attempting guest session acquisition...")
            portal_resp = await self._client.get(
                SPOR_OMSWI + "/",
                follow_redirects=True,
            )
            # The response sets ema-adc-cookie; httpx stores it automatically

            # Step 2: Try guest permissions endpoint
            await asyncio.sleep(REQUEST_DELAY_SECS)
            guest_resp = await self._client.get(SPOR_GUEST_PERMISSIONS)

            if guest_resp.status_code == 200:
                data = guest_resp.json()
                # The response may contain a token in various locations
                token = data.get("token") or data.get("access_token")
                if token:
                    self._token = token
                    self._client.headers["Authorization"] = f"Bearer {token}"
                    self._authenticated = True
                    logger.info("SPOR: guest authentication successful")
                    return True
                else:
                    # 200 but no token -- permissions came back but we may
                    # already be authenticated via cookies
                    self._authenticated = True
                    logger.info(
                        "SPOR: guest endpoint returned 200 (cookie auth)"
                    )
                    return True

            logger.warning(
                "SPOR: guest auth failed with HTTP %d. "
                "The SPOR API requires authentication that cannot be "
                "obtained programmatically from non-browser clients. "
                "Falling back to curated data.",
                guest_resp.status_code,
            )
            return False

        except Exception as exc:
            logger.warning("SPOR: guest auth failed: %s", exc)
            return False

    @property
    def is_authenticated(self) -> bool:
        return self._authenticated

    async def search_locations(
        self,
        country_iso2: str | None = None,
        name: str | None = None,
        status: str = "ACTIVE",
        page_size: int = SEARCH_PAGE_SIZE,
        max_results: int = MAX_ORGS_PER_COUNTRY,
    ) -> list[dict[str, Any]]:
        """Search OMS locations with optional country/name filters.

        The SPOR locations endpoint returns pharmaceutical sites with:
        - Organisation name and SPOR ID
        - Address (street, city, postal code, country)
        - Roles (manufacturer, MAH, importer, etc.)
        - Status (active/inactive)

        Returns parsed location dicts.
        """
        if not self._client or not self._authenticated:
            return []

        all_results: list[dict] = []
        page = 1

        while len(all_results) < max_results:
            params: dict[str, Any] = {
                "summary": "true",
                "status": status,
                "pagesize": min(page_size, max_results - len(all_results)),
                "page": page,
            }
            if country_iso2:
                params["country"] = country_iso2
            if name:
                params["name"] = name

            await asyncio.sleep(REQUEST_DELAY_SECS)

            try:
                resp = await self._client.get(
                    SPOR_LOCATIONS_URL, params=params
                )
                if resp.status_code == 401:
                    logger.warning("SPOR: session expired during search")
                    self._authenticated = False
                    break
                if resp.status_code != 200:
                    logger.warning(
                        "SPOR locations search returned %d", resp.status_code
                    )
                    break

                data = resp.json()
                locations = self._parse_locations_response(data)
                if not locations:
                    break

                all_results.extend(locations)

                # Check if there are more pages
                total = self._extract_total(data)
                if total and len(all_results) >= total:
                    break
                page += 1

            except Exception as exc:
                logger.warning("SPOR locations search failed: %s", exc)
                break

        return all_results

    async def get_organisation(self, org_id: str) -> dict[str, Any] | None:
        """Fetch full details for a single organisation by SPOR ID."""
        if not self._client or not self._authenticated:
            return None

        await asyncio.sleep(REQUEST_DELAY_SECS)

        try:
            resp = await self._client.get(
                f"{SPOR_ORGANISATIONS_URL}/{org_id}"
            )
            if resp.status_code != 200:
                return None
            return resp.json()
        except Exception as exc:
            logger.warning(
                "SPOR: failed to fetch org %s: %s", org_id, exc
            )
            return None

    # ------------------------------------------------------------------
    # Response parsing helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_locations_response(data: dict) -> list[dict[str, Any]]:
        """Parse SPOR locations response into a flat list of site dicts.

        The SPOR response uses a nested XML-like JSON structure:
        {"locations": {"total-items": N, "location": [...]}}
        Each location has: name, identifier, address, status, roles, etc.
        """
        locations_wrapper = data.get("locations", data)
        if isinstance(locations_wrapper, dict):
            items = locations_wrapper.get("location", [])
        elif isinstance(locations_wrapper, list):
            items = locations_wrapper
        else:
            return []

        if isinstance(items, dict):
            items = [items]

        parsed = []
        for item in items:
            if not isinstance(item, dict):
                continue

            loc: dict[str, Any] = {}

            # Name
            loc["name"] = (
                item.get("name", "")
                or item.get("organisation-name", "")
                or ""
            ).strip()
            if not loc["name"]:
                continue

            # SPOR ID
            id_block = item.get("identifier", item.get("id", {}))
            if isinstance(id_block, dict):
                loc["spor_id"] = id_block.get("id", id_block.get("value", ""))
            elif isinstance(id_block, str):
                loc["spor_id"] = id_block
            else:
                loc["spor_id"] = ""

            # Address
            addr = item.get("address", {})
            if isinstance(addr, dict):
                loc["street"] = addr.get("street", addr.get("streetAddress", ""))
                loc["city"] = addr.get("city", addr.get("municipalityName", ""))
                loc["postal_code"] = addr.get(
                    "postalCode", addr.get("postCode", addr.get("zip", ""))
                )
                country_block = addr.get("country", {})
                if isinstance(country_block, dict):
                    loc["country_iso2"] = country_block.get(
                        "code", country_block.get("iso2", "")
                    )
                    loc["country_name"] = country_block.get(
                        "name", country_block.get("shortName", "")
                    )
                elif isinstance(country_block, str):
                    loc["country_iso2"] = country_block
                    loc["country_name"] = country_block
                else:
                    loc["country_iso2"] = ""
                    loc["country_name"] = ""
            else:
                loc["street"] = ""
                loc["city"] = ""
                loc["postal_code"] = ""
                loc["country_iso2"] = ""
                loc["country_name"] = ""

            # Roles / organization type
            roles = item.get("roles", item.get("role", []))
            if isinstance(roles, dict):
                roles = [roles]
            loc["roles"] = []
            for role in roles:
                if isinstance(role, dict):
                    role_name = role.get("name", role.get("role-name", ""))
                    if role_name:
                        loc["roles"].append(role_name.strip().lower())
                elif isinstance(role, str):
                    loc["roles"].append(role.strip().lower())

            # Status
            loc["status"] = (
                item.get("status", item.get("statusCode", "active"))
            )
            if isinstance(loc["status"], dict):
                loc["status"] = loc["status"].get("name", "active")

            # Organisation ID (parent)
            org_ref = item.get("organisation", item.get("org-id", {}))
            if isinstance(org_ref, dict):
                loc["org_id"] = org_ref.get("id", "")
            elif isinstance(org_ref, str):
                loc["org_id"] = org_ref
            else:
                loc["org_id"] = ""

            parsed.append(loc)

        return parsed

    @staticmethod
    def _extract_total(data: dict) -> int | None:
        """Extract total-items count from SPOR response."""
        locations_wrapper = data.get("locations", data)
        if isinstance(locations_wrapper, dict):
            total = locations_wrapper.get("total-items")
            if total is not None:
                try:
                    return int(total)
                except (ValueError, TypeError):
                    pass
        return None


# ---------------------------------------------------------------------------
# Main Adapter
# ---------------------------------------------------------------------------
class EMASPORAdapter:
    """Multi-step enrichment adapter that fetches EU manufacturing site data
    from the EMA SPOR/OMS API and curated sources, then updates existing EU
    companies with real facility addresses, types, and GMP status.

    Pipeline steps:
    1. Try SPOR OMS guest auth; if it works, query locations by country
    2. Merge SPOR results with curated EU manufacturing sites database
    3. Match sites to existing market_company rows (from EMA Article 57)
    4. Create/update market_facility rows with real addresses
    5. Geocode via Nominatim
    6. Create/update market_license rows with GMP status
    """

    source_type = "ema_spor"

    def __init__(self, db: AsyncSession):
        self.db = db
        self.run: MarketSourceRun | None = None
        self._normalizer = NormalizeService()

        # Chemistry taxonomy cache
        self._families: dict[str, MarketChemistryFamily] = {}
        self._molecules: dict[str, MarketChemistryMolecule] = {}

        # Tracking counters
        self._spor_sites_fetched = 0
        self._curated_sites_used = 0
        self._facilities_created = 0
        self._facilities_updated = 0
        self._companies_enriched = 0
        self._geocoded = 0
        self._licenses_created = 0
        self._candidates_created = 0

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    async def execute(self) -> MarketSourceRun:
        """Run the full SPOR/OMS enrichment pipeline.

        Returns the completed MarketSourceRun.
        """
        await self._start_run()
        try:
            await self._load_chemistry_taxonomy()

            # Step 1: Try SPOR API
            spor_sites = await self._fetch_spor_sites()

            # Step 2: Load curated sites
            curated_sites = self._load_curated_sites()

            # Step 3: Merge and dedup
            all_sites = self._merge_sites(spor_sites, curated_sites)

            logger.info(
                "EMA SPOR: %d SPOR sites + %d curated = %d merged sites",
                len(spor_sites), len(curated_sites), len(all_sites),
            )

            # Step 4: Resolve sites to companies + create facilities
            await self._resolve_sites(all_sites)

            await self._complete_run()

        except Exception as exc:
            await self._fail_run(str(exc))
            raise

        return self.run

    # ------------------------------------------------------------------
    # Step 1: SPOR API fetch
    # ------------------------------------------------------------------
    async def _fetch_spor_sites(self) -> list[dict[str, Any]]:
        """Query the SPOR OMS API for manufacturing sites across EU countries.

        Returns a list of normalized site dicts.
        """
        all_sites: list[dict[str, Any]] = []

        async with _SPORClient() as client:
            auth_ok = await client.try_guest_auth()

            if not auth_ok:
                logger.info(
                    "EMA SPOR: SPOR API auth failed (expected -- API requires "
                    "browser-based OAuth session). Using curated data only."
                )
                return []

            # Query each EU country
            for iso2, iso3 in EU_COUNTRIES_ISO2_TO_ISO3.items():
                logger.info("EMA SPOR: querying SPOR for country %s", iso2)
                locations = await client.search_locations(
                    country_iso2=iso2,
                    max_results=MAX_ORGS_PER_COUNTRY,
                )

                for loc in locations:
                    site = self._normalize_spor_location(loc, iso3)
                    if site:
                        all_sites.append(site)

                self._spor_sites_fetched += len(locations)

        logger.info(
            "EMA SPOR: fetched %d sites from SPOR API across %d countries",
            len(all_sites), len(EU_COUNTRIES_ISO2_TO_ISO3),
        )
        return all_sites

    def _normalize_spor_location(
        self, loc: dict[str, Any], fallback_iso3: str
    ) -> dict[str, Any] | None:
        """Normalize a SPOR location dict to our internal format."""
        name = loc.get("name", "").strip()
        if not name:
            return None

        country_iso2 = loc.get("country_iso2", "")
        country_iso3 = EU_COUNTRIES_ISO2_TO_ISO3.get(
            country_iso2.upper(), fallback_iso3
        )

        # Determine facility type from roles
        facility_type = "manufacturing"
        roles = loc.get("roles", [])
        for role in roles:
            mapped = OMS_ROLE_TO_FACILITY_TYPE.get(role)
            if mapped:
                facility_type = mapped
                break

        return {
            "company_name": name,
            "country": country_iso3,
            "city": loc.get("city", ""),
            "address": self._build_address(
                loc.get("street", ""),
                loc.get("postal_code", ""),
                loc.get("city", ""),
            ),
            "postal_code": loc.get("postal_code", ""),
            "facility_type": facility_type,
            "gmp_status": "EU-GMP" if "manufactur" in " ".join(roles) else None,
            "site_name": name,
            "spor_id": loc.get("spor_id", ""),
            "roles": roles,
            "source": "spor_api",
        }

    @staticmethod
    def _build_address(street: str, postal: str, city: str) -> str:
        """Build a display address from parts."""
        parts = [p.strip() for p in [street, postal, city] if p and p.strip()]
        return ", ".join(parts) if parts else ""

    # ------------------------------------------------------------------
    # Step 2: Curated sites
    # ------------------------------------------------------------------
    def _load_curated_sites(self) -> list[dict[str, Any]]:
        """Load the hardcoded curated EU manufacturing sites.

        Returns site dicts in the same format as _normalize_spor_location.
        """
        sites = []
        for entry in _EU_MANUFACTURING_SITES:
            sites.append({
                "company_name": entry["company_name"],
                "country": entry["country"],
                "city": entry.get("city", ""),
                "address": entry.get("address", ""),
                "postal_code": entry.get("postal_code", ""),
                "facility_type": entry.get("facility_type", "manufacturing"),
                "gmp_status": entry.get("gmp_status"),
                "site_name": entry.get("site_name", entry["company_name"]),
                "spor_id": "",
                "roles": [],
                "source": "curated",
            })
        self._curated_sites_used = len(sites)
        return sites

    # ------------------------------------------------------------------
    # Step 3: Merge and dedup
    # ------------------------------------------------------------------
    def _merge_sites(
        self,
        spor_sites: list[dict[str, Any]],
        curated_sites: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Merge SPOR and curated sites, deduplicating by (canonical_name, city).

        SPOR data takes priority when duplicates exist (it has real SPOR IDs).
        """
        seen: dict[str, dict[str, Any]] = {}

        # Add SPOR sites first (higher priority)
        for site in spor_sites:
            key = self._dedup_key(site)
            if key:
                seen[key] = site

        # Add curated sites only if not already present from SPOR
        for site in curated_sites:
            key = self._dedup_key(site)
            if key and key not in seen:
                seen[key] = site

        return list(seen.values())

    def _dedup_key(self, site: dict[str, Any]) -> str | None:
        """Build a dedup key from company name + city."""
        name = site.get("company_name", "")
        if not name:
            return None
        canonical = self._normalizer.normalize_company_name(name)
        city = (site.get("city") or "").strip().upper()
        return f"{canonical}:{city}" if canonical else None

    # ------------------------------------------------------------------
    # Step 4: Resolve sites to companies + facilities
    # ------------------------------------------------------------------
    async def _resolve_sites(self, sites: list[dict[str, Any]]) -> None:
        """Match sites to existing market_company rows and create facilities.

        For each site:
        1. Find matching company by canonical name (or name + country)
        2. Create/update market_facility with real address data
        3. Geocode the facility
        4. Create EU-GMP license if GMP status is present
        5. Stage a market_candidate row for audit trail
        """
        enriched_companies: set[str] = set()

        for site in sites:
            company_name = site.get("company_name", "")
            if not company_name:
                continue

            display_name = self._normalizer.normalize_company_name_display(
                company_name
            )
            country_iso3 = site.get("country", "")

            # Find existing company
            company = await self._find_company(display_name, country_iso3)

            if not company:
                # Create new company
                company = MarketCompany(
                    name=display_name,
                    name_aliases=(
                        [company_name]
                        if company_name != display_name
                        else None
                    ),
                    country=country_iso3 or None,
                    verticals=["pharma"],
                    company_type="manufacturer",
                    tier=self._normalizer.classify_tier(country_iso3),
                    relationship_type="prospect",
                )
                self.db.add(company)
                await self.db.flush()

            # Ensure pharma is in verticals
            if company.verticals:
                if "pharma" not in company.verticals:
                    company.verticals = company.verticals + ["pharma"]
            else:
                company.verticals = ["pharma"]

            # Create or update facility
            facility = await self._find_or_create_facility(company, site)
            if facility:
                enriched_companies.add(str(company.id))

            # Create EU-GMP license
            if site.get("gmp_status") and facility:
                await self._ensure_gmp_license(facility, site)

            # Stage candidate for audit trail
            await self._stage_candidate(company, facility, site)

        self._companies_enriched = len(enriched_companies)

        # Geocode all new/updated facilities that lack coordinates
        await self._geocode_facilities()

        await self.db.flush()

    async def _find_company(
        self, display_name: str, country_iso3: str
    ) -> MarketCompany | None:
        """Find an existing market_company by display name, with optional
        country filter for disambiguation."""
        # Try exact name + country first
        if country_iso3:
            result = await self.db.execute(
                select(MarketCompany).where(
                    MarketCompany.name == display_name,
                    MarketCompany.country == country_iso3,
                ).limit(1)
            )
            company = result.scalar_one_or_none()
            if company:
                return company

        # Try name only (company may be registered under a different country)
        result = await self.db.execute(
            select(MarketCompany).where(
                MarketCompany.name == display_name
            ).limit(1)
        )
        company = result.scalar_one_or_none()
        if company:
            return company

        # Try partial match via aliases JSONB contains
        # (e.g. "Bayer AG" matching company named "Bayer")
        canonical = self._normalizer.normalize_company_name(display_name)
        if canonical and len(canonical) >= 4:
            result = await self.db.execute(
                select(MarketCompany).where(
                    func.upper(MarketCompany.name).contains(canonical[:20])
                ).limit(1)
            )
            company = result.scalar_one_or_none()
            if company:
                return company

        return None

    async def _find_or_create_facility(
        self, company: MarketCompany, site: dict[str, Any]
    ) -> MarketFacility | None:
        """Find existing facility or create a new one from site data.

        Matches on (company_id, city, country). If found, updates with
        richer data from the new source.
        """
        city = (site.get("city") or "").strip()
        country = site.get("country") or company.country
        address = site.get("address", "")
        facility_type = site.get("facility_type", "manufacturing")
        site_name = site.get("site_name", "")

        # Check for existing facility at same company + city + country
        query = select(MarketFacility).where(
            MarketFacility.company_id == company.id,
        )
        if city:
            query = query.where(
                func.upper(MarketFacility.city) == city.upper()
            )
        if country:
            query = query.where(MarketFacility.country == country)

        result = await self.db.execute(query.limit(1))
        facility = result.scalar_one_or_none()

        if facility:
            # Update with richer data if we have it
            updated = False
            if address and (not facility.address or len(address) > len(facility.address or "")):
                facility.address = address
                updated = True
            if city and not facility.city:
                facility.city = city
                updated = True
            if facility_type and facility_type != "manufacturing" and facility.facility_type == "manufacturing":
                facility.facility_type = facility_type
                updated = True
            if site.get("gmp_status") and not facility.gmp_status:
                facility.gmp_status = site["gmp_status"]
                updated = True
            if site_name and facility.name and "(" in facility.name and ")" in facility.name:
                # Replace generic names like "Bayer (DEU)" with real site names
                facility.name = site_name
                updated = True

            if updated:
                self._facilities_updated += 1
            return facility

        # Create new facility
        facility = MarketFacility(
            company_id=company.id,
            name=site_name or f"{company.name} ({city or country or 'EU'})",
            address=address or None,
            city=city or None,
            state_province=None,
            country=country or company.country,
            facility_type=facility_type,
            gmp_status=site.get("gmp_status"),
        )
        self.db.add(facility)
        await self.db.flush()
        self._facilities_created += 1
        return facility

    async def _ensure_gmp_license(
        self, facility: MarketFacility, site: dict[str, Any]
    ) -> None:
        """Create an EU-GMP license for the facility if one doesn't exist."""
        result = await self.db.execute(
            select(MarketLicense).where(
                MarketLicense.facility_id == facility.id,
                MarketLicense.license_type == "eu_gmp",
            ).limit(1)
        )
        existing = result.scalar_one_or_none()
        if existing:
            return

        spor_id = site.get("spor_id", "")
        license_number = spor_id if spor_id else None

        lic = MarketLicense(
            facility_id=facility.id,
            license_type="eu_gmp",
            license_number=license_number,
            regulator_url="https://eudragmdp.ema.europa.eu/inspections/",
            status="active",
            raw_payload={
                "source": site.get("source", "curated"),
                "gmp_status": site.get("gmp_status"),
                "roles": site.get("roles", []),
                "spor_id": spor_id,
            },
        )
        self.db.add(lic)
        self._licenses_created += 1

    async def _stage_candidate(
        self,
        company: MarketCompany,
        facility: MarketFacility | None,
        site: dict[str, Any],
    ) -> None:
        """Create a market_candidate row for audit trail."""
        candidate = MarketCandidate(
            source_run_id=self.run.id,
            source_type=self.source_type,
            raw_name=site.get("company_name", ""),
            raw_address=site.get("address", ""),
            raw_country=site.get("country", ""),
            raw_payload={
                "site_name": site.get("site_name", ""),
                "city": site.get("city", ""),
                "postal_code": site.get("postal_code", ""),
                "facility_type": site.get("facility_type", ""),
                "gmp_status": site.get("gmp_status"),
                "spor_id": site.get("spor_id", ""),
                "roles": site.get("roles", []),
                "source": site.get("source", "curated"),
            },
            resolved_company_id=company.id,
            resolved_facility_id=facility.id if facility else None,
            resolution_method="name_country_match",
            resolution_score=90,
        )
        self.db.add(candidate)
        self._candidates_created += 1

    # ------------------------------------------------------------------
    # Step 5: Geocoding
    # ------------------------------------------------------------------
    async def _geocode_facilities(self) -> None:
        """Geocode all facilities from this run that lack lat/lng."""
        # Find facilities created/updated in this run that need geocoding
        result = await self.db.execute(
            select(MarketFacility).where(
                MarketFacility.latitude.is_(None),
                MarketFacility.city.isnot(None),
            ).limit(200)  # Cap to avoid overwhelming Nominatim
        )
        facilities = list(result.scalars().all())

        if not facilities:
            return

        logger.info("EMA SPOR: geocoding %d facilities", len(facilities))

        for facility in facilities:
            coords = await NormalizeService.geocode(
                city=facility.city,
                country=facility.country,
            )
            if coords:
                facility.latitude, facility.longitude = coords
                self._geocoded += 1

        logger.info(
            "EMA SPOR: geocoded %d / %d facilities",
            self._geocoded, len(facilities),
        )

    # ------------------------------------------------------------------
    # Chemistry taxonomy loading
    # ------------------------------------------------------------------
    async def _load_chemistry_taxonomy(self) -> None:
        """Load chemistry families and molecules for edge creation."""
        from sqlalchemy.orm import selectinload

        families = await self.db.execute(
            select(MarketChemistryFamily).options(
                selectinload(MarketChemistryFamily.molecules)
            )
        )
        for fam in families.scalars().all():
            self._families[fam.name.lower()] = fam
            for mol in fam.molecules:
                self._molecules[mol.cas_number] = mol
                if mol.common_names:
                    for name in mol.common_names:
                        self._molecules[name.lower()] = mol

        logger.info(
            "EMA SPOR: loaded %d chemistry families, %d molecules",
            len(self._families), len(self._molecules),
        )

    # ------------------------------------------------------------------
    # Run tracking
    # ------------------------------------------------------------------
    async def _start_run(self) -> None:
        """Create a new source_run record."""
        self.run = MarketSourceRun(
            source_type=self.source_type,
            status="running",
            started_at=datetime.now(timezone.utc),
        )
        self.db.add(self.run)
        await self.db.flush()
        logger.info("EMA SPOR adapter run started: %s", self.run.id)

    async def _complete_run(self) -> None:
        """Mark run as completed with counts."""
        self.run.status = "completed"
        self.run.completed_at = datetime.now(timezone.utc)
        self.run.rows_fetched = self._spor_sites_fetched + self._curated_sites_used
        self.run.rows_new = self._facilities_created
        self.run.rows_updated = self._facilities_updated
        await self.db.commit()

        logger.info(
            "EMA SPOR adapter completed: "
            "spor_fetched=%d curated=%d "
            "facilities_created=%d facilities_updated=%d "
            "companies_enriched=%d geocoded=%d licenses=%d candidates=%d",
            self._spor_sites_fetched, self._curated_sites_used,
            self._facilities_created, self._facilities_updated,
            self._companies_enriched, self._geocoded,
            self._licenses_created, self._candidates_created,
        )

    async def _fail_run(self, error_message: str) -> None:
        """Mark run as failed."""
        if self.run:
            self.run.status = "failed"
            self.run.completed_at = datetime.now(timezone.utc)
            self.run.rows_fetched = (
                self._spor_sites_fetched + self._curated_sites_used
            )
            self.run.rows_new = self._facilities_created
            self.run.rows_updated = self._facilities_updated
            self.run.error_message = error_message[:2000]
            await self.db.commit()
        logger.error("EMA SPOR adapter failed: %s", error_message)
