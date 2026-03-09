"""Enhanced feature engineering using pandas-ta (42 features).

Computes momentum, trend, volatility, volume, microstructure, and time
features from OHLCV DataFrames.  pandas-ta is imported lazily — if
unavailable, all indicators fall back to pure numpy implementations.

This is a Q-Logic module: zero infra imports (no asyncpg, redis, kafka).
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# NSE market hours (IST)
_MARKET_OPEN_HOUR = 9
_MARKET_OPEN_MINUTE = 15
_MARKET_CLOSE_HOUR = 15
_MARKET_CLOSE_MINUTE = 30
_MARKET_MINUTES = (_MARKET_CLOSE_HOUR * 60 + _MARKET_CLOSE_MINUTE) - (
    _MARKET_OPEN_HOUR * 60 + _MARKET_OPEN_MINUTE
)  # 375 minutes


class EnhancedFeatureEngineer:
    """42-feature pipeline from OHLCV data.

    Groups:
        - Momentum (8): RSI 14/7, Stoch K/D, Williams %R, CCI, MFI, ROC
        - Trend (8): EMA 9/21 ratio, SMA 50 ratio, ADX, +DI/-DI, Aroon osc, PSAR dir
        - Volatility (6): BB position/width, ATR %, NATR, KC position, Donchian position
        - Volume (6): OBV slope, VWAP ratio, AD slope, CMF, vol ratio, vol zscore
        - Microstructure (6): spread %, tick intensity, Amihud illiq, Kyle lambda,
          price impact, realized vol 20
        - Time (8): minute of day, hour sin/cos, day sin/cos, minutes since open,
          minutes to close, is_first_30min
    """

    # Ordered list of feature names (42 total)
    _FEATURE_NAMES: list[str] = [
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

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute all 42 features from an OHLCV DataFrame.

        Parameters
        ----------
        df : pd.DataFrame
            Must have columns: open, high, low, close, volume.
            Index should be a DatetimeIndex for time features;
            if not, time features will be set to 0.

        Returns
        -------
        pd.DataFrame
            DataFrame with 42 feature columns, same index as *df*.
            Rows with insufficient lookback will contain NaN for
            the affected features.  Caller is responsible for
            dropping or filling NaN rows.
        """
        if df.empty:
            return pd.DataFrame(columns=self._FEATURE_NAMES)

        result = pd.DataFrame(index=df.index)

        self._add_momentum(df, result)
        self._add_trend(df, result)
        self._add_volatility(df, result)
        self._add_volume(df, result)
        self._add_microstructure(df, result)
        self._add_time(df, result)

        return result

    @property
    def feature_names(self) -> list[str]:
        """Return the ordered list of feature names."""
        return list(self._FEATURE_NAMES)

    # ------------------------------------------------------------------
    # Momentum (8 features)
    # ------------------------------------------------------------------

    def _add_momentum(self, df: pd.DataFrame, result: pd.DataFrame) -> None:
        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        try:
            import pandas_ta as ta  # noqa: F811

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

        except (ImportError, Exception):
            result["rsi_14"] = self._rsi_numpy(close.values, 14)
            result["rsi_7"] = self._rsi_numpy(close.values, 7)
            result["stoch_k"] = self._stoch_numpy(
                high.values, low.values, close.values, 14,
            )
            result["stoch_d"] = (
                result["stoch_k"].rolling(3).mean()
            )
            result["willr_14"] = self._willr_numpy(
                high.values, low.values, close.values, 14,
            )
            result["cci_20"] = self._cci_numpy(
                high.values, low.values, close.values, 20,
            )
            result["mfi_14"] = self._mfi_numpy(
                high.values, low.values, close.values, volume.values, 14,
            )
            result["roc_10"] = close.pct_change(10) * 100.0

    # ------------------------------------------------------------------
    # Trend (8 features)
    # ------------------------------------------------------------------

    def _add_trend(self, df: pd.DataFrame, result: pd.DataFrame) -> None:
        close = df["close"]
        high = df["high"]
        low = df["low"]

        try:
            import pandas_ta as ta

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
                result["aroon_osc_25"] = aroon_df.iloc[:, 2] if aroon_df.shape[1] > 2 else aroon_df.iloc[:, 0] - aroon_df.iloc[:, 1]
            else:
                result["aroon_osc_25"] = np.nan

            psar_df = ta.psar(high, low, close)
            if psar_df is not None and not psar_df.empty:
                # PSAR long column (non-NaN when bullish)
                psar_long = psar_df.iloc[:, 0]
                result["psar_direction"] = np.where(psar_long.notna(), 1.0, -1.0)
            else:
                result["psar_direction"] = np.nan

        except (ImportError, Exception):
            ema9 = close.ewm(span=9, adjust=False).mean()
            ema21 = close.ewm(span=21, adjust=False).mean()
            sma50 = close.rolling(50).mean()

            result["ema_9_ratio"] = ema9 / close
            result["ema_21_ratio"] = ema21 / close
            result["sma_50_ratio"] = sma50 / close

            # ADX via numpy
            adx, pdi, mdi = self._adx_numpy(
                high.values, low.values, close.values, 14,
            )
            result["adx_14"] = adx
            result["plus_di_14"] = pdi
            result["minus_di_14"] = mdi

            # Aroon oscillator
            result["aroon_osc_25"] = self._aroon_osc_numpy(
                high.values, low.values, 25,
            )

            # PSAR direction (simplified: +1 if close > EMA21, else -1)
            result["psar_direction"] = np.where(close > ema21, 1.0, -1.0)

    # ------------------------------------------------------------------
    # Volatility (6 features)
    # ------------------------------------------------------------------

    def _add_volatility(self, df: pd.DataFrame, result: pd.DataFrame) -> None:
        close = df["close"]
        high = df["high"]
        low = df["low"]

        try:
            import pandas_ta as ta

            bb = ta.bbands(close, length=20, std=2.0)
            if bb is not None and not bb.empty:
                upper = bb.iloc[:, 2]
                lower = bb.iloc[:, 0]
                width = upper - lower
                result["bb_position"] = np.where(
                    width > 0, (close - lower) / width, 0.5,
                )
                result["bb_width"] = width / close
            else:
                result["bb_position"] = np.nan
                result["bb_width"] = np.nan

            atr = ta.atr(high, low, close, length=14)
            result["atr_14_pct"] = (atr / close) * 100.0

            natr = ta.natr(high, low, close, length=14)
            result["natr_14"] = natr

            kc = ta.kc(high, low, close, length=20)
            if kc is not None and not kc.empty:
                kc_upper = kc.iloc[:, 2]
                kc_lower = kc.iloc[:, 0]
                kc_width = kc_upper - kc_lower
                result["kc_position"] = np.where(
                    kc_width > 0, (close - kc_lower) / kc_width, 0.5,
                )
            else:
                result["kc_position"] = np.nan

            dc = ta.donchian(high, low, length=20)
            if dc is not None and not dc.empty:
                dc_upper = dc.iloc[:, 2] if dc.shape[1] > 2 else dc.iloc[:, 1]
                dc_lower = dc.iloc[:, 0]
                dc_width = dc_upper - dc_lower
                result["donchian_position"] = np.where(
                    dc_width > 0, (close - dc_lower) / dc_width, 0.5,
                )
            else:
                result["donchian_position"] = np.nan

        except (ImportError, Exception):
            sma20 = close.rolling(20).mean()
            std20 = close.rolling(20).std()
            upper = sma20 + 2.0 * std20
            lower = sma20 - 2.0 * std20
            width = upper - lower
            result["bb_position"] = np.where(
                width > 0, (close - lower) / width, 0.5,
            )
            result["bb_width"] = width / close

            atr_vals = self._atr_numpy(high.values, low.values, close.values, 14)
            result["atr_14_pct"] = (atr_vals / close.values) * 100.0
            result["natr_14"] = result["atr_14_pct"]  # NATR ≈ ATR%

            # Keltner channel position
            ema20 = close.ewm(span=20, adjust=False).mean()
            kc_upper = ema20 + 1.5 * atr_vals
            kc_lower = ema20 - 1.5 * atr_vals
            kc_width = kc_upper - kc_lower
            result["kc_position"] = np.where(
                kc_width > 0, (close.values - kc_lower) / kc_width, 0.5,
            )

            # Donchian position
            hh = high.rolling(20).max()
            ll = low.rolling(20).min()
            dc_width = hh - ll
            result["donchian_position"] = np.where(
                dc_width > 0, (close - ll) / dc_width, 0.5,
            )

    # ------------------------------------------------------------------
    # Volume (6 features)
    # ------------------------------------------------------------------

    def _add_volume(self, df: pd.DataFrame, result: pd.DataFrame) -> None:
        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        try:
            import pandas_ta as ta

            obv = ta.obv(close, volume)
            result["obv_slope_20"] = self._slope_series(obv, 20)

            result["vwap_ratio"] = close / ta.vwap(high, low, close, volume) if hasattr(ta, "vwap") else np.nan

            ad = ta.ad(high, low, close, volume)
            result["ad_slope_20"] = self._slope_series(ad, 20)

            cmf = ta.cmf(high, low, close, volume, length=20)
            result["cmf_20"] = cmf

        except (ImportError, Exception):
            # OBV
            obv = self._obv_numpy(close.values, volume.values)
            result["obv_slope_20"] = self._slope_series(
                pd.Series(obv, index=df.index), 20,
            )

            # VWAP ratio (rolling typical price * volume / cumulative volume)
            tp = (high + low + close) / 3.0
            cum_tpv = (tp * volume).cumsum()
            cum_vol = volume.cumsum()
            vwap = np.where(cum_vol > 0, cum_tpv / cum_vol, close)
            result["vwap_ratio"] = close / vwap

            # A/D line
            ad = self._ad_numpy(
                high.values, low.values, close.values, volume.values,
            )
            result["ad_slope_20"] = self._slope_series(
                pd.Series(ad, index=df.index), 20,
            )

            # CMF
            result["cmf_20"] = self._cmf_numpy(
                high.values, low.values, close.values, volume.values, 20,
            )

        # Volume ratio and z-score (always numpy)
        vol_sma = volume.rolling(20).mean()
        vol_std = volume.rolling(20).std()
        result["vol_ratio_20"] = np.where(vol_sma > 0, volume / vol_sma, np.nan)
        result["vol_zscore_20"] = np.where(
            vol_std > 0, (volume - vol_sma) / vol_std, 0.0,
        )

    # ------------------------------------------------------------------
    # Microstructure (6 features)
    # ------------------------------------------------------------------

    def _add_microstructure(self, df: pd.DataFrame, result: pd.DataFrame) -> None:
        close = df["close"].values.astype(np.float64)
        high = df["high"].values.astype(np.float64)
        low = df["low"].values.astype(np.float64)
        volume = df["volume"].values.astype(np.float64)
        n = len(close)

        # Spread % (high-low / mid)
        mid = (high + low) / 2.0
        spread = np.where(mid > 0, (high - low) / mid * 100.0, 0.0)
        result["spread_pct"] = spread

        # Tick intensity (volume / spread, normalized)
        result["tick_intensity"] = np.where(
            spread > 0, volume / (spread * 1000.0), 0.0,
        )

        # Amihud illiquidity (|return| / volume, rolling 20)
        returns = np.empty(n, dtype=np.float64)
        returns[0] = 0.0
        returns[1:] = np.abs(np.diff(close) / np.where(close[:-1] != 0, close[:-1], 1.0))
        vol_safe = np.where(volume > 0, volume, 1.0)
        amihud_raw = returns / vol_safe
        result["amihud_illiq"] = pd.Series(amihud_raw, index=df.index).rolling(20).mean()

        # Kyle lambda (price impact per unit volume, rolling regression)
        kyle = np.full(n, np.nan)
        price_changes = np.diff(close, prepend=close[0])
        for i in range(20, n):
            v_win = volume[i - 20 : i]
            p_win = price_changes[i - 20 : i]
            v_var = np.var(v_win)
            if v_var > 0:
                kyle[i] = np.cov(p_win, v_win)[0, 1] / v_var
        result["kyle_lambda"] = kyle

        # Price impact (absolute return * sign(volume change))
        vol_change = np.diff(volume, prepend=volume[0])
        sign_vol = np.sign(vol_change)
        result["price_impact"] = np.abs(price_changes) * sign_vol

        # Realized volatility (20-bar)
        log_returns = np.log(close / np.where(close != 0, np.roll(close, 1), 1.0))
        log_returns[0] = 0.0
        result["realized_vol_20"] = (
            pd.Series(log_returns, index=df.index).rolling(20).std()
            * np.sqrt(252)
        )

    # ------------------------------------------------------------------
    # Time (8 features)
    # ------------------------------------------------------------------

    def _add_time(self, df: pd.DataFrame, result: pd.DataFrame) -> None:
        n = len(df)

        if isinstance(df.index, pd.DatetimeIndex):
            idx = df.index
            minutes = idx.hour * 60 + idx.minute
            result["minute_of_day"] = minutes.values.astype(np.float64)

            hours_frac = idx.hour + idx.minute / 60.0
            result["hour_sin"] = np.sin(2 * math.pi * hours_frac / 24.0)
            result["hour_cos"] = np.cos(2 * math.pi * hours_frac / 24.0)

            day_frac = idx.dayofweek.astype(np.float64)
            result["day_sin"] = np.sin(2 * math.pi * day_frac / 5.0)
            result["day_cos"] = np.cos(2 * math.pi * day_frac / 5.0)

            market_open_min = _MARKET_OPEN_HOUR * 60 + _MARKET_OPEN_MINUTE
            market_close_min = _MARKET_CLOSE_HOUR * 60 + _MARKET_CLOSE_MINUTE
            mins_since_open = np.clip(
                minutes.values.astype(np.float64) - market_open_min, 0, _MARKET_MINUTES,
            )
            mins_to_close = np.clip(
                market_close_min - minutes.values.astype(np.float64), 0, _MARKET_MINUTES,
            )
            result["minutes_since_open"] = mins_since_open
            result["minutes_to_close"] = mins_to_close
            result["is_first_30min"] = np.where(mins_since_open <= 30, 1.0, 0.0)
        else:
            # No datetime index — fill with zeros
            for col in [
                "minute_of_day", "hour_sin", "hour_cos",
                "day_sin", "day_cos",
                "minutes_since_open", "minutes_to_close", "is_first_30min",
            ]:
                result[col] = np.zeros(n)

    # ------------------------------------------------------------------
    # Numpy fallback helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _rsi_numpy(closes: np.ndarray, period: int) -> np.ndarray:
        """RSI using Wilder's smoothing (numpy fallback)."""
        n = len(closes)
        out = np.full(n, np.nan)
        if n < period + 1:
            return out

        deltas = np.diff(closes)
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)

        avg_gain = np.mean(gains[:period])
        avg_loss = np.mean(losses[:period])

        if avg_loss == 0.0:
            out[period] = 100.0
        else:
            rs = avg_gain / avg_loss
            out[period] = 100.0 - 100.0 / (1.0 + rs)

        for i in range(period, len(deltas)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
            if avg_loss == 0.0:
                out[i + 1] = 100.0
            else:
                rs = avg_gain / avg_loss
                out[i + 1] = 100.0 - 100.0 / (1.0 + rs)
        return out

    @staticmethod
    def _stoch_numpy(
        high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int,
    ) -> np.ndarray:
        """Stochastic %K (numpy fallback)."""
        n = len(close)
        out = np.full(n, np.nan)
        for i in range(period - 1, n):
            hh = np.max(high[i - period + 1 : i + 1])
            ll = np.min(low[i - period + 1 : i + 1])
            rng = hh - ll
            if rng > 0:
                out[i] = (close[i] - ll) / rng * 100.0
            else:
                out[i] = 50.0
        return out

    @staticmethod
    def _willr_numpy(
        high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int,
    ) -> np.ndarray:
        """Williams %R (numpy fallback)."""
        n = len(close)
        out = np.full(n, np.nan)
        for i in range(period - 1, n):
            hh = np.max(high[i - period + 1 : i + 1])
            ll = np.min(low[i - period + 1 : i + 1])
            rng = hh - ll
            if rng > 0:
                out[i] = (hh - close[i]) / rng * -100.0
            else:
                out[i] = -50.0
        return out

    @staticmethod
    def _cci_numpy(
        high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int,
    ) -> np.ndarray:
        """CCI (numpy fallback)."""
        tp = (high + low + close) / 3.0
        n = len(tp)
        out = np.full(n, np.nan)
        for i in range(period - 1, n):
            window = tp[i - period + 1 : i + 1]
            mean_tp = np.mean(window)
            mad = np.mean(np.abs(window - mean_tp))
            if mad > 0:
                out[i] = (tp[i] - mean_tp) / (0.015 * mad)
            else:
                out[i] = 0.0
        return out

    @staticmethod
    def _mfi_numpy(
        high: np.ndarray,
        low: np.ndarray,
        close: np.ndarray,
        volume: np.ndarray,
        period: int,
    ) -> np.ndarray:
        """Money Flow Index (numpy fallback)."""
        tp = (high + low + close) / 3.0
        rmf = tp * volume
        n = len(tp)
        out = np.full(n, np.nan)
        if n < period + 1:
            return out
        for i in range(period, n):
            pos_flow = 0.0
            neg_flow = 0.0
            for j in range(i - period + 1, i + 1):
                if tp[j] > tp[j - 1]:
                    pos_flow += rmf[j]
                elif tp[j] < tp[j - 1]:
                    neg_flow += rmf[j]
            if neg_flow > 0:
                ratio = pos_flow / neg_flow
                out[i] = 100.0 - 100.0 / (1.0 + ratio)
            else:
                out[i] = 100.0
        return out

    @staticmethod
    def _atr_numpy(
        high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int,
    ) -> np.ndarray:
        """ATR using Wilder's smoothing (numpy fallback)."""
        n = len(close)
        out = np.full(n, np.nan)
        if n < period + 1:
            return out

        tr = np.empty(n, dtype=np.float64)
        tr[0] = high[0] - low[0]
        for i in range(1, n):
            hl = high[i] - low[i]
            hc = abs(high[i] - close[i - 1])
            lc = abs(low[i] - close[i - 1])
            tr[i] = max(hl, hc, lc)

        atr_val = np.mean(tr[1 : period + 1])
        out[period] = atr_val
        for i in range(period + 1, n):
            atr_val = (atr_val * (period - 1) + tr[i]) / period
            out[i] = atr_val
        return out

    @staticmethod
    def _adx_numpy(
        high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """ADX, +DI, -DI (numpy fallback)."""
        n = len(close)
        adx = np.full(n, np.nan)
        pdi = np.full(n, np.nan)
        mdi = np.full(n, np.nan)
        if n < 2 * period:
            return adx, pdi, mdi

        # True range
        tr = np.empty(n, dtype=np.float64)
        tr[0] = high[0] - low[0]
        plus_dm = np.zeros(n, dtype=np.float64)
        minus_dm = np.zeros(n, dtype=np.float64)
        for i in range(1, n):
            tr[i] = max(
                high[i] - low[i],
                abs(high[i] - close[i - 1]),
                abs(low[i] - close[i - 1]),
            )
            up = high[i] - high[i - 1]
            down = low[i - 1] - low[i]
            if up > down and up > 0:
                plus_dm[i] = up
            if down > up and down > 0:
                minus_dm[i] = down

        # Wilder smoothing
        atr_s = np.mean(tr[1 : period + 1])
        pdm_s = np.mean(plus_dm[1 : period + 1])
        mdm_s = np.mean(minus_dm[1 : period + 1])

        if atr_s > 0:
            pdi[period] = pdm_s / atr_s * 100.0
            mdi[period] = mdm_s / atr_s * 100.0
        dx_vals: list[float] = []
        di_sum = pdi[period] + mdi[period] if not np.isnan(pdi[period]) else 0.0
        if di_sum > 0:
            dx_vals.append(abs(pdi[period] - mdi[period]) / di_sum * 100.0)

        for i in range(period + 1, n):
            atr_s = (atr_s * (period - 1) + tr[i]) / period
            pdm_s = (pdm_s * (period - 1) + plus_dm[i]) / period
            mdm_s = (mdm_s * (period - 1) + minus_dm[i]) / period
            if atr_s > 0:
                pdi[i] = pdm_s / atr_s * 100.0
                mdi[i] = mdm_s / atr_s * 100.0
            else:
                pdi[i] = 0.0
                mdi[i] = 0.0
            di_sum = pdi[i] + mdi[i]
            if di_sum > 0:
                dx_vals.append(abs(pdi[i] - mdi[i]) / di_sum * 100.0)

            if len(dx_vals) >= period:
                if len(dx_vals) == period:
                    adx[i] = np.mean(dx_vals[-period:])
                else:
                    adx[i] = (adx[i - 1] * (period - 1) + dx_vals[-1]) / period

        return adx, pdi, mdi

    @staticmethod
    def _aroon_osc_numpy(
        high: np.ndarray, low: np.ndarray, period: int,
    ) -> np.ndarray:
        """Aroon oscillator (numpy fallback)."""
        n = len(high)
        out = np.full(n, np.nan)
        for i in range(period, n):
            window_high = high[i - period : i + 1]
            window_low = low[i - period : i + 1]
            days_since_high = period - np.argmax(window_high)
            days_since_low = period - np.argmin(window_low)
            aroon_up = days_since_high / period * 100.0
            aroon_down = days_since_low / period * 100.0
            out[i] = aroon_up - aroon_down
        return out

    @staticmethod
    def _obv_numpy(close: np.ndarray, volume: np.ndarray) -> np.ndarray:
        """On-Balance Volume (numpy fallback)."""
        n = len(close)
        obv = np.zeros(n, dtype=np.float64)
        for i in range(1, n):
            if close[i] > close[i - 1]:
                obv[i] = obv[i - 1] + volume[i]
            elif close[i] < close[i - 1]:
                obv[i] = obv[i - 1] - volume[i]
            else:
                obv[i] = obv[i - 1]
        return obv

    @staticmethod
    def _ad_numpy(
        high: np.ndarray, low: np.ndarray, close: np.ndarray, volume: np.ndarray,
    ) -> np.ndarray:
        """Accumulation/Distribution line (numpy fallback)."""
        n = len(close)
        ad = np.zeros(n, dtype=np.float64)
        for i in range(n):
            hl = high[i] - low[i]
            if hl > 0:
                clv = ((close[i] - low[i]) - (high[i] - close[i])) / hl
            else:
                clv = 0.0
            mfv = clv * volume[i]
            ad[i] = (ad[i - 1] if i > 0 else 0.0) + mfv
        return ad

    @staticmethod
    def _cmf_numpy(
        high: np.ndarray,
        low: np.ndarray,
        close: np.ndarray,
        volume: np.ndarray,
        period: int,
    ) -> np.ndarray:
        """Chaikin Money Flow (numpy fallback)."""
        n = len(close)
        out = np.full(n, np.nan)
        hl = high - low
        clv = np.where(hl > 0, ((close - low) - (high - close)) / hl, 0.0)
        mfv = clv * volume
        for i in range(period - 1, n):
            vol_sum = np.sum(volume[i - period + 1 : i + 1])
            if vol_sum > 0:
                out[i] = np.sum(mfv[i - period + 1 : i + 1]) / vol_sum
            else:
                out[i] = 0.0
        return out

    @staticmethod
    def _slope_series(series: pd.Series, period: int) -> pd.Series:
        """Linear regression slope over rolling window."""
        x = np.arange(period, dtype=np.float64)
        x_mean = x.mean()
        x_var = np.sum((x - x_mean) ** 2)

        def _slope(window: np.ndarray) -> float:
            if len(window) < period or np.any(np.isnan(window)):
                return np.nan
            y_mean = np.mean(window)
            return float(np.sum((x - x_mean) * (window - y_mean)) / x_var) if x_var > 0 else 0.0

        return series.rolling(period).apply(_slope, raw=True)
