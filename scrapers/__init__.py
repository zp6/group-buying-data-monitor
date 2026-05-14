# scrapers package
from .base import BaseScraper
from .dianping import DianpingScraper
from .douyin import DouyinScraper
from .gaode import GaodeScraper
from .meituan import MeituanScraper
from .eleme import ElemeScraper
from .jd import JDScraper

__all__ = [
    "BaseScraper",
    "DianpingScraper",
    "DouyinScraper",
    "GaodeScraper",
    "MeituanScraper",
    "ElemeScraper",
    "JDScraper",
]
