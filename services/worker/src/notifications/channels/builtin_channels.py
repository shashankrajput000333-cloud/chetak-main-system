"""Built-in notification channels -- auto-registered via decorators.

Migrated from ``notification_tasks.py`` into the composable registry pattern.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Any

import httpx

from ..registry import NotificationChannel, NotificationMessage, register_channel

logger = logging.getLogger(__name__)

__all__ = ["TelegramChannel", "EmailChannel", "LogChannel"]

_TELEGRAM_API = "https://api.telegram.org"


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

        severity_emoji = {"info": "ℹ️", "warning": "⚠️", "critical": "🚨"}.get(
            message.severity, "📌"
        )
        text = f"{severity_emoji} <b>{message.title}</b>\n{message.body}"
        if message.source:
            text += f"\n\n<i>Source: {message.source}</i>"

        url = f"{_TELEGRAM_API}/bot{self._bot_token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url,
                    json={
                        "chat_id": self._chat_id,
                        "text": text[:4096],
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                )
                if resp.status_code == 200 and resp.json().get("ok"):
                    return True
                logger.warning("Telegram send failed: %s", resp.text[:200])
                return False
        except httpx.HTTPError:
            logger.exception("Telegram HTTP error")
            return False


@register_channel("email")
class EmailChannel(NotificationChannel):
    """Send notifications via SMTP.

    Requires config: ``smtp_host``, ``smtp_port``, ``smtp_user``,
    ``smtp_password``, ``from_addr``, ``to_addr``, ``use_tls``.
    """

    def __init__(self) -> None:
        self._smtp_host: str = ""
        self._smtp_port: int = 587
        self._smtp_user: str = ""
        self._smtp_password: str = ""
        self._from_addr: str = ""
        self._to_addr: str = ""
        self._use_tls: bool = True

    async def initialize(self, config: dict[str, Any]) -> None:
        self._smtp_host = config.get("smtp_host", "")
        self._smtp_port = int(config.get("smtp_port", 587))
        self._smtp_user = config.get("smtp_user", "")
        self._smtp_password = config.get("smtp_password", "")
        self._from_addr = config.get("from_addr", "")
        self._to_addr = config.get("to_addr", "")
        self._use_tls = config.get("use_tls", True)
        if not self._smtp_host:
            logger.warning("SMTP host not configured, email channel disabled")
            self.enabled = False

    async def send(self, message: NotificationMessage) -> bool:
        if not self.enabled:
            return False

        msg = EmailMessage()
        msg["Subject"] = f"[Chetak {message.severity.upper()}] {message.title}"
        msg["From"] = self._from_addr
        msg["To"] = self._to_addr
        msg.set_content(message.body)

        # Add HTML version
        html_body = (
            f"<h3>{message.title}</h3>"
            f"<p>{message.body}</p>"
        )
        if message.source:
            html_body += f"<p><small>Source: {message.source}</small></p>"
        msg.add_alternative(html_body, subtype="html")

        try:
            with smtplib.SMTP(self._smtp_host, self._smtp_port, timeout=15) as server:
                if self._use_tls:
                    server.starttls()
                if self._smtp_user:
                    server.login(self._smtp_user, self._smtp_password)
                server.send_message(msg)
            return True
        except smtplib.SMTPException:
            logger.exception("Email send failed")
            return False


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
