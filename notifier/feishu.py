# ============================================================
# 飞书 Webhook 消息推送
# ============================================================
# 通过飞书自定义机器人 Webhook 发送消息卡片。
# 文档：https://open.feishu.cn/document/server-docs/im-v1/bot-messages/create
# ============================================================

import logging
import json
from datetime import datetime
from typing import Any

import requests

logger = logging.getLogger("monitor.notifier.feishu")


class FeishuNotifier:
    """飞书 Webhook 消息推送"""

    def __init__(self, config: dict):
        self.config = config
        feishu_cfg = config.get("feishu", {})
        self.review_webhook = feishu_cfg.get("review_webhook", "")
        self.takeaway_webhook = feishu_cfg.get("takeaway_webhook", "")
        self.warning_color = feishu_cfg.get("warning_color", "red")
        self.normal_color = feishu_cfg.get("normal_color", "blue")
        self.at_users = feishu_cfg.get("at_users", [])

    # ----------------------------------------------------------
    # 发送消息
    # ----------------------------------------------------------
    def send(self, webhook_url: str, payload: dict) -> bool:
        """发送消息到飞书 Webhook"""
        try:
            resp = requests.post(
                webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            result = resp.json()
            if result.get("code") == 0 or result.get("StatusCode") == 0:
                logger.info("飞书消息推送成功")
                return True
            else:
                logger.error("飞书推送失败: %s", json.dumps(result, ensure_ascii=False))
                return False
        except Exception as exc:
            logger.error("飞书推送异常: %s", exc)
            return False

    # ----------------------------------------------------------
    # 构建评价平台消息卡片
    # ----------------------------------------------------------
    def build_review_card(self, store_name: str, data_list: list[dict],
                          alerts: list[str] | None = None) -> dict:
        """
        构建评价平台（大众点评/抖音/高德）的消息卡片

        data_list: 各平台的抓取结果列表
        alerts: 异常告警列表
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        has_alert = bool(alerts)
        theme_color = self.warning_color if has_alert else self.normal_color

        # 卡头
        header = {
            "title": {
                "tag": "plain_text",
                "content": f"📊 评价平台数据报告 - {store_name}",
            },
            "subtitle": {
                "tag": "plain_text",
                "content": f"更新时间：{now}",
            },
            "template": theme_color,
        }

        elements = []

        # 告警区域
        if alerts:
            alert_text = "⚠️ **异常告警：**\n" + "\n".join(f"- {a}" for a in alerts)
            elements.append({
                "tag": "markdown",
                "content": alert_text,
            })
            elements.append({"tag": "hr"})

        # 各平台数据
        platform_names = {
            "dianping": "大众点评",
            "douyin": "抖音来客",
            "gaode": "高德地图",
        }

        for data in data_list:
            platform = data.get("platform", "unknown")
            name = platform_names.get(platform, platform)

            lines = [f"**🏪 {name}**"]

            if data.get("rating") is not None:
                stars = "⭐" * round(data["rating"])
                lines.append(f"评分：**{data['rating']}** {stars}")

            if data.get("review_count") is not None:
                lines.append(f"评论数：**{data['review_count']}**")

            if data.get("rank") is not None:
                lines.append(f"排名：**第 {data['rank']} 名**")

            extra = data.get("extra", {})

            # 平台特色数据
            if extra.get("avg_price"):
                lines.append(f"人均：¥{extra['avg_price']}")

            if extra.get("return_rate"):
                lines.append(f"回头率：{extra['return_rate']}")

            if extra.get("consume_count"):
                lines.append(f"消费人数：{extra['consume_count']}")

            if extra.get("user_levels"):
                lines.append("用户级别分布：" +
                             " | ".join(f"{k}:{v}"
                                        for k, v in extra["user_levels"].items()))

            if extra.get("recent_comments"):
                lines.append("\n📋 **最新评论：**")
                for i, c in enumerate(extra["recent_comments"][:3], 1):
                    text = c if isinstance(c, str) else c.get("text", "")
                    lines.append(f"  {i}. {text[:100]}")

            elements.append({
                "tag": "markdown",
                "content": "\n".join(lines),
            })

        # @人
        at_text = ""
        if self.at_users:
            at_text = " ".join(f"<at user_id=\"{uid}\"></at>" for uid in self.at_users)

        if at_text:
            elements.append({
                "tag": "markdown",
                "content": at_text,
            })

        card = {
            "header": header,
            "elements": elements,
        }

        payload = {
            "msg_type": "interactive",
            "card": json.dumps(card, ensure_ascii=False),
        }

        return payload

    # ----------------------------------------------------------
    # 构建外卖平台消息卡片
    # ----------------------------------------------------------
    def build_takeaway_card(self, store_name: str, data_list: list[dict],
                            alerts: list[str] | None = None) -> dict:
        """
        构建外卖平台（美团/饿了么/京东）的消息卡片
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        has_alert = bool(alerts)
        theme_color = self.warning_color if has_alert else self.normal_color

        header = {
            "title": {
                "tag": "plain_text",
                "content": f"🛵 外卖平台数据报告 - {store_name}",
            },
            "subtitle": {
                "tag": "plain_text",
                "content": f"更新时间：{now}",
            },
            "template": theme_color,
        }

        elements = []

        if alerts:
            alert_text = "⚠️ **异常告警：**\n" + "\n".join(f"- {a}" for a in alerts)
            elements.append({"tag": "markdown", "content": alert_text})
            elements.append({"tag": "hr"})

        platform_names = {
            "meituan": "美团外卖",
            "eleme": "饿了么",
            "jd": "京东外卖",
        }

        for data in data_list:
            platform = data.get("platform", "unknown")
            name = platform_names.get(platform, platform)

            lines = [f"**🛒 {name}**"]

            if data.get("rating") is not None:
                lines.append(f"门店评分：**{data['rating']}**")

            if data.get("review_count") is not None:
                lines.append(f"评论数：**{data['review_count']}**")

            extra = data.get("extra", {})

            if extra.get("month_orders"):
                lines.append(f"月售：**{extra['month_orders']}** 单")

            if extra.get("today_orders"):
                lines.append(f"今日订单：**{extra['today_orders']}** 单")

            if extra.get("conversion_rate"):
                lines.append(f"转化率：**{extra['conversion_rate']}**")

            if extra.get("rank") or data.get("rank"):
                rank = data.get("rank") or extra.get("rank")
                lines.append(f"商圈排名：**第 {rank} 名**")

            elements.append({
                "tag": "markdown",
                "content": "\n".join(lines),
            })

        # 对比上一次数据（变化趋势）
        comparison = self._build_comparison(data_list)
        if comparison:
            elements.append({"tag": "hr"})
            elements.append({
                "tag": "markdown",
                "content": comparison,
            })

        card = {
            "header": header,
            "elements": elements,
        }

        payload = {
            "msg_type": "interactive",
            "card": json.dumps(card, ensure_ascii=False),
        }

        return payload

    # ----------------------------------------------------------
    # 发送评价平台报告
    # ----------------------------------------------------------
    def send_review_report(self, store_name: str, data_list: list[dict],
                           alerts: list[str] | None = None) -> bool:
        """发送评价平台数据报告"""
        if not self.review_webhook:
            logger.warning("未配置评价平台 Webhook")
            return False

        payload = self.build_review_card(store_name, data_list, alerts)
        return self.send(self.review_webhook, payload)

    # ----------------------------------------------------------
    # 发送外卖平台报告
    # ----------------------------------------------------------
    def send_takeaway_report(self, store_name: str, data_list: list[dict],
                             alerts: list[str] | None = None) -> bool:
        """发送外卖平台数据报告"""
        if not self.takeaway_webhook:
            logger.warning("未配置外卖平台 Webhook")
            return False

        payload = self.build_takeaway_card(store_name, data_list, alerts)
        return self.send(self.takeaway_webhook, payload)

    # ----------------------------------------------------------
    # 发送纯文本告警
    # ----------------------------------------------------------
    def send_alert(self, message: str, is_review: bool = True) -> bool:
        """发送紧急告警文本消息"""
        webhook = self.review_webhook if is_review else self.takeaway_webhook
        if not webhook:
            return False

        payload = {
            "msg_type": "text",
            "content": {
                "text": f"🚨 团购监测告警\n{message}",
            },
        }
        return self.send(webhook, payload)

    # ----------------------------------------------------------
    # 数据对比
    # ----------------------------------------------------------
    @staticmethod
    def _build_comparison(data_list: list[dict]) -> str | None:
        """构建与上次数据的对比信息（简化版）"""
        # 完整版需要从历史数据加载上次快照
        # 这里只做框架，实际对比在 scheduler 中调用时传入
        return None

    def build_comparison_text(self, current: list[dict],
                              previous: list[dict]) -> str:
        """对比当前和上次数据，生成趋势文本"""
        lines = ["📈 **数据变化趋势：**"]

        prev_map = {d.get("platform"): d for d in previous}

        for curr in current:
            platform = curr.get("platform", "")
            prev = prev_map.get(platform, {})

            changes = []
            for key in ["rating", "review_count", "rank"]:
                cv = curr.get(key)
                pv = prev.get(key)
                if cv is not None and pv is not None:
                    diff = cv - pv
                    if diff != 0:
                        arrow = "↑" if diff > 0 else "↓"
                        if key == "rank":
                            # 排名越小越好
                            emoji = "👍" if diff < 0 else "⚠️"
                        else:
                            emoji = "👍" if diff > 0 else "⚠️"
                        changes.append(f"{key}: {pv}→{cv} {arrow} {emoji}")

            if changes:
                lines.append(f"  {platform}: " + " | ".join(changes))

        if len(lines) == 1:
            return ""
        return "\n".join(lines)
