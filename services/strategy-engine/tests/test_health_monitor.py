"""Tests for HealthMonitor graduated response."""
from __future__ import annotations

import time
from unittest.mock import MagicMock

from src.lifecycle.health_monitor import (
    HealthConfig,
    HealthLevel,
    HealthMonitor,
    StrategyHealth,
)

# ── StrategyHealth ──────────────────────────────────────────────────


class TestStrategyHealth:
    def test_initial_state(self) -> None:
        h = StrategyHealth(strategy_id="s1")
        assert h.level == HealthLevel.HEALTHY
        assert h.error_count == 0
        assert h.restart_count == 0

    def test_record_error_increments(self) -> None:
        h = StrategyHealth(strategy_id="s1")
        h.error_window_start = time.monotonic()
        h.record_error()
        h.record_error()
        assert h.error_count == 2

    def test_record_error_resets_after_window(self) -> None:
        h = StrategyHealth(strategy_id="s1")
        h.error_window_start = time.monotonic() - 120  # 2 minutes ago
        h.error_count = 99
        h.record_error()
        # Window reset -> count should be 1
        assert h.error_count == 1

    def test_heartbeat(self) -> None:
        h = StrategyHealth(strategy_id="s1")
        # Force old heartbeat to be in the past
        h.last_heartbeat = time.monotonic() - 1.0
        old = h.last_heartbeat
        h.heartbeat()
        assert h.last_heartbeat > old

    def test_seconds_since_heartbeat(self) -> None:
        h = StrategyHealth(strategy_id="s1")
        time.sleep(0.05)
        assert h.seconds_since_heartbeat >= 0.04

    def test_is_in_cooldown(self) -> None:
        h = StrategyHealth(strategy_id="s1")
        assert h.is_in_cooldown is False
        h.cooldown_until = time.monotonic() + 60
        assert h.is_in_cooldown is True


# ── HealthMonitor ───────────────────────────────────────────────────


def _make_monitor(
    cfg: HealthConfig | None = None,
) -> tuple[HealthMonitor, MagicMock]:
    """Create a HealthMonitor with a mocked engine."""
    engine = MagicMock()
    engine.kill_switch = MagicMock()
    engine.kill_switch.is_strategy_halted.return_value = False
    engine._strategy_configs = {}
    monitor = HealthMonitor(engine, cfg or HealthConfig())
    return monitor, engine


class TestHealthMonitor:
    def test_register_unregister(self) -> None:
        monitor, _ = _make_monitor()
        monitor.register("s1")
        assert monitor.get_health("s1") is not None
        monitor.unregister("s1")
        assert monitor.get_health("s1") is None

    def test_heartbeat_recorded(self) -> None:
        monitor, _ = _make_monitor()
        monitor.register("s1")
        time.sleep(0.01)
        monitor.heartbeat("s1")
        h = monitor.get_health("s1")
        assert h.seconds_since_heartbeat < 0.5

    def test_graduated_warning(self) -> None:
        cfg = HealthConfig(warn_errors=3)
        monitor, _ = _make_monitor(cfg)
        monitor.register("s1")
        for _ in range(3):
            monitor.record_error("s1")
        assert monitor.get_health("s1").level == HealthLevel.WARNING

    def test_graduated_throttle(self) -> None:
        cfg = HealthConfig(warn_errors=3, throttle_errors=5)
        monitor, _ = _make_monitor(cfg)
        monitor.register("s1")
        for _ in range(5):
            monitor.record_error("s1")
        assert monitor.get_health("s1").level == HealthLevel.THROTTLED

    def test_graduated_pause(self) -> None:
        cfg = HealthConfig(pause_errors=10)
        monitor, engine = _make_monitor(cfg)
        monitor.register("s1")
        for _ in range(10):
            monitor.record_error("s1")
        assert monitor.get_health("s1").level == HealthLevel.PAUSED
        engine.kill_switch.halt_strategy.assert_called()

    def test_graduated_halt(self) -> None:
        cfg = HealthConfig(halt_errors=20, auto_restart_enabled=False)
        monitor, engine = _make_monitor(cfg)
        monitor.register("s1")
        for _ in range(20):
            monitor.record_error("s1")
        assert monitor.get_health("s1").level == HealthLevel.HALTED
        engine.kill_switch.halt_strategy.assert_called()

    def test_error_on_unregistered(self) -> None:
        monitor, _ = _make_monitor()
        # Should not raise
        monitor.record_error("unknown")
        monitor.heartbeat("unknown")

    def test_heartbeat_timeout_triggers_pause(self) -> None:
        cfg = HealthConfig(heartbeat_timeout=0.01)
        monitor, _ = _make_monitor(cfg)
        monitor.register("s1")
        # Simulate a strategy that was receiving ticks then stopped
        health = monitor.get_health("s1")
        health.received_first_heartbeat = True
        health.last_heartbeat = time.monotonic() - 100
        monitor._check_all()
        assert health.level >= HealthLevel.PAUSED

    def test_heartbeat_timeout_skipped_before_first_tick(self) -> None:
        """Strategies that never received a tick should NOT be paused."""
        cfg = HealthConfig(heartbeat_timeout=0.01)
        monitor, _ = _make_monitor(cfg)
        monitor.register("s1")
        # Heartbeat expired but no tick ever arrived
        monitor.get_health("s1").last_heartbeat = time.monotonic() - 100
        monitor._check_all()
        assert monitor.get_health("s1").level == HealthLevel.HEALTHY

    def test_recovery_to_healthy(self) -> None:
        cfg = HealthConfig(warn_errors=3, heartbeat_timeout=60)
        monitor, _ = _make_monitor(cfg)
        monitor.register("s1")
        for _ in range(3):
            monitor.record_error("s1")
        assert monitor.get_health("s1").level == HealthLevel.WARNING

        # Reset error count and re-evaluate
        h = monitor.get_health("s1")
        h.error_count = 0
        h.heartbeat()
        monitor._evaluate(h)
        assert h.level == HealthLevel.HEALTHY

    def test_get_all_health(self) -> None:
        monitor, _ = _make_monitor()
        monitor.register("s1")
        monitor.register("s2")
        all_health = monitor.get_all_health()
        assert len(all_health) == 2
        assert "s1" in all_health
        assert "s2" in all_health

    def test_cancel(self) -> None:
        monitor, _ = _make_monitor()
        monitor.cancel()
        assert monitor._cancel_event.is_set()
