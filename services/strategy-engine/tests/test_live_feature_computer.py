"""Tests for LiveFeatureComputer — rolling OHLCV → 42-feature vector.

Verifies:
- Candle aggregation from tick stream (minute boundary detection)
- Warmup guard (returns None until _MIN_CANDLES reached)
- Feature caching (recomputes only on candle close)
- Feature vector shape and NaN handling
- Reset clears all buffers
- MLSignalStrategy wiring (uses LiveFeatureComputer instead of FeatureComputer)
"""
from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np

# ── Helpers ──────────────────────────────────────────────────────────

def _make_tick(
    symbol: str = "NSE:RELIANCE",
    price: float = 2500.0,
    volume: int = 100,
    minute: int = 0,
    hour: int = 9,
) -> SimpleNamespace:
    """Create a tick-like object."""
    ts = datetime(2026, 3, 10, hour, minute, 0, tzinfo=UTC)
    return SimpleNamespace(
        symbol=symbol,
        price=price,
        volume=volume,
        timestamp=ts,
    )


def _feed_candles(
    computer,
    symbol: str = "NSE:RELIANCE",
    n: int = 60,
    base_price: float = 2500.0,
    start_hour: int = 9,
    start_minute: int = 15,
) -> None:
    """Feed n minutes of ticks to build n closed candles.

    Each minute gets 3 ticks (open, high, close) to simulate real candle,
    then the next minute starts → closes the previous candle.
    """
    for i in range(n + 1):
        minute = start_minute + i
        hour = start_hour + minute // 60
        minute = minute % 60
        price = base_price + i * 0.5
        # First tick of new minute (closes previous candle)
        tick = _make_tick(symbol, price, 100, minute, hour)
        computer.update(tick)
        # A few more ticks in same minute
        tick2 = _make_tick(symbol, price + 1.0, 200, minute, hour)
        computer.update(tick2)
        tick3 = _make_tick(symbol, price - 0.5, 150, minute, hour)
        computer.update(tick3)


# ── Tests: Candle aggregation ────────────────────────────────────────


def test_candle_close_on_minute_boundary() -> None:
    """Ticks in different minutes create separate closed candles."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    # Minute 0: two ticks
    computer.update(_make_tick(minute=0, price=100.0))
    computer.update(_make_tick(minute=0, price=105.0))
    assert computer.candle_count("NSE:RELIANCE") == 0  # no candle closed yet

    # Minute 1: first tick closes minute-0 candle
    computer.update(_make_tick(minute=1, price=102.0))
    assert computer.candle_count("NSE:RELIANCE") == 1


def test_candle_ohlcv_values() -> None:
    """Closed candle has correct OHLCV from constituent ticks."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    # Minute 0: O=100, H=110, L=95, C=105, V=600
    computer.update(_make_tick(minute=0, price=100.0, volume=100))
    computer.update(_make_tick(minute=0, price=110.0, volume=200))
    computer.update(_make_tick(minute=0, price=95.0, volume=150))
    computer.update(_make_tick(minute=0, price=105.0, volume=150))

    # Minute 1 tick closes minute-0 candle
    computer.update(_make_tick(minute=1, price=106.0, volume=50))

    candles = list(computer._candles["NSE:RELIANCE"])
    assert len(candles) == 1
    c = candles[0]
    assert c["open"] == 100.0
    assert c["high"] == 110.0
    assert c["low"] == 95.0
    assert c["close"] == 105.0
    assert c["volume"] == 600


def test_multiple_symbols_independent() -> None:
    """Each symbol has its own candle buffer."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    computer.update(_make_tick(symbol="NSE:RELIANCE", minute=0, price=2500))
    computer.update(_make_tick(symbol="NSE:TCS", minute=0, price=3500))
    computer.update(_make_tick(symbol="NSE:RELIANCE", minute=1, price=2510))

    assert computer.candle_count("NSE:RELIANCE") == 1
    assert computer.candle_count("NSE:TCS") == 0  # no minute boundary yet


# ── Tests: Warmup guard ──────────────────────────────────────────────


def test_get_features_returns_none_during_warmup() -> None:
    """Returns None when fewer than _MIN_CANDLES (55) are closed."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    # Feed 30 candles (< 55 minimum)
    _feed_candles(computer, n=30)
    assert computer.get_features("NSE:RELIANCE") is None


def test_get_features_returns_array_after_warmup() -> None:
    """Returns 42-element numpy array after enough candles."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    _feed_candles(computer, n=60)
    features = computer.get_features("NSE:RELIANCE")

    assert features is not None
    assert isinstance(features, np.ndarray)
    assert features.shape == (42,)
    assert features.dtype == np.float64


def test_get_features_no_nans() -> None:
    """Feature vector has no NaN or inf values (nan_to_num applied)."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    _feed_candles(computer, n=60)
    features = computer.get_features("NSE:RELIANCE")

    assert features is not None
    assert not np.any(np.isnan(features))
    assert not np.any(np.isinf(features))


# ── Tests: Caching ───────────────────────────────────────────────────


def test_features_cached_between_candle_closes() -> None:
    """Repeated get_features calls return same cached array."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    _feed_candles(computer, n=60)
    f1 = computer.get_features("NSE:RELIANCE")
    f2 = computer.get_features("NSE:RELIANCE")

    assert f1 is f2  # exact same object (cached)


def test_cache_invalidated_on_candle_close() -> None:
    """New candle close → cache invalidated → features recomputed."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    _feed_candles(computer, n=60, start_hour=9, start_minute=15)
    f1 = computer.get_features("NSE:RELIANCE")
    assert f1 is not None

    # Feed more ticks in a new minute (minute 16 + 60 = minute 16)
    computer.update(_make_tick(minute=20, hour=10, price=2600.0))
    computer.update(_make_tick(minute=21, hour=10, price=2605.0))

    f2 = computer.get_features("NSE:RELIANCE")
    # After cache invalidation, new computation (or from different candles)
    assert f2 is not None
    # Should be a different object since cache was invalidated
    assert f1 is not f2


# ── Tests: Reset ─────────────────────────────────────────────────────


def test_reset_clears_all_buffers() -> None:
    """reset() empties all per-symbol state."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer

    computer = LiveFeatureComputer()

    _feed_candles(computer, n=60)
    assert computer.candle_count("NSE:RELIANCE") >= 55
    assert computer.get_features("NSE:RELIANCE") is not None

    computer.reset()

    assert computer.candle_count("NSE:RELIANCE") == 0
    assert computer.get_features("NSE:RELIANCE") is None


# ── Tests: Feature names ─────────────────────────────────────────────


def test_feature_names_42() -> None:
    """FEATURE_NAMES has exactly 42 entries."""
    from src.ml.enhanced_feature_computer import FEATURE_NAMES

    assert len(FEATURE_NAMES) == 42


def test_feature_names_match_property() -> None:
    """LiveFeatureComputer.feature_names matches module FEATURE_NAMES."""
    from src.ml.enhanced_feature_computer import FEATURE_NAMES, LiveFeatureComputer

    computer = LiveFeatureComputer()
    assert computer.feature_names == FEATURE_NAMES


# ── Tests: MLSignalStrategy wiring ───────────────────────────────────


def test_ml_signal_uses_live_feature_computer() -> None:
    """MLSignalStrategy instantiates LiveFeatureComputer (not FeatureComputer)."""
    from src.ml.enhanced_feature_computer import LiveFeatureComputer
    from src.strategies.ml_signal import MLSignalStrategy

    strategy = MLSignalStrategy()
    assert isinstance(strategy._feature_computer, LiveFeatureComputer)


def test_ml_signal_version_bumped() -> None:
    """MLSignalStrategy version is 3.0.0 (reflects 82-feature multi-TF change)."""
    from src.strategies.ml_signal import MLSignalStrategy

    assert MLSignalStrategy.version == "3.0.0"


def test_ml_signal_on_tick_feeds_feature_computer() -> None:
    """on_tick() calls update() + get_features() on LiveFeatureComputer."""
    from src.strategies.ml_signal import MLSignalStrategy

    mock_model_server = MagicMock()
    mock_model_server.has_models = True
    mock_model_server.predict.return_value = {"xgboost": 0.8}

    strategy = MLSignalStrategy(model_server=mock_model_server)
    strategy.config = SimpleNamespace(strategy_id="test_ml", params={})

    # Patch feature_computer
    mock_fc = MagicMock()
    mock_fc.get_features.return_value = np.random.randn(42)
    strategy._feature_computer = mock_fc

    # Mock signal scorer
    from src.models import SignalType

    strategy._signal_scorer = MagicMock()
    strategy._signal_scorer.score.return_value = (SignalType.BUY, 0.8)

    tick = _make_tick()
    signal = strategy.on_tick(tick)

    mock_fc.update.assert_called_once_with(tick)
    mock_fc.get_features.assert_called_once_with("NSE:RELIANCE")
    assert signal is not None
    assert signal.signal_type == SignalType.BUY


def test_ml_signal_on_tick_returns_none_during_warmup() -> None:
    """on_tick() returns None when features are not yet available."""
    from src.strategies.ml_signal import MLSignalStrategy

    mock_model_server = MagicMock()
    mock_model_server.has_models = True

    strategy = MLSignalStrategy(model_server=mock_model_server)

    mock_fc = MagicMock()
    mock_fc.get_features.return_value = None  # warmup not complete
    strategy._feature_computer = mock_fc

    tick = _make_tick()
    signal = strategy.on_tick(tick)

    assert signal is None
    mock_fc.update.assert_called_once_with(tick)


def test_ml_signal_on_stop_resets_feature_computer() -> None:
    """on_stop() calls reset() on feature computer."""
    from src.strategies.ml_signal import MLSignalStrategy

    strategy = MLSignalStrategy()
    mock_fc = MagicMock()
    strategy._feature_computer = mock_fc

    strategy.on_stop()

    mock_fc.reset.assert_called_once()
