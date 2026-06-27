"""DingTalk notification channel.

Supports sending messages via DingTalk group webhook (with HMAC-SHA256
signature) and work notification API for targeted user delivery.
"""

import base64
import hashlib
import hmac
import time
import urllib.parse
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from aegisops import logger
from aegisops.notification.base import (
    BaseNotificationChannel,
    NotificationMessage,
    NotificationResult,
)

# 钉钉 API 端点
_DINGTALK_WEBHOOK_URL = "https://oapi.dingtalk.com/robot/send"
_DINGTALK_ACCESS_TOKEN_URL = "https://oapi.dingtalk.com/gettoken"
_DINGTALK_WORK_NOTICE_URL = "https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2"


class DingTalkChannel(BaseNotificationChannel):
    """DingTalk notification channel.

    Supports:
    - Group webhook with HMAC-SHA256 signature
    - Interactive action card messages for approval requests
    - Markdown messages for alerts, escalations, decisions, reports
    - Work notification API for targeted user delivery

    Config requirements:
        - webhook_url: Group robot webhook URL (without query params).
        - secret: Signing secret for webhook HMAC-SHA256.
        - app_key: App key for work notification API.
        - app_secret: App secret for work notification API.
    """

    def __init__(self, name: str, config: dict) -> None:
        """Initialize DingTalk channel.

        Args:
            name: Channel identifier name.
            config: DingTalk configuration dict containing webhook_url, secret,
                    app_key, and app_secret.
        """
        super().__init__(name, config)
        self.webhook_url: str = config["webhook_url"]
        self.secret: str = config["secret"]
        self.app_key: str = config["app_key"]
        self.app_secret: str = config["app_secret"]
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    # ------------------------------------------------------------------
    # 公开方法
    # ------------------------------------------------------------------

    async def send(self, message: NotificationMessage) -> NotificationResult:
        """Send notification via DingTalk.

        根据 message_type 选择不同的发送方式：
        - approval_request: 使用交互式卡片消息（带 action_buttons）
        - alert / escalation: 使用 markdown 群消息
        - report: 使用 markdown 群消息
        - decision: 使用 markdown 群消息

        如果指定了 recipient，同时通过工作通知 API 发送给指定用户。
        """
        try:
            if message.message_type == "approval_request":
                # 审批请求使用交互式卡片
                msg_body = self._build_action_card(message)
                result = await self._send_webhook(msg_body)
            else:
                # 其他类型使用 markdown 消息
                msg_body = self._build_markdown(message)
                result = await self._send_webhook(msg_body)

            # 如果有指定收件人，通过工作通知 API 发送
            if message.recipient and result.success:
                await self._send_work_notice(message)

            return result
        except Exception as e:
            logger.error(
                "dingtalk_send_failed",
                message_type=message.message_type,
                error=str(e),
            )
            return NotificationResult(
                success=False,
                channel=self.name,
                error=str(e),
            )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def health_check(self) -> bool:
        """验证钉钉 webhook 连通性.

        Returns:
            True if webhook is reachable and returns success, False otherwise.
        """
        try:
            timestamp, sign = self._generate_sign()
            url = f"{self.webhook_url}&timestamp={timestamp}&sign={sign}"
            payload = {
                "msgtype": "text",
                "text": {"content": "AegisOps health check"},
            }
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(url, json=payload)
                data = resp.json()
                return data.get("errcode") == 0
        except Exception as e:
            logger.error("dingtalk_health_check_failed", error=str(e))
            return False

    # ------------------------------------------------------------------
    # Webhook 发送
    # ------------------------------------------------------------------

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def _send_webhook(self, msg_body: dict[str, Any]) -> NotificationResult:
        """通过钉钉群机器人 webhook 发送消息.

        使用 HMAC-SHA256 签名进行安全验证。

        Args:
            msg_body: 钉钉消息体（已包含 msgtype 和对应内容字段）。

        Returns:
            NotificationResult with send status.
        """
        timestamp, sign = self._generate_sign()
        url = f"{self.webhook_url}&timestamp={timestamp}&sign={sign}"

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=msg_body)
            data = resp.json()

        if data.get("errcode") == 0:
            logger.info("dingtalk_webhook_sent", message_id=data.get("msgid"))
            return NotificationResult(
                success=True,
                channel=self.name,
                message_id=str(data.get("msgid")),
            )
        else:
            err_msg = data.get("errmsg", "unknown error")
            logger.error("dingtalk_webhook_error", errcode=data.get("errcode"), errmsg=err_msg)
            return NotificationResult(
                success=False,
                channel=self.name,
                error=err_msg,
            )

    # ------------------------------------------------------------------
    # 工作通知 API
    # ------------------------------------------------------------------

    async def _send_work_notice(self, message: NotificationMessage) -> None:
        """通过钉钉工作通知 API 发送给指定用户.

        需要先获取 access_token，然后调用异步发送工作通知接口。

        Args:
            message: 通知消息，recipient 字段为钉钉用户 ID。
        """
        token = await self._get_access_token()
        if not token:
            logger.error("dingtalk_work_notice_no_token")
            return

        msg_body = self._build_markdown(message)

        payload = {
            "agent_id": self.config.get("agent_id", ""),
            "userid_list": message.recipient or "",
            "msg": msg_body,
        }

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                _DINGTALK_WORK_NOTICE_URL,
                params={"access_token": token},
                json=payload,
            )
            data = resp.json()

        if data.get("errcode") != 0:
            logger.error(
                "dingtalk_work_notice_failed",
                errcode=data.get("errcode"),
                errmsg=data.get("errmsg"),
            )
        else:
            logger.info("dingtalk_work_notice_sent", recipient=message.recipient)

    # ------------------------------------------------------------------
    # Access Token 管理
    # ------------------------------------------------------------------

    async def _get_access_token(self) -> str | None:
        """获取钉钉 access_token（带缓存）.

        Returns:
            access_token string, or None if failed.
        """
        now = time.time()
        if self._access_token and now < self._token_expires_at:
            return self._access_token

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    _DINGTALK_ACCESS_TOKEN_URL,
                    params={
                        "appkey": self.app_key,
                        "appsecret": self.app_secret,
                    },
                )
                data = resp.json()

            if data.get("errcode") == 0:
                self._access_token = data["access_token"]
                # 提前 5 分钟过期
                self._token_expires_at = now + data.get("expires_in", 7200) - 300
                return self._access_token
            else:
                logger.error(
                    "dingtalk_get_token_failed",
                    errcode=data.get("errcode"),
                    errmsg=data.get("errmsg"),
                )
                return None
        except Exception as e:
            logger.error("dingtalk_get_token_exception", error=str(e))
            return None

    # ------------------------------------------------------------------
    # 签名算法
    # ------------------------------------------------------------------

    def _generate_sign(self) -> tuple[str, str]:
        """生成钉钉 webhook 签名.

        签名算法：timestamp（毫秒） + "\\n" + secret → HMAC-SHA256 → Base64 → URL encode

        Returns:
            (timestamp, sign) tuple, both URL-safe string.
        """
        timestamp = str(int(round(time.time() * 1000)))
        string_to_sign = f"{timestamp}\n{self.secret}"
        hmac_code = hmac.new(
            self.secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        return timestamp, sign

    # ------------------------------------------------------------------
    # 消息构建
    # ------------------------------------------------------------------

    def _build_markdown(self, message: NotificationMessage) -> dict[str, Any]:
        """构建钉钉 markdown 格式消息体.

        根据 message_type 生成不同内容的 markdown 文本。

        Args:
            message: 通知消息。

        Returns:
            钉钉消息体 dict（含 msgtype="markdown"）。
        """
        # 严重性标签
        severity_tag = self._severity_to_tag(message.severity)

        if message.message_type == "alert":
            text = (
                f"{severity_tag} **告警通知**\n\n"
                f"### {message.title}\n\n"
                f"> 级别：{message.severity}\n\n"
                f"> 详情：\n{message.content}\n\n"
                f"> 实例ID：{message.instance_id or 'N/A'}\n\n"
            )
            if message.extra.get("diagnosis_summary"):
                text += f"> 诊断摘要：\n{message.extra['diagnosis_summary']}\n\n"
            title = f"[告警] {message.severity} - {message.title}"

        elif message.message_type == "escalation":
            text = (
                f"{severity_tag} **升级通知**\n\n"
                f"### {message.title}\n\n"
                f"> 级别：{message.severity}\n\n"
                f"> 详情：\n{message.content}\n\n"
                f"> 实例ID：{message.instance_id or 'N/A'}\n\n"
            )
            if message.extra.get("reason"):
                text += f"> 升级原因：{message.extra['reason']}\n\n"
            title = f"[升级] {message.severity} - {message.title}"

        elif message.message_type == "report":
            text = (
                f"**诊断报告**\n\n"
                f"### {message.title}\n\n"
                f"> 实例ID：{message.instance_id or 'N/A'}\n\n"
                f"> 决策ID：{message.decision_id or 'N/A'}\n\n"
                f"> 报告内容：\n{message.content}\n\n"
            )
            title = f"[报告] {message.title}"

        elif message.message_type == "decision":
            text = (
                f"**决策通知**\n\n"
                f"### {message.title}\n\n"
                f"> 决策ID：{message.decision_id or 'N/A'}\n\n"
                f"> 内容：\n{message.content}\n\n"
            )
            if message.extra.get("confidence"):
                text += f"> 置信度：{message.extra['confidence']:.0%}\n\n"
            title = f"[决策] {message.title}"

        else:
            # 默认格式
            text = (
                f"**{message.title}**\n\n"
                f"{message.content}\n\n"
            )
            title = message.title

        return {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": text,
            },
        }

    def _build_action_card(self, message: NotificationMessage) -> dict[str, Any]:
        """构建钉钉交互式卡片消息体（带按钮）.

        用于审批请求场景，提供确认/拒绝等操作按钮。

        Args:
            message: 通知消息，action_buttons 字段提供按钮配置。

        Returns:
            钉钉消息体 dict（含 msgtype="actionCard"）。
        """
        # 卡片文本内容
        text = (
            f"### {message.title}\n\n"
            f"> 实例ID：{message.instance_id or 'N/A'}\n\n"
            f"> 决策ID：{message.decision_id or 'N/A'}\n\n"
            f"{message.content}\n\n"
        )
        if message.extra.get("confidence"):
            text += f"> 置信度：{message.extra['confidence']:.0%}\n\n"

        # 构建按钮列表
        btns = []
        if message.action_buttons:
            for btn in message.action_buttons:
                btns.append({
                    "title": btn.get("label", "操作"),
                    "actionURL": btn.get("value", ""),
                })
        else:
            # 默认按钮
            btns.append({
                "title": "查看详情",
                "actionURL": message.extra.get("detail_url", ""),
            })

        return {
            "msgtype": "actionCard",
            "actionCard": {
                "title": f"[审批] {message.title}",
                "text": text,
                "btnOrientation": "1",  # 按钮竖直排列
                "btns": btns,
            },
        }

    # ------------------------------------------------------------------
    # 工具方法
    # ------------------------------------------------------------------

    @staticmethod
    def _severity_to_tag(severity: str) -> str:
        """将严重级别转换为钉钉消息中的醒目标签."""
        severity_tags = {
            "P0": "# 🚨",
            "P1": "# ⚠️",
            "P2": "# 🔶",
            "P3": "# 🔷",
        }
        return severity_tags.get(severity, "")
