"""Email notification channel.

Sends notifications via SMTP using aiosmtplib, with HTML-formatted
emails including severity-based subject prefixes and approval links.
"""

from email.message import EmailMessage
from typing import Any

import aiosmtplib
from tenacity import retry, stop_after_attempt, wait_exponential

from aegisops import logger
from aegisops.notification.base import (
    BaseNotificationChannel,
    NotificationMessage,
    NotificationResult,
)


class EmailChannel(BaseNotificationChannel):
    """Email notification channel.

    Sends HTML-formatted emails via SMTP (TLS on port 587).
    P0/P1 alerts receive [URGENT] subject prefix.
    Approval request emails embed approval action links.

    Config requirements:
        - smtp_host: SMTP server hostname.
        - smtp_port: SMTP server port (default 587).
        - username: SMTP authentication username.
        - password: SMTP authentication password.
        - from_addr: Sender email address.
        - use_tls: Whether to use TLS (default True).
    """

    def __init__(self, name: str, config: dict) -> None:
        """Initialize Email channel.

        Args:
            name: Channel identifier name.
            config: Email configuration dict containing smtp_host, smtp_port,
                    username, password, from_addr, use_tls.
        """
        super().__init__(name, config)
        self.smtp_host: str = config["smtp_host"]
        self.smtp_port: int = config.get("smtp_port", 587)
        self.username: str = config["username"]
        self.password: str = config["password"]
        self.from_addr: str = config["from_addr"]
        self.use_tls: bool = config.get("use_tls", True)

    # ------------------------------------------------------------------
    # 公开方法
    # ------------------------------------------------------------------

    async def send(self, message: NotificationMessage) -> NotificationResult:
        """Send notification via Email.

        根据 message_type 设置邮件主题和格式，构建 HTML 邮件并发送。
        """
        try:
            email_msg = self._build_email(message)
            message_id = await self._send_smtp(email_msg, message.recipients, message.recipient)

            logger.info(
                "email_sent",
                subject=email_msg["Subject"],
                recipients=message.recipients or [message.recipient],
            )
            return NotificationResult(
                success=True,
                channel=self.name,
                message_id=message_id,
            )
        except Exception as e:
            logger.error(
                "email_send_failed",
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
        """测试 SMTP 连接是否正常.

        Returns:
            True if SMTP connection succeeds, False otherwise.
        """
        try:
            await aiosmtplib.SMTP.connect(
                hostname=self.smtp_host,
                port=self.smtp_port,
                use_tls=self.use_tls,
                timeout=10,
            )
            return True
        except Exception as e:
            logger.error("email_health_check_failed", error=str(e))
            return False

    # ------------------------------------------------------------------
    # 邮件构建
    # ------------------------------------------------------------------

    def _build_email(self, message: NotificationMessage) -> EmailMessage:
        """构建 EmailMessage（MIME 格式）.

        邮件主题格式: "[AegisOps] [{severity}] {title}"
        P0/P1 告警加 [URGENT] 前缀。
        邮件正文为 HTML 格式，包含告警/决策详情表格。

        Args:
            message: 通知消息。

        Returns:
            构建好的 EmailMessage 对象。
        """
        # 构建主题行
        severity_prefix = ""
        if message.severity in ("P0", "P1"):
            severity_prefix = "[URGENT] "
        subject = f"{severity_prefix}[AegisOps] [{message.severity}] {message.title}"

        # 构建 HTML 正文
        html_body = self._build_html_body(message)

        email_msg = EmailMessage()
        email_msg["From"] = self.from_addr
        email_msg["Subject"] = subject
        email_msg["Content-Type"] = "text/html; charset=utf-8"
        email_msg.set_content(html_body, subtype="html", charset="utf-8")

        return email_msg

    def _build_html_body(self, message: NotificationMessage) -> str:
        """构建 HTML 格式邮件正文.

        根据 message_type 生成不同样式的邮件内容，包含详情表格。

        Args:
            message: 通知消息。

        Returns:
            HTML 字符串。
        """
        # 通用头部
        severity_color = {
            "P0": "#dc3545",
            "P1": "#fd7e14",
            "P2": "#ffc107",
            "P3": "#28a745",
        }.get(message.severity, "#6c757d")

        message_type_label = {
            "alert": "告警通知",
            "decision": "决策通知",
            "approval_request": "审批请求",
            "report": "诊断报告",
            "escalation": "升级通知",
        }.get(message.message_type, message.message_type)

        html_parts = [
            "<!DOCTYPE html>",
            '<html><head><meta charset="utf-8">',
            "<style>",
            "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }",
            ".container { max-width: 680px; margin: 0 auto; padding: 20px; }",
            ".header { padding: 15px 20px; border-radius: 6px 6px 0 0; color: #fff; }",
            ".body { padding: 20px; border: 1px solid #dee2e6; border-top: none; }",
            "table { width: 100%; border-collapse: collapse; margin: 15px 0; }",
            "th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #dee2e6; }",
            "th { background-color: #f8f9fa; font-weight: 600; }",
            ".btn { display: inline-block; padding: 10px 24px; margin: 4px; border-radius: 4px; "
            "text-decoration: none; font-weight: 500; }",
            ".btn-primary { background-color: #007bff; color: #fff; }",
            ".btn-danger { background-color: #dc3545; color: #fff; }",
            ".footer { padding: 12px 20px; font-size: 12px; color: #6c757d; text-align: center; }",
            "</style></head><body>",
            '<div class="container">',
            f'<div class="header" style="background-color: {severity_color};">',
            f"<h3 style='margin:0;'>{message_type_label}</h3>",
            "</div>",
            '<div class="body">',
            f"<h4>{message.title}</h4>",
        ]

        # 详情表格
        table_rows = [
            ("级别", message.severity),
        ]
        if message.instance_id:
            table_rows.append(("实例ID", message.instance_id))
        if message.decision_id is not None:
            table_rows.append(("决策ID", str(message.decision_id)))
        if message.extra.get("confidence"):
            table_rows.append(("置信度", f"{message.extra['confidence']:.0%}"))

        html_parts.append("<table>")
        html_parts.append("<tr><th>属性</th><th>值</th></tr>")
        for label, value in table_rows:
            html_parts.append(f"<tr><td>{label}</td><td>{value}</td></tr>")
        html_parts.append("</table>")

        # 内容区
        html_parts.append(f"<p>{message.content}</p>")

        # 审批链接
        if message.message_type == "approval_request" and message.action_buttons:
            html_parts.append("<hr>")
            html_parts.append("<p><strong>操作：</strong></p>")
            for btn in message.action_buttons:
                label = btn.get("label", "操作")
                url = btn.get("value", "#")
                action = btn.get("action", "")
                btn_class = "btn-primary" if action == "approve" else "btn-danger"
                html_parts.append(
                    f'<a class="btn {btn_class}" href="{url}">{label}</a>'
                )

        # 诊断摘要
        if message.extra.get("diagnosis_summary"):
            html_parts.append("<hr>")
            html_parts.append("<p><strong>诊断摘要：</strong></p>")
            html_parts.append(
                f'<pre style="background:#f8f9fa;padding:12px;border-radius:4px;'
                f'overflow:auto;">{message.extra["diagnosis_summary"]}</pre>'
            )

        # 升级原因
        if message.extra.get("reason"):
            html_parts.append("<hr>")
            html_parts.append(f"<p><strong>升级原因：</strong>{message.extra['reason']}</p>")

        # 页脚
        html_parts.extend([
            "</div>",
            '<div class="footer">AegisOps Automated Operations System</div>',
            "</div></body></html>",
        ])

        return "\n".join(html_parts)

    # ------------------------------------------------------------------
    # SMTP 发送
    # ------------------------------------------------------------------

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def _send_smtp(
        self,
        email_msg: EmailMessage,
        recipients: list[str] | None = None,
        recipient: str | None = None,
    ) -> str | None:
        """通过 SMTP 发送邮件.

        使用 aiosmtplib 进行异步 SMTP 通信。

        Args:
            email_msg: 已构建好的 EmailMessage 对象。
            recipients: 多收件人列表。
            recipient: 单收件人。

        Returns:
            服务端返回的 message-id（如有）。
        """
        # 合并收件人
        to_list = list(recipients or [])
        if recipient and recipient not in to_list:
            to_list.append(recipient)

        if not to_list:
            logger.warning("email_no_recipients")
            return None

        email_msg["To"] = ", ".join(to_list)

        smtp_client = aiosmtplib.SMTP(
            hostname=self.smtp_host,
            port=self.smtp_port,
            use_tls=self.use_tls,
        )
        async with smtp_client:
            await smtp_client.login(self.username, self.password)
            result = await smtp_client.send_message(email_msg)

        return str(result) if result else None
