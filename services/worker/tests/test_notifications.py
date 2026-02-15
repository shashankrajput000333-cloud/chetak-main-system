"""Tests for notification registry and dispatcher."""
from __future__ import annotations

import pytest

from src.notifications.registry import (
    CHANNEL_REGISTRY,
    NotificationChannel,
    NotificationDispatcher,
    NotificationMessage,
    get_channel,
    register_channel,
)


# ── Test channel implementations ────────────────────────────────────────


class _InMemoryChannel(NotificationChannel):
    """In-memory channel for testing."""

    name = "test_memory"
    sent: list[NotificationMessage] = []

    async def send(self, message: NotificationMessage) -> bool:
        self.sent.append(message)
        return True


class _FailingChannel(NotificationChannel):
    """Channel that always fails for testing."""

    name = "test_failing"

    async def send(self, message: NotificationMessage) -> bool:
        raise RuntimeError("Delivery failed")


# ── Tests ───────────────────────────────────────────────────────────────


class TestNotificationMessage:
    def test_defaults(self):
        msg = NotificationMessage(title="Test", body="Hello")
        assert msg.severity == "info"
        assert msg.source == ""
        assert msg.metadata is None

    def test_custom_fields(self):
        msg = NotificationMessage(
            title="Alert",
            body="Risk breach",
            severity="critical",
            source="risk_engine",
            metadata={"var_pct": 2.5},
        )
        assert msg.severity == "critical"
        assert msg.metadata["var_pct"] == 2.5

    def test_frozen(self):
        msg = NotificationMessage(title="T", body="B")
        with pytest.raises(AttributeError):
            msg.title = "changed"


class TestRegisterChannel:
    def test_register_decorator(self):
        @register_channel("test_unit")
        class TestChannel(NotificationChannel):
            async def send(self, message: NotificationMessage) -> bool:
                return True

        assert "test_unit" in CHANNEL_REGISTRY
        assert CHANNEL_REGISTRY["test_unit"] is TestChannel

        # Cleanup
        del CHANNEL_REGISTRY["test_unit"]

    def test_register_non_channel_raises(self):
        with pytest.raises(TypeError):

            @register_channel("bad")
            class NotAChannel:
                pass


class TestGetChannel:
    def test_get_existing(self):
        @register_channel("test_get")
        class TestChannel(NotificationChannel):
            async def send(self, message: NotificationMessage) -> bool:
                return True

        cls = get_channel("test_get")
        assert cls is TestChannel
        del CHANNEL_REGISTRY["test_get"]

    def test_get_missing_raises(self):
        with pytest.raises(KeyError, match="not registered"):
            get_channel("nonexistent_channel")


class TestNotificationDispatcher:
    @pytest.mark.asyncio
    async def test_send_all(self):
        channel = _InMemoryChannel()
        channel.sent = []
        dispatcher = NotificationDispatcher(channels={"memory": channel})
        msg = NotificationMessage(title="Test", body="Hello")

        results = await dispatcher.send_all(msg)
        assert results["memory"] is True
        assert len(channel.sent) == 1

    @pytest.mark.asyncio
    async def test_send_to_specific(self):
        channel = _InMemoryChannel()
        channel.sent = []
        dispatcher = NotificationDispatcher(channels={"memory": channel})
        msg = NotificationMessage(title="Test", body="Hello")

        result = await dispatcher.send_to("memory", msg)
        assert result is True

    @pytest.mark.asyncio
    async def test_send_to_unknown(self):
        dispatcher = NotificationDispatcher(channels={})
        msg = NotificationMessage(title="Test", body="Hello")

        result = await dispatcher.send_to("nonexistent", msg)
        assert result is False

    @pytest.mark.asyncio
    async def test_failing_channel_handled(self):
        channel = _FailingChannel()
        dispatcher = NotificationDispatcher(channels={"fail": channel})
        msg = NotificationMessage(title="Test", body="Hello")

        results = await dispatcher.send_all(msg)
        assert results["fail"] is False

    @pytest.mark.asyncio
    async def test_severity_filter(self):
        channel = _InMemoryChannel()
        channel.sent = []
        dispatcher = NotificationDispatcher(channels={"memory": channel})

        info_msg = NotificationMessage(title="Info", body="Low", severity="info")
        results = await dispatcher.send_all(info_msg, min_severity="warning")
        assert results["memory"] is False  # Below threshold

        warn_msg = NotificationMessage(title="Warn", body="Medium", severity="warning")
        results = await dispatcher.send_all(warn_msg, min_severity="warning")
        assert results["memory"] is True

    @pytest.mark.asyncio
    async def test_disabled_channel_skipped(self):
        channel = _InMemoryChannel()
        channel.sent = []
        channel.enabled = False
        dispatcher = NotificationDispatcher(channels={"memory": channel})
        msg = NotificationMessage(title="Test", body="Hello")

        results = await dispatcher.send_all(msg)
        assert results["memory"] is False
        assert len(channel.sent) == 0
