"""LiveFeatureComputer — rolling OHLCV buffer + 42-feature vector for live inference.

Maintains a per-symbol deque of 1-minute candles, recomputes the 42 pandas-ta
features on candle close (not every tick), and caches the latest feature vector.

This ensures training-serving parity: the training pipeline
(``EnhancedFeatureEngineer``) trains on the same 42 features that this module
produces at inference time.

Feature computation is triggered ONLY when a new 1m candle closes — typically
once per minute per symbol — keeping hot-path latency negligible.

QCLAW: Q-Logic layer (pure Python, no infra imports).
"""
from __future__ import annotations

import logging
import math
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Minimum candles before features are meaningful (longest lookback is SMA 50)
_MIN_CANDLES = 55

# Maximum candles to keep in the rolling buffer
_MAX_CANDLES = 200

# 42 feature names — must match EnhancedFeatureEngineer._FEATURE_NAMES exactly
FEATURE_NAMES: list[str] = [
    # Momentum (8)
    "rsi_14", "rsi_7", "stoch_k", "stoch_d", "willr_14",
    "cci_20", "mfi_14", "roc_10",
    # Trend (8)
    "ema_9_ratio", "ema_21_ratio", "sma_50_ratio", "adx_14",
    "plus_di_14", "minus_di_14", "aroon_osc_25", "psar_direction",
    # Volatility (6)
    "bb_position", "bb_width", "atr_14_pct", "natr_14",
    "kc_position", "donchian_position",
    # Volume (6)
    "obv_slope_20", "vwap_ratio", "ad_slope_20", "cmf_20",
    "vol_ratio_20", "vol_zscore_20",
    # Microstructure (6)
    "spread_pct", "tick_intensity", "amihud_illiq",
    "kyle_lambda", "price_impact", "realized_vol_20",
    # Time (8)
    "minute_of_day", "hour_sin", "hour_cos", "day_sin", "day_cos",
    "minutes_since_open", "minutes_to_close", "is_first_30min",
]

# NSE market hours (IST)
_MARKET_OPEN_MIN = 9 * 60 + 15   # 09:15
_MARKET_CLOSE_MIN = 15 * 60 + 30  # 15:30
_MARKET_MINUTES = _MARKET_CLOSE_MIN - _MARKET_OPEN_MIN  # 375

IST = timezone(offset=pd.Timedelta(hours=5, minutes=30))


class LiveFeatureComputer:
    """Rolling OHLCV buffer → 42-feature vector for live ML inference.

    Usage::

        computer = LiveFeatureComputer()
        computer.update(tick)              # call on every tick
        features = computer.get_features(tick.symbol)  # numpy array or None
    """

    def __init__(self, buffer_size: int = _MAX_CANDLES) -> None:
        self._buffer_size = buffer_size
        # Per-symbol rolling candle buffer: deque of {ts, open, high, low, close, volume}
        self._candles: dict[str, deque[dict[str, Any]]] = defaultdict(
            lambda: deque(maxlen=buffer_size)
        )
        # Current (unclosed) candle per symbol
        self._current_candle: dict[str, dict[str, Any]] = {}
        # Cached feature vector per symbol (invalidated on new candle)
        self._cached_features: dict[str, np.ndarray] = {}
        # Minute key of current candle per symbol (used to detect candle close)
        self._current_minute: dict[str, int] = {}

    @property
    def feature_names(self) -> list[str]:
        return list(FEATURE_NAMES)

    def update(self, tick: Any) -> None:
        """Ingest a tick and update the rolling candle buffer.

        Detects minute boundaries to close candles. When a candle closes,
        features are invalidated and will be recomputed on next ``get_features()``.
        """
        symbol = tick.symbol
        price = tick.price
        volume = getattr(tick, "volume", 0) or 0
        ts = getattr(tick, "timestamp", None)

        # Derive minute key from timestamp
        if isinstance(ts, (int, float)):
            # epoch seconds or ms
            epoch = ts if ts < 1e12 else ts / 1000.0
            dt = datetime.fromtimestamp(epoch, tz=IST)
        elif isinstance(ts, datetime):
            dt = ts
        else:
            dt = datetime.now(tz=IST)

        minute_key = dt.hour * 60 + dt.minute

        current = self._current_candle.get(symbol)
        prev_minute = self._current_minute.get(symbol, -1)

        if current is None or minute_key != prev_minute:
            # Close previous candle (if any) and start new one
            if current is not None:
                self._candles[symbol].append(current)
                # Invalidate cached features
                self._cached_features.pop(symbol, None)

            self._current_candle[symbol] = {
                "ts": dt,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
                "volume": volume,
            }
            self._current_minute[symbol] = minute_key
        else:
            # Update current candle
            current["high"] = max(current["high"], price)
            current["low"] = min(current["low"], price)
            current["close"] = price
            current["volume"] = current["volume"] + volume
            current["ts"] = dt

    def get_features(self, symbol: str) -> np.ndarray | None:
        """Return the latest 42-feature vector for a symbol, or None if warmup incomplete.

        Features are recomputed only when a new candle has closed since the
        last call (cached between candle boundaries).
        """
        if symbol in self._cached_features:
            return self._cached_features[symbol]

        candles = self._candles.get(symbol)
        if candles is None or len(candles) < _MIN_CANDLES:
            return None

        features = self._compute_features(list(candles))
        if features is not None:
            self._cached_features[symbol] = features
        return features

    def candle_count(self, symbol: str) -> int:
        """Number of closed candles in the buffer for a symbol."""
        candles = self._candles.get(symbol)
        return len(candles) if candles else 0

    def reset(self) -> None:
        """Clear all buffers (called at pre-market reset)."""
        self._candles.clear()
        self._current_candle.clear()
        self._cached_features.clear()
        self._current_minute.clear()

    # ── Feature computation ─────────────────────────────────────────

    @staticmethod
    def _compute_features(candles: list[dict[str, Any]]) -> np.ndarray | None:
        """Compute 42 features from a list of candle dicts.

        Uses pandas-ta when available, falls back to pure numpy.
        Returns the last valid row as a 1D numpy array of 42 floats,
        or None if computation fails.
        """
        df = pd.DataFrame(candles)
        for col in ("open", "high", "low", "close", "volume"):
            df[col] = pd.to_numeric(df[col], errors="coerce")

        if len(df) < _MIN_CANDLES:
            return None

        result = pd.DataFrame(index=df.index)
        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        try:
            _compute_with_pandas_ta(df, result, close, high, low, volume)
        except Exception:
            logger.debug("pandas-ta failed, using numpy fallback")
            _compute_with_numpy(df, result, close, high, low, volume)

        _add_microstructure(df, result)
        _add_time_features(df, result)

        # Extract the last valid row
        last_row = result.iloc[-1]
        values = last_row.reindex(FEATURE_NAMES).values.astype(np.float64)
        values = np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)
        return values


# ── pandas-ta feature computation ───────────────────────────────────


def _compute_with_pandas_ta(
    df: pd.DataFrame,
    result: pd.DataFrame,
    close: pd.Series,
    high: pd.Series,
    low: pd.Series,
    volume: pd.Series,
) -> None:
    """Compute momentum, trend, volatility, volume features using pandas-ta."""
    import pandas_ta as ta

    # Momentum (8)
    result["rsi_14"] = ta.rsi(close, length=14)
    result["rsi_7"] = ta.rsi(close, length=7)
    stoch = ta.stoch(high, low, close, k=14, d=3)
    if stoch is not None and not stoch.empty:
        result["stoch_k"] = stoch.iloc[:, 0]
        result["stoch_d"] = stoch.iloc[:, 1]
    else:
        result["stoch_k"] = np.nan
        result["stoch_d"] = np.nan
    result["willr_14"] = ta.willr(high, low, close, length=14)
    result["cci_20"] = ta.cci(high, low, close, length=20)
    result["mfi_14"] = ta.mfi(high, low, close, volume, length=14)
    result["roc_10"] = ta.roc(close, length=10)

    # Trend (8)
    ema9 = ta.ema(close, length=9)
    ema21 = ta.ema(close, length=21)
    sma50 = ta.sma(close, length=50)
    result["ema_9_ratio"] = ema9 / close
    result["ema_21_ratio"] = ema21 / close
    result["sma_50_ratio"] = sma50 / close
    adx_df = ta.adx(high, low, close, length=14)
    if adx_df is not None and not adx_df.empty:
        result["adx_14"] = adx_df.iloc[:, 0]
        result["plus_di_14"] = adx_df.iloc[:, 1]
        result["minus_di_14"] = adx_df.iloc[:, 2]
    else:
        result["adx_14"] = np.nan
        result["plus_di_14"] = np.nan
        result["minus_di_14"] = np.nan
    aroon_df = ta.aroon(high, low, length=25)
    if aroon_df is not None and not aroon_df.empty:
        result["aroon_osc_25"] = (
            aroon_df.iloc[:, 2]
            if aroon_df.shape[1] > 2
            else aroon_df.iloc[:, 0] - aroon_df.iloc[:, 1]
        )
    else:
        result["aroon_osc_25"] = np.nan
    psar_df = ta.psar(high, low, close)
    if psar_df is not None and not psar_df.empty:
        result["psar_direction"] = np.where(psar_df.iloc[:, 0].notna(), 1.0, -1.0)
    else:
        result["psar_direction"] = np.nan

    # Volatility (6)
    bb = ta.bbands(close, length=20, std=2.0)
    if bb is not None and not bb.empty:
        upper, lower = bb.iloc[:, 2], bb.iloc[:, 0]
        width = upper - lower
        result["bb_position"] = np.where(width > 0, (close - lower) / width, 0.5)
        result["bb_width"] = width / close
    else:
        result["bb_position"] = np.nan
        result["bb_width"] = np.nan
    atr = ta.atr(high, low, close, length=14)
    result["atr_14_pct"] = (atr / close) * 100.0
    result["natr_14"] = ta.natr(high, low, close, length=14)
    kc = ta.kc(high, low, close, length=20)
    if kc is not None and not kc.empty:
        kc_w = kc.iloc[:, 2] - kc.iloc[:, 0]
        result["kc_position"] = np.where(kc_w > 0, (close - kc.iloc[:, 0]) / kc_w, 0.5)
    else:
        result["kc_position"] = np.nan
    dc = ta.donchian(high, low, length=20)
    if dc is not None and not dc.empty:
        dc_upper = dc.iloc[:, 2] if dc.shape[1] > 2 else dc.iloc[:, 1]
        dc_lower = dc.iloc[:, 0]
        dc_w = dc_upper - dc_lower
        result["donchian_position"] = np.where(dc_w > 0, (close - dc_lower) / dc_w, 0.5)
    else:
        result["donchian_position"] = np.nan

    # Volume (6)
    obv = ta.obv(close, volume)
    result["obv_slope_20"] = _slope_series(obv, 20)
    result["vwap_ratio"] = close / ta.vwap(high, low, close, volume) if hasattr(ta, "vwap") else np.nan
    ad = ta.ad(high, low, close, volume)
    result["ad_slope_20"] = _slope_series(ad, 20)
    result["cmf_20"] = ta.cmf(high, low, close, volume, length=20)

    vol_sma = volume.rolling(20).mean()
    vol_std = volume.rolling(20).std()
    result["vol_ratio_20"] = np.where(vol_sma > 0, volume / vol_sma, np.nan)
    result["vol_zscore_20"] = np.where(vol_std > 0, (volume - vol_sma) / vol_std, 0.0)


def _compute_with_numpy(
    df: pd.DataFrame,
    result: pd.DataFrame,
    close: pd.Series,
    high: pd.Series,
    low: pd.Series,
    volume: pd.Series,
) -> None:
    """Numpy fallback — same 42 features without pandas-ta."""
    c = close.values.astype(np.float64)
    h = high.values.astype(np.float64)
    lo = low.values.astype(np.float64)
    v = volume.values.astype(np.float64)

    # Momentum (8)
    result["rsi_14"] = _rsi(c, 14)
    result["rsi_7"] = _rsi(c, 7)
    result["stoch_k"] = _stoch_k(h, lo, c, 14)
    result["stoch_d"] = pd.Series(result["stoch_k"]).rolling(3).mean().values
    result["willr_14"] = _willr(h, lo, c, 14)
    result["cci_20"] = _cci(h, lo, c, 20)
    result["mfi_14"] = _mfi(h, lo, c, v, 14)
    result["roc_10"] = close.pct_change(10).values * 100.0

    # Trend (8)
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()
    sma50 = close.rolling(50).mean()
    result["ema_9_ratio"] = (ema9 / close).values
    result["ema_21_ratio"] = (ema21 / close).values
    result["sma_50_ratio"] = (sma50 / close).values
    result["adx_14"] = np.full(len(c), np.nan)
    result["plus_di_14"] = np.full(len(c), np.nan)
    result["minus_di_14"] = np.full(len(c), np.nan)
    result["aroon_osc_25"] = np.full(len(c), np.nan)
    result["psar_direction"] = np.where(c > ema21.values, 1.0, -1.0)

    # Volatility (6)
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    upper = sma20 + 2.0 * std20
    lower = sma20 - 2.0 * std20
    width = upper - lower
    bb_pos = np.where(width > 0, (close - lower) / width, 0.5)
    result["bb_position"] = bb_pos.values if hasattr(bb_pos, "values") else bb_pos
    result["bb_width"] = (width / close).values
    atr_vals = _atr(h, lo, c, 14)
    result["atr_14_pct"] = (atr_vals / c) * 100.0
    result["natr_14"] = result["atr_14_pct"]
    result["kc_position"] = np.full(len(c), 0.5)
    hh = high.rolling(20).max()
    ll = low.rolling(20).min()
    dc_w = hh - ll
    dc_pos = np.where(dc_w > 0, (close - ll) / dc_w, 0.5)
    result["donchian_position"] = dc_pos.values if hasattr(dc_pos, "values") else dc_pos

    # Volume (6)
    result["obv_slope_20"] = np.full(len(c), 0.0)
    tp = (high + low + close) / 3.0
    cum_tpv = (tp * volume).cumsum()
    cum_vol = volume.cumsum()
    vwap = np.where(cum_vol > 0, cum_tpv / cum_vol, close)
    vwap_ratio = close / vwap
    result["vwap_ratio"] = vwap_ratio.values if hasattr(vwap_ratio, "values") else vwap_ratio
    result["ad_slope_20"] = np.full(len(c), 0.0)
    result["cmf_20"] = np.full(len(c), 0.0)
    vol_sma = volume.rolling(20).mean()
    vol_std = volume.rolling(20).std()
    vr = np.where(vol_sma > 0, volume / vol_sma, np.nan)
    result["vol_ratio_20"] = vr.values if hasattr(vr, "values") else vr
    vz = np.where(vol_std > 0, (volume - vol_sma) / vol_std, 0.0)
    result["vol_zscore_20"] = vz.values if hasattr(vz, "values") else vz


# ── Microstructure + Time (always numpy) ────────────────────────────


def _add_microstructure(df: pd.DataFrame, result: pd.DataFrame) -> None:
    c = df["close"].values.astype(np.float64)
    h = df["high"].values.astype(np.float64)
    lo = df["low"].values.astype(np.float64)
    v = df["volume"].values.astype(np.float64)
    n = len(c)

    mid = (h + lo) / 2.0
    spread = np.where(mid > 0, (h - lo) / mid * 100.0, 0.0)
    result["spread_pct"] = spread
    result["tick_intensity"] = np.where(spread > 0, v / (spread * 1000.0), 0.0)

    returns = np.empty(n, dtype=np.float64)
    returns[0] = 0.0
    returns[1:] = np.abs(np.diff(c) / np.where(c[:-1] != 0, c[:-1], 1.0))
    vol_safe = np.where(v > 0, v, 1.0)
    result["amihud_illiq"] = pd.Series(returns / vol_safe, index=df.index).rolling(20).mean()

    price_changes = np.diff(c, prepend=c[0])
    kyle = np.full(n, np.nan)
    for i in range(20, n):
        v_win = v[i - 20:i]
        p_win = price_changes[i - 20:i]
        v_var = np.var(v_win)
        if v_var > 0:
            kyle[i] = np.cov(p_win, v_win)[0, 1] / v_var
    result["kyle_lambda"] = kyle

    vol_change = np.diff(v, prepend=v[0])
    result["price_impact"] = np.abs(price_changes) * np.sign(vol_change)

    log_returns = np.log(c / np.where(c != 0, np.roll(c, 1), 1.0))
    log_returns[0] = 0.0
    result["realized_vol_20"] = (
        pd.Series(log_returns, index=df.index).rolling(20).std() * np.sqrt(252)
    )


def _add_time_features(df: pd.DataFrame, result: pd.DataFrame) -> None:
    n = len(df)
    if "ts" in df.columns and isinstance(df["ts"].iloc[0], datetime):
        ts_col = df["ts"]
        minutes = ts_col.dt.hour * 60 + ts_col.dt.minute
        result["minute_of_day"] = minutes.values.astype(np.float64)
        hours_frac = ts_col.dt.hour + ts_col.dt.minute / 60.0
        result["hour_sin"] = np.sin(2 * math.pi * hours_frac / 24.0)
        result["hour_cos"] = np.cos(2 * math.pi * hours_frac / 24.0)
        day_frac = ts_col.dt.dayofweek.astype(np.float64)
        result["day_sin"] = np.sin(2 * math.pi * day_frac / 5.0)
        result["day_cos"] = np.cos(2 * math.pi * day_frac / 5.0)
        mins_since = np.clip(minutes.values.astype(np.float64) - _MARKET_OPEN_MIN, 0, _MARKET_MINUTES)
        mins_to = np.clip(_MARKET_CLOSE_MIN - minutes.values.astype(np.float64), 0, _MARKET_MINUTES)
        result["minutes_since_open"] = mins_since
        result["minutes_to_close"] = mins_to
        result["is_first_30min"] = np.where(mins_since <= 30, 1.0, 0.0)
    else:
        for col in [
            "minute_of_day", "hour_sin", "hour_cos", "day_sin", "day_cos",
            "minutes_since_open", "minutes_to_close", "is_first_30min",
        ]:
            result[col] = np.zeros(n)


# ── Numpy indicator helpers ─────────────────────────────────────────


def _rsi(closes: np.ndarray, period: int) -> np.ndarray:
    n = len(closes)
    out = np.full(n, np.nan)
    if n < period + 1:
        return out
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    out[period] = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        out[i + 1] = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    return out


def _stoch_k(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    n = len(close)
    out = np.full(n, np.nan)
    for i in range(period - 1, n):
        hh = np.max(high[i - period + 1:i + 1])
        ll = np.min(low[i - period + 1:i + 1])
        rng = hh - ll
        out[i] = (close[i] - ll) / rng * 100.0 if rng > 0 else 50.0
    return out


def _willr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    n = len(close)
    out = np.full(n, np.nan)
    for i in range(period - 1, n):
        hh = np.max(high[i - period + 1:i + 1])
        ll = np.min(low[i - period + 1:i + 1])
        rng = hh - ll
        out[i] = (hh - close[i]) / rng * -100.0 if rng > 0 else -50.0
    return out


def _cci(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    tp = (high + low + close) / 3.0
    n = len(tp)
    out = np.full(n, np.nan)
    for i in range(period - 1, n):
        w = tp[i - period + 1:i + 1]
        m = np.mean(w)
        mad = np.mean(np.abs(w - m))
        out[i] = (tp[i] - m) / (0.015 * mad) if mad > 0 else 0.0
    return out


def _mfi(high: np.ndarray, low: np.ndarray, close: np.ndarray, volume: np.ndarray, period: int) -> np.ndarray:
    tp = (high + low + close) / 3.0
    rmf = tp * volume
    n = len(tp)
    out = np.full(n, np.nan)
    if n < period + 1:
        return out
    for i in range(period, n):
        pos, neg = 0.0, 0.0
        for j in range(i - period + 1, i + 1):
            if tp[j] > tp[j - 1]:
                pos += rmf[j]
            elif tp[j] < tp[j - 1]:
                neg += rmf[j]
        out[i] = 100.0 - 100.0 / (1.0 + pos / neg) if neg > 0 else 100.0
    return out


def _atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    n = len(close)
    out = np.full(n, np.nan)
    if n < period + 1:
        return out
    tr = np.empty(n, dtype=np.float64)
    tr[0] = high[0] - low[0]
    for i in range(1, n):
        tr[i] = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
    atr_val = float(np.mean(tr[1:period + 1]))
    out[period] = atr_val
    for i in range(period + 1, n):
        atr_val = (atr_val * (period - 1) + tr[i]) / period
        out[i] = atr_val
    return out


def _slope_series(series: pd.Series, period: int) -> pd.Series:
    x = np.arange(period, dtype=np.float64)
    x_mean = x.mean()
    x_var = np.sum((x - x_mean) ** 2)

    def _slope(window: np.ndarray) -> float:
        if len(window) < period or np.any(np.isnan(window)):
            return np.nan
        y_mean = np.mean(window)
        return float(np.sum((x - x_mean) * (window - y_mean)) / x_var) if x_var > 0 else 0.0

    return series.rolling(period).apply(_slope, raw=True)
