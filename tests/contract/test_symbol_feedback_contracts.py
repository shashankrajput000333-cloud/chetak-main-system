"""Contract tests -- verify symbol feedback loop wiring between services.

These tests verify that producers and consumers agree on Redis keys,
data formats, and behavioral contracts across the Brain->Scout->Worker pipeline.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_file(relative_path: str) -> str:
    """Read a file relative to REPO_ROOT, returning empty string on failure."""
    try:
        return (REPO_ROOT / relative_path).read_text(errors="ignore")
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# Redis key / channel name contracts
# ---------------------------------------------------------------------------


class TestSymbolFeedbackKeyContracts:
    """Verify Redis key names match between producer and consumer."""

    REDIS_KEYS_SRC = _read_file("services/backend/src/core/redis_keys.py")
    BRAIN_ORCHESTRATOR = _read_file(
        "services/strategy-engine/src/lifecycle/daily_orchestrator.py"
    )
    SCOUT_PROCESSOR = _read_file(
        "services/feed-processor/src/processing/processor.py"
    )
    SCOUT_MAIN = _read_file("services/feed-processor/src/main.py")
    AUTOPILOT_TASKS = _read_file(
        "services/worker/src/tasks/autopilot_tasks.py"
    )

    def test_active_symbols_key_in_redis_keys_module(self) -> None:
        """engine:active_symbols must be defined in centralized redis_keys.py."""
        assert 'ENGINE_ACTIVE_SYMBOLS = "engine:active_symbols"' in self.REDIS_KEYS_SRC

    def test_symbols_updated_channel_in_redis_keys_module(self) -> None:
        """engine:symbols_updated must be defined in centralized redis_keys.py."""
        assert 'ENGINE_SYMBOLS_UPDATED = "engine:symbols_updated"' in self.REDIS_KEYS_SRC

    def test_brain_writes_active_symbols(self) -> None:
        """Brain daily_orchestrator must write engine:active_symbols."""
        assert "engine:active_symbols" in self.BRAIN_ORCHESTRATOR, (
            "daily_orchestrator.py must SET engine:active_symbols"
        )

    def test_brain_publishes_symbols_updated(self) -> None:
        """Brain daily_orchestrator must publish engine:symbols_updated."""
        assert "engine:symbols_updated" in self.BRAIN_ORCHESTRATOR, (
            "daily_orchestrator.py must PUBLISH engine:symbols_updated"
        )

    def test_scout_subscribes_to_symbols_updated(self) -> None:
        """Scout processor must subscribe to engine:symbols_updated."""
        assert "engine:symbols_updated" in self.SCOUT_PROCESSOR, (
            "processor.py must subscribe to engine:symbols_updated"
        )

    def test_scout_reads_active_symbols_at_startup(self) -> None:
        """Scout main.py must read engine:active_symbols at startup."""
        assert "engine:active_symbols" in self.SCOUT_MAIN, (
            "main.py must read engine:active_symbols from Redis"
        )

    def test_autopilot_writes_active_symbols(self) -> None:
        """AutoPilot tasks must write engine:active_symbols to Redis DB 2."""
        assert "engine:active_symbols" in self.AUTOPILOT_TASKS, (
            "autopilot_tasks.py must write engine:active_symbols"
        )


# ---------------------------------------------------------------------------
# Benchmark symbol contracts
# ---------------------------------------------------------------------------


class TestBenchmarkSymbolContract:
    """Verify benchmark symbols are always included."""

    def test_benchmarks_in_trading_defaults(self) -> None:
        """TradingDefaults must include NIFTY50 and NIFTYBANK as benchmarks."""
        from chetak_config_common.trading_defaults import TRADING_DEFAULTS

        assert "NSE:NIFTY50" in TRADING_DEFAULTS.benchmark_symbols
        assert "NSE:NIFTYBANK" in TRADING_DEFAULTS.benchmark_symbols

    def test_default_symbols_include_benchmarks(self) -> None:
        """Default symbols must include all benchmark symbols."""
        from chetak_config_common.trading_defaults import TRADING_DEFAULTS

        for bench in TRADING_DEFAULTS.benchmark_symbols:
            assert bench in TRADING_DEFAULTS.default_symbols, (
                f"Benchmark {bench} missing from default_symbols"
            )


# ---------------------------------------------------------------------------
# Position guard contract
# ---------------------------------------------------------------------------


class TestPositionGuardContract:
    """Verify SubscriptionManager protects position-held symbols."""

    def test_position_symbols_never_unsubscribed(self) -> None:
        """Symbols with open positions must NOT appear in to_unsubscribe."""
        from subscription_manager import SubscriptionManager

        mgr = SubscriptionManager(current={"NSE:RELIANCE", "NSE:TCS", "NSE:ITC"})
        to_add, to_remove = mgr.compute_diff(
            new_top20={"NSE:RELIANCE", "NSE:HDFCBANK"},
            open_positions={"NSE:ITC"},  # ITC has position
        )
        assert "NSE:ITC" not in to_remove, "Position guard must protect ITC"
        assert "NSE:HDFCBANK" in to_add, "New symbol must be in to_add"
        assert "NSE:TCS" in to_remove, "TCS (no position, dropped) must be in to_remove"

    def test_empty_positions_allows_full_unsubscribe(self) -> None:
        """Without open positions, all dropped symbols are unsubscribed."""
        from subscription_manager import SubscriptionManager

        mgr = SubscriptionManager(current={"NSE:A", "NSE:B", "NSE:C"})
        to_add, to_remove = mgr.compute_diff(
            new_top20={"NSE:A"},
            open_positions=set(),
        )
        assert to_remove == {"NSE:B", "NSE:C"}
        assert to_add == set()


# ---------------------------------------------------------------------------
# Universe audit trail contract
# ---------------------------------------------------------------------------


class TestUniverseAuditContract:
    """Verify universe audit trail format."""

    REDIS_KEYS_SRC = _read_file("services/backend/src/core/redis_keys.py")

    def test_audit_key_method_exists(self) -> None:
        """redis_keys.py must have universe_audit() method."""
        assert "def universe_audit" in self.REDIS_KEYS_SRC

    def test_audit_key_format(self) -> None:
        """Audit key must follow universe:audit:{YYYY-MM-DD} format."""
        # Verify the format by reading the method body
        assert 'universe:audit:{date}' in self.REDIS_KEYS_SRC


# ---------------------------------------------------------------------------
# Capital consistency contract
# ---------------------------------------------------------------------------


class TestCapitalConsistencyContract:
    """Verify capital defaults are consistent across services."""

    def test_paper_capital_matches_defaults(self) -> None:
        """TradingDefaults paper_capital must be 20,000."""
        from chetak_config_common.trading_defaults import TRADING_DEFAULTS

        assert TRADING_DEFAULTS.paper_capital == 20_000.0

    def test_risk_budget_reasonable(self) -> None:
        """Default risk_budget must not exceed paper_capital."""
        from chetak_config_common.trading_defaults import TRADING_DEFAULTS

        assert TRADING_DEFAULTS.default_risk_budget <= TRADING_DEFAULTS.paper_capital, (
            f"risk_budget ({TRADING_DEFAULTS.default_risk_budget}) exceeds "
            f"paper_capital ({TRADING_DEFAULTS.paper_capital})"
        )

    def test_benchmark_symbols_are_indices(self) -> None:
        """Benchmark symbols must be index symbols (NIFTY prefix)."""
        from chetak_config_common.trading_defaults import TRADING_DEFAULTS

        for sym in TRADING_DEFAULTS.benchmark_symbols:
            assert "NIFTY" in sym, f"Benchmark {sym} does not look like an index"
