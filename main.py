#!/usr/bin/env python3
"""
团购+外卖数据监测系统 - 主入口
多平台数据抓取、分析与飞书推送
"""
import argparse
import json
import logging
import sys
from datetime import datetime

import yaml

from scrapers import DianPingScraper, DouyinScraper, GaodeScraper
from scrapers import MeituanScraper, ElemeScraper, JDScraper
from notifier.feishu import FeishuNotifier
from scheduler import DataScheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("monitor.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


def load_config(path: str = "config.yaml") -> dict:
    """Load configuration from YAML file."""
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_scrapers(config: dict) -> dict:
    """Initialize all scrapers from config."""
    store = config.get("store", {})
    scrapers = {}

    platforms = config.get("platforms", {})
    headers = config.get("http", {}).get("headers", {})

    if platforms.get("dianping", {}).get("enabled", True):
        scrapers["dianping"] = DianPingScraper(store, platforms["dianping"], headers)
    if platforms.get("douyin", {}).get("enabled", True):
        scrapers["douyin"] = DouyinScraper(store, platforms["douyin"], headers)
    if platforms.get("gaode", {}).get("enabled", True):
        scrapers["gaode"] = GaodeScraper(store, platforms["gaode"], headers)
    if platforms.get("meituan", {}).get("enabled", True):
        scrapers["meituan"] = MeituanScraper(store, platforms["meituan"], headers)
    if platforms.get("eleme", {}).get("enabled", True):
        scrapers["eleme"] = ElemeScraper(store, platforms["eleme"], headers)
    if platforms.get("jd", {}).get("enabled", True):
        scrapers["jd"] = JDScraper(store, platforms["jd"], headers)

    return scrapers


def run_once(config_path: str = "config.yaml"):
    """Run all scrapers once and send notification."""
    config = load_config(config_path)
    scrapers = get_scrapers(config)
    notifier = FeishuNotifier(config.get("feishu", {}))

    results = {}
    errors = {}

    for name, scraper in scrapers.items():
        try:
            logger.info(f"Fetching data from {name}...")
            data = scraper.fetch()
            results[name] = data
            logger.info(f"  {name}: OK ({len(data)} items)")
        except Exception as e:
            logger.error(f"  {name}: FAILED - {e}")
            errors[name] = str(e)

    # Send notification
    if results:
        try:
            notifier.send_report(results, errors)
            logger.info("Notification sent successfully")
        except Exception as e:
            logger.error(f"Failed to send notification: {e}")

    # Save to file
    output = {
        "timestamp": datetime.now().isoformat(),
        "results": results,
        "errors": errors,
    }
    filename = f"data/{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    try:
        import os
        os.makedirs("data", exist_ok=True)
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"Data saved to {filename}")
    except Exception as e:
        logger.error(f"Failed to save data: {e}")

    return results, errors


def run_daemon(config_path: str = "config.yaml"):
    """Run as scheduled daemon."""
    config = load_config(config_path)
    scrapers = get_scrapers(config)
    notifier = FeishuNotifier(config.get("feishu", {}))
    scheduler = DataScheduler(scrapers, notifier, config.get("schedule", {}))
    scheduler.start()


def main():
    parser = argparse.ArgumentParser(description="团购+外卖数据监测系统")
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--once", action="store_true", help="只运行一次")
    parser.add_argument("--daemon", action="store_true", help="作为守护进程运行")
    parser.add_argument("--platform", help="只运行指定平台 (dianping/douyin/gaode/meituan/eleme/jd)")
    args = parser.parse_args()

    if args.once:
        run_once(args.config)
    elif args.daemon:
        run_daemon(args.config)
    else:
        # Default: run once
        run_once(args.config)


if __name__ == "__main__":
    main()
