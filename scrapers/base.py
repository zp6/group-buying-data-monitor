# ============================================================
# 基础爬虫类 —— 所有平台爬虫的父类
# ============================================================

import logging
import time
import random
from abc import ABC, abstractmethod
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from utils import random_headers, polite_delay


logger = logging.getLogger("monitor.scraper")


class BaseScraper(ABC):
    """
    爬虫基类，封装通用逻辑：
    - requests Session（自动重试）
    - User-Agent 轮换
    - 请求频率控制
    - Selenium fallback 入口
    - 统一的 scrape() 接口
    """

    platform_name: str = "base"

    def __init__(self, config: dict, store_config: dict):
        self.config = config
        self.store_config = store_config
        self.global_cfg = config.get("global", {})
        self.store_name = store_config.get("name", "unknown")

        # 构建 requests Session
        self.session = self._build_session()

        # Selenium driver（懒加载）
        self._driver = None

    # ----------------------------------------------------------
    # Session 构建
    # ----------------------------------------------------------
    def _build_session(self) -> requests.Session:
        session = requests.Session()
        retries = Retry(
            total=self.global_cfg.get("max_retries", 3),
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.headers.update(random_headers())
        return session

    # ----------------------------------------------------------
    # 安全请求
    # ----------------------------------------------------------
    def safe_get(self, url: str, params: dict | None = None,
                 extra_headers: dict | None = None,
                 timeout: int | None = None) -> requests.Response | None:
        """带频率控制、UA 轮换、异常捕获的 GET 请求"""
        timeout = timeout or self.global_cfg.get("request_timeout", 15)
        try:
            polite_delay(self.config)
            headers = random_headers(extra_headers)
            resp = self.session.get(url, params=params, headers=headers,
                                    timeout=timeout)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            logger.error("[%s] GET %s 失败: %s", self.platform_name, url, exc)
            return None

    def safe_post(self, url: str, data: Any = None, json_data: Any = None,
                  extra_headers: dict | None = None,
                  timeout: int | None = None) -> requests.Response | None:
        """带频率控制、UA 轮换、异常捕获的 POST 请求"""
        timeout = timeout or self.global_cfg.get("request_timeout", 15)
        try:
            polite_delay(self.config)
            headers = random_headers(extra_headers)
            resp = self.session.post(url, data=data, json=json_data,
                                     headers=headers, timeout=timeout)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            logger.error("[%s] POST %s 失败: %s", self.platform_name, url, exc)
            return None

    # ----------------------------------------------------------
    # Selenium fallback
    # ----------------------------------------------------------
    def _get_driver(self):
        """懒加载 Selenium Chrome driver"""
        if self._driver is not None:
            return self._driver

        if not self.global_cfg.get("selenium_enabled", True):
            raise RuntimeError("Selenium 未启用，请在配置中开启")

        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")
        options.add_argument(f"--user-agent={random_headers()['User-Agent']}")

        cd_path = self.global_cfg.get("chromedriver_path", "")
        if cd_path:
            service = Service(executable_path=cd_path)
            self._driver = webdriver.Chrome(service=service, options=options)
        else:
            self._driver = webdriver.Chrome(options=options)

        self._driver.set_page_load_timeout(30)
        logger.info("[%s] Selenium Chrome driver 已启动", self.platform_name)
        return self._driver

    def close_driver(self):
        """关闭 Selenium driver"""
        if self._driver:
            self._driver.quit()
            self._driver = None

    # ----------------------------------------------------------
    # 抽象方法 —— 子类实现
    # ----------------------------------------------------------
    @abstractmethod
    def scrape(self) -> dict:
        """
        执行一次完整的数据抓取，返回标准化字典：

        {
            "platform": "平台名",
            "store": "门店名",
            "timestamp": "ISO格式时间",
            "rating": 4.5,          # 评分
            "review_count": 1200,   # 评论数
            "rank": 5,              # 排名（如有）
            "extra": {},            # 平台特有数据
        }
        """
        ...

    def close(self):
        """清理资源"""
        self.close_driver()
        self.session.close()
