# ============================================================
# 京东外卖爬虫
# ============================================================
# 京东外卖（京东到家）数据通过商家后台获取。
# ============================================================

import logging
import re
import json
from datetime import datetime

from bs4 import BeautifulSoup

from .base import BaseScraper

logger = logging.getLogger("monitor.scraper.jd")


class JDScraper(BaseScraper):
    """京东外卖（京东到家）数据抓取"""

    platform_name = "jd"

    def __init__(self, config: dict, store_config: dict):
        super().__init__(config, store_config)
        plat = store_config.get("platforms", {}).get("jd", {})
        self.shop_id = plat.get("shop_id", "")
        cookies = plat.get("cookies", "")
        if cookies:
            self._set_cookies(cookies)

    def _set_cookies(self, cookie_str: str):
        for item in cookie_str.split(";"):
            item = item.strip()
            if "=" in item:
                k, v = item.split("=", 1)
                self.session.cookies.set(k.strip(), v.strip(),
                                         domain=".jd.com")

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

        if not self.shop_id:
            logger.warning("[%s] 未配置京东外卖门店 ID", self.platform_name)
            return result

        # 尝试 H5 页面
        h5_data = self._scrape_h5()
        if h5_data:
            result.update(h5_data)
            return result

        # fallback Selenium
        logger.info("[%s] H5 抓取失败，尝试 Selenium fallback",
                     self.platform_name)
        sel_data = self._scrape_selenium()
        if sel_data:
            result.update(sel_data)

        return result

    def _scrape_h5(self) -> dict | None:
        """抓取京东到家门店页面"""
        try:
            url = f"https://daojia.jd.com/html/store/{self.shop_id}"
            extra_headers = {
                "Referer": "https://daojia.jd.com/",
            }
            resp = self.safe_get(url, extra_headers=extra_headers)
            if not resp:
                return None

            return self._parse_html(resp.text)
        except Exception as exc:
            logger.error("[%s] H5 抓取异常: %s", self.platform_name, exc)
            return None

    def _scrape_selenium(self) -> dict | None:
        """Selenium 方式抓取京东商家后台"""
        try:
            driver = self._get_driver()
            url = "https://biz.jd.com/"
            driver.get(url)

            import time
            time.sleep(5)

            if "login" in driver.current_url.lower():
                logger.warning("[%s] 京东商家后台需要登录", self.platform_name)
                return None

            page_source = driver.page_source
            return self._parse_html(page_source)
        except Exception as exc:
            logger.error("[%s] Selenium 抓取异常: %s", self.platform_name, exc)
            return None

    def _parse_html(self, html: str) -> dict | None:
        """解析京东页面"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            data = {}

            # 从 script 标签提取初始数据
            for script in soup.find_all("script"):
                text = script.string or ""
                if "storeInfo" in text or "shopInfo" in text:
                    # 尝试提取包含门店信息的 JSON
                    json_match = re.search(
                        r'"(?:storeInfo|shopInfo)"\s*:\s*(\{[^}]+\})', text
                    )
                    if json_match:
                        try:
                            jdata = json.loads(json_match.group(1))
                            if jdata.get("rating"):
                                data["rating"] = float(jdata["rating"])
                            if jdata.get("commentCount"):
                                data["review_count"] = int(jdata["commentCount"])
                        except (json.JSONDecodeError, ValueError):
                            pass

            # 通用选择器
            rating_tag = soup.select_one(
                "[class*='rating'] span, [class*='score'] span, .store-score"
            )
            if rating_tag and not data.get("rating"):
                match = re.search(r"[\d.]+", rating_tag.get_text())
                if match:
                    data["rating"] = float(match.group())

            # 月售
            sale_tag = soup.select_one(
                "[class*='month-sale'], [class*='sale-num'], "
                "[class*='order-count']"
            )
            if sale_tag:
                match = re.search(r"[\d]+", sale_tag.get_text())
                if match:
                    data["extra"]["month_orders"] = int(match.group())

            # 门店评分
            score_tag = soup.select_one("[class*='shop-score']")
            if score_tag and not data.get("rating"):
                match = re.search(r"[\d.]+", score_tag.get_text())
                if match:
                    data["rating"] = float(match.group())

            if data:
                return data
            return None
        except Exception as exc:
            logger.error("[%s] HTML 解析异常: %s", self.platform_name, exc)
            return None
