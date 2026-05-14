# ============================================================
# 大众点评爬虫
# ============================================================
# 注意：大众点评反爬严格，优先用 requests + cookies，
# 失败时 fallback 到 Selenium 模拟浏览器。
# ============================================================

import logging
import re
import json
from datetime import datetime

from bs4 import BeautifulSoup

from .base import BaseScraper

logger = logging.getLogger("monitor.scraper.dianping")


class DianpingScraper(BaseScraper):
    """大众点评数据抓取"""

    platform_name = "dianping"

    def __init__(self, config: dict, store_config: dict):
        super().__init__(config, store_config)
        plat = store_config.get("platforms", {}).get("dianping", {})
        self.shop_id = plat.get("shop_id", "")
        self.url = plat.get("url", "")
        if not self.url and self.shop_id:
            self.url = f"https://www.dianping.com/shop/{self.shop_id}"

        # 大众点评需要带 cookies 才能正常访问
        cookies = plat.get("cookies", "")
        if cookies:
            self._set_cookies(cookies)

    def _set_cookies(self, cookie_str: str):
        """解析并设置 cookies"""
        for item in cookie_str.split(";"):
            item = item.strip()
            if "=" in item:
                k, v = item.split("=", 1)
                self.session.cookies.set(k.strip(), v.strip(),
                                         domain=".dianping.com")

    def scrape(self) -> dict:
        """抓取大众点评数据"""
        result = self._base_result()

        if not self.url:
            logger.warning("[%s] 未配置店铺 URL", self.platform_name)
            return result

        # 先尝试 requests 方式
        data = self._scrape_requests()
        if data:
            result.update(data)
            return result

        # fallback 到 Selenium
        logger.info("[%s] requests 方式失败，尝试 Selenium fallback",
                     self.platform_name)
        data = self._scrape_selenium()
        if data:
            result.update(data)
        return result

    def _base_result(self) -> dict:
        return {
            "platform": self.platform_name,
            "store": self.store_name,
            "timestamp": datetime.now().isoformat(),
            "rating": None,
            "review_count": None,
            "rank": None,
            "extra": {},
        }

    def _scrape_requests(self) -> dict | None:
        """使用 requests + BeautifulSoup 抓取"""
        try:
            extra_headers = {
                "Referer": "https://www.dianping.com/",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
            resp = self.safe_get(self.url, extra_headers=extra_headers)
            if not resp:
                return None

            # 大众点评可能返回验证页面
            if "验证" in resp.text or "verify" in resp.url.lower():
                logger.warning("[%s] 触发验证码，需要更新 cookies",
                               self.platform_name)
                return None

            return self._parse_html(resp.text)
        except Exception as exc:
            logger.error("[%s] requests 抓取异常: %s", self.platform_name, exc)
            return None

    def _scrape_selenium(self) -> dict | None:
        """使用 Selenium fallback 抓取"""
        try:
            driver = self._get_driver()
            driver.get(self.url)

            # 等待页面加载
            import time
            time.sleep(3)

            # 处理可能的验证码弹窗（简单关闭）
            try:
                from selenium.webdriver.common.by import By
                close_btns = driver.find_elements(By.CSS_SELECTOR,
                                                   ".close-btn, .captcha-close")
                for btn in close_btns:
                    btn.click()
                    time.sleep(1)
            except Exception:
                pass

            page_source = driver.page_source
            return self._parse_html(page_source)
        except Exception as exc:
            logger.error("[%s] Selenium 抓取异常: %s", self.platform_name, exc)
            return None

    def _parse_html(self, html: str) -> dict | None:
        """解析大众点评页面 HTML"""
        try:
            soup = BeautifulSoup(html, "html.parser")
            data = {}

            # 评分 —— 多种选择器兼容
            rating_tag = (
                soup.select_one(".shop-score .score") or
                soup.select_one(".rating-score .score") or
                soup.select_one("[class*='score'] span") or
                soup.select_one(".item-score")
            )
            if rating_tag:
                rating_text = rating_tag.get_text(strip=True)
                match = re.search(r"[\d.]+", rating_text)
                if match:
                    data["rating"] = float(match.group())

            # 评论数
            review_tag = (
                soup.select_one(".shop-score .review-num") or
                soup.select_one("[class*='review'] .num") or
                soup.select_one(".comment-count") or
                soup.select_one("#commentcount")
            )
            if review_tag:
                review_text = review_tag.get_text(strip=True)
                match = re.search(r"[\d]+", review_text)
                if match:
                    data["review_count"] = int(match.group())

            # 门店排名（在列表页中）
            rank_tag = soup.select_one(".rank-num")
            if rank_tag:
                match = re.search(r"[\d]+", rank_tag.get_text())
                if match:
                    data["rank"] = int(match.group())

            # 平均价格
            price_tag = (
                soup.select_one(".avg-price") or
                soup.select_one("[class*='price'] .num")
            )
            if price_tag:
                match = re.search(r"[\d.]+", price_tag.get_text())
                if match:
                    data["extra"]["avg_price"] = float(match.group())

            # 最新评论（前5条）
            comments = []
            comment_tags = soup.select(".comment-list .comment-item, "
                                       ".review-list .review-item")[:5]
            for tag in comment_tags:
                text_tag = tag.select_one(".comment-text, .review-text")
                if text_tag:
                    comments.append(text_tag.get_text(strip=True)[:200])
            if comments:
                data["extra"]["recent_comments"] = comments

            # 只有解析到至少一个关键字段才算成功
            if data.get("rating") or data.get("review_count"):
                return data

            logger.warning("[%s] 未能从页面中解析到有效数据",
                           self.platform_name)
            return None
        except Exception as exc:
            logger.error("[%s] HTML 解析异常: %s", self.platform_name, exc)
            return None
