"""Tests for ChartInk Momentum Strategy."""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.chartink_momentum import ChartInkMomentumStrategy

_GOOD = {
    "volume_ratio": 2.0,
    "rsi_14": 60.0,
    "ema_9": 101.0,
    "ema_21": 100.0,
    "vwap": 99.0,
    "atr_14": 2.0,
}


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_ci",
        name="Test CI",
        strategy_type="chartink_momentum",
        symbols=["NSE:RELIANCE-EQ"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:RELIANCE-EQ",
    price: float = 100.0,
    volume: int = 1000,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(symbol=symbol, timestamp=timestamp, price=price, volume=volume)


class TestChartInkMomentumBuy:
    def test_buy_when_in_scan_and_conditions_met(self) -> None:
        """BUY when symbol is in scan results and all conditions pass."""
        s = ChartInkMomentumStrategy()
        s.on_start(_config())
        s.set_scan_results(["NSE:RELIANCE-EQ"])
        s._indicator_state = _GOOD
        signal = s.on_tick(_tick(price=100.0))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 100.0
        assert 0.5 <= signal.confidence <= 1.0
        assert signal.metadata["scanner"] == "chartink"
        assert signal.metadata["stop"] == 99.0
        assert signal.metadata["target"] == 100.0 * (1 + 1.5 / 100)


class TestChartInkMomentumNoSignal:
    def test_no_signal_symbol_not_in_scan(self) -> None:
        """No signal for symbol NOT in scan results."""
        s = ChartInkMomentumStrategy()
        s.on_start(_config())
        s.set_scan_results(["NSE:TCS-EQ"])
        s._indicator_state = _GOOD
        assert s.on_tick(_tick(symbol="NSE:RELIANCE-EQ")) is None

    def test_no_signal_low_volume_ratio(self) -> None:
        """No signal when volume_ratio < threshold (1.5)."""
        s = ChartInkMomentumStrategy()
        s.on_start(_config())
        s.set_scan_results(["NSE:RELIANCE-EQ"])
        s._indicator_state = {**_GOOD, "volume_ratio": 1.2}
        assert s.on_tick(_tick(price=100.0)) is None

    def test_no_signal_empty_scan_results(self) -> None:
        """Empty scan results = no signals for any symbol."""
        s = ChartInkMomentumStrategy()
        s.on_start(_config())
        # default _scan_symbols is empty
        s._indicator_state = _GOOD
        assert s.on_tick(_tick(price=100.0)) is None

    def test_no_signal_price_lte_vwap(self) -> None:
        """No signal when price <= VWAP."""
        s = ChartInkMomentumStrategy()
        s.on_start(_config())
        s.set_scan_results(["NSE:RELIANCE-EQ"])
        s._indicator_state = {**_GOOD, "vwap": 101.0}
        assert s.on_tick(_tick(price=100.0)) is None


class TestChartInkMomentumScanResults:
    def test_set_scan_results_stores_symbols(self) -> None:
        """set_scan_results stores symbols as a set."""
        s = ChartInkMomentumStrategy()
        s.set_scan_results(["NSE:A-EQ", "NSE:B-EQ"])
        assert "NSE:A-EQ" in s._scan_symbols
        assert "NSE:B-EQ" in s._scan_symbols
        assert len(s._scan_symbols) == 2


class TestChartInkMomentumRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("chartink_momentum")
        assert cls is ChartInkMomentumStrategy
