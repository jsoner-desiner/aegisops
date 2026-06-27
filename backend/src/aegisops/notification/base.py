"""Notification channel abstract base class.

Defines the core data models and interface that all notification
channels (DingTalk, Email, etc.) must implement.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class NotificationMessage:
    """Unified notification message model.

    Attributes:
        title: Notification title.
        content: Notification body content.
        message_type: Type of message (alert, decision, approval_request, report, escalation).
        severity: Severity level (P0, P1, P2, P3).
        recipient: Single recipient identifier.
        recipients: Multiple recipient identifiers.
        instance_id: Associated instance ID.
        decision_id: Associated decision ID.
        action_buttons: Optional interactive action buttons for card messages.
        extra: Additional metadata.
    """

    title: str
    content: str
    message_type: str  # alert, decision, approval_request, report, escalation
    severity: str  # P0, P1, P2, P3
    recipient: str | None = None
    recipients: list[str] = field(default_factory=list)
    instance_id: str | None = None
    decision_id: int | None = None
    action_buttons: list[dict] | None = None  # [{label, action, value}, ...]
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class NotificationResult:
    """Result of a notification send operation.

    Attributes:
        success: Whether the notification was sent successfully.
        channel: Name of the channel used.
        message_id: External message ID returned by the channel (if any).
        error: Error message if the send failed.
    """

    success: bool
    channel: str
    message_id: str | None = None
    error: str | None = None


class BaseNotificationChannel(ABC):
    """Abstract base class for notification channels.

    All notification channels must inherit from this class and
    implement the send and health_check methods.
    """

    def __init__(self, name: str, config: dict) -> None:
        """Initialize channel.

        Args:
            name: Channel identifier name.
            config: Channel-specific configuration dict.
        """
        self.name = name
        self.config = config

    @abstractmethod
    async def send(self, message: NotificationMessage) -> NotificationResult:
        """Send a single notification message.

        Args:
            message: The notification message to send.

        Returns:
            NotificationResult with send status.
        """
        ...

    async def send_batch(
        self, messages: list[NotificationMessage]
    ) -> list[NotificationResult]:
        """Send multiple notification messages sequentially.

        Default implementation calls send for each message.
        Subclasses may override for batch optimization.

        Args:
            messages: List of notification messages to send.

        Returns:
            List of NotificationResult for each message.
        """
        results: list[NotificationResult] = []
        for msg in messages:
            result = await self.send(msg)
            results.append(result)
        return results

    @abstractmethod
    async def health_check(self) -> bool:
        """Check channel connectivity and health.

        Returns:
            True if the channel is healthy, False otherwise.
        """
        ...
