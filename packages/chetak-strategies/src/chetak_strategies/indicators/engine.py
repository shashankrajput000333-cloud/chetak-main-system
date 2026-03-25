"""IndicatorEngine -- multi-timeframe technical indicator computation.

Maintains per-symbol, per-timeframe rolling OHLCV buffers and computes
indicators on candle close. Uses numpy for performance; TA-Lib optional.

Supported timeframes: 1m, 5m, 15m, 1h, 1d
Supported indicators:
  - SMA (20, 50, 200), EMA (9, 21)
  - RSI (14), MACD (12/26/9)
  - Bollinger Bands (20, 2)
  - ATR (14)
  - Volume MA (20), Volume Ratio
  - VWAP (intraday, resets daily)
  - ADX (14), Stochastic (14, 3, 3)
  - OBV (On Balance Volume)
  - CCI (20, Commodity Channel Index)
  - Ichimoku Cloud (tenkan, kijun, span A/B)
  - TRIX (14-period triple EMA rate of change)
  - Ultimate Oscillator (7/14/28 multi-timeframe momentum)
  - Mass Index (9-period double EMA range sum)
  - Keltner Channel Squeeze (BB inside KC detection)

All indicator values are stored in a flat dict keyed by
``<indicator>_<period>[_<timeframe>]`` (e.g. ``ema_9``, ``rsi_14_5m``).

Source: STRATEGY_ENGINE_ARCHITECTURE.md Section 10
"""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from chetak_models import NormalizedTick
from chetak_strategies.indicators.support_resistance import compute_support_resistance

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional numba acceleration (graceful fallback to pure-numpy)
# ---------------------------------------------------------------------------
try:
    from numba import njit

    _HAS_NUMBA = True
except ImportError:  # pragma: no cover
    _HAS_NUMBA = False


def _ema_numba(data: np.ndarray, period: int) -> float:  # type: ignore[type-arg]
    """Numba-accelerated EMA computation (scalar result)."""
    alpha = 2.0 / (period + 1)
    result = data[0]
    for i in range(1, len(data)):
        result = alpha * data[i] + (1.0 - alpha) * result
    return result  # type: ignore[return-value]


def _ema_array_numba(data: np.ndarray, period: int) -> np.ndarray:  # type: ignore[type-arg]
    """Numba-accelerated EMA computation (full array)."""
    alpha = 2.0 / (period + 1)
    out = np.empty_like(data)
    out[0] = data[0]
    for i in range(1, len(data)):
        out[i] = alpha * data[i] + (1.0 - alpha) * out[i - 1]
    return out


if _HAS_NUMBA:
    _ema_numba = njit(_ema_numba)  # type: ignore[assignment]
    _ema_array_numba = njit(_ema_array_numba)  # type: ignore[assignment]

# Maximum candles kept per symbol per timeframe (rolling window)
MAX_CANDLE_HISTORY = 500

# Supported timeframes in milliseconds
TIMEFRAME_MS: dict[str, int] = {
    "1m": 60_000,
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "1d": 86_400_000,
}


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
class TimeframeState:
    """Per-timeframe rolling state for a single symbol."""

    interval_ms: int
    candles: deque[Candle] = field(
        default_factory=lambda: deque(maxlen=MAX_CANDLE_HISTORY)
    )
    current_candle: Candle | None = None


@dataclass
class SymbolState:
    """Per-symbol rolling state across all timeframes."""

    timeframes: dict[str, TimeframeState] = field(default_factory=dict)
    last_price: float = 0.0
    tick_count: int = 0
    # VWAP state (resets daily)
    vwap_cum_pv: float = 0.0  # cumulative (price * volume)
    vwap_cum_vol: float = 0.0  # cumulative volume
    vwap_day: int = 0  # day number for reset detection
    # OBV state
    obv: float = 0.0
    prev_close: float = 0.0


class IndicatorEngine:
    """Compute multi-timeframe technical indicators from tick stream.

    Usage::

        engine = IndicatorEngine(timeframes=["1m", "5m", "15m"])
        indicators = engine.on_tick(tick)
        # indicators = {"ema_9": ..., "rsi_14_5m": ..., "vwap": ...}
    """

    def __init__(
        self,
        timeframes: list[str] | None = None,
        warmup_bars: int = 20,
    ) -> None:
        self._timeframes = timeframes or ["1m"]
        self._warmup_bars = warmup_bars
        self._states: dict[str, SymbolState] = {}
        # Validate timeframes
        for tf in self._timeframes:
            if tf not in TIMEFRAME_MS:
                raise ValueError(
                    f"Unsupported timeframe: {tf}. "
                    f"Available: {list(TIMEFRAME_MS.keys())}"
                )

    def on_tick(self, tick: NormalizedTick) -> dict[str, float]:
        """Process a tick. Returns combined indicators across all timeframes.

        Indicators only update on candle close for each timeframe.
        VWAP and OBV update on every tick.
        """
        state = self._states.get(tick.symbol)
        if state is None:
            state = SymbolState()
            for tf in self._timeframes:
                state.timeframes[tf] = TimeframeState(
                    interval_ms=TIMEFRAME_MS[tf]
                )
            self._states[tick.symbol] = state

        state.last_price = tick.price
        state.tick_count += 1

        # Update VWAP (resets daily)
        self._update_vwap(state, tick)

        # Update OBV
        self._update_obv(state, tick)

        # Update candles for each timeframe and compute indicators
        indicators: dict[str, float] = {}
        for tf_name, tf_state in state.timeframes.items():
            candle_closed = self._update_candle(tf_state, tick)
            if candle_closed and len(tf_state.candles) >= self._warmup_bars:
                tf_indicators = self._compute_indicators(
                    tf_state, state, tf_name
                )
                indicators.update(tf_indicators)

        # Always add tick-level indicators
        if state.vwap_cum_vol > 0:
            indicators["vwap"] = round(
                state.vwap_cum_pv / state.vwap_cum_vol, 2
            )
        indicators["obv"] = state.obv

        # Add regime detection if sufficient data
        regime = self.detect_regime(tick.symbol, self._timeframes[0])
        if regime["regime"] != "unknown":
            indicators["regime_adx"] = regime["adx"]
            indicators["regime_atr_pct"] = regime["atr_pct"]

        return indicators

    def detect_regime(
        self, symbol: str, timeframe: str = "1m"
    ) -> dict[str, str | float]:
        """Classify current market regime using ADX + ATR + volatility.

        Returns a dict with:
          - ``regime``: ``"trending"``, ``"ranging"``, or ``"volatile"``
          - ``adx``: current ADX value (trend strength)
          - ``atr_pct``: ATR as percentage of price (volatility)
          - ``trend_direction``: ``"bullish"``, ``"bearish"``, or ``"neutral"``

        ADX thresholds:
          - >25  → strong trend (trending)
          - <20  → weak trend (ranging)
          - 20-25 + high ATR% → volatile/transitional
        """
        state = self._states.get(symbol)
        if state is None:
            return {"regime": "unknown", "adx": 0.0, "atr_pct": 0.0, "trend_direction": "neutral"}

        tf_state = state.timeframes.get(timeframe)
        if tf_state is None or len(tf_state.candles) < 28:
            return {"regime": "unknown", "adx": 0.0, "atr_pct": 0.0, "trend_direction": "neutral"}

        closes = np.array([c.close for c in tf_state.candles], dtype=np.float64)
        highs = np.array([c.high for c in tf_state.candles], dtype=np.float64)
        lows = np.array([c.low for c in tf_state.candles], dtype=np.float64)

        adx = self._adx(highs, lows, closes, 14)
        atr = self._atr(highs, lows, closes, 14)
        price = closes[-1]
        atr_pct = (atr / price * 100) if price > 0 else 0.0

        # Trend direction via EMA crossover
        if len(closes) >= 21:
            ema_fast = self._ema(closes, 9)
            ema_slow = self._ema(closes, 21)
            if ema_fast > ema_slow * 1.001:
                direction = "bullish"
            elif ema_fast < ema_slow * 0.999:
                direction = "bearish"
            else:
                direction = "neutral"
        else:
            direction = "neutral"

        # Regime classification
        if adx > 25:
            regime = "trending"
        elif adx < 20:
            regime = "ranging"
        else:
            # Transitional zone: high volatility = volatile, else ranging
            regime = "volatile" if atr_pct > 1.5 else "ranging"

        return {
            "regime": regime,
            "adx": round(adx, 2),
            "atr_pct": round(atr_pct, 3),
            "trend_direction": direction,
        }

    def get_last_price(self, symbol: str) -> float:
        state = self._states.get(symbol)
        return state.last_price if state else 0.0

    def get_indicators(
        self, symbol: str, timeframe: str = "1m"
    ) -> dict[str, float]:
        """Compute indicators on demand for a symbol/timeframe."""
        state = self._states.get(symbol)
        if state is None:
            return {}
        tf_state = state.timeframes.get(timeframe)
        if tf_state is None or len(tf_state.candles) < 5:
            return {}
        indicators = self._compute_indicators(tf_state, state, timeframe)
        if state.vwap_cum_vol > 0:
            indicators["vwap"] = round(
                state.vwap_cum_pv / state.vwap_cum_vol, 2
            )
        indicators["obv"] = state.obv
        return indicators

    # -- VWAP ---------------------------------------------------------------

    @staticmethod
    def _update_vwap(state: SymbolState, tick: NormalizedTick) -> None:
        """Update intraday VWAP (resets at market open each day)."""
        day = tick.timestamp // 86_400_000
        if day != state.vwap_day:
            state.vwap_cum_pv = 0.0
            state.vwap_cum_vol = 0.0
            state.vwap_day = day
        state.vwap_cum_pv += tick.price * tick.volume
        state.vwap_cum_vol += tick.volume

    # -- OBV ----------------------------------------------------------------

    @staticmethod
    def _update_obv(state: SymbolState, tick: NormalizedTick) -> None:
        """Update On Balance Volume."""
        if state.prev_close > 0:
            if tick.price > state.prev_close:
                state.obv += tick.volume
            elif tick.price < state.prev_close:
                state.obv -= tick.volume
        state.prev_close = tick.price

    # -- Candle building ----------------------------------------------------

    @staticmethod
    def _update_candle(tf: TimeframeState, tick: NormalizedTick) -> bool:
        """Accumulate tick into current candle. Returns True on close."""
        ts = tick.timestamp
        interval = tf.interval_ms
        candle_start = (ts // interval) * interval

        if tf.current_candle is None:
            tf.current_candle = Candle(
                timestamp=candle_start,
                open=tick.price,
                high=tick.price,
                low=tick.price,
                close=tick.price,
                volume=tick.volume,
            )
            return False

        if candle_start > tf.current_candle.timestamp:
            tf.candles.append(tf.current_candle)
            tf.current_candle = Candle(
                timestamp=candle_start,
                open=tick.price,
                high=tick.price,
                low=tick.price,
                close=tick.price,
                volume=tick.volume,
            )
            return True

        c = tf.current_candle
        c.high = max(c.high, tick.price)
        c.low = min(c.low, tick.price)
        c.close = tick.price
        c.volume += tick.volume
        return False

    # -- Indicator computation ----------------------------------------------

    def _compute_indicators(
        self,
        tf: TimeframeState,
        sym_state: SymbolState,
        tf_name: str,
    ) -> dict[str, float]:
        """Compute all indicators for a given timeframe's candle history."""
        closes = np.array(
            [c.close for c in tf.candles], dtype=np.float64
        )
        highs = np.array(
            [c.high for c in tf.candles], dtype=np.float64
        )
        lows = np.array(
            [c.low for c in tf.candles], dtype=np.float64
        )
        volumes = np.array(
            [c.volume for c in tf.candles], dtype=np.float64
        )

        indicators: dict[str, float] = {}
        n = len(closes)
        suffix = "" if tf_name == "1m" else f"_{tf_name}"

        # -- SMA ------------------------------------------------------------
        for period in (20, 50, 200):
            if n >= period:
                indicators[f"sma_{period}{suffix}"] = float(
                    np.mean(closes[-period:])
                )

        # -- EMA ------------------------------------------------------------
        for period in (9, 21):
            if n >= period:
                indicators[f"ema_{period}{suffix}"] = float(
                    self._ema(closes, period)
                )

        # -- RSI ------------------------------------------------------------
        if n >= 15:
            indicators[f"rsi_14{suffix}"] = float(
                self._rsi(closes, 14)
            )

        # -- MACD -----------------------------------------------------------
        if n >= 26:
            macd_line, signal_line, histogram = self._macd(closes)
            indicators[f"macd{suffix}"] = float(macd_line)
            indicators[f"macd_signal{suffix}"] = float(signal_line)
            indicators[f"macd_histogram{suffix}"] = float(histogram)

        # -- Bollinger Bands ------------------------------------------------
        if n >= 20:
            mid = float(np.mean(closes[-20:]))
            std = float(np.std(closes[-20:]))
            indicators[f"bb_upper{suffix}"] = mid + 2 * std
            indicators[f"bb_middle{suffix}"] = mid
            indicators[f"bb_lower{suffix}"] = mid - 2 * std

        # -- ATR ------------------------------------------------------------
        if n >= 15:
            indicators[f"atr_14{suffix}"] = float(
                self._atr(highs, lows, closes, 14)
            )

        # -- Volume MA ------------------------------------------------------
        if n >= 20:
            vol_ma = float(np.mean(volumes[-20:]))
            indicators[f"volume_ma_20{suffix}"] = vol_ma
            if vol_ma > 0:
                indicators[f"volume_ratio{suffix}"] = float(
                    volumes[-1] / vol_ma
                )

        # -- ADX (Average Directional Index) --------------------------------
        if n >= 28:
            indicators[f"adx_14{suffix}"] = float(
                self._adx(highs, lows, closes, 14)
            )

        # -- Stochastic Oscillator ------------------------------------------
        if n >= 14:
            k, d = self._stochastic(highs, lows, closes, 14, 3)
            indicators[f"stoch_k{suffix}"] = float(k)
            indicators[f"stoch_d{suffix}"] = float(d)

        # -- CCI (Commodity Channel Index) ----------------------------------
        if n >= 20:
            indicators[f"cci_20{suffix}"] = float(
                self._cci(highs, lows, closes, 20)
            )

        # -- MA Slope Indicators (ATR-normalized) ----------------------------
        if n >= 24:
            atr_val = indicators.get(f"atr_14{suffix}", 0.0)
            sma_20_val = indicators.get(f"sma_20{suffix}")
            ema_9_val = indicators.get(f"ema_9{suffix}")

            # SMA_20 slope: change over last 5 bars, normalized by ATR
            if sma_20_val is not None and n >= 25:
                sma_current = float(np.mean(closes[-20:]))
                sma_5_ago = float(np.mean(closes[-25:-5]))
                if atr_val > 0:
                    indicators[f"sma_20_slope_5{suffix}"] = (sma_current - sma_5_ago) / (4 * atr_val)
                else:
                    indicators[f"sma_20_slope_5{suffix}"] = 0.0

            # EMA_9 slope: change over last 5 bars, normalized by ATR
            if ema_9_val is not None and n >= 14:
                ema_now = ema_9_val
                # Approximate EMA 5 bars ago from buffer
                older_closes = closes[-14:-5]
                if len(older_closes) >= 9:
                    ema_5_ago = float(_ema_numba(np.array(older_closes, dtype=np.float64), 9)) if _HAS_NUMBA else float(np.mean(older_closes[-9:]))
                    if atr_val > 0:
                        indicators[f"ema_9_slope_5{suffix}"] = (ema_now - ema_5_ago) / (4 * atr_val)
                    else:
                        indicators[f"ema_9_slope_5{suffix}"] = 0.0

        # -- Fibonacci Retracement Levels ------------------------------------
        if n >= 50:
            from chetak_strategies.indicators.fibonacci import compute_fibonacci_levels
            fib_levels = compute_fibonacci_levels(
                np.array(highs), np.array(lows), lookback=50
            )
            for key, val in fib_levels.items():
                indicators[f"{key}{suffix}"] = val

        # -- Ichimoku Cloud -------------------------------------------------
        # Tenkan-sen (9-period midpoint), Kijun-sen (26-period midpoint),
        # Senkou Span A ((tenkan+kijun)/2), Senkou Span B (52-period midpoint)
        if n >= 52:
            tenkan = (float(np.max(highs[-9:])) + float(np.min(lows[-9:]))) / 2.0
            kijun = (float(np.max(highs[-26:])) + float(np.min(lows[-26:]))) / 2.0
            senkou_a = (tenkan + kijun) / 2.0
            senkou_b = (float(np.max(highs[-52:])) + float(np.min(lows[-52:]))) / 2.0
            indicators[f"ichimoku_tenkan{suffix}"] = tenkan
            indicators[f"ichimoku_kijun{suffix}"] = kijun
            indicators[f"ichimoku_spanA{suffix}"] = senkou_a
            indicators[f"ichimoku_spanB{suffix}"] = senkou_b

        # -- TRIX (Triple EMA rate of change) -------------------------------
        # TRIX = 100 * (EMA3[-1] - EMA3[-2]) / EMA3[-2]
        # where EMA3 = EMA(EMA(EMA(close, 14), 14), 14)
        # Needs 3x14 = 42 bars for triple EMA to stabilize
        if n >= 42:
            ema1 = self._ema_array(closes, 14)
            ema2 = self._ema_array(ema1, 14)
            ema3 = self._ema_array(ema2, 14)
            if len(ema3) >= 2 and ema3[-2] != 0.0:
                indicators[f"trix_14{suffix}"] = (
                    100.0 * (float(ema3[-1]) - float(ema3[-2])) / float(ema3[-2])
                )
            else:
                indicators[f"trix_14{suffix}"] = 0.0

        # -- Ultimate Oscillator (7/14/28 multi-timeframe momentum) ---------
        # BP = Close - min(Low, PrevClose)
        # TR = max(High, PrevClose) - min(Low, PrevClose)
        # UO = 100 * (4*Avg7 + 2*Avg14 + Avg28) / 7
        if n >= 29:  # 28 periods + 1 for previous close
            bp = np.empty(n - 1, dtype=np.float64)
            tr_uo = np.empty(n - 1, dtype=np.float64)
            for i in range(1, n):
                prev_c = closes[i - 1]
                bp[i - 1] = closes[i] - min(lows[i], prev_c)
                tr_uo[i - 1] = max(highs[i], prev_c) - min(lows[i], prev_c)
            # Guard against zero true range
            tr_uo_safe = np.where(tr_uo == 0.0, 1e-10, tr_uo)
            sum_tr7 = float(np.sum(tr_uo_safe[-7:]))
            sum_tr14 = float(np.sum(tr_uo_safe[-14:]))
            sum_tr28 = float(np.sum(tr_uo_safe[-28:]))
            avg7 = float(np.sum(bp[-7:])) / sum_tr7
            avg14 = float(np.sum(bp[-14:])) / sum_tr14
            avg28 = float(np.sum(bp[-28:])) / sum_tr28
            indicators[f"ultosc{suffix}"] = (
                100.0 * (4.0 * avg7 + 2.0 * avg14 + avg28) / 7.0
            )

        # -- Mass Index (volatility reversal detector) ----------------------
        # Mass Index = sum of (EMA9(H-L) / EMA9(EMA9(H-L))) for last 25 bars
        # EMA9 needs 9 bars to seed, double EMA needs 9 more -> 18 + 25 = 43
        # but with rolling EMA from bar 0 we get usable values by bar 34
        if n >= 34:
            hl_range = highs - lows
            ema_hl = self._ema_array(hl_range, 9)
            ema_ema_hl = self._ema_array(ema_hl, 9)
            # Safe divide: replace zeros with 1e-10 before dividing
            safe_denom = np.where(ema_ema_hl != 0.0, ema_ema_hl, 1e-10)
            ratios = ema_hl / safe_denom
            # Where denominator was zero, force ratio to 1.0
            ratios = np.where(ema_ema_hl != 0.0, ratios, 1.0)
            indicators[f"mass_index{suffix}"] = float(np.sum(ratios[-25:]))

        # -- Keltner Channel Squeeze ----------------------------------------
        # Squeeze = BB inside KC (volatility compression, breakout imminent)
        # KC: EMA21 +/- 1.5*ATR14.  BB: SMA20 +/- 2*std
        # Squeeze = 1.0 if bb_upper < kc_upper AND bb_lower > kc_lower
        if n >= 21:
            ema_val = indicators.get(f"ema_21{suffix}", 0.0)
            if ema_val == 0.0:
                ema_val = indicators.get(f"sma_20{suffix}", 0.0)
            atr_kc = indicators.get(f"atr_14{suffix}", 0.0)
            bb_up = indicators.get(f"bb_upper{suffix}", 0.0)
            bb_lo = indicators.get(f"bb_lower{suffix}", 0.0)
            if ema_val > 0.0 and atr_kc > 0.0 and bb_up > 0.0:
                kc_upper = ema_val + 1.5 * atr_kc
                kc_lower = ema_val - 1.5 * atr_kc
                squeeze = 1.0 if bb_up < kc_upper and bb_lo > kc_lower else 0.0
                indicators[f"kc_squeeze{suffix}"] = squeeze

        # -- Support / Resistance Levels ------------------------------------
        if n >= 30:
            sr_result = compute_support_resistance(
                highs, lows, closes, volumes,
                current_price=float(closes[-1]),
            )
            for key, val in sr_result.items():
                indicators[f"{key}{suffix}"] = val

        return indicators

    # -- Pure-numpy indicator implementations --------------------------------

    @staticmethod
    def _ema(data: np.ndarray, period: int) -> float:
        """Exponential moving average (last value).

        Delegates to numba-jitted implementation when available for ~5-10x
        speedup on arrays > 100 elements.
        """
        if _HAS_NUMBA:
            return float(_ema_numba(data, period))
        alpha = 2.0 / (period + 1)
        ema = data[0]
        for val in data[1:]:
            ema = alpha * val + (1 - alpha) * ema
        return float(ema)

    @staticmethod
    def _ema_array(data: np.ndarray, period: int) -> np.ndarray:
        """Exponential moving average (full array).

        Delegates to numba-jitted implementation when available.
        """
        if _HAS_NUMBA:
            return _ema_array_numba(data, period)
        alpha = 2.0 / (period + 1)
        out = np.empty_like(data)
        out[0] = data[0]
        for i in range(1, len(data)):
            out[i] = alpha * data[i] + (1 - alpha) * out[i - 1]
        return out

    @staticmethod
    def _rsi(closes: np.ndarray, period: int = 14) -> float:
        """Relative Strength Index (last value) using Wilder's smoothing."""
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
        """MACD line, signal line, histogram (last values)."""
        alpha_f = 2.0 / (fast + 1)
        alpha_s = 2.0 / (slow + 1)

        fast_ema = np.empty_like(closes)
        slow_ema = np.empty_like(closes)
        fast_ema[0] = slow_ema[0] = closes[0]
        for i in range(1, len(closes)):
            fast_ema[i] = alpha_f * closes[i] + (1 - alpha_f) * fast_ema[i - 1]
            slow_ema[i] = alpha_s * closes[i] + (1 - alpha_s) * slow_ema[i - 1]

        macd_line = fast_ema - slow_ema
        alpha_sig = 2.0 / (signal + 1)
        signal_line = np.empty_like(macd_line)
        signal_line[0] = macd_line[0]
        for i in range(1, len(macd_line)):
            signal_line[i] = (
                alpha_sig * macd_line[i]
                + (1 - alpha_sig) * signal_line[i - 1]
            )

        histogram = macd_line - signal_line
        return (
            float(macd_line[-1]),
            float(signal_line[-1]),
            float(histogram[-1]),
        )

    @staticmethod
    def _atr(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int = 14,
    ) -> float:
        """Average True Range using Wilder's smoothing (last value).

        Uses SMA for the initial period, then exponential smoothing:
        ATR[i] = (ATR[i-1] * (period-1) + TR[i]) / period
        This matches TradingView/Bloomberg ATR and is less noisy than SMA.
        """
        tr = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(
                np.abs(highs[1:] - closes[:-1]),
                np.abs(lows[1:] - closes[:-1]),
            ),
        )
        if len(tr) < period:
            return float(np.mean(tr))
        # Wilder's smoothing: SMA seed, then exponential
        atr = float(np.mean(tr[:period]))
        for i in range(period, len(tr)):
            atr = (atr * (period - 1) + float(tr[i])) / period
        return atr

    @staticmethod
    def _adx(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int = 14,
    ) -> float:
        """Average Directional Index (last value).

        ADX measures trend strength regardless of direction.
        >25 indicates a strong trend, <20 indicates ranging.
        """
        # True Range
        tr = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(
                np.abs(highs[1:] - closes[:-1]),
                np.abs(lows[1:] - closes[:-1]),
            ),
        )

        # Directional Movement
        up_move = highs[1:] - highs[:-1]
        down_move = lows[:-1] - lows[1:]

        plus_dm = np.where(
            (up_move > down_move) & (up_move > 0), up_move, 0.0
        )
        minus_dm = np.where(
            (down_move > up_move) & (down_move > 0), down_move, 0.0
        )

        # Smoothed averages (Wilder's smoothing)
        atr_smooth = np.empty(len(tr))
        plus_dm_smooth = np.empty(len(plus_dm))
        minus_dm_smooth = np.empty(len(minus_dm))

        atr_smooth[0] = np.mean(tr[:period])
        plus_dm_smooth[0] = np.mean(plus_dm[:period])
        minus_dm_smooth[0] = np.mean(minus_dm[:period])

        for i in range(1, len(tr)):
            atr_smooth[i] = (
                atr_smooth[i - 1] * (period - 1) + tr[i]
            ) / period
            plus_dm_smooth[i] = (
                plus_dm_smooth[i - 1] * (period - 1) + plus_dm[i]
            ) / period
            minus_dm_smooth[i] = (
                minus_dm_smooth[i - 1] * (period - 1) + minus_dm[i]
            ) / period

        # +DI and -DI
        plus_di = 100 * plus_dm_smooth / np.maximum(atr_smooth, 1e-10)
        minus_di = 100 * minus_dm_smooth / np.maximum(atr_smooth, 1e-10)

        # DX
        dx = 100 * np.abs(plus_di - minus_di) / np.maximum(
            plus_di + minus_di, 1e-10
        )

        # ADX (smoothed DX)
        if len(dx) < period:
            return float(np.mean(dx))
        adx = np.empty(len(dx))
        adx[period - 1] = np.mean(dx[:period])
        for i in range(period, len(dx)):
            adx[i] = (adx[i - 1] * (period - 1) + dx[i]) / period
        return float(adx[-1])

    @staticmethod
    def _stochastic(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        k_period: int = 14,
        d_period: int = 3,
    ) -> tuple[float, float]:
        """Stochastic Oscillator (%K, %D).

        %K = (Close - Lowest Low) / (Highest High - Lowest Low) * 100
        %D = SMA(%K, d_period)

        Uses numpy sliding_window_view for O(n) vectorized rolling max/min
        instead of O(n*k) Python loop.
        """
        n = len(closes)

        if n >= k_period:
            # Vectorized path: rolling max/min via sliding windows
            h_windows = sliding_window_view(highs, k_period)
            l_windows = sliding_window_view(lows, k_period)
            h_max = np.max(h_windows, axis=1)
            l_min = np.min(l_windows, axis=1)

            # closes aligned to the last element of each window
            aligned_closes = closes[k_period - 1 :]
            range_vals = h_max - l_min

            k_full = np.where(
                range_vals > 0,
                (aligned_closes - l_min) / range_vals * 100,
                50.0,
            )

            # %K is the last value
            k_val = float(k_full[-1])

            # %D is SMA of last d_period %K values
            if len(k_full) >= d_period:
                d_val = float(np.mean(k_full[-d_period:]))
            else:
                d_val = k_val
        else:
            # Fallback for very short arrays (< k_period candles)
            h_high = float(np.max(highs))
            l_low = float(np.min(lows))
            range_val = h_high - l_low
            k_val = (
                (float(closes[-1]) - l_low) / range_val * 100
                if range_val > 0
                else 50.0
            )
            d_val = k_val

        return k_val, d_val

    def reset(self) -> None:
        """Clear all indicator buffers for a fresh trading day."""
        self._states.clear()

    @staticmethod
    def _cci(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int = 20,
    ) -> float:
        """Commodity Channel Index.

        CCI = (TP - SMA(TP)) / (0.015 * Mean Deviation)
        where TP = (High + Low + Close) / 3
        """
        tp = (highs + lows + closes) / 3.0
        tp_window = tp[-period:]
        sma = float(np.mean(tp_window))
        mean_dev = float(np.mean(np.abs(tp_window - sma)))
        if mean_dev == 0:
            return 0.0
        return float((tp_window[-1] - sma) / (0.015 * mean_dev))
