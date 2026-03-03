"""ML-enhanced backtesting module.

Trains a classifier on historical OHLCV features, generates prediction-based
signals, and runs a backtest using the existing BacktestEngine infrastructure.

Feature computation is self-contained (no cross-service imports) to keep
the simulation service independent of the worker service.

QCLAW: Q-Logic (pure math features) + Q-Adapter (DB reads via DataLoader).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..backtesting.engine import (
    BacktestConfig,
    BacktestResult,
    Trade,
)

__all__ = [
    "MLBacktestConfig",
    "MLBacktestResult",
    "run_ml_backtest",
]

# ---------------------------------------------------------------------------
# Config & result dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MLBacktestConfig:
    """Configuration for an ML-enhanced backtest."""

    strategy_name: str = "ml_signal"
    symbols: list[str] = field(default_factory=list)
    start_date: str = ""
    end_date: str = ""
    initial_capital: float = 1_000_000.0
    slippage_bps: float = 5.0
    model_type: str = "logistic"  # "logistic" or "xgboost"
    train_pct: float = 0.8


@dataclass
class MLBacktestResult:
    """Results from an ML-enhanced backtest."""

    # Core backtest metrics (flattened from BacktestResult)
    total_pnl: float = 0.0
    total_trades: int = 0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    profit_factor: float = 0.0
    equity_curve: list[float] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)
    elapsed_ms: float = 0.0
    # ML-specific
    model_accuracy: float = 0.0
    feature_importance: dict[str, float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Feature engineering (self-contained, no cross-service imports)
# ---------------------------------------------------------------------------

_FEATURE_NAMES = [
    "rsi_14",
    "ema_spread_pct",
    "atr_pct",
    "volume_ratio",
    "close_vs_high_pct",
    "close_vs_low_pct",
    "returns_1",
    "returns_5",
]

_WARMUP = 30  # bars to skip for indicator warmup


def _ema(arr: NDArray[np.floating], period: int) -> NDArray[np.floating]:
    """Exponential moving average (Wilder's smoothing)."""
    alpha = 1.0 / period
    out = np.empty_like(arr)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1 - alpha) * out[i - 1]
    return out


def _rsi(closes: NDArray[np.floating], period: int = 14) -> NDArray[np.floating]:
    """RSI using Wilder's smoothing."""
    n = len(closes)
    rsi = np.full(n, 50.0)
    if n < period + 1:
        return rsi
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            rsi[i + 1] = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi[i + 1] = 100.0 - 100.0 / (1.0 + rs)
    return rsi


def _atr(
    highs: NDArray[np.floating],
    lows: NDArray[np.floating],
    closes: NDArray[np.floating],
    period: int = 14,
) -> NDArray[np.floating]:
    """Average True Range."""
    n = len(closes)
    atr_out = np.zeros(n)
    if n < 2:
        return atr_out
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(
            np.abs(highs[1:] - closes[:-1]),
            np.abs(lows[1:] - closes[:-1]),
        ),
    )
    tr = np.concatenate([[highs[0] - lows[0]], tr])
    if n < period:
        return tr
    atr_out[period - 1] = np.mean(tr[:period])
    for i in range(period, n):
        atr_out[i] = (atr_out[i - 1] * (period - 1) + tr[i]) / period
    return atr_out


def _compute_ml_features(
    candles: list[dict[str, Any]],
) -> tuple[NDArray[np.floating], NDArray[np.int_]]:
    """Compute feature matrix and binary labels from OHLCV candles.

    Returns:
        (features, labels) where features is (N, F) and labels is (N,)
        with 1 = next-bar return > 0, 0 otherwise.
    """
    n = len(candles)
    if n == 0:
        return np.empty((0, len(_FEATURE_NAMES))), np.empty(0, dtype=np.int_)

    closes = np.array([c["close"] for c in candles], dtype=np.float64)
    highs = np.array([c["high"] for c in candles], dtype=np.float64)
    lows = np.array([c["low"] for c in candles], dtype=np.float64)
    volumes = np.array([c["volume"] for c in candles], dtype=np.float64)

    # Indicators
    rsi_14 = _rsi(closes, 14)
    ema_9 = _ema(closes, 9)
    ema_21 = _ema(closes, 21)
    ema_spread = (ema_9 - ema_21) / np.where(ema_21 == 0, 1.0, ema_21) * 100.0
    atr_14 = _atr(highs, lows, closes, 14)
    atr_pct = atr_14 / np.where(closes == 0, 1.0, closes) * 100.0

    # Volume ratio (current / 20-bar MA)
    vol_ma = np.convolve(volumes, np.ones(20) / 20, mode="full")[:n]
    vol_ratio = volumes / np.where(vol_ma == 0, 1.0, vol_ma)

    # Price position within bar range
    bar_range = highs - lows
    close_vs_high = (highs - closes) / np.where(bar_range == 0, 1.0, bar_range)
    close_vs_low = (closes - lows) / np.where(bar_range == 0, 1.0, bar_range)

    # Returns
    returns_1 = np.zeros(n)
    returns_1[1:] = (closes[1:] - closes[:-1]) / np.where(
        closes[:-1] == 0, 1.0, closes[:-1],
    ) * 100.0
    returns_5 = np.zeros(n)
    returns_5[5:] = (closes[5:] - closes[:-5]) / np.where(
        closes[:-5] == 0, 1.0, closes[:-5],
    ) * 100.0

    # Stack features
    feature_matrix = np.column_stack([
        rsi_14,
        ema_spread,
        atr_pct,
        vol_ratio,
        close_vs_high,
        close_vs_low,
        returns_1,
        returns_5,
    ])

    # Labels: next-bar return > 0
    labels = np.zeros(n, dtype=np.int_)
    labels[:-1] = (closes[1:] > closes[:-1]).astype(np.int_)

    # Trim warmup rows (indicators unreliable before _WARMUP bars)
    valid = slice(_WARMUP, n - 1)  # also drop last row (no future label)
    return feature_matrix[valid], labels[valid]


# ---------------------------------------------------------------------------
# Data loading (mockable in tests)
# ---------------------------------------------------------------------------


async def _load_candles(
    dsn: str, symbols: list[str], start_date: str, end_date: str,
) -> list[dict[str, Any]]:
    """Load OHLCV candles from TimescaleDB via DataLoader."""
    from ..backtesting.data_loader import DataLoader

    loader = DataLoader(dsn=dsn)
    all_candles: list[dict[str, Any]] = []
    for symbol in symbols:
        candles = await loader.load_ohlcv(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            timeframe="1m",
        )
        all_candles.extend(candles)
    return all_candles


# ---------------------------------------------------------------------------
# ML backtest runner
# ---------------------------------------------------------------------------


async def run_ml_backtest(
    config: MLBacktestConfig,
    dsn: str = "",
) -> MLBacktestResult:
    """Run an ML-enhanced backtest.

    1. Load OHLCV candles
    2. Compute features inline (RSI, EMA spread, ATR%, etc.)
    3. Train/test split by time
    4. Train classifier (LogisticRegression or XGBoost)
    5. Generate prediction-based signals
    6. Simulate fills and compute metrics

    Args:
        config: ML backtest configuration.
        dsn: TimescaleDB connection string.

    Returns:
        MLBacktestResult with backtest metrics + model accuracy + feature importance.
    """
    t0 = time.perf_counter()

    candles = await _load_candles(
        dsn, config.symbols, config.start_date, config.end_date,
    )

    if not candles:
        return MLBacktestResult(elapsed_ms=0.0)

    features, labels = _compute_ml_features(candles)
    if features.shape[0] < 20:
        return MLBacktestResult(
            elapsed_ms=(time.perf_counter() - t0) * 1000,
        )

    # Time-based train/test split
    split_idx = int(len(features) * config.train_pct)
    x_train, x_test = features[:split_idx], features[split_idx:]
    y_train, y_test = labels[:split_idx], labels[split_idx:]

    # Train model
    model, feature_importance = _train_model(
        config.model_type, x_train, y_train,
    )

    # Predict on test set
    predictions = model.predict(x_test)
    accuracy = float(np.mean(predictions == y_test))

    # Simulate trading from predictions
    test_candles = candles[_WARMUP + split_idx: _WARMUP + split_idx + len(x_test)]
    bt_result = _simulate_from_predictions(
        predictions, test_candles, config.initial_capital, config.slippage_bps,
    )

    elapsed = (time.perf_counter() - t0) * 1000

    return MLBacktestResult(
        total_pnl=bt_result.total_pnl,
        total_trades=bt_result.total_trades,
        win_rate=bt_result.win_rate,
        sharpe_ratio=bt_result.sharpe_ratio,
        sortino_ratio=bt_result.sortino_ratio,
        max_drawdown=bt_result.max_drawdown,
        profit_factor=bt_result.profit_factor,
        equity_curve=bt_result.equity_curve,
        trades=bt_result.trades,
        elapsed_ms=elapsed,
        model_accuracy=accuracy,
        feature_importance=feature_importance,
    )


def _train_model(
    model_type: str,
    x_train: NDArray[np.floating],
    y_train: NDArray[np.int_],
) -> tuple[Any, dict[str, float]]:
    """Train a classifier and extract feature importance.

    Returns:
        (fitted_model, feature_importance_dict)
    """
    if model_type == "xgboost":
        try:
            import xgboost as xgb
        except ImportError as exc:
            msg = "xgboost not installed — use model_type='logistic'"
            raise ImportError(msg) from exc
        clf = xgb.XGBClassifier(
            n_estimators=50,
            max_depth=4,
            learning_rate=0.1,
            use_label_encoder=False,
            eval_metric="logloss",
            verbosity=0,
        )
        clf.fit(x_train, y_train)
        importances = clf.feature_importances_
    else:
        # Default: pure-numpy logistic regression (no sklearn dependency)
        clf = _NumpyLogisticRegression(max_iter=500, lr=0.01)
        clf.fit(x_train, y_train)
        importances = np.abs(clf.coef_)

    # Build importance dict
    fi: dict[str, float] = {}
    for i, name in enumerate(_FEATURE_NAMES):
        if i < len(importances):
            fi[name] = float(importances[i])
    return clf, fi


class _NumpyLogisticRegression:
    """Pure-numpy logistic regression (no sklearn dependency).

    Uses gradient descent with standardized features internally.
    """

    __slots__ = ("max_iter", "lr", "coef_", "_mean", "_std", "_weights", "_bias")

    def __init__(self, max_iter: int = 500, lr: float = 0.01) -> None:
        self.max_iter = max_iter
        self.lr = lr
        self.coef_: NDArray[np.floating] = np.array([])
        self._mean: NDArray[np.floating] = np.array([])
        self._std: NDArray[np.floating] = np.array([])
        self._weights: NDArray[np.floating] = np.array([])
        self._bias: float = 0.0

    def fit(
        self, x: NDArray[np.floating], y: NDArray[np.int_],
    ) -> _NumpyLogisticRegression:
        """Fit via gradient descent on standardized features."""
        self._mean = np.mean(x, axis=0)
        self._std = np.std(x, axis=0)
        self._std[self._std == 0] = 1.0  # avoid div-by-zero
        xs = (x - self._mean) / self._std

        n, f = xs.shape
        w = np.zeros(f)
        b = 0.0

        for _ in range(self.max_iter):
            z = xs @ w + b
            # Numerically stable sigmoid
            h = 1.0 / (1.0 + np.exp(-np.clip(z, -250, 250)))
            err = h - y
            dw = (xs.T @ err) / n
            db = np.mean(err)
            w -= self.lr * dw
            b -= self.lr * db

        self._weights = w
        self._bias = b
        self.coef_ = np.abs(w)
        return self

    def predict(self, x: NDArray[np.floating]) -> NDArray[np.int_]:
        """Predict binary class labels."""
        xs = (x - self._mean) / self._std
        z = xs @ self._weights + self._bias
        h = 1.0 / (1.0 + np.exp(-np.clip(z, -250, 250)))
        return (h >= 0.5).astype(np.int_)


def _simulate_from_predictions(
    predictions: NDArray[np.int_],
    candles: list[dict[str, Any]],
    capital: float,
    slippage_bps: float,
) -> BacktestResult:
    """Walk through predictions and simulate fills.

    prediction=1 → BUY (or hold long), prediction=0 → SELL/flat.
    """
    equity = capital
    position = 0
    entry_price = 0.0
    entry_time = 0
    trades: list[Trade] = []
    equity_curve: list[float] = [capital]
    total_commission = 0.0
    total_slippage = 0.0

    n = min(len(predictions), len(candles))
    for i in range(n):
        c = candles[i]
        price = c["close"]
        ts = c.get("timestamp", 0)
        slip = price * slippage_bps / 10_000

        if predictions[i] == 1 and position == 0:
            # Open long
            qty = max(1, int(capital * 0.10 / price))
            fill = price + slip
            position = qty
            entry_price = fill
            entry_time = ts
            total_slippage += slip * qty
        elif predictions[i] == 0 and position > 0:
            # Close long
            fill = price - slip
            pnl = (fill - entry_price) * position
            commission = price * position * 0.0003  # ~3bps
            net_pnl = pnl - commission
            equity += net_pnl
            total_commission += commission
            total_slippage += slip * position
            trades.append(Trade(
                entry_time=entry_time,
                exit_time=ts,
                symbol=c.get("symbol", ""),
                side="BUY",
                quantity=position,
                entry_price=entry_price,
                exit_price=fill,
                pnl=net_pnl,
                gross_pnl=pnl,
                commission=commission,
                slippage=slip * position,
            ))
            position = 0

        # Mark-to-market
        if position > 0:
            mtm = capital + (price - entry_price) * position
            equity_curve.append(mtm)
        else:
            equity_curve.append(equity)

    # Force-close if still open
    if position > 0 and candles:
        last = candles[min(n - 1, len(candles) - 1)]
        fill = last["close"] - last["close"] * slippage_bps / 10_000
        pnl = (fill - entry_price) * position
        commission = last["close"] * position * 0.0003
        equity += pnl - commission
        trades.append(Trade(
            entry_time=entry_time,
            exit_time=last.get("timestamp", 0),
            symbol=last.get("symbol", ""),
            side="BUY",
            quantity=position,
            entry_price=entry_price,
            exit_price=fill,
            pnl=pnl - commission,
            gross_pnl=pnl,
            commission=commission,
            slippage=fill * slippage_bps / 10_000 * position,
        ))

    # Metrics
    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl <= 0]
    total_pnl = sum(t.pnl for t in trades)
    win_rate = len(wins) / len(trades) * 100 if trades else 0.0
    gross_wins = sum(t.pnl for t in wins)
    gross_losses = abs(sum(t.pnl for t in losses))
    profit_factor = gross_wins / gross_losses if gross_losses > 0 else 0.0

    # Sharpe from equity curve
    if len(equity_curve) > 1:
        returns = np.diff(equity_curve) / np.array(equity_curve[:-1])
        returns = returns[np.isfinite(returns)]
        sharpe = (
            float(np.mean(returns) / np.std(returns) * np.sqrt(252))
            if len(returns) > 1 and np.std(returns) > 0
            else 0.0
        )
        neg_returns = returns[returns < 0]
        sortino = (
            float(np.mean(returns) / np.std(neg_returns) * np.sqrt(252))
            if len(neg_returns) > 0 and np.std(neg_returns) > 0
            else 0.0
        )
    else:
        sharpe = 0.0
        sortino = 0.0

    # Max drawdown
    peak = capital
    max_dd = 0.0
    for val in equity_curve:
        if val > peak:
            peak = val
        dd = (peak - val) / peak if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

    config = BacktestConfig(
        strategy_name="ml_signal",
        strategy_params={},
        symbols=[candles[0]["symbol"]] if candles else [],
        initial_capital=capital,
        slippage_bps=slippage_bps,
    )
    return BacktestResult(
        config=config,
        total_pnl=total_pnl,
        total_trades=len(trades),
        win_rate=win_rate,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        max_drawdown=max_dd * 100,
        profit_factor=profit_factor,
        equity_curve=equity_curve,
        trades=trades,
        total_commission=total_commission,
        total_slippage=total_slippage,
    )
