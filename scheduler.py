"""
定时调度器
评价平台：10:00-20:00 每2小时
外卖平台：午餐10:30-12:30 / 晚餐17:00-19:00 每30分钟
"""
import json
import logging
import os
import threading
import time
from datetime import datetime, time as dt_time

logger = logging.getLogger(__name__)

# 平台分类
REVIEW_PLATFORMS = ["dianping", "douyin", "gaode"]
DELIVERY_PLATFORMS = ["meituan", "eleme", "jd"]

# 调度时间窗口
REVIEW_WINDOW = (dt_time(10, 0), dt_time(20, 0))  # 10:00-20:00
LUNCH_WINDOW = (dt_time(10, 30), dt_time(12, 30))  # 10:30-12:30
DINNER_WINDOW = (dt_time(17, 0), dt_time(19, 0))  # 17:00-19:00


def in_time_window(t: dt_time, window: tuple) -> bool:
    """Check if current time is within a time window."""
    return window[0] <= t <= window[1]


class DataScheduler:
    """Schedule periodic data collection and notification."""

    def __init__(self, scrapers: dict, notifier, schedule_config: dict):
        self.scrapers = scrapers
        self.notifier = notifier
        self.config = schedule_config
        self.running = False
        self._thread = None

        # Override intervals from config
        self.review_interval = schedule_config.get("review_interval", 7200)  # 2 hours
        self.delivery_interval = schedule_config.get("delivery_interval", 1800)  # 30 min

        self._review_last_run = 0
        self._delivery_last_run = 0

    def _fetch_platforms(self, platform_names: list) -> tuple:
        """Fetch data from specified platforms."""
        results = {}
        errors = {}

        for name in platform_names:
            scraper = self.scrapers.get(name)
            if not scraper:
                continue
            try:
                logger.info(f"Fetching {name}...")
                data = scraper.fetch()
                results[name] = data
                logger.info(f"  {name}: OK")
            except Exception as e:
                logger.error(f"  {name}: FAILED - {e}")
                errors[name] = str(e)

        return results, errors

    def _run_review_cycle(self):
        """Run review platform data collection."""
        now = datetime.now()
        current_time = now.time()

        if not in_time_window(current_time, REVIEW_WINDOW):
            logger.debug("Outside review platform window, skipping")
            return

        elapsed = time.time() - self._review_last_run
        if elapsed < self.review_interval:
            return

        logger.info("=== Review Platform Cycle ===")
        results, errors = self._fetch_platforms(REVIEW_PLATFORMS)

        if results:
            self.notifier.send_report(results, errors, category="评价平台")
            self._save_data(results, errors, "review")

        self._review_last_run = time.time()

    def _run_delivery_cycle(self):
        """Run delivery platform data collection."""
        now = datetime.now()
        current_time = now.time()

        in_lunch = in_time_window(current_time, LUNCH_WINDOW)
        in_dinner = in_time_window(current_time, DINNER_WINDOW)

        if not (in_lunch or in_dinner):
            logger.debug("Outside delivery platform window, skipping")
            return

        elapsed = time.time() - self._delivery_last_run
        if elapsed < self.delivery_interval:
            return

        logger.info("=== Delivery Platform Cycle ===")
        results, errors = self._fetch_platforms(DELIVERY_PLATFORMS)

        if results:
            self.notifier.send_report(results, errors, category="外卖平台")
            self._save_data(results, errors, "delivery")

        self._delivery_last_run = time.time()

    def _save_data(self, results, errors, category):
        """Save fetched data to JSON file."""
        output = {
            "timestamp": datetime.now().isoformat(),
            "category": category,
            "results": results,
            "errors": errors,
        }
        filename = f"data/{category}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        try:
            os.makedirs("data", exist_ok=True)
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(output, f, ensure_ascii=False, indent=2, default=str)
            logger.info(f"Data saved to {filename}")
        except Exception as e:
            logger.error(f"Failed to save data: {e}")

    def _run_loop(self):
        """Main scheduling loop."""
        logger.info("Scheduler started")
        self._review_last_run = 0
        self._delivery_last_run = 0

        while self.running:
            try:
                self._run_review_cycle()
                self._run_delivery_cycle()
            except Exception as e:
                logger.error(f"Scheduler error: {e}")

            # Check every 60 seconds
            time.sleep(60)

        logger.info("Scheduler stopped")

    def start(self):
        """Start the scheduler in a background thread."""
        if self.running:
            logger.warning("Scheduler already running")
            return

        self.running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("Scheduler thread started")

        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Received interrupt, stopping...")
            self.stop()

    def stop(self):
        """Stop the scheduler."""
        self.running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("Scheduler stopped")
