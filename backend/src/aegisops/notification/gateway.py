"""Notification gateway - unified notification dispatching.

Routes notifications to appropriate channels based on message type
and severity, providing a single entry point for all notifications.
"""

from typing import Any

from aegisops import logger
from aegisops.notification.base import (
    BaseNotificationChannel,
    NotificationMessage,
    NotificationResult,
)

# 严重级别定义
_SEVERITY_CRITICAL = {"P0", "P1"}
_SEVERITY_NORMAL = {"P2", "P3"}


class NotificationGateway:
    """Unified notification gateway.

    根据消息类型和严重级别自动选择合适的渠道组合进行通知分发。

    渠道选择策略：
        - approval_request → 钉钉（必须） + 邮件（如果有 recipient）
        - alert P0/P1     → 钉钉 + 邮件
        - alert P2/P3     → 钉钉
        - escalation      → 钉钉 + 邮件
        - report          → 邮件
        - decision        → 钉钉
    """

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize gateway from config.

        从 config 加载启用的渠道配置，延迟初始化各渠道实例。

        Args:
            config: 通知网关配置，包含各渠道的开关和配置。
                    示例:
                    {
                        "dingtalk": {"enabled": True, "webhook_url": "...", ...},
                        "email": {"enabled": True, "smtp_host": "...", ...},
                    }
        """
        self._config = config or {}
        self._channels: dict[str, BaseNotificationChannel] = {}

        # 延迟初始化已启用的渠道
        self._init_channels()

    def _init_channels(self) -> None:
        """从配置中初始化已启用的通知渠道."""
        # 钉钉渠道
        dingtalk_cfg = self._config.get("dingtalk", {})
        if dingtalk_cfg.get("enabled", False):
            try:
                from aegisops.notification.dingtalk import DingTalkChannel
                self._channels["dingtalk"] = DingTalkChannel(
                    name="dingtalk",
                    config=dingtalk_cfg,
                )
                logger.info("notification_channel_init", channel="dingtalk")
            except Exception as e:
                logger.error("notification_channel_init_failed", channel="dingtalk", error=str(e))

        # 邮件渠道
        email_cfg = self._config.get("email", {})
        if email_cfg.get("enabled", False):
            try:
                from aegisops.notification.email_channel import EmailChannel
                self._channels["email"] = EmailChannel(
                    name="email",
                    config=email_cfg,
                )
                logger.info("notification_channel_init", channel="email")
            except Exception as e:
                logger.error("notification_channel_init_failed", channel="email", error=str(e))

    def register_channel(self, channel: BaseNotificationChannel) -> None:
        """注册通知渠道.

        Args:
            channel: 已初始化的渠道实例。
        """
        self._channels[channel.name] = channel
        logger.info("notification_channel_registered", channel=channel.name)

    # ------------------------------------------------------------------
    # 核心分发
    # ------------------------------------------------------------------

    async def notify(self, message: NotificationMessage) -> list[NotificationResult]:
        """发送通知到合适的渠道组合.

        根据 message_type 和 severity 自动选择渠道，并并行/串行发送。

        Args:
            message: 统一通知消息。

        Returns:
            各渠道发送结果列表。
        """
        channels = self._select_channels(message.message_type, message.severity)

        if not channels:
            logger.warning(
                "notification_no_channels",
                message_type=message.message_type,
                severity=message.severity,
            )
            return []

        logger.info(
            "notification_dispatching",
            message_type=message.message_type,
            severity=message.severity,
            channels=[ch.name for ch in channels],
        )

        results: list[NotificationResult] = []
        for channel in channels:
            try:
                result = await channel.send(message)
                results.append(result)
            except Exception as e:
                logger.error(
                    "notification_channel_error",
                    channel=channel.name,
                    error=str(e),
                )
                results.append(
                    NotificationResult(
                        success=False,
                        channel=channel.name,
                        error=str(e),
                    )
                )

        return results

    # ------------------------------------------------------------------
    # 渠道选择策略
    # ------------------------------------------------------------------

    def _select_channels(
        self, message_type: str, severity: str
    ) -> list[BaseNotificationChannel]:
        """根据消息类型和严重级别选择渠道组合.

        渠道选择策略：
            - approval_request → 钉钉（必须） + 邮件（如果有 recipient）
            - alert P0/P1     → 钉钉 + 邮件
            - alert P2/P3     → 钉钉
            - escalation      → 钉钉 + 邮件
            - report          → 邮件
            - decision        → 钉钉

        Args:
            message_type: 消息类型。
            severity: 严重级别。

        Returns:
            选中渠道实例列表。
        """
        selected: list[BaseNotificationChannel] = []
        dingtalk = self._channels.get("dingtalk")
        email = self._channels.get("email")

        if message_type == "approval_request":
            # 审批请求：钉钉必须，邮件可选
            if dingtalk:
                selected.append(dingtalk)
            if email:
                selected.append(email)

        elif message_type == "alert":
            if severity in _SEVERITY_CRITICAL:
                # P0/P1 告警：钉钉 + 邮件
                if dingtalk:
                    selected.append(dingtalk)
                if email:
                    selected.append(email)
            else:
                # P2/P3 告警：仅钉钉
                if dingtalk:
                    selected.append(dingtalk)

        elif message_type == "escalation":
            # 升级：钉钉 + 邮件
            if dingtalk:
                selected.append(dingtalk)
            if email:
                selected.append(email)

        elif message_type == "report":
            # 报告：仅邮件
            if email:
                selected.append(email)

        elif message_type == "decision":
            # 决策：仅钉钉
            if dingtalk:
                selected.append(dingtalk)

        else:
            # 未知类型：尝试所有渠道
            logger.warning(
                "notification_unknown_message_type",
                message_type=message_type,
            )
            selected = list(self._channels.values())

        return selected

    # ------------------------------------------------------------------
    # 便捷方法
    # ------------------------------------------------------------------

    async def notify_approval_request(
        self,
        decision_id: int,
        instance_id: str,
        action: str,
        confidence: float,
        justification: str,
        approver: str,
    ) -> list[NotificationResult]:
        """构建并发送审批请求通知.

        Args:
            decision_id: 决策 ID。
            instance_id: 实例 ID。
            action: 建议动作（如 rerun）。
            confidence: 决策置信度。
            justification: 决策理由。
            approver: 审批人标识。

        Returns:
            各渠道发送结果列表。
        """
        message = NotificationMessage(
            title=f"审批请求：{action}",
            content=justification,
            message_type="approval_request",
            severity="P1",
            recipient=approver,
            instance_id=instance_id,
            decision_id=decision_id,
            action_buttons=[
                {
                    "label": "确认重跑",
                    "action": "approve",
                    "value": f"aegisops://approval/approve?decision_id={decision_id}",
                },
                {
                    "label": "拒绝",
                    "action": "reject",
                    "value": f"aegisops://approval/reject?decision_id={decision_id}",
                },
            ],
            extra={
                "confidence": confidence,
                "detail_url": f"aegisops://approval/detail?decision_id={decision_id}",
            },
        )
        return await self.notify(message)

    async def notify_alert(
        self,
        alert_data: dict[str, Any],
        diagnosis_summary: str | None = None,
    ) -> list[NotificationResult]:
        """构建并发送告警通知.

        Args:
            alert_data: 告警数据，需包含 title, severity, instance_id 等字段。
            diagnosis_summary: 诊断摘要文本。

        Returns:
            各渠道发送结果列表。
        """
        message = NotificationMessage(
            title=alert_data.get("title", "未知告警"),
            content=alert_data.get("content", alert_data.get("description", "")),
            message_type="alert",
            severity=alert_data.get("severity", "P2"),
            instance_id=alert_data.get("instance_id"),
            extra={
                "alert_data": alert_data,
                "diagnosis_summary": diagnosis_summary,
            },
        )
        return await self.notify(message)

    async def notify_escalation(
        self,
        alert_data: dict[str, Any],
        reason: str,
    ) -> list[NotificationResult]:
        """构建并发送升级通知.

        Args:
            alert_data: 原始告警数据。
            reason: 升级原因。

        Returns:
            各渠道发送结果列表。
        """
        message = NotificationMessage(
            title=f"升级通知：{alert_data.get('title', '未知告警')}",
            content=alert_data.get("content", alert_data.get("description", "")),
            message_type="escalation",
            severity=alert_data.get("severity", "P1"),
            instance_id=alert_data.get("instance_id"),
            extra={
                "alert_data": alert_data,
                "reason": reason,
            },
        )
        return await self.notify(message)
