# ============================================================
# 饿了么爬虫
# ============================================================
# 饿了么数据主要通过商家后台获取，方式：
# 1. 饿了么开放平台 API（需申请）
# 2. Selenium 模拟登录商家后台
# 3. 抓取 H5 页面（需 cookies）
# ============================================================

import logging
import re
import json
from datetime import datetime

from bs4 import BeautifulSoup

from .base import BaseScraper

logger = logging.getLogger("monitor.scraper.eleme")


class ElemeScraper(BaseScraper):
    """饿了么数据抓取"""

    platform_name = "eleme"

    def __init__(self, config: dict, store_config: dict):
        super().__init__(config, store_config)
        plat = store_config.get("platforms", {}).get("eleme", {})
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
                                         domain=".ele.me")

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
            logger.warning("[%s] 未配置饿了么门店 ID", self.platform_name)
            return result

        # 尝试 H5 页面
        api_data = self._scrape_h5()
        if api_data:
            result.update(api_data)
            return result

        # fallback Selenium
        logger.info("[%s] H5 抓取失败，尝试 Selenium fallback",
                     self.platform_name)
        sel_data = self._scrape_selenium()
        if sel_data:
            result.update(sel_data)

        return result

    def _scrape_h5(self) -> dict | None:
        """抓取饿了么 H5 页面"""
        try:
            url = f"https://h5.ele.me/shop/{self.shop_id}"
            extra_headers = {
                "Referer": "https://h5.ele.me/",
            }
            resp = self.safe_get(url, extra_headers=extra_headers)
            if not resp:
                return None

            return self._parse_html(resp.text)
        except Exception as exc:
            logger.error("[%s] H5 抓取异常: %s", self.platform_name, exc)
            return None

    def _scrape_selenium(self) -> dict | None:
        """Selenium 方式抓取饿了么商家后台"""
        try:
            driver = self._get_driver()
            url = "https://os.ele.me/"
            driver.get(url)

            import time
            time.sleep(5)

            if "login" in driver.current_url.lower():
                logger.warning("[%s] 饿了么商家后台需要登录",
                               self.platform_name)
                return None

            from selenium.webdriver.common.by import By

            data = {}

            # 尝试获取订单数据
            try:
                # 商家后台通常有经营概况面板
                page_source = driver.page_source
                return self._parse_html(page_source)
            except Exception:
                pass

            if data:
                return data
            return None
        except Exception as exc:
            logger.error("[%s] Selenium 抓取异常: %s", self.platform_name, exc)
            return None

    def _parse_html(self, html: str) -> dict | None:
        """解析饿了么页面"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            data = {}

            # 从 script 标签提取初始数据
            for script in soup.find_all("script"):
                text = script.string or ""
                if "__INITIAL_STATE__" in text or "window.__store__" in text:
                    json_match = re.search(r'\{.*\}', text, re.DOTALL)
                    if json_match:
                        try:
                            jdata = json.loads(json_match.group())
                            # 提取门店信息
                            shop_info = (
                                self._deep_get(jdata, "shop") or
                                self._deep_get(jdata, "shopInfo") or
                                self._deep_get(jdata, "store") or
                                {}
                            )
                            if isinstance(shop_info, dict):
                                if shop_info.get("rating"):
                                    data["rating"] = float(shop_info["rating"])
                                if shop_info.get("commentCount"):
                                    data["review_count"] = int(
                                        shop_info["commentCount"])
                                if shop_info.get("monthSaleNum"):
                                    data["extra"]["month_orders"] = int(
                                        shop_info["monthSaleNum"])
                        except (json.JSONDecodeError, ValueError, TypeError):
                            pass

            # 通用选择器
            if not data.get("rating"):
                rating_tag = soup.select_one(
                    ".shop-rating .score, [class*='rating'] span"
                )
                if rating_tag:
                    match = re.search(r"[\d.]+", rating_tag.get_text())
                    if match:
                        data["rating"] = float(match.group())

            # 月售
            sale_tag = soup.select_one(
                "[class*='month-sale'], [class*='sale-count']"
            )
            if sale_tag:
                match = re.search(r"[\d]+", sale_tag.get_text())
                if match:
                    data["extra"]["month_orders"] = int(match.group())

            # 转化率相关
            cvr_tag = soup.select_one("[class*='conversion'], [class*='cvr']")
            if cvr_tag:
                match = re.search(r"[\d.]+%", cvr_tag.get_text())
                if match:
                    data["extra"]["conversion_rate"] = match.group()

            if data:
                return data
            return None
        except Exception as exc:
            logger.error("[%s] HTML 解析异常: %s", self.platform_name, exc)
            return None

    @staticmethod
    def _deep_get(d: dict, path: str, default=None):
        keys = path.split(".")
        current = d
        for k in keys:
            if isinstance(current, dict):
                current = current.get(k)
            else:
                return default
            if current is None:
                return default
        return current
