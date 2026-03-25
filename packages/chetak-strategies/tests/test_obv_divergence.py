"""Tests for OBV Divergence Strategy.

Detects institutional accumulation/distribution via OBV divergence from price.
Bullish: OBV new high while price NOT new high. Bearish: OBV new low while price NOT new low.
"""
from __future__ import annotations

from collections import deque

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.obv_divergence import OBVDivergenceStrategy


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_obv_div",
        name="Test OBV Div",
        strategy_type="obv_divergence",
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


def _prefill_bullish(s: OBVDivergenceStrategy, sym: str = "NSE:RELIANCE-EQ") -> None:
    """Pre-fill buffers for bullish divergence test.

    Price peaked at 105 then pulled back to ~100. OBV trending up to 2900.
    Divergence: OBV keeps rising (institutional buying) while price pulls back.
    """
    # Price rose to 105, then pulled back — max = 105.0
    prices = [100.0 + i * 0.5 for i in range(10)] + [105.0 - i * 0.5 for i in range(10)]
    s._price_buf[sym] = deque(prices, maxlen=20)
    s._obv_buf[sym] = deque([1000 + i * 100 for i in range(20)], maxlen=20)


def _prefill_bearish(s: OBVDivergenceStrategy, sym: str = "NSE:RELIANCE-EQ") -> None:
    """Pre-fill buffers for bearish divergence test.

    Price bottomed at 95 then recovered to ~100. OBV trending down to -900.
    Divergence: OBV keeps falling (institutional selling) while price recovers.
    """
    # Price fell to 95, then recovered — min = 95.0
    prices = [100.0 - i * 0.5 for i in range(10)] + [95.0 + i * 0.5 for i in range(10)]
    s._price_buf[sym] = deque(prices, maxlen=20)
    s._obv_buf[sym] = deque([1000 - i * 100 for i in range(20)], maxlen=20)


def _buy_indicators(
    obv: float = 3100.0,
    ema_9: float = 101.0,
    ema_21: float = 100.0,
    rsi: float = 55.0,
    atr: float = 2.0,
) -> dict:
    return {
        "obv": obv,
        "ema_9": ema_9,
        "ema_21": ema_21,
        "rsi_14": rsi,
        "atr_14": atr,
    }


def _sell_indicators(
    obv: float = -1100.0,
    ema_9: float = 99.0,
    ema_21: float = 100.0,
    rsi: float = 45.0,
    atr: float = 2.0,
) -> dict:
    return {
        "obv": obv,
        "ema_9": ema_9,
        "ema_21": ema_21,
        "rsi_14": rsi,
        "atr_14": atr,
    }


class TestOBVDivergenceBuy:
    def test_buy_on_bullish_divergence(self) -> None:
        """BUY: OBV new high (3100 > 2900), price NOT new high (100.1 < 100.19*1.0),
        ema_9 > ema_21, rsi < 65."""
        s = OBVDivergenceStrategy()
        s.on_start(_config())
        _prefill_bullish(s)
        s._indicator_state = _buy_indicators(obv=3100.0, ema_9=101.0, ema_21=100.0, rsi=55.0)

        signal = s.on_tick(_tick(price=100.1, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 100.1
        assert 0.0 <= signal.confidence <= 1.0
        assert signal.metadata["divergence"] == "bullish"
        assert "stop" in signal.metadata
        assert "target" in signal.metadata


class TestOBVDivergenceSell:
    def test_sell_on_bearish_divergence(self) -> None:
        """SELL: OBV new low (-1100 < -900), price NOT new low (99.9 > 99.81*1.0),
        ema_9 < ema_21, rsi > 35."""
        s = OBVDivergenceStrategy()
        s.on_start(_config())
        _prefill_bearish(s)
        s._indicator_state = _sell_indicators(obv=-1100.0, ema_9=99.0, ema_21=100.0, rsi=45.0)

        signal = s.on_tick(_tick(price=99.9, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 99.9
        assert signal.metadata["divergence"] == "bearish"
        assert "stop" in signal.metadata
        assert "target" in signal.metadata


class TestOBVDivergenceNoSignal:
    def test_no_signal_no_divergence(self) -> None:
        """No signal when OBV is NOT making new high (1500 < 2900)."""
        s = OBVDivergenceStrategy()
        s.on_start(_config())
        _prefill_bullish(s)
        s._indicator_state = _buy_indicators(obv=1500.0, ema_9=101.0, ema_21=100.0, rsi=55.0)

        assert s.on_tick(_tick(price=100.1, timestamp=1_000_000)) is None

    def test_no_signal_rsi_overbought(self) -> None:
        """No BUY signal when RSI >= 65 (overbought filter)."""
        s = OBVDivergenceStrategy()
        s.on_start(_config())
        _prefill_bullish(s)
        s._indicator_state = _buy_indicators(obv=3100.0, ema_9=101.0, ema_21=100.0, rsi=70.0)

        assert s.on_tick(_tick(price=100.1, timestamp=1_000_000)) is None

    def test_no_signal_ema_contradicts(self) -> None:
        """No BUY signal when ema_9 < ema_21 (trend contradicts)."""
        s = OBVDivergenceStrategy()
        s.on_start(_config())
        _prefill_bullish(s)
        s._indicator_state = _buy_indicators(obv=3100.0, ema_9=99.0, ema_21=100.0, rsi=55.0)

        assert s.on_tick(_tick(price=100.1, timestamp=1_000_000)) is None


class TestOBVDivergenceConfig:
    def test_lookback_configurable(self) -> None:
        """Custom lookback param is applied."""
        s = OBVDivergenceStrategy()
        s.on_start(_config({"lookback": 10}))
        assert s._lookback == 10


class TestOBVDivergenceCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second signal within 300s cooldown is suppressed."""
        s = OBVDivergenceStrategy()
        s.on_start(_config({"cooldown_ms": 300_000}))
        _prefill_bullish(s)
        s._indicator_state = _buy_indicators(obv=3100.0, ema_9=101.0, ema_21=100.0, rsi=55.0)

        # First signal fires
        sig1 = s.on_tick(_tick(price=100.1, timestamp=1_000_000))
        assert sig1 is not None

        # Re-prefill since buffer was modified
        _prefill_bullish(s)

        # Within cooldown -> suppressed
        assert s.on_tick(_tick(price=100.1, timestamp=1_100_000)) is None

        # Re-prefill again
        _prefill_bullish(s)

        # After cooldown -> fires
        sig3 = s.on_tick(_tick(price=100.1, timestamp=1_400_000))
        assert sig3 is not None


class TestOBVDivergenceRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("obv_divergence")
        assert cls is OBVDivergenceStrategy
