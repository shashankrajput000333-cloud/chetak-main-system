"""NotificationChannel ABC and channel registry.

Notification channels deliver alerts and messages to external systems
(Telegram, Email, Slack, webhooks, etc.).  Each channel registers via the
``@register_channel`` decorator.

The ``NotificationDispatcher`` fans out a single message to all enabled
channels or a specific one.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "NotificationChannel",
    "NotificationMessage",
    "NotificationDispatcher",
    "CHANNEL_REGISTRY",
    "register_channel",
    "get_channel",
]


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NotificationMessage:
    """Standardised notification payload."""

    title: str
    body: str
    severity: str = "info"  # info, warning, critical
    source: str = ""  # e.g. "risk_engine", "oms", "worker"
    metadata: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Abstract Base Class
# ---------------------------------------------------------------------------


class NotificationChannel(ABC):
    """Interface for notification delivery channels.

    Subclasses must implement ``send()`` and optionally ``batch_send()``.
    """

    name: str = "base"
    enabled: bool = True

    @abstractmethod
    async def send(self, message: NotificationMessage) -> bool:
        """Send a single notification.

        Args:
            message: The notification to deliver.

        Returns:
            True if delivery succeeded, False otherwise.
        """
        ...

    async def batch_send(self, messages: list[NotificationMessage]) -> list[bool]:
        """Send multiple notifications. Default: call send() for each.

        Override for channels that support batch APIs.
        """
        return [await self.send(m) for m in messages]

    async def initialize(self, config: dict[str, Any]) -> None:
        """Optional: initialize with config (API keys, URLs, etc.)."""
        pass

    async def shutdown(self) -> None:
        """Optional: graceful cleanup."""
        pass


# ---------------------------------------------------------------------------
# Registry (backed by chetak_config_common.Registry[T])
# ---------------------------------------------------------------------------

from chetak_config_common.registry import Registry as _Registry

_registry: _Registry[NotificationChannel] = _Registry(
    "channel", base_class=NotificationChannel
)

# Backward-compat aliases
CHANNEL_REGISTRY = _registry.entries
register_channel = _registry.register
get_channel = _registry.get


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


class NotificationDispatcher:
    """Sends messages to all enabled channels or a specific one.

    Usage::

        dispatcher = NotificationDispatcher()
        await dispatcher.send_all(message)
        await dispatcher.send_to("telegram", message)
    """

    def __init__(self, channels: dict[str, NotificationChannel] | None = None) -> None:
        if channels is not None:
            self._channels = channels
        else:
            self._channels = {name: cls() for name, cls in CHANNEL_REGISTRY.items()}

    async def send_all(
        self,
        message: NotificationMessage,
        *,
        min_severity: str = "info",
    ) -> dict[str, bool]:
        """Send to all enabled channels meeting the severity threshold.

        Returns:
            Dict mapping channel name -> delivery success.
        """
        severity_order = {"info": 0, "warning": 1, "critical": 2}
        min_level = severity_order.get(min_severity, 0)
        msg_level = severity_order.get(message.severity, 0)

        results: dict[str, bool] = {}
        for name, channel in self._channels.items():
            if not channel.enabled:
                results[name] = False
                continue
            if msg_level < min_level:
                results[name] = False
                continue
            try:
                results[name] = await channel.send(message)
            except Exception:
                logger.exception("Channel '%s' failed to send", name)
                results[name] = False
        return results

    async def send_to(self, channel_name: str, message: NotificationMessage) -> bool:
        """Send to a specific channel by name."""
        channel = self._channels.get(channel_name)
        if channel is None:
            logger.warning("Channel '%s' not found in dispatcher", channel_name)
            return False
        try:
            return await channel.send(message)
        except Exception:
            logger.exception("Channel '%s' failed to send", channel_name)
            return False
