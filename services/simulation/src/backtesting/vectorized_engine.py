"""Vectorized backtesting engine -- numpy-based fast historical replay.

Alternative to the event-driven BacktestEngine. Trades accuracy for speed
by computing indicators as full-array operations and generating signals
as boolean masks. Uses the same BacktestConfig/BacktestResult interface.

Usage::

    engine = VectorizedBacktestEngine(dsn="postgresql://...")
    result = await engine.run(BacktestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9, "slow_period": 21},
        symbols=["NSE:RELIANCE-EQ"],
        start_date="2025-01-01", end_date="2025-12-31",
    ))
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import Any

import numpy as np

from chetak_config_common.clock import now_ms

from .data_loader import DataLoader, HistoricalCandle
from .engine import (
    BacktestConfig,
    BacktestResult,
    Trade,
    _compute_calmar,
    _compute_sortino,
    _drawdown_curve,
    _max_drawdown_duration,
)
from .performance import PerformanceCalculator
from .transaction_costs import IndianTransactionCostModel

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Vectorized indicator functions (pure numpy, no loops)
# ---------------------------------------------------------------------------

_SUPPORTED_STRATEGIES = {"ema_crossover"}


def _ema(prices: np.ndarray, period: int) -> np.ndarray:
    """Compute EMA over a price array using numpy vectorized recursion."""
    alpha = 2.0 / (period + 1)
    ema = np.empty_like(prices)
    ema[0] = prices[0]
    for i in range(1, len(prices)):
        ema[i] = alpha * prices[i] + (1 - alpha) * ema[i - 1]
    return ema


def _rsi(prices: np.ndarray, period: int = 14) -> np.ndarray:
    """Compute RSI (Wilder's smoothing) over a price array."""
    deltas = np.diff(prices, prepend=prices[0])
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)

    avg_gain = np.empty_like(prices)
    avg_loss = np.empty_like(prices)
    avg_gain[:period] = np.nan
    avg_loss[:period] = np.nan

    if len(prices) <= period:
        return np.full_like(prices, 50.0)

    avg_gain[period] = np.mean(gains[1 : period + 1])
    avg_loss[period] = np.mean(losses[1 : period + 1])

    for i in range(period + 1, len(prices)):
        avg_gain[i] = (avg_gain[i - 1] * (period - 1) + gains[i]) / period
        avg_loss[i] = (avg_loss[i - 1] * (period - 1) + losses[i]) / period

    rs = np.where(avg_loss > 0, avg_gain / avg_loss, 100.0)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi[:period] = 50.0  # fill warmup with neutral
    return rsi


# ---------------------------------------------------------------------------
# Vectorized signal generators (return boolean masks)
# ---------------------------------------------------------------------------


def _ema_crossover_signals(
    closes: np.ndarray,
    fast_period: int = 9,
    slow_period: int = 21,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate buy/sell boolean masks for EMA crossover.

    Returns:
        (buy_mask, sell_mask) -- boolean arrays same length as closes.
    """
    fast_ema = _ema(closes, fast_period)
    slow_ema = _ema(closes, slow_period)

    fast_above = fast_ema > slow_ema

    # Crossover: transition from below to above (buy) or above to below (sell)
    prev_fast_above = np.roll(fast_above, 1)
    prev_fast_above[0] = fast_above[0]  # no signal on first bar

    buy_mask = fast_above & ~prev_fast_above
    sell_mask = ~fast_above & prev_fast_above

    # Suppress signals during warmup (need slow_period bars)
    warmup = max(fast_period, slow_period)
    buy_mask[:warmup] = False
    sell_mask[:warmup] = False

    return buy_mask, sell_mask


def _generate_signals(
    strategy_name: str,
    closes: np.ndarray,
    params: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray]:
    """Dispatch to the appropriate vectorized signal generator."""
    if strategy_name == "ema_crossover":
        return _ema_crossover_signals(
            closes,
            fast_period=params.get("fast_period", 9),
            slow_period=params.get("slow_period", 21),
        )
    raise ValueError(
        f"Unknown strategy: {strategy_name}. "
        f"Available (vectorized): {sorted(_SUPPORTED_STRATEGIES)}"
    )


# ---------------------------------------------------------------------------
# Vectorized fill simulation
# ---------------------------------------------------------------------------


def _simulate_fills(
    closes: np.ndarray,
    buy_mask: np.ndarray,
    sell_mask: np.ndarray,
    slippage_bps: float,
    initial_capital: float,
    max_position_size: int,
    allow_short: bool,
    cost_model: IndianTransactionCostModel | None,
    flat_fee_pct: float,
    timestamps: np.ndarray,
) -> tuple[list[Trade], np.ndarray, float, float]:
    """Simulate fills vectorized-style, walking through signals sequentially.

    Returns:
        (trades, equity_curve, total_commission, total_slippage)
    """
    n = len(closes)
    equity = np.empty(n + 1)
    equity[0] = initial_capital
    capital = initial_capital
    total_commission = 0.0
    total_slippage = 0.0
    trades: list[Trade] = []

    # Position state
    in_position = False
    position_side = ""
    position_qty = 0
    entry_price = 0.0
    entry_time = 0
    entry_bar = 0

    slip_factor = slippage_bps / 10_000

    for i in range(n):
        close = float(closes[i])
        ts = int(timestamps[i])

        # Check for exit signal first
        if in_position:
            should_exit = (
                (position_side == "BUY" and sell_mask[i])
                or (position_side == "SELL" and buy_mask[i])
            )
            if should_exit:
                # Exit fill: slippage adverse to position
                if position_side == "BUY":
                    exit_price = close * (1 - slip_factor)
                else:
                    exit_price = close * (1 + slip_factor)
                exit_price = round(exit_price, 2)

                direction = 1.0 if position_side == "BUY" else -1.0
                gross_pnl = (exit_price - entry_price) * position_qty * direction

                if cost_model:
                    exit_fee = cost_model.calculate(exit_price, position_qty, "SELL" if position_side == "BUY" else "BUY")
                else:
                    exit_fee = exit_price * position_qty * flat_fee_pct / 100

                net_pnl = gross_pnl - exit_fee
                capital += net_pnl
                total_commission += exit_fee
                slip_amt = abs(exit_price - close)
                total_slippage += slip_amt * position_qty

                trades.append(Trade(
                    entry_time=entry_time,
                    exit_time=ts,
                    symbol="",  # filled later per-symbol
                    side=position_side,
                    quantity=position_qty,
                    entry_price=entry_price,
                    exit_price=exit_price,
                    pnl=round(net_pnl, 2),
                    gross_pnl=round(gross_pnl, 2),
                    commission=round(exit_fee, 2),
                    slippage=round(slip_amt, 4),
                    hold_bars=i - entry_bar,
                ))
                in_position = False

        # Check for entry signal
        if not in_position:
            if buy_mask[i]:
                side = "BUY"
            elif sell_mask[i] and allow_short:
                side = "SELL"
            else:
                side = ""

            if side:
                # Entry fill: slippage adverse to entry direction
                if side == "BUY":
                    fill_price = close * (1 + slip_factor)
                else:
                    fill_price = close * (1 - slip_factor)
                fill_price = round(fill_price, 2)

                qty = min(
                    max_position_size,
                    int(capital * 0.1 / max(close, 1)),
                )
                if qty > 0:
                    if cost_model:
                        entry_fee = cost_model.calculate(fill_price, qty, side)
                    else:
                        entry_fee = fill_price * qty * flat_fee_pct / 100

                    capital -= entry_fee
                    total_commission += entry_fee

                    in_position = True
                    position_side = side
                    position_qty = qty
                    entry_price = fill_price
                    entry_time = ts
                    entry_bar = i

        # Mark-to-market equity
        if in_position:
            direction = 1.0 if position_side == "BUY" else -1.0
            unrealized = (close - entry_price) * position_qty * direction
            equity[i + 1] = capital + unrealized
        else:
            equity[i + 1] = capital

    # Force-close remaining position at last bar
    if in_position and n > 0:
        close = float(closes[-1])
        ts = int(timestamps[-1])
        direction = 1.0 if position_side == "BUY" else -1.0
        gross_pnl = (close - entry_price) * position_qty * direction
        if cost_model:
            exit_fee = cost_model.calculate(close, position_qty, "SELL" if position_side == "BUY" else "BUY")
        else:
            exit_fee = close * position_qty * flat_fee_pct / 100

        net_pnl = gross_pnl - exit_fee
        capital += net_pnl
        total_commission += exit_fee

        trades.append(Trade(
            entry_time=entry_time,
            exit_time=ts,
            symbol="",
            side=position_side,
            quantity=position_qty,
            entry_price=entry_price,
            exit_price=close,
            pnl=round(net_pnl, 2),
            gross_pnl=round(gross_pnl, 2),
            commission=round(exit_fee, 2),
            slippage=0.0,
            hold_bars=n - 1 - entry_bar,
        ))
        equity[-1] = capital

    return trades, equity[:n + 1], round(total_commission, 2), round(total_slippage, 2)


# ---------------------------------------------------------------------------
# VectorizedBacktestEngine
# ---------------------------------------------------------------------------


class VectorizedBacktestEngine:
    """Numpy-based vectorized backtester.

    Same input (BacktestConfig) and output (BacktestResult) as the
    event-driven BacktestEngine, but computes indicators and signals
    as full-array operations for significantly faster execution.

    Currently supports: ema_crossover.
    """

    def __init__(self, dsn: str = "") -> None:
        self._dsn = dsn

    async def _load_candles(
        self, symbols: list[str], start_ts: int, end_ts: int,
    ) -> list[HistoricalCandle]:
        """Load candles from TimescaleDB (parallel across symbols)."""
        loader = DataLoader(dsn=self._dsn)
        await loader.connect()
        candle_lists = await asyncio.gather(
            *[loader.load_candles(sym, start_ts, end_ts, "1m") for sym in symbols]
        )
        await loader.close()
        all_candles: list[HistoricalCandle] = []
        for cl in candle_lists:
            all_candles.extend(cl)
        all_candles.sort(key=lambda c: c.timestamp)
        return all_candles

    async def run(self, config: BacktestConfig) -> BacktestResult:
        """Execute a vectorized backtest."""
        t0 = time.monotonic()

        # Validate strategy name
        if config.strategy_name not in _SUPPORTED_STRATEGIES:
            raise ValueError(
                f"Unknown strategy: {config.strategy_name}. "
                f"Available (vectorized): {sorted(_SUPPORTED_STRATEGIES)}"
            )

        logger.info(
            "Vectorized backtest starting: %s on %s (%s to %s)",
            config.strategy_name, config.symbols,
            config.start_date, config.end_date,
        )

        # Load data
        start_ts = (
            int(datetime.fromisoformat(config.start_date).timestamp() * 1000)
            if config.start_date else 0
        )
        end_ts = (
            int(datetime.fromisoformat(config.end_date).timestamp() * 1000)
            if config.end_date else now_ms()
        )

        all_candles = await self._load_candles(config.symbols, start_ts, end_ts)

        if not all_candles:
            elapsed = (time.monotonic() - t0) * 1000
            return BacktestResult(config=config, elapsed_ms=round(elapsed, 1))

        # Process each symbol separately, then merge trades + equity
        all_trades: list[Trade] = []
        combined_equity: np.ndarray | None = None
        total_commission = 0.0
        total_slippage = 0.0

        cost_model = (
            IndianTransactionCostModel()
            if config.use_indian_cost_model else None
        )
        flat_fee_pct = config.flat_commission_pct

        # Group candles by symbol
        symbol_candles: dict[str, list[HistoricalCandle]] = {}
        for c in all_candles:
            symbol_candles.setdefault(c.symbol, []).append(c)

        # Capital split equally across symbols
        n_symbols = max(len(symbol_candles), 1)
        per_symbol_capital = config.initial_capital / n_symbols

        for sym, candles in symbol_candles.items():
            closes = np.array([c.close for c in candles], dtype=np.float64)
            timestamps = np.array([c.timestamp for c in candles], dtype=np.int64)

            # Generate signals as boolean masks
            buy_mask, sell_mask = _generate_signals(
                config.strategy_name, closes, config.strategy_params,
            )

            # Simulate fills
            trades, equity, comm, slip = _simulate_fills(
                closes=closes,
                buy_mask=buy_mask,
                sell_mask=sell_mask,
                slippage_bps=config.slippage_bps,
                initial_capital=per_symbol_capital,
                max_position_size=config.max_position_size,
                allow_short=config.allow_short,
                cost_model=cost_model,
                flat_fee_pct=flat_fee_pct,
                timestamps=timestamps,
            )

            # Tag trades with symbol
            for t in trades:
                t.symbol = sym

            all_trades.extend(trades)
            total_commission += comm
            total_slippage += slip

            # Merge equity curves (sum across symbols)
            if combined_equity is None:
                combined_equity = equity.copy()
            else:
                # Align lengths (pad shorter with last value)
                max_len = max(len(combined_equity), len(equity))
                if len(combined_equity) < max_len:
                    pad = np.full(max_len - len(combined_equity), combined_equity[-1])
                    combined_equity = np.concatenate([combined_equity, pad])
                if len(equity) < max_len:
                    pad = np.full(max_len - len(equity), equity[-1])
                    equity = np.concatenate([equity, pad])
                combined_equity = combined_equity + equity

        if combined_equity is None:
            elapsed = (time.monotonic() - t0) * 1000
            return BacktestResult(config=config, elapsed_ms=round(elapsed, 1))

        equity_list = combined_equity.tolist()

        # Compute metrics (reuse existing helpers)
        trade_dicts = [{"pnl": t.pnl} for t in all_trades]
        perf = PerformanceCalculator.calculate(trade_dicts, equity_list)
        sortino = _compute_sortino(equity_list)
        calmar = _compute_calmar(
            equity_list, perf.max_drawdown,
            config.start_date, config.end_date,
        )
        dd_duration = _max_drawdown_duration(equity_list)
        dd_curve = _drawdown_curve(equity_list)

        total_pnl = equity_list[-1] - config.initial_capital
        avg_hold = (
            round(sum(t.hold_bars for t in all_trades) / max(len(all_trades), 1), 1)
            if all_trades else 0.0
        )

        elapsed = (time.monotonic() - t0) * 1000

        result = BacktestResult(
            config=config,
            total_pnl=round(total_pnl, 2),
            total_trades=len(all_trades),
            win_rate=perf.win_rate,
            sharpe_ratio=perf.sharpe_ratio,
            sortino_ratio=round(sortino, 3),
            calmar_ratio=round(calmar, 3),
            max_drawdown=perf.max_drawdown,
            max_drawdown_duration_days=dd_duration,
            profit_factor=perf.profit_factor,
            avg_win=perf.avg_win,
            avg_loss=perf.avg_loss,
            avg_hold_bars=avg_hold,
            total_commission=total_commission,
            total_slippage=total_slippage,
            equity_curve=equity_list,
            drawdown_curve=dd_curve,
            trades=all_trades,
            elapsed_ms=round(elapsed, 1),
        )

        logger.info(
            "Vectorized backtest complete: %d trades, PnL=%.2f, "
            "Sharpe=%.3f, MaxDD=%.2f%%, elapsed=%.0fms",
            len(all_trades), result.total_pnl,
            result.sharpe_ratio, result.max_drawdown, elapsed,
        )
        return result
