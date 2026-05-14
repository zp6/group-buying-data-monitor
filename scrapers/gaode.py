# ============================================================
# 高德地图爬虫
# ============================================================
# 高德有公开 API（Web服务API），优先使用 API 获取数据。
# 文档：https://lbs.amap.com/api/webservice/guide/api/search
# ============================================================

import logging
from datetime import datetime

from .base import BaseScraper

logger = logging.getLogger("monitor.scraper.gaode")


class GaodeScraper(BaseScraper):
    """高德地图数据抓取（基于高德 Web 服务 API）"""

    platform_name = "gaode"

    # 高德 API 基础 URL
    DETAIL_URL = "https://restapi.amap.com/v3/place/detail"
    SEARCH_URL = "https://restapi.amap.com/v3/place/text"
    # 评论接口（高德评论 API）
    COMMENT_URL = "https://restapi.amap.com/v3/place/comment"

    def __init__(self, config: dict, store_config: dict):
        super().__init__(config, store_config)
        plat = store_config.get("platforms", {}).get("gaode", {})
        self.poi_id = plat.get("poi_id", "")
        self.api_key = plat.get("api_key", "")

    def scrape(self) -> dict:
        result = {
            "platform": self.platform_name,
            "store": self.store_name,
            "timestamp": datetime.now().isoformat(),
            "rating": None,
            "review_count": None,
            "rank": None,
            "extra": {},
        }

        if not self.api_key:
            logger.warning("[%s] 未配置高德 API Key", self.platform_name)
            return result

        if not self.poi_id:
            logger.warning("[%s] 未配置 POI ID", self.platform_name)
            return result

        # 1. 获取 POI 详情（含评分）
        detail = self._get_detail()
        if detail:
            result.update(detail)

        # 2. 获取评论数
        comments = self._get_comments()
        if comments:
            result["review_count"] = comments.get("review_count")
            result["extra"].update(comments.get("extra", {}))

        return result

    def _get_detail(self) -> dict | None:
        """通过高德 POI 详情 API 获取门店信息"""
        try:
            params = {
                "key": self.api_key,
                "id": self.poi_id,
                "extensions": "all",  # all 返回详细信息
            }
            resp = self.safe_get(self.DETAIL_URL, params=params)
            if not resp:
                return None

            data = resp.json()
            if data.get("status") != "1":
                logger.warning("[%s] 高德 API 返回错误: %s",
                               self.platform_name, data.get("info"))
                return None

            pois = data.get("pois", [])
            if not pois:
                logger.warning("[%s] 未找到 POI 数据", self.platform_name)
                return None

            poi = pois[0]
            result = {}

            # 评分
            rating = poi.get("rating")
            if rating:
                try:
                    result["rating"] = float(rating)
                except ValueError:
                    pass

            # POI 名称
            result["extra"] = {
                "name": poi.get("name", ""),
                "address": poi.get("address", ""),
                "type": poi.get("type", ""),
                "tel": poi.get("tel", ""),
            }

            # 营业状态
            biz = poi.get("biz_ext", {})
            if biz:
                result["extra"]["open_time"] = biz.get("open_time", "")
                # 回头率
                if "return_rate" in biz:
                    result["extra"]["return_rate"] = biz["return_rate"]

            # 榜单信息
            deep_type = poi.get("deep_type", "")
            if deep_type:
                result["extra"]["deep_type"] = deep_type

            # 搜索排名（需要额外查询）
            rank = self._get_rank(poi.get("name", ""), poi.get("cityname", ""))
            if rank:
                result["rank"] = rank

            return result
        except Exception as exc:
            logger.error("[%s] 高德详情 API 异常: %s", self.platform_name, exc)
            return None

    def _get_rank(self, shop_name: str, city: str) -> int | None:
        """
        通过搜索 API 获取门店在同类搜索中的排名
        """
        try:
            # 用门店类型 + 区域搜索，找到目标门店的位置
            params = {
                "key": self.api_key,
                "keywords": shop_name,
                "city": city or "全国",
                "citylimit": "true" if city else "false",
                "extensions": "base",
            }
            resp = self.safe_get(self.SEARCH_URL, params=params)
            if not resp:
                return None

            data = resp.json()
            pois = data.get("pois", [])
            for idx, poi in enumerate(pois, 1):
                if poi.get("id") == self.poi_id:
                    return idx
            return None
        except Exception as exc:
            logger.error("[%s] 排名查询异常: %s", self.platform_name, exc)
            return None

    def _get_comments(self) -> dict | None:
        """获取评论数据（高德评论 API）"""
        try:
            params = {
                "key": self.api_key,
                "id": self.poi_id,
                "offset": "0",
                "limit": "20",
            }
            resp = self.safe_get(self.COMMENT_URL, params=params)
            if not resp:
                return None

            data = resp.json()
            if data.get("status") != "1":
                return None

            total = data.get("total", 0)
            comments = data.get("comments", [])

            result = {
                "review_count": int(total) if total else None,
                "extra": {},
            }

            # 最新评论摘要
            recent = []
            for c in comments[:5]:
                recent.append({
                    "text": c.get("text", "")[:200],
                    "score": c.get("score"),
                    "date": c.get("date", ""),
                })
            if recent:
                result["extra"]["recent_comments"] = recent

            return result
        except Exception as exc:
            logger.error("[%s] 评论 API 异常: %s", self.platform_name, exc)
            return None
