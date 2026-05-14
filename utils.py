# ============================================================
# 团购+外卖数据监测系统 - 工具函数
# ============================================================

import random
import time
import logging
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

import yaml


logger = logging.getLogger("monitor")


# ----------------------------------------------------------
# 配置加载
# ----------------------------------------------------------
def load_config(config_path: str = "config.yaml") -> dict:
    """加载 YAML 配置文件"""
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# ----------------------------------------------------------
# User-Agent 池
# ----------------------------------------------------------
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36",
]


def random_ua() -> str:
    """随机返回一个 User-Agent"""
    return random.choice(USER_AGENTS)


def random_headers(extra: dict | None = None) -> dict:
    """构造随机请求头"""
    headers = {
        "User-Agent": random_ua(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Cache-Control": "no-cache",
    }
    if extra:
        headers.update(extra)
    return headers


# ----------------------------------------------------------
# 请求频率控制
# ----------------------------------------------------------
def polite_delay(cfg: dict):
    """根据配置随机等待一段时间"""
    lo = cfg.get("global", {}).get("request_delay_min", 2)
    hi = cfg.get("global", {}).get("request_delay_max", 5)
    delay = random.uniform(lo, hi)
    logger.debug("礼貌等待 %.2f 秒", delay)
    time.sleep(delay)


# ----------------------------------------------------------
# 日志初始化
# ----------------------------------------------------------
def setup_logging(cfg: dict):
    """初始化日志系统"""
    level_name = cfg.get("global", {}).get("log_level", "INFO")
    log_file = cfg.get("global", {}).get("log_file", "logs/monitor.log")

    level = getattr(logging, level_name.upper(), logging.INFO)

    # 确保日志目录存在
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    # 格式
    fmt = "%(asctime)s [%(levelname)s] %(name)s - %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    logging.basicConfig(level=level, format=fmt, datefmt=datefmt,
                        handlers=[
                            logging.FileHandler(log_file, encoding="utf-8"),
                            logging.StreamHandler(),
                        ])


# ----------------------------------------------------------
# 数据持久化
# ----------------------------------------------------------
def data_dir(cfg: dict) -> Path:
    """返回数据存储根目录"""
    d = Path(cfg.get("global", {}).get("data_dir", "data"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_snapshot(cfg: dict, platform: str, store_name: str, data: dict):
    """保存一次抓取快照为 JSON 文件"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    # 数据按 平台/门店 分目录
    out_dir = data_dir(cfg) / platform / store_name
    out_dir.mkdir(parents=True, exist_ok=True)
    fname = out_dir / f"{ts}.json"
    with open(fname, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info("快照已保存: %s", fname)
    return str(fname)


def load_latest_snapshot(cfg: dict, platform: str, store_name: str) -> dict | None:
    """加载最近一次快照，用于对比变化"""
    out_dir = data_dir(cfg) / platform / store_name
    if not out_dir.exists():
        return None
    files = sorted(out_dir.glob("*.json"))
    if not files:
        return None
    with open(files[-1], "r", encoding="utf-8") as f:
        return json.load(f)


# ----------------------------------------------------------
# 数据哈希（去重用）
# ----------------------------------------------------------
def data_hash(data: dict) -> str:
    """计算数据字典的 MD5 哈希"""
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.md5(raw.encode()).hexdigest()


# ----------------------------------------------------------
# 阈值检查
# ----------------------------------------------------------
def check_thresholds(cfg: dict, data: dict) -> list[str]:
    """根据阈值配置检查数据是否异常，返回异常描述列表"""
    alerts: list[str] = []
    th = cfg.get("thresholds", {})

    rating = data.get("rating")
    if rating is not None and th.get("rating_min"):
        if float(rating) < th["rating_min"]:
            alerts.append(f"评分 {rating} 低于阈值 {th['rating_min']}")

    rank = data.get("rank")
    if rank is not None and th.get("rank_max"):
        if int(rank) > th["rank_max"]:
            alerts.append(f"排名 {rank} 跌出阈值 {th['rank_max']}")

    return alerts
