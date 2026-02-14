"""Tests for RiskPolicy, RiskThresholds, and PolicyLoader."""

import asyncio

import pytest

from chetak_risk_common.loader import PolicyLoader
from chetak_risk_common.policy import RiskLevel, RiskPolicy, RiskThresholds
from chetak_risk_common.result import RiskCheckResult, RiskRejection


def test_default_risk_policy() -> None:
    """Default policy matches conservative DDL defaults."""
    policy = RiskPolicy()
    assert policy.scope == "global"
    assert policy.engine is not None
    assert policy.engine.max_position_size == 1000
    assert policy.engine.daily_loss_limit == 25000.0
    assert policy.rate_limit_per_sec == 10
    assert policy.enforce_market_hours is True
    assert policy.kill_switch_enabled is True


def test_risk_thresholds() -> None:
    """RiskThresholds has correct defaults."""
    t = RiskThresholds()
    assert t.max_exposure_inr == 2_000_000.0
    assert t.duplicate_order_window_ms == 1000


def test_risk_check_result() -> None:
    """RiskCheckResult is frozen."""
    result = RiskCheckResult(approved=True, check_name="position_size")
    assert result.approved
    with pytest.raises(AttributeError):
        result.approved = False  # type: ignore[misc]


def test_risk_rejection() -> None:
    """RiskRejection captures context."""
    rej = RiskRejection(
        check_name="daily_loss",
        reason="Daily loss limit exceeded",
        risk_level="critical",
    )
    assert rej.check_name == "daily_loss"
    assert rej.risk_level == "critical"


def test_policy_loader_defaults() -> None:
    """PolicyLoader returns default policy when cache is empty."""
    loader = PolicyLoader()
    policy = loader.get_policy()
    assert policy.scope == "global"
    assert loader.is_stale  # never loaded


class FakeDB:
    """Fake database for testing PolicyLoader."""

    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    async def fetch(self, query: str, *args):
        return self._rows


def test_policy_loader_load() -> None:
    """PolicyLoader loads from fake DB."""
    db = FakeDB([
        {
            "scope": "global",
            "scope_id": None,
            "max_position_size": 500,
            "max_drawdown_pct": 3.0,
            "max_loss_per_trade": 2000.0,
            "daily_loss_limit": 10000.0,
            "max_price_deviation_pct": 3.0,
            "max_exposure_inr": 1_000_000.0,
            "duplicate_order_window_ms": 500,
            "rate_limit_per_sec": 5,
            "global_rate_limit_per_sec": 10,
            "per_broker_rate_limit_per_sec": 3,
            "max_order_value_inr": 200_000.0,
            "max_concurrent_orders": 50,
            "enforce_market_hours": True,
            "market_open_time": "09:15:00",
            "market_close_time": "15:30:00",
            "market_hours_buffer_min": 5,
            "kill_switch_enabled": True,
        }
    ])

    loader = PolicyLoader()
    count = asyncio.get_event_loop().run_until_complete(loader.load_policies(db))
    assert count == 1

    policy = loader.get_policy("global")
    assert policy.engine.max_position_size == 500
    assert policy.rate_limit_per_sec == 5
    assert not loader.is_stale
