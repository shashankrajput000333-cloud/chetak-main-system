"""Tests for Multi-Timeframe Confluence Strategy."""

from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.mtf_confluence import MTFConfluenceStrategy

_BULLISH = {
    "ema_9": 101, "ema_21": 100,
    "ema_9_5m": 101, "ema_21_5m": 100,
    "ema_9_15m": 101, "ema_21_15m": 100,
    "rsi_14": 55, "rsi_14_5m": 55,
    "macd_histogram": 0.5,
    "volume_ratio": 1.2, "adx_14": 25, "atr_14": 2.0,
}

_BEARISH = {
    "ema_9": 99, "ema_21": 100,
    "ema_9_5m": 99, "ema_21_5m": 100,
    "ema_9_15m": 99, "ema_21_15m": 100,
    "rsi_14": 45, "rsi_14_5m": 45,
    "macd_histogram": -0.5,
    "volume_ratio": 1.2, "adx_14": 25, "atr_14": 2.0,
}


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_mtf",
        name="Test MTF",
        strategy_type="mtf_confluence",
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


class TestMTFConfluenceBuy:
    def test_buy_when_all_three_tfs_bullish(self) -> None:
        """BUY when 1m+5m+15m EMAs align bullish with RSI>50 and MACD>0."""
        s = MTFConfluenceStrategy()
        s.on_start(_config())
        s._indicator_state = dict(_BULLISH)
        signal = s.on_tick(_tick(price=100.0))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.metadata["alignment"] == "bullish_3tf"
        assert signal.metadata["stop"] == 100.0 - 2.0
        assert signal.metadata["target"] == 100.0 + 4.0


class TestMTFConfluenceSell:
    def test_sell_when_all_three_tfs_bearish(self) -> None:
        """SELL when 1m+5m+15m EMAs align bearish with RSI<50 and MACD<0."""
        s = MTFConfluenceStrategy()
        s.on_start(_config())
        s._indicator_state = dict(_BEARISH)
        signal = s.on_tick(_tick(price=100.0))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.metadata["alignment"] == "bearish_3tf"
        assert signal.metadata["stop"] == 100.0 + 2.0
        assert signal.metadata["target"] == 100.0 - 4.0


class TestMTFConfluenceNoSignal:
    def test_no_signal_when_15m_disagrees(self) -> None:
        """No signal when 15m timeframe disagrees with 1m and 5m."""
        s = MTFConfluenceStrategy()
        s.on_start(_config())
        indicators = dict(_BULLISH)
        indicators["ema_9_15m"] = 99  # 15m bearish while 1m+5m bullish
        s._indicator_state = indicators
        assert s.on_tick(_tick()) is None

    def test_no_signal_when_volume_below_threshold(self) -> None:
        """No signal when volume_ratio < min_volume_ratio."""
        s = MTFConfluenceStrategy()
        s.on_start(_config())
        indicators = dict(_BULLISH)
        indicators["volume_ratio"] = 0.8
        s._indicator_state = indicators
        assert s.on_tick(_tick()) is None

    def test_no_signal_when_adx_below_threshold(self) -> None:
        """No signal when ADX < min_adx (20)."""
        s = MTFConfluenceStrategy()
        s.on_start(_config())
        indicators = dict(_BULLISH)
        indicators["adx_14"] = 15.0
        s._indicator_state = indicators
        assert s.on_tick(_tick()) is None


class TestMTFConfluenceConfidence:
    def test_confidence_scales_with_macd_strength(self) -> None:
        """Confidence = min(1.0, 0.5 + abs(macd_histogram) / 4.0)."""
        s = MTFConfluenceStrategy()
        s.on_start(_config())

        # Small MACD -> lower confidence
        ind_small = dict(_BULLISH)
        ind_small["macd_histogram"] = 0.2
        s._indicator_state = ind_small
        sig_small = s.on_tick(_tick(timestamp=1_000_000))
        assert sig_small is not None
        assert sig_small.confidence == min(1.0, 0.5 + 0.2 / 4.0)

        # Large MACD -> capped at 1.0
        ind_large = dict(_BULLISH)
        ind_large["macd_histogram"] = 10.0
        s._indicator_state = ind_large
        sig_large = s.on_tick(_tick(timestamp=2_000_000))
        assert sig_large is not None
        assert sig_large.confidence == 1.0


class TestMTFConfluenceCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second signal within cooldown window is suppressed."""
        s = MTFConfluenceStrategy()
        s.on_start(_config({"cooldown_ms": 300_000}))
        s._indicator_state = dict(_BULLISH)

        # First signal
        assert s.on_tick(_tick(timestamp=1_000_000)) is not None
        # Within cooldown
        assert s.on_tick(_tick(timestamp=1_200_000)) is None
        # After cooldown
        assert s.on_tick(_tick(timestamp=1_400_000)) is not None


class TestMTFConfluenceRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("mtf_confluence")
        assert cls is MTFConfluenceStrategy
