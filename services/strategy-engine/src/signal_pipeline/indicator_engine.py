"""IndicatorEngine -- compute technical indicators from tick-by-tick data.

Maintains per-symbol rolling OHLCV buffers and computes indicators on demand.
Uses numpy for performance; TA-Lib optional (falls back to pure numpy).

All indicator values are stored in a flat dict keyed by
``<indicator>_<period>`` (e.g. ``ema_9``, ``rsi_14``).
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from ..models import NormalizedTick

logger = logging.getLogger(__name__)

# Maximum candles kept per symbol (rolling window)
MAX_CANDLE_HISTORY = 300


@dataclass(slots=True)
class Candle:
    """Single OHLCV candle."""

    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass
class SymbolState:
    """Per-symbol rolling state for indicator computation."""

    candles: deque[Candle] = field(
        default_factory=lambda: deque(maxlen=MAX_CANDLE_HISTORY)
    )
    # Tick accumulator for building current candle
    current_candle: Candle | None = None
    candle_interval_ms: int = 60_000  # 1-minute candles by default
    tick_count: int = 0
    last_price: float = 0.0


class IndicatorEngine:
    """Compute technical indicators from a stream of ticks.

    The engine builds 1-minute candles from ticks, then computes indicators
    on the candle close array.

    Usage::

        engine = IndicatorEngine(candle_interval_ms=60_000)
        indicators = engine.on_tick(tick)
        # indicators = {"ema_9": 2456.3, "rsi_14": 55.2, ...} or {}
    """

    def __init__(self, candle_interval_ms: int = 60_000) -> None:
        self._candle_interval_ms = candle_interval_ms
        self._states: dict[str, SymbolState] = {}

    def on_tick(self, tick: NormalizedTick) -> dict[str, float]:
        """Process a tick.  Returns indicator dict if a candle just closed,
        otherwise empty dict (indicators only update on candle close).

        Always updates ``last_price`` for real-time use.
        """
        state = self._states.get(tick.symbol)
        if state is None:
            state = SymbolState(candle_interval_ms=self._candle_interval_ms)
            self._states[tick.symbol] = state

        state.last_price = tick.price
        state.tick_count += 1

        candle_closed = self._update_candle(state, tick)
        if candle_closed and len(state.candles) >= 5:
            return self._compute_indicators(state)
        return {}

    def get_last_price(self, symbol: str) -> float:
        state = self._states.get(symbol)
        return state.last_price if state else 0.0

    def get_indicators(self, symbol: str) -> dict[str, float]:
        """Compute indicators on demand for a symbol."""
        state = self._states.get(symbol)
        if state is None or len(state.candles) < 5:
            return {}
        return self._compute_indicators(state)

    # ── Candle building ────────────────────────────────────────────────

    def _update_candle(self, state: SymbolState, tick: NormalizedTick) -> bool:
        """Accumulate tick into current candle.  Returns True if candle closed."""
        ts = tick.timestamp
        interval = state.candle_interval_ms

        # Align to candle boundary
        candle_start = (ts // interval) * interval

        if state.current_candle is None:
            state.current_candle = Candle(
                timestamp=candle_start,
                open=tick.price,
                high=tick.price,
                low=tick.price,
                close=tick.price,
                volume=tick.volume,
            )
            return False

        if candle_start > state.current_candle.timestamp:
            # Close current candle, start new one
            state.candles.append(state.current_candle)
            state.current_candle = Candle(
                timestamp=candle_start,
                open=tick.price,
                high=tick.price,
                low=tick.price,
                close=tick.price,
                volume=tick.volume,
            )
            return True

        # Update current candle
        c = state.current_candle
        c.high = max(c.high, tick.price)
        c.low = min(c.low, tick.price)
        c.close = tick.price
        c.volume = tick.volume
        return False

    # ── Indicator computation ──────────────────────────────────────────

    def _compute_indicators(self, state: SymbolState) -> dict[str, float]:
        """Compute all standard indicators from candle history."""
        closes = np.array([c.close for c in state.candles], dtype=np.float64)
        highs = np.array([c.high for c in state.candles], dtype=np.float64)
        lows = np.array([c.low for c in state.candles], dtype=np.float64)
        volumes = np.array([c.volume for c in state.candles], dtype=np.float64)

        indicators: dict[str, float] = {}
        n = len(closes)

        # SMA
        for period in (20, 50):
            if n >= period:
                indicators[f"sma_{period}"] = float(np.mean(closes[-period:]))

        # EMA
        for period in (9, 21):
            if n >= period:
                indicators[f"ema_{period}"] = float(self._ema(closes, period))

        # RSI
        if n >= 15:
            indicators["rsi_14"] = float(self._rsi(closes, 14))

        # MACD
        if n >= 26:
            macd_line, signal_line, histogram = self._macd(closes)
            indicators["macd"] = float(macd_line)
            indicators["macd_signal"] = float(signal_line)
            indicators["macd_histogram"] = float(histogram)

        # Bollinger Bands
        if n >= 20:
            mid = float(np.mean(closes[-20:]))
            std = float(np.std(closes[-20:]))
            indicators["bb_upper"] = mid + 2 * std
            indicators["bb_middle"] = mid
            indicators["bb_lower"] = mid - 2 * std

        # ATR
        if n >= 15:
            indicators["atr_14"] = float(self._atr(highs, lows, closes, 14))

        # Volume MA
        if n >= 20:
            vol_ma = float(np.mean(volumes[-20:]))
            indicators["volume_ma_20"] = vol_ma
            if vol_ma > 0:
                indicators["volume_ratio"] = float(volumes[-1] / vol_ma)

        return indicators

    # ── Pure-numpy indicator implementations ───────────────────────────

    @staticmethod
    def _ema(data: np.ndarray, period: int) -> float:
        """Exponential moving average (last value)."""
        alpha = 2.0 / (period + 1)
        ema = data[0]
        for val in data[1:]:
            ema = alpha * val + (1 - alpha) * ema
        return ema

    @staticmethod
    def _rsi(closes: np.ndarray, period: int = 14) -> float:
        """Relative strength index (last value)."""
        deltas = np.diff(closes)
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)

        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])

        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    @staticmethod
    def _macd(
        closes: np.ndarray,
        fast: int = 12,
        slow: int = 26,
        signal: int = 9,
    ) -> tuple[float, float, float]:
        """MACD line, signal line, histogram (last values)."""
        def _ema_array(data: np.ndarray, period: int) -> np.ndarray:
            alpha = 2.0 / (period + 1)
            out = np.empty_like(data)
            out[0] = data[0]
            for i in range(1, len(data)):
                out[i] = alpha * data[i] + (1 - alpha) * out[i - 1]
            return out

        fast_ema = _ema_array(closes, fast)
        slow_ema = _ema_array(closes, slow)
        macd_line = fast_ema - slow_ema
        signal_line = _ema_array(macd_line, signal)
        histogram = macd_line - signal_line
        return float(macd_line[-1]), float(signal_line[-1]), float(histogram[-1])

    @staticmethod
    def _atr(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int = 14,
    ) -> float:
        """Average True Range (last value)."""
        tr = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(
                np.abs(highs[1:] - closes[:-1]),
                np.abs(lows[1:] - closes[:-1]),
            ),
        )
        return float(np.mean(tr[-period:]))
