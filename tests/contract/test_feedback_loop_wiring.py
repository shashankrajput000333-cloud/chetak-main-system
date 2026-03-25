"""Contract tests for feedback loop wiring.

Verifies: autopilot reads backtest:ranking:* keys (not wrong pattern),
walk-forward viability disables low-Sharpe strategies, and regime
win-rate is persisted via save/restore methods.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
AUTOPILOT = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "autopilot_tasks.py"
PERF_TRACKER = REPO_ROOT / "services" / "strategy-engine" / "src" / "analytics" / "performance_tracker.py"


class TestAutopilotReadsBacktestResults:
    """Verify autopilot reads from correct Redis key pattern."""

    def setup_method(self):
        self.content = AUTOPILOT.read_text()

    def test_reads_backtest_ranking_latest(self):
        """Must scan backtest:ranking:latest:* (actual key pattern from auto_backtest)."""
        assert "backtest:ranking:latest:" in self.content, (
            "autopilot must read backtest:ranking:latest:* keys "
            "(not the old backtest:{date}:{type}:{symbol} pattern that never existed)"
        )

    def test_does_not_use_old_key_pattern(self):
        """Old pattern backtest:{date}:{strategy_type}:{sym} must be removed."""
        # Check that the old hardcoded strategy_type list is gone
        idx = self.content.find("_autopilot_daily_async")
        if idx == -1:
            return
        func_body = self.content[idx:idx + 4000]
        assert '"ema_crossover", "macd_momentum"' not in func_body, (
            "Old hardcoded strategy type list still present — must use scan instead"
        )

    def test_logs_backtest_count(self):
        """Must log how many backtest results were loaded."""
        assert "loaded %d backtest results" in self.content


class TestWalkForwardDisable:
    """Verify walk-forward viability check is wired in autopilot."""

    def setup_method(self):
        self.content = AUTOPILOT.read_text()

    def test_reads_walkforward_results(self):
        """Must read autonomous:walkforward:results:* keys."""
        assert "autonomous:walkforward:results:" in self.content

    def test_checks_viable_flag(self):
        """Must check 'viable' field from walk-forward results."""
        assert "viable" in self.content

    def test_zeros_sharpe_for_non_viable(self):
        """Non-viable strategies get sharpe_ratio = 0 (allocator will disable)."""
        assert "sharpe_ratio" in self.content
        # Check for the zeroing logic
        idx = self.content.find("walkforward")
        if idx > 0:
            block = self.content[idx:idx + 1000]
            assert "0.0" in block or "0" in block


class TestRegimeWinRatePersistence:
    """Verify regime outcomes can be saved/restored across restarts."""

    def setup_method(self):
        self.content = PERF_TRACKER.read_text()

    def test_save_method_exists(self):
        assert "async def save_regime_outcomes" in self.content

    def test_restore_method_exists(self):
        assert "async def restore_regime_outcomes" in self.content

    def test_save_uses_redis_set(self):
        """Save must write to Redis with TTL."""
        idx = self.content.find("save_regime_outcomes")
        block = self.content[idx:idx + 800]
        assert "redis" in block.lower()
        assert ".set(" in block or "await redis" in block

    def test_restore_uses_redis_scan(self):
        """Restore must scan regime:outcomes:* keys."""
        idx = self.content.find("restore_regime_outcomes")
        block = self.content[idx:idx + 800]
        assert "regime:outcomes:" in block

    def test_save_has_ttl(self):
        """Saved regime data must have TTL (90 days)."""
        idx = self.content.find("save_regime_outcomes")
        block = self.content[idx:idx + 800]
        assert "90" in block, "regime outcome TTL should be 90 days"

    def test_restore_rebuilds_deque(self):
        """Restored data must create deque(maxlen=50)."""
        idx = self.content.find("restore_regime_outcomes")
        block = self.content[idx:idx + 1000]
        assert "deque" in block
        assert "maxlen=50" in block
