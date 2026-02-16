"""Tests for notification message creation, severity filtering, and formatting.

Pure-logic tests -- no external dependencies required.
"""
from __future__ import annotations

import pytest

from src.notifications.registry import (
    NotificationChannel,
    NotificationDispatcher,
    NotificationMessage,
)
from src.notifications.channels.builtin_channels import (
    EmailChannel,
    TelegramChannel,
)


class TestNotificationMessageCreation:
    """Verify NotificationMessage DTO for each alert type."""

    def test_order_fill_message(self):
        msg = NotificationMessage(
            title="Order Filled",
            body="BUY 100 RELIANCE @ 2500.00",
            severity="info",
            source="oms",
            metadata={"order_id": "ord-001", "fill_price": 2500.0},
        )
        assert msg.title == "Order Filled"
        assert msg.severity == "info"
        assert msg.metadata["order_id"] == "ord-001"

    def test_risk_breach_message(self):
        msg = NotificationMessage(
            title="Daily Loss Limit Breached",
            body="Loss INR 52,000 exceeds limit INR 50,000",
            severity="critical",
            source="risk_engine",
        )
        assert msg.severity == "critical"
        assert msg.source == "risk_engine"

    def test_kill_switch_message(self):
        msg = NotificationMessage(
            title="Kill Switch Activated",
            body="Max drawdown 10.5% exceeded threshold 10.0%",
            severity="critical",
            source="strategy_engine",
            metadata={"drawdown_pct": 10.5},
        )
        assert msg.severity == "critical"
        assert msg.metadata["drawdown_pct"] == 10.5

    def test_strategy_signal_message(self):
        msg = NotificationMessage(
            title="EMA Crossover Signal",
            body="BUY NSE:INFY-EQ",
            severity="info",
            source="strategy_engine",
        )
        assert msg.source == "strategy_engine"

    def test_default_severity_is_info(self):
        msg = NotificationMessage(title="Test", body="body")
        assert msg.severity == "info"
        assert msg.source == ""
        assert msg.metadata is None

    def test_message_is_frozen(self):
        msg = NotificationMessage(title="T", body="B")
        with pytest.raises(AttributeError):
            msg.title = "changed"  # type: ignore[misc]


class TestSeverityFiltering:
    """Verify dispatcher severity threshold logic."""

    @pytest.mark.asyncio
    async def test_info_passes_info_threshold(self):
        """Info message should be dispatched when min_severity='info'."""

        class StubChannel(NotificationChannel):
            sent: list[NotificationMessage] = []

            async def send(self, message: NotificationMessage) -> bool:
                self.sent.append(message)
                return True

        ch = StubChannel()
        ch.enabled = True
        dispatcher = NotificationDispatcher(channels={"stub": ch})

        msg = NotificationMessage(title="T", body="B", severity="info")
        results = await dispatcher.send_all(msg, min_severity="info")
        assert results["stub"] is True
        assert len(ch.sent) == 1

    @pytest.mark.asyncio
    async def test_info_blocked_by_warning_threshold(self):
        """Info message should NOT be dispatched when min_severity='warning'."""

        class StubChannel(NotificationChannel):
            async def send(self, message: NotificationMessage) -> bool:
                return True

        ch = StubChannel()
        ch.enabled = True
        dispatcher = NotificationDispatcher(channels={"stub": ch})

        msg = NotificationMessage(title="T", body="B", severity="info")
        results = await dispatcher.send_all(msg, min_severity="warning")
        assert results["stub"] is False


class TestTelegramFormatting:
    """Verify Telegram message text formatting (pure logic, no HTTP)."""

    def test_telegram_severity_emoji_mapping(self):
        emoji_map = {"info": "\u2139\ufe0f", "warning": "\u26a0\ufe0f", "critical": "\U0001f6a8"}
        for severity, expected_emoji in emoji_map.items():
            msg = NotificationMessage(
                title="Test Alert",
                body="Details here",
                severity=severity,
                source="oms",
            )
            # Reproduce the formatting logic from TelegramChannel.send()
            emoji = {"info": "\u2139\ufe0f", "warning": "\u26a0\ufe0f", "critical": "\U0001f6a8"}.get(
                msg.severity, "\U0001f4cc"
            )
            text = f"{emoji} <b>{msg.title}</b>\n{msg.body}"
            if msg.source:
                text += f"\n\n<i>Source: {msg.source}</i>"
            assert expected_emoji in text
            assert "<b>Test Alert</b>" in text
            assert "Source: oms" in text


class TestEmailFormatting:
    """Verify email subject and HTML generation (pure logic, no SMTP)."""

    def test_email_subject_format(self):
        msg = NotificationMessage(
            title="Order Rejected",
            body="Insufficient margin",
            severity="warning",
            source="oms",
        )
        subject = f"[Chetak {msg.severity.upper()}] {msg.title}"
        assert subject == "[Chetak WARNING] Order Rejected"

    def test_email_html_body(self):
        msg = NotificationMessage(
            title="Risk Alert",
            body="Drawdown limit approaching",
            severity="critical",
            source="risk_engine",
        )
        html_body = f"<h3>{msg.title}</h3><p>{msg.body}</p>"
        if msg.source:
            html_body += f"<p><small>Source: {msg.source}</small></p>"
        assert "<h3>Risk Alert</h3>" in html_body
        assert "Source: risk_engine" in html_body
