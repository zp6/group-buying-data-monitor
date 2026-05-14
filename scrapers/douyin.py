# ============================================================
# 抖音来客爬虫
# ============================================================
# 抖音来客数据需要从商家后台获取，此处提供两种方式：
# 1. 抖音开放平台 API（需要申请）
# 2. Selenium 模拟登录商家后台抓取
# ============================================================

import logging
import re
import json
from datetime import datetime

from bs4 import BeautifulSoup

from .base import BaseScraper

logger = logging.getLogger("monitor.scraper.douyin")


class DouyinScraper(BaseScraper):
    """抖音来客数据抓取"""

    platform_name = "douyin"

    def __init__(self, config: dict, store_config: dict):
        super().__init__(config, store_config)
        plat = store_config.get("platforms", {}).get("douyin", {})
        self.shop_id = plat.get("shop_id", "")
        self.poi_id = plat.get("poi_id", "")
        cookies = plat.get("cookies", "")
        if cookies:
            self._set_cookies(cookies)

    def _set_cookies(self, cookie_str: str):
        for item in cookie_str.split(";"):
            item = item.strip()
            if "=" in item:
                k, v = item.split("=", 1)
                self.session.cookies.set(k.strip(), v.strip(),
                                         domain=".douyin.com")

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
            logger.warning("[%s] 未配置店铺 ID", self.platform_name)
            return result

        # 尝试 API 方式
        api_data = self._scrape_api()
        if api_data:
            result.update(api_data)
            return result

        # fallback 到 Selenium
        logger.info("[%s] API 方式失败，尝试 Selenium fallback",
                     self.platform_name)
        sel_data = self._scrape_selenium()
        if sel_data:
            result.update(sel_data)

        return result

    def _scrape_api(self) -> dict | None:
        """通过抖音开放平台 API 获取数据（需要 access_token）"""
        # 注意：抖音开放平台需要 OAuth 授权，此处为框架代码
        # 实际使用时需要配置 client_key / client_secret / access_token
        try:
            # 尝试从店铺页面获取公开信息
            url = f"https://www.douyin.com/poi/{self.poi_id}" if self.poi_id else None
            if not url:
                return None

            extra_headers = {
                "Referer": "https://www.douyin.com/",
            }
            resp = self.safe_get(url, extra_headers=extra_headers)
            if not resp:
                return None

            return self._parse_html(resp.text)
        except Exception as exc:
            logger.error("[%s] API 抓取异常: %s", self.platform_name, exc)
            return None

    def _scrape_selenium(self) -> dict | None:
        """Selenium 方式抓取抖音来客商家后台"""
        try:
            driver = self._get_driver()

            # 访问商家后台
            url = "https://fxg.jinritemai.com/"
            driver.get(url)

            import time
            time.sleep(5)

            # 需要商家已登录（cookies），否则跳转登录页
            if "login" in driver.current_url.lower():
                logger.warning("[%s] 抖音来客需要登录，请先配置 cookies",
                               self.platform_name)
                return None

            page_source = driver.page_source
            return self._parse_html(page_source)
        except Exception as exc:
            logger.error("[%s] Selenium 抓取异常: %s", self.platform_name, exc)
            return None

    def _parse_html(self, html: str) -> dict | None:
        """解析抖音页面数据"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            data = {}

            # 尝试从页面内嵌 JSON 获取数据
            # 抖音页面通常在 <script> 标签中包含初始数据
            for script in soup.find_all("script"):
                text = script.string or ""
                # 搜索评分相关数据
                if "score" in text or "rating" in text:
                    # 尝试提取 JSON
                    json_match = re.search(r'\{[^}]*"score"[^}]*\}', text)
                    if json_match:
                        try:
                            jdata = json.loads(json_match.group())
                            if "score" in jdata:
                                data["rating"] = float(jdata["score"])
                        except (json.JSONDecodeError, ValueError):
                            pass

            # 评论数
            review_tag = soup.select_one("[class*='comment-count'], "
                                          "[class*='review-count']")
            if review_tag:
                match = re.search(r"[\d]+", review_tag.get_text())
                if match:
                    data["review_count"] = int(match.group())

            # 用户级别分布（抖音特色数据）
            # 在商家后台可以看到各等级用户评论分布
            user_level_tags = soup.select("[class*='user-level']")
            if user_level_tags:
                levels = {}
                for tag in user_level_tags:
                    text = tag.get_text(strip=True)
                    if ":" in text or "：" in text:
                        parts = re.split(r"[:：]", text)
                        if len(parts) == 2:
                            levels[parts[0].strip()] = parts[1].strip()
                if levels:
                    data["extra"]["user_levels"] = levels

            # 消费人数
            consume_tag = soup.select_one("[class*='consume-num'], "
                                           "[class*='order-count']")
            if consume_tag:
                match = re.search(r"[\d]+", consume_tag.get_text())
                if match:
                    data["extra"]["consume_count"] = int(match.group())

            if data:
                return data
            return None
        except Exception as exc:
            logger.error("[%s] HTML 解析异常: %s", self.platform_name, exc)
            return None
