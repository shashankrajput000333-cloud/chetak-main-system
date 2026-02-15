"""IndicatorEngine: per-symbol candle building and technical indicator computation.

Source: STRATEGY_ENGINE_ARCHITECTURE.md Section 10
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from chetak_models import NormalizedTick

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

    candles: deque[Candle] = field(default_factory=lambda: deque(maxlen=MAX_CANDLE_HISTORY))
    current_candle: Candle | None = None
    candle_interval_ms: int = 60_000
    tick_count: int = 0
    last_price: float = 0.0


class IndicatorEngine:
    """Builds candles from ticks and computes indicators per symbol."""

    def __init__(self, candle_interval_ms: int = 60_000) -> None:
        self._candle_interval_ms = candle_interval_ms
        self._states: dict[str, SymbolState] = {}

    def on_tick(self, tick: NormalizedTick) -> dict[str, float]:
        """Process a tick; return current indicators for the symbol."""
        state = self._states.get(tick.symbol)
        if state is None:
            state = SymbolState(candle_interval_ms=self._candle_interval_ms)
            self._states[tick.symbol] = state

        state.last_price = tick.price
        state.tick_count += 1
        candle_closed = self._update_candle(state, tick)

        if candle_closed or len(state.candles) > 0:
            return self._compute_indicators(state)
        return {}

    def get_last_price(self, symbol: str) -> float:
        state = self._states.get(symbol)
        return state.last_price if state else 0.0

    def get_indicators(self, symbol: str) -> dict[str, float]:
        state = self._states.get(symbol)
        if state is None or len(state.candles) == 0:
            return {}
        return self._compute_indicators(state)

    # ------------------------------------------------------------------

    def _update_candle(self, state: SymbolState, tick: NormalizedTick) -> bool:
        """Update the current candle. Return True if a candle was closed."""
        candle_ts = (tick.timestamp // state.candle_interval_ms) * state.candle_interval_ms

        if state.current_candle is None or state.current_candle.timestamp != candle_ts:
            # Close previous candle
            closed = False
            if state.current_candle is not None:
                state.candles.append(state.current_candle)
                closed = True
            state.current_candle = Candle(
                timestamp=candle_ts,
                open=tick.price, high=tick.price,
                low=tick.price, close=tick.price,
                volume=tick.volume,
            )
            return closed

        c = state.current_candle
        c.high = max(c.high, tick.price)
        c.low = min(c.low, tick.price)
        c.close = tick.price
        c.volume += tick.volume
        return False

    def _compute_indicators(self, state: SymbolState) -> dict[str, float]:
        """Compute all indicators from candle history."""
        candles = list(state.candles)
        if not candles:
            return {}

        closes = np.array([c.close for c in candles], dtype=np.float64)
        highs = np.array([c.high for c in candles], dtype=np.float64)
        lows = np.array([c.low for c in candles], dtype=np.float64)
        volumes = np.array([c.volume for c in candles], dtype=np.float64)
        price = state.last_price or closes[-1]

        result: dict[str, float] = {}

        # RSI
        if len(closes) >= 15:
            result["rsi_14"] = self._rsi(closes, 14)

        # MACD
        if len(closes) >= 26:
            macd_line, macd_sig, macd_hist = self._macd(closes)
            result["macd"] = macd_line
            result["macd_signal"] = macd_sig
            result["macd_histogram"] = macd_hist

        # EMA ratios
        if len(closes) >= 9:
            result["ema_9_ratio"] = self._ema(closes, 9) / price if price > 0 else math.nan
        if len(closes) >= 21:
            result["ema_21_ratio"] = self._ema(closes, 21) / price if price > 0 else math.nan

        # SMA ratios
        if len(closes) >= 20:
            result["sma_20_ratio"] = float(closes[-20:].mean()) / price if price > 0 else math.nan
        if len(closes) >= 50:
            result["sma_50_ratio"] = float(closes[-50:].mean()) / price if price > 0 else math.nan

        # Bollinger Band position
        if len(closes) >= 20:
            sma20 = float(closes[-20:].mean())
            std20 = float(closes[-20:].std())
            bb_up = sma20 + 2 * std20
            bb_low = sma20 - 2 * std20
            bb_range = bb_up - bb_low
            result["bb_position"] = (price - bb_low) / bb_range if bb_range > 0 else 0.5

        # ATR
        if len(closes) >= 15:
            result["atr_14_pct"] = self._atr(highs, lows, closes, 14) / price * 100 if price > 0 else 0.0

        # Volume ratio
        if len(volumes) >= 20:
            avg_vol = float(volumes[-20:].mean())
            result["volume_ratio"] = float(volumes[-1]) / avg_vol if avg_vol > 0 else 0.0

        return result

    # ------------------------------------------------------------------
    # Static indicator functions
    # ------------------------------------------------------------------

    @staticmethod
    def _ema(data: np.ndarray, period: int) -> float:
        if len(data) < period:
            return float(data[-1])
        alpha = 2.0 / (period + 1)
        ema = float(data[0])
        for val in data[1:]:
            ema = alpha * float(val) + (1 - alpha) * ema
        return ema

    @staticmethod
    def _rsi(closes: np.ndarray, period: int = 14) -> float:
        deltas = np.diff(closes)
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)
        if len(gains) < period:
            return 50.0  # not enough data
        # Wilder's smoothing: simple average for first period, then exponential
        avg_gain = float(np.mean(gains[:period]))
        avg_loss = float(np.mean(losses[:period]))
        for i in range(period, len(gains)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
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
        fast_ema = IndicatorEngine._ema(closes, fast)
        slow_ema = IndicatorEngine._ema(closes, slow)
        macd_line = fast_ema - slow_ema
        # Approximate signal line from last `signal` closes
        if len(closes) >= slow + signal:
            macd_vals = []
            for i in range(signal):
                idx = len(closes) - signal + i
                fe = IndicatorEngine._ema(closes[: idx + 1], fast)
                se = IndicatorEngine._ema(closes[: idx + 1], slow)
                macd_vals.append(fe - se)
            sig_val = IndicatorEngine._ema(np.array(macd_vals), signal)
        else:
            sig_val = macd_line
        return macd_line, sig_val, macd_line - sig_val

    @staticmethod
    def _atr(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int = 14,
    ) -> float:
        n = len(closes)
        if n < 2:
            return 0.0
        tr = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(
                np.abs(highs[1:] - closes[:-1]),
                np.abs(lows[1:] - closes[:-1]),
            ),
        )
        return float(tr[-period:].mean()) if len(tr) >= period else float(tr.mean())
