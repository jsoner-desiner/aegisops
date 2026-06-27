"""Notification module for AegisOps.

Provides multi-channel notification dispatching, supporting
DingTalk, Email, and other channels via a unified gateway.
"""

from aegisops.notification.base import (
    NotificationMessage,
    NotificationResult,
    BaseNotificationChannel,
)
from aegisops.notification.dingtalk import DingTalkChannel
from aegisops.notification.email_channel import EmailChannel
from aegisops.notification.gateway import NotificationGateway

__all__ = [
    "NotificationMessage",
    "NotificationResult",
    "BaseNotificationChannel",
    "DingTalkChannel",
    "EmailChannel",
    "NotificationGateway",
]
