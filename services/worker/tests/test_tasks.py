"""Tests for Celery worker tasks (unit-level, no broker)."""
from __future__ import annotations

import pytest

from src.notifications.registry import NotificationMessage


class TestNotificationMessageCreation:
    """Test that notification messages can be created for task payloads."""

    def test_order_alert(self):
        msg = NotificationMessage(
            title="Order Filled",
            body="NSE:RELIANCE-EQ BUY 10 @ 2500.00",
            severity="info",
            source="oms",
            metadata={"order_id": "ord-123", "fill_price": 2500.0},
        )
        assert msg.title == "Order Filled"
        assert msg.metadata["order_id"] == "ord-123"

    def test_risk_alert(self):
        msg = NotificationMessage(
            title="Risk Breach",
            body="VaR threshold exceeded: 2.5% > 2.0%",
            severity="critical",
            source="risk_engine",
        )
        assert msg.severity == "critical"

    def test_strategy_alert(self):
        msg = NotificationMessage(
            title="Strategy Signal",
            body="EMA Crossover: BUY NSE:RELIANCE-EQ",
            severity="info",
            source="strategy_engine",
            metadata={"strategy_id": "strat-1", "signal": "BUY"},
        )
        assert msg.source == "strategy_engine"
