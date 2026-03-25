"""Tests for Volume Breakout Strategy.

Buys on new 20-bar high with volume surge, sells on new 20-bar low.
Uses volume_ratio, RSI, and ADX as filters.
"""
from __future__ import annotations

from collections import deque

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.volume_breakout import VolumeBreakoutStrategy


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_vb",
        name="Test VB",
        strategy_type="volume_breakout",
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


def _prefill(s: VolumeBreakoutStrategy, sym: str = "NSE:RELIANCE-EQ") -> None:
    """Pre-fill price buffers with 20 bars in the 98-100 range."""
    s._price_high_buf[sym] = deque(
        [98.0 + i * 0.1 for i in range(20)], maxlen=20,
    )
    s._price_low_buf[sym] = deque(
        [98.0 + i * 0.1 for i in range(20)], maxlen=20,
    )


def _buy_indicators(vol_ratio: float = 2.5, rsi: float = 60.0, adx: float = 25.0) -> dict:
    return {
        "volume_ratio": vol_ratio,
        "rsi_14": rsi,
        "adx_14": adx,
        "atr_14": 2.0,
    }


class TestVolumeBreakoutBuy:
    def test_buy_on_new_high_with_volume(self) -> None:
        """BUY when price makes new 20-bar high + volume_ratio > 2.0."""
        s = VolumeBreakoutStrategy()
        s.on_start(_config())
        _prefill(s)
        s._indicator_state = _buy_indicators(vol_ratio=2.5, rsi=60.0, adx=25.0)

        signal = s.on_tick(_tick(price=105.0, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 105.0
        assert 0.4 <= signal.confidence <= 1.0
        assert signal.metadata["volume_ratio"] == 2.5
        assert signal.metadata["adx"] == 25.0
        assert "stop" in signal.metadata
        assert "target" in signal.metadata


class TestVolumeBreakoutSell:
    def test_sell_on_new_low_with_volume(self) -> None:
        """SELL when price makes new 20-bar low + volume_ratio > 2.0."""
        s = VolumeBreakoutStrategy()
        s.on_start(_config())
        _prefill(s)
        s._indicator_state = _buy_indicators(vol_ratio=2.5, rsi=40.0, adx=25.0)

        signal = s.on_tick(_tick(price=90.0, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 90.0
        assert signal.metadata["volume_ratio"] == 2.5


class TestVolumeBreakoutNoSignal:
    def test_no_signal_low_volume(self) -> None:
        """No signal when volume_ratio < 2.0."""
        s = VolumeBreakoutStrategy()
        s.on_start(_config())
        _prefill(s)
        s._indicator_state = _buy_indicators(vol_ratio=1.5, rsi=60.0, adx=25.0)

        assert s.on_tick(_tick(price=105.0, timestamp=1_000_000)) is None

    def test_no_signal_rsi_contradicts(self) -> None:
        """No BUY signal when RSI < 50 (contradicts bullish breakout)."""
        s = VolumeBreakoutStrategy()
        s.on_start(_config())
        _prefill(s)
        s._indicator_state = _buy_indicators(vol_ratio=2.5, rsi=45.0, adx=25.0)

        # Price makes new high but RSI < 50 -> no BUY
        assert s.on_tick(_tick(price=105.0, timestamp=1_000_000)) is None

    def test_no_signal_low_adx(self) -> None:
        """No signal when ADX < 18 (no trend)."""
        s = VolumeBreakoutStrategy()
        s.on_start(_config())
        _prefill(s)
        s._indicator_state = _buy_indicators(vol_ratio=2.5, rsi=60.0, adx=15.0)

        assert s.on_tick(_tick(price=105.0, timestamp=1_000_000)) is None


class TestVolumeBreakoutCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second signal within cooldown window is suppressed."""
        s = VolumeBreakoutStrategy()
        s.on_start(_config({"cooldown_ms": 300_000}))
        _prefill(s)
        s._indicator_state = _buy_indicators(vol_ratio=2.5, rsi=60.0, adx=25.0)

        # First signal fires
        sig1 = s.on_tick(_tick(price=105.0, timestamp=1_000_000))
        assert sig1 is not None

        # Re-prefill since buffer was modified by first tick
        _prefill(s)

        # Within cooldown -> suppressed
        assert s.on_tick(_tick(price=106.0, timestamp=1_100_000)) is None

        # Re-prefill again
        _prefill(s)

        # After cooldown -> fires
        sig3 = s.on_tick(_tick(price=107.0, timestamp=1_400_000))
        assert sig3 is not None


class TestVolumeBreakoutRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("volume_breakout")
        assert cls is VolumeBreakoutStrategy
