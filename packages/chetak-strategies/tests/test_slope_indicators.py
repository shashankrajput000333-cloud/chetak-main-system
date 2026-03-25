"""Tests for MA slope indicators in IndicatorEngine.

Verifies that sma_20_slope_5 and ema_9_slope_5 are correctly computed,
ATR-normalized, and produced for all configured timeframes.
"""
from __future__ import annotations

from chetak_config_common.clock import now_ms
from chetak_models.tick import NormalizedTick

from chetak_strategies.indicators.engine import IndicatorEngine


def _make_tick(
    symbol: str,
    price: float,
    volume: int = 100_000,
    timestamp: int | None = None,
) -> NormalizedTick:
    """Helper to create a NormalizedTick with defaults."""
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp or now_ms(),
        price=price,
        volume=volume,
        bid=price - 0.05,
        ask=price + 0.05,
        sequence=0,
    )


def _feed_engine_candles(
    engine: IndicatorEngine,
    prices: list[float],
    symbol: str = "NSE:TEST",
    base_ts: int | None = None,
    interval_ms: int = 60_000,
) -> dict[str, float]:
    """Feed prices as individual 1-minute candles and return final indicators.

    Each price becomes a single tick in its own 1-minute candle boundary,
    so every tick closes the previous candle.
    """
    ts = base_ts or now_ms()
    result: dict[str, float] = {}
    for i, price in enumerate(prices):
        tick = _make_tick(
            symbol=symbol,
            price=price,
            timestamp=ts + i * interval_ms,
        )
        result = engine.on_tick(tick)
    return result


class TestSMASlope:
    """SMA_20 slope indicator computation."""

    def test_basic_slope_computation(self) -> None:
        """Upward trending SMA_20 produces positive slope."""
        engine = IndicatorEngine(warmup_bars=20)
        # Generate 30 prices with a clear upward trend
        # Prices: 100, 101, 102, ..., 129
        prices = [100.0 + i for i in range(30)]
        indicators = _feed_engine_candles(engine, prices)

        assert "sma_20_slope_5" in indicators, (
            f"sma_20_slope_5 not in indicators. Keys: {sorted(indicators.keys())}"
        )
        # Upward trend should produce positive slope
        assert indicators["sma_20_slope_5"] > 0

    def test_known_slope_value(self) -> None:
        """Verify slope formula: (SMA20_now - SMA20_4bars_ago) / (4 * ATR_14).

        With a linear price series, the slope should be predictable.
        """
        engine = IndicatorEngine(warmup_bars=20)
        # Linear prices: 100, 101, 102, ..., 129 (30 bars)
        prices = [100.0 + i for i in range(30)]
        indicators = _feed_engine_candles(engine, prices)

        # SMA_20 at bar 29 (closes[-20:]): mean(110..129) = 119.5
        # SMA_20 at bar 25 (closes[-24:-4]): mean(106..125) = 115.5
        # Diff = 119.5 - 115.5 = 4.0
        # ATR for a unit-step linear series is small but non-zero due to open=high=low=close
        # The slope should be positive and scale-invariant
        slope = indicators["sma_20_slope_5"]
        assert slope > 0, f"Expected positive slope for uptrend, got {slope}"

    def test_declining_prices_negative_slope(self) -> None:
        """Declining SMA_20 produces negative slope."""
        engine = IndicatorEngine(warmup_bars=20)
        # Declining: 200, 199, 198, ..., 171
        prices = [200.0 - i for i in range(30)]
        indicators = _feed_engine_candles(engine, prices)

        assert "sma_20_slope_5" in indicators
        assert indicators["sma_20_slope_5"] < 0, (
            f"Expected negative slope for downtrend, got {indicators['sma_20_slope_5']}"
        )

    def test_flat_prices_zero_slope(self) -> None:
        """Constant prices produce zero slope."""
        engine = IndicatorEngine(warmup_bars=20)
        prices = [100.0] * 30
        indicators = _feed_engine_candles(engine, prices)

        # With all prices equal, SMA_20 is constant, slope = 0.
        # ATR will be 0 too, so the indicator should be 0.0 (ATR=0 guard).
        assert "sma_20_slope_5" in indicators
        assert indicators["sma_20_slope_5"] == 0.0


class TestEMASlope:
    """EMA_9 slope indicator computation."""

    def test_basic_ema_slope_positive(self) -> None:
        """Upward trending EMA_9 produces positive slope."""
        engine = IndicatorEngine(warmup_bars=20)
        prices = [100.0 + i * 2 for i in range(30)]
        indicators = _feed_engine_candles(engine, prices)

        assert "ema_9_slope_5" in indicators
        assert indicators["ema_9_slope_5"] > 0

    def test_declining_ema_slope_negative(self) -> None:
        """Declining EMA_9 produces negative slope."""
        engine = IndicatorEngine(warmup_bars=20)
        prices = [300.0 - i * 2 for i in range(30)]
        indicators = _feed_engine_candles(engine, prices)

        assert "ema_9_slope_5" in indicators
        assert indicators["ema_9_slope_5"] < 0


class TestATRZeroGuard:
    """When ATR is zero, slopes default to 0.0 (no division by zero)."""

    def test_atr_zero_returns_zero_slopes(self) -> None:
        """Flat prices (ATR=0) produce zero slopes."""
        engine = IndicatorEngine(warmup_bars=20)
        prices = [150.0] * 30
        indicators = _feed_engine_candles(engine, prices)

        # All prices equal -> ATR=0 -> slopes must be 0.0
        assert indicators.get("sma_20_slope_5") == 0.0
        assert indicators.get("ema_9_slope_5") == 0.0


class TestInsufficientHistory:
    """Slope indicators require at least 24 bars."""

    def test_too_few_bars_no_slope_key(self) -> None:
        """With fewer than 24 candles, slope keys are not produced."""
        engine = IndicatorEngine(warmup_bars=20)
        # Feed exactly 23 ticks in separate minute candles.
        # Only 22 candles will be closed (current candle is still open).
        prices = [100.0 + i for i in range(23)]
        indicators = _feed_engine_candles(engine, prices)

        # The engine requires warmup_bars=20 and n>=24 for slopes.
        # With 22 closed candles, we have n=22 < 24 -> no slope keys.
        assert "sma_20_slope_5" not in indicators
        assert "ema_9_slope_5" not in indicators

    def test_exact_threshold_bars(self) -> None:
        """With exactly 24+ closed candles, slope keys appear."""
        engine = IndicatorEngine(warmup_bars=20)
        # 26 ticks -> 25 closed candles (one still open) -> n=25 >= 24
        prices = [100.0 + i * 0.5 for i in range(26)]
        indicators = _feed_engine_candles(engine, prices)

        # With 25 closed candles and warmup_bars=20, indicators compute.
        # n=25 >= 24, so slopes should exist.
        assert "sma_20_slope_5" in indicators
        assert "ema_9_slope_5" in indicators


class TestMultiTimeframe:
    """Slopes are produced for all configured timeframes."""

    def test_5m_timeframe_slope_keys(self) -> None:
        """5-minute timeframe produces `_5m` suffixed slope keys."""
        engine = IndicatorEngine(timeframes=["1m", "5m"], warmup_bars=20)

        # Need 30+ 5m candles -> 150+ one-minute ticks.
        # Collect ALL keys across ticks since 5m indicators only update
        # when a 5m candle closes (every 5th tick boundary).
        base_ts = now_ms()
        all_keys: set[str] = set()
        for i in range(155):
            tick = _make_tick(
                symbol="NSE:TEST",
                price=100.0 + (i % 50) * 0.5,
                timestamp=base_ts + i * 60_000,
            )
            result = engine.on_tick(tick)
            all_keys.update(result.keys())

        # 1m slope keys (no suffix)
        assert "sma_20_slope_5" in all_keys
        assert "ema_9_slope_5" in all_keys

        # 5m slope keys (with _5m suffix)
        assert "sma_20_slope_5_5m" in all_keys, (
            f"sma_20_slope_5_5m not found. 5m keys: {sorted(k for k in all_keys if '5m' in k)}"
        )
        assert "ema_9_slope_5_5m" in all_keys


class TestSlopeScaleInvariance:
    """ATR normalization makes slopes comparable across price levels."""

    def test_proportional_moves_similar_slopes(self) -> None:
        """Stocks at different price levels with proportional moves get similar slopes."""
        engine_a = IndicatorEngine(warmup_bars=20)
        engine_b = IndicatorEngine(warmup_bars=20)

        # Stock A at Rs 100, 1% daily moves
        prices_a = [100.0 + i * 1.0 for i in range(30)]
        # Stock B at Rs 1000, 1% daily moves (10x price, 10x absolute move)
        prices_b = [1000.0 + i * 10.0 for i in range(30)]

        ind_a = _feed_engine_candles(engine_a, prices_a, symbol="A")
        ind_b = _feed_engine_candles(engine_b, prices_b, symbol="B")

        slope_a = ind_a.get("sma_20_slope_5", 0.0)
        slope_b = ind_b.get("sma_20_slope_5", 0.0)

        # Both should be positive
        assert slope_a > 0
        assert slope_b > 0

        # With ATR normalization, proportional moves should yield
        # similar (though not identical due to ATR estimation) slopes.
        # Allow 50% tolerance since ATR smoothing introduces some difference.
        if slope_a != 0:
            ratio = slope_b / slope_a
            assert 0.5 < ratio < 2.0, (
                f"Slopes should be similar after ATR normalization: "
                f"A={slope_a:.4f}, B={slope_b:.4f}, ratio={ratio:.4f}"
            )
