# ============================================================
# 美团外卖爬虫
# ============================================================
# 美团外卖数据需要从商家后台获取，主要方式：
# 1. 美团开放平台 API（需要申请成为开发者）
# 2. Selenium 模拟登录商家后台
# 3. 抓取美团外卖 App/网页数据（需要 cookies）
# ============================================================

import logging
import re
import json
from datetime import datetime

from bs4 import BeautifulSoup

from .base import BaseScraper

logger = logging.getLogger("monitor.scraper.meituan")


class MeituanScraper(BaseScraper):
    """美团外卖数据抓取"""

    platform_name = "meituan"

    def __init__(self, config: dict, store_config: dict):
        super().__init__(config, store_config)
        plat = store_config.get("platforms", {}).get("meituan", {})
        self.wm_poi_id = plat.get("wm_poi_id", "")
        cookies = plat.get("cookies", "")
        if cookies:
            self._set_cookies(cookies)

    def _set_cookies(self, cookie_str: str):
        for item in cookie_str.split(";"):
            item = item.strip()
            if "=" in item:
                k, v = item.split("=", 1)
                self.session.cookies.set(k.strip(), v.strip(),
                                         domain=".meituan.com")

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

        if not self.wm_poi_id:
            logger.warning("[%s] 未配置美团外卖门店 ID", self.platform_name)
            return result

        # 尝试 requests 抓取公开页面
        api_data = self._scrape_requests()
        if api_data:
            result.update(api_data)
            return result

        # fallback Selenium
        logger.info("[%s] requests 失败，尝试 Selenium fallback",
                     self.platform_name)
        sel_data = self._scrape_selenium()
        if sel_data:
            result.update(sel_data)

        return result

    def _scrape_requests(self) -> dict | None:
        """通过 requests 抓取美团外卖门店信息"""
        try:
            # 美团外卖 H5 页面
            url = f"https://h5.waimai.meituan.com/waimai/mshop/{self.wm_poi_id}"
            extra_headers = {
                "Referer": "https://h5.waimai.meituan.com/",
                "Origin": "https://h5.waimai.meituan.com",
            }
            resp = self.safe_get(url, extra_headers=extra_headers)
            if not resp:
                return None

            # 美团可能在 script 标签中包含初始数据
            return self._parse_html(resp.text)
        except Exception as exc:
            logger.error("[%s] requests 抓取异常: %s", self.platform_name, exc)
            return None

    def _scrape_selenium(self) -> dict | None:
        """Selenium 方式抓取美团商家后台"""
        try:
            driver = self._get_driver()

            # 访问美团外卖商家后台
            url = "https://e.waimai.meituan.com/"
            driver.get(url)

            import time
            time.sleep(5)

            if "login" in driver.current_url.lower():
                logger.warning("[%s] 美团商家后台需要登录", self.platform_name)
                return None

            # 尝试从后台页面提取数据
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC

            # 等待数据加载
            wait = WebDriverWait(driver, 10)

            data = {}

            # 尝试获取今日订单数
            try:
                order_elem = driver.find_element(
                    By.CSS_SELECTOR,
                    "[class*='order-count'], [class*='today-order']"
                )
                match = re.search(r"[\d]+", order_elem.text)
                if match:
                    data["extra"]["today_orders"] = int(match.group())
            except Exception:
                pass

            # 尝试获取评分
            try:
                rating_elem = driver.find_element(
                    By.CSS_SELECTOR,
                    "[class*='rating'], [class*='score']"
                )
                match = re.search(r"[\d.]+", rating_elem.text)
                if match:
                    data["rating"] = float(match.group())
            except Exception:
                pass

            if data:
                return data
            return None
        except Exception as exc:
            logger.error("[%s] Selenium 抓取异常: %s", self.platform_name, exc)
            return None

    def _parse_html(self, html: str) -> dict | None:
        """解析美团页面"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            data = {}

            # 从 script 标签提取初始数据
            for script in soup.find_all("script"):
                text = script.string or ""
                # 搜索 window.__INITIAL_STATE__ 或类似数据
                if "__INITIAL_STATE__" in text or "window.__data__" in text:
                    # 提取 JSON 数据
                    json_match = re.search(r'\{.*\}', text, re.DOTALL)
                    if json_match:
                        try:
                            jdata = json.loads(json_match.group())
                            # 提取评分
                            rating = self._deep_get(jdata, "shopInfo.rating")
                            if rating:
                                data["rating"] = float(rating)
                            # 提取评论数
                            review_count = self._deep_get(jdata,
                                                           "shopInfo.commentCount")
                            if review_count:
                                data["review_count"] = int(review_count)
                            # 提取月售
                            month_sale = self._deep_get(jdata,
                                                         "shopInfo.monthSaleNum")
                            if month_sale:
                                data["extra"]["month_orders"] = int(month_sale)
                        except (json.JSONDecodeError, ValueError, TypeError):
                            pass

            # 通用 HTML 选择器
            if not data.get("rating"):
                rating_tag = soup.select_one("[class*='rating'] span, "
                                              "[class*='score'] span")
                if rating_tag:
                    match = re.search(r"[\d.]+", rating_tag.get_text())
                    if match:
                        data["rating"] = float(match.group())

            # 月售
            sale_tag = soup.select_one("[class*='month-sale'], "
                                        "[class*='sale-num']")
            if sale_tag:
                match = re.search(r"[\d]+", sale_tag.get_text())
                if match:
                    data["extra"]["month_orders"] = int(match.group())

            if data:
                return data
            return None
        except Exception as exc:
            logger.error("[%s] HTML 解析异常: %s", self.platform_name, exc)
            return None

    @staticmethod
    def _deep_get(d: dict, path: str, default=None):
        """深度获取嵌套字典值"""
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
