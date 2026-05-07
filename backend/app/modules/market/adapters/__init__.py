"""Market Map source adapters package.

Each adapter fetches data from a regulator/source, normalizes it,
and writes to market_candidate + market_source_run.
"""

from app.modules.market.adapters.base import BaseAdapter
from app.modules.market.adapters.fda_decrs import FDADecrsAdapter
from app.modules.market.adapters.openfda import OpenFDAAdapter
from app.modules.market.adapters.ema_article57 import EMAArticle57Adapter
from app.modules.market.adapters.pharmexcil import PharmexcilAdapter
from app.modules.market.adapters.ifra import IFRAAdapter
from app.modules.market.adapters.fema_gras import FEMAGrasAdapter
from app.modules.market.adapters.india_hpc import IndiaHPCAdapter
from app.modules.market.adapters.japan_companies import JapanCompaniesAdapter
from app.modules.market.adapters.anvisa import ANVISAAdapter
from app.modules.market.adapters.uk_companies import UKCompaniesAdapter
from app.modules.market.adapters.china_companies import ChinaCompaniesAdapter
from app.modules.market.adapters.korea_companies import KoreaCompaniesAdapter
from app.modules.market.adapters.dailymed_spl import DailyMedSPLAdapter
from app.modules.market.adapters.ema_spor import EMASPORAdapter
from app.modules.market.adapters.pharmacompass import PharmaCompassAdapter
from app.modules.market.adapters.us_hpc_manufacturers import USHPCManufacturersAdapter

__all__ = [
    "BaseAdapter",
    "FDADecrsAdapter",
    "OpenFDAAdapter",
    "EMAArticle57Adapter",
    "PharmexcilAdapter",
    "IFRAAdapter",
    "FEMAGrasAdapter",
    "IndiaHPCAdapter",
    "JapanCompaniesAdapter",
    "ANVISAAdapter",
    "UKCompaniesAdapter",
    "ChinaCompaniesAdapter",
    "KoreaCompaniesAdapter",
    "DailyMedSPLAdapter",
    "EMASPORAdapter",
    "PharmaCompassAdapter",
    "USHPCManufacturersAdapter",
]
