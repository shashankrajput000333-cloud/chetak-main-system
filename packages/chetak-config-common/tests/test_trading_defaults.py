"""Tests for TradingDefaults frozen dataclass and TRADING_DEFAULTS singleton."""
from __future__ import annotations

import pytest

from chetak_config_common.trading_defaults import TRADING_DEFAULTS, TradingDefaults


class TestTradingDefaults:
    """Verify the TradingDefaults dataclass contract."""

    def test_singleton_is_tradingdefaults_instance(self) -> None:
        assert isinstance(TRADING_DEFAULTS, TradingDefaults)

    def test_frozen_immutability(self) -> None:
        """Frozen dataclass must reject attribute assignment."""
        with pytest.raises(AttributeError):
            TRADING_DEFAULTS.paper_capital = 999  # type: ignore[misc]

    def test_slots_enabled(self) -> None:
        """Slots must be enabled (no __dict__)."""
        assert not hasattr(TRADING_DEFAULTS, "__dict__")

    # ── Capital defaults ──────────────────────────────────────────────

    def test_paper_capital(self) -> None:
        assert TRADING_DEFAULTS.paper_capital == 20_000.0

    def test_backtest_capital(self) -> None:
        assert TRADING_DEFAULTS.backtest_capital == 1_000_000.0

    def test_default_risk_budget(self) -> None:
        assert TRADING_DEFAULTS.default_risk_budget == 5_000.0

    def test_max_stock_price(self) -> None:
        assert TRADING_DEFAULTS.max_stock_price == 4_000.0

    # ── ML thresholds ────────────────────────────────────────────────

    def test_ml_penalty_floor(self) -> None:
        assert TRADING_DEFAULTS.ml_penalty_floor == 0.5

    def test_l1_alpha_threshold(self) -> None:
        assert TRADING_DEFAULTS.l1_alpha_threshold == 0.3

    def test_ml_confidence_threshold(self) -> None:
        assert TRADING_DEFAULTS.ml_confidence_threshold == 0.6

    # ── Symbols ──────────────────────────────────────────────────────

    def test_default_symbols_is_tuple(self) -> None:
        assert isinstance(TRADING_DEFAULTS.default_symbols, tuple)

    def test_default_symbols_count(self) -> None:
        assert len(TRADING_DEFAULTS.default_symbols) == 10

    def test_default_symbols_contains_nifty50(self) -> None:
        assert "NSE:NIFTY50" in TRADING_DEFAULTS.default_symbols

    def test_default_symbols_contains_niftybank(self) -> None:
        """Fyers uses NSE:NIFTYBANK (not NSE:BANKNIFTY)."""
        assert "NSE:NIFTYBANK" in TRADING_DEFAULTS.default_symbols

    def test_benchmark_symbols_is_tuple(self) -> None:
        assert isinstance(TRADING_DEFAULTS.benchmark_symbols, tuple)

    def test_benchmark_symbols_count(self) -> None:
        assert len(TRADING_DEFAULTS.benchmark_symbols) == 2

    def test_benchmark_symbols_subset_of_default(self) -> None:
        for sym in TRADING_DEFAULTS.benchmark_symbols:
            assert sym in TRADING_DEFAULTS.default_symbols

    # ── Buffers ──────────────────────────────────────────────────────

    def test_warmup_candles(self) -> None:
        assert TRADING_DEFAULTS.warmup_candles == 200

    def test_anomaly_warmup_ticks(self) -> None:
        assert TRADING_DEFAULTS.anomaly_warmup_ticks == 500

    # ── Custom instantiation ─────────────────────────────────────────

    def test_custom_override(self) -> None:
        """Users can create a custom TradingDefaults with different values."""
        custom = TradingDefaults(paper_capital=50_000.0, warmup_candles=300)
        assert custom.paper_capital == 50_000.0
        assert custom.warmup_candles == 300
        # Other fields retain defaults
        assert custom.backtest_capital == 1_000_000.0

    def test_equality_of_identical_instances(self) -> None:
        """Two instances with same values should be equal (frozen dataclass)."""
        a = TradingDefaults()
        b = TradingDefaults()
        assert a == b

    # ── Package re-export ────────────────────────────────────────────

    def test_importable_from_package_root(self) -> None:
        """Verify it's wired in __init__.py."""
        from chetak_config_common import TRADING_DEFAULTS, TradingDefaults

        assert isinstance(TRADING_DEFAULTS, TradingDefaults)
        assert TRADING_DEFAULTS.paper_capital == 20_000.0
