"""Built-in notification channels -- auto-registered via decorators.

Migrated from ``notification_tasks.py`` into the composable registry pattern.
"""

from __future__ import annotations

import logging
from typing import Any

from ..registry import NotificationChannel, NotificationMessage, register_channel

logger = logging.getLogger(__name__)

__all__ = ["TelegramChannel", "EmailChannel", "LogChannel"]


@register_channel("telegram")
class TelegramChannel(NotificationChannel):
    """Send notifications via Telegram Bot API.

    Requires config: ``bot_token``, ``chat_id``.
    """

    def __init__(self) -> None:
        self._bot_token: str = ""
        self._chat_id: str = ""

    async def initialize(self, config: dict[str, Any]) -> None:
        self._bot_token = config.get("bot_token", "")
        self._chat_id = config.get("chat_id", "")
        if not self._bot_token:
            logger.warning("Telegram bot_token not configured, channel disabled")
            self.enabled = False

    async def send(self, message: NotificationMessage) -> bool:
        if not self.enabled:
            return False
        text = f"[{message.severity.upper()}] {message.title}\n{message.body}"
        if message.source:
            text += f"\nSource: {message.source}"
        logger.info("Telegram -> %s: %s...", self._chat_id, text[:80])
        # TODO: Replace with actual httpx POST to Telegram Bot API
        # url = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
        # async with httpx.AsyncClient() as client:
        #     resp = await client.post(url, json={"chat_id": self._chat_id, "text": text})
        #     return resp.status_code == 200
        return True


@register_channel("email")
class EmailChannel(NotificationChannel):
    """Send notifications via email (SMTP or SES).

    Requires config: ``smtp_host``, ``smtp_port``, ``from_addr``, ``to_addr``.
    """

    def __init__(self) -> None:
        self._smtp_host: str = ""
        self._from_addr: str = ""
        self._to_addr: str = ""

    async def initialize(self, config: dict[str, Any]) -> None:
        self._smtp_host = config.get("smtp_host", "")
        self._from_addr = config.get("from_addr", "")
        self._to_addr = config.get("to_addr", "")
        if not self._smtp_host:
            logger.warning("SMTP host not configured, email channel disabled")
            self.enabled = False

    async def send(self, message: NotificationMessage) -> bool:
        if not self.enabled:
            return False
        logger.info(
            "Email -> %s: [%s] %s",
            self._to_addr, message.severity.upper(), message.title,
        )
        # TODO: Replace with actual SMTP/SES send
        # import smtplib
        # from email.message import EmailMessage
        # msg = EmailMessage()
        # msg["Subject"] = f"[{message.severity.upper()}] {message.title}"
        # msg["From"] = self._from_addr
        # msg["To"] = self._to_addr
        # msg.set_content(message.body)
        # with smtplib.SMTP(self._smtp_host) as server:
        #     server.send_message(msg)
        return True


@register_channel("log")
class LogChannel(NotificationChannel):
    """Fallback channel that logs notifications to the Python logger.

    Always enabled, zero configuration required.  Useful for development and
    as an audit trail.
    """

    async def send(self, message: NotificationMessage) -> bool:
        level = {
            "info": logging.INFO,
            "warning": logging.WARNING,
            "critical": logging.CRITICAL,
        }.get(message.severity, logging.INFO)
        logger.log(
            level,
            "NOTIFICATION [%s] %s: %s (source=%s)",
            message.severity,
            message.title,
            message.body,
            message.source,
        )
        return True
