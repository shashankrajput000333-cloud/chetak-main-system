"""Backtesting engine -- event-driven historical replay with realistic fills.

Replays historical candle data through strategy.on_tick(), simulates order
execution with configurable slippage + Indian transaction cost model, and
computes a full suite of performance metrics.

Usage::

    engine = BacktestEngine(dsn="postgresql://...")
    result = await engine.run(BacktestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9, "slow_period": 21},
        symbols=["NSE:RELIANCE-EQ"],
        start_date="2025-01-01", end_date="2025-12-31",
        initial_capital=1_000_000, slippage_bps=5.0,
    ))
"""
from __future__ import annotations

import asyncio
import logging
import math
import time
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from chetak_config_common.clock import now_ms
from chetak_models.enums import SignalType
from chetak_strategies import STRATEGY_REGISTRY

from .data_loader import DataLoader, HistoricalCandle
from .performance import PerformanceCalculator
from .simulated_execution import SimulatedExecution
from .transaction_costs import IndianTransactionCostModel

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration and result data classes
# ---------------------------------------------------------------------------

@dataclass
class BacktestConfig:
    """Configuration for a backtest run."""

    strategy_name: str
    strategy_params: dict
    symbols: list[str] = field(default_factory=list)
    # Backward compat: single symbol shortcut
    symbol: str = ""
    start_date: str = ""
    end_date: str = ""
    initial_capital: float = 1_000_000.0
    # Slippage
    slippage_bps: float = 5.0
    volume_impact_bps: float = 0.0  # volume-impact model (0 = disabled)
    # Fees
    use_indian_cost_model: bool = True
    flat_commission_pct: float = 0.03  # fallback if Indian model disabled
    # Execution
    max_position_size: int = 500
    allow_short: bool = False

    def __post_init__(self) -> None:
        if self.symbol and not self.symbols:
            self.symbols = [self.symbol]


@dataclass
class Trade:
    """Single round-trip trade record."""

    entry_time: int  # epoch ms
    exit_time: int
    symbol: str
    side: str  # BUY or SELL
    quantity: int
    entry_price: float
    exit_price: float
    pnl: float
    gross_pnl: float
    commission: float
    slippage: float
    hold_bars: int = 0


@dataclass
class BacktestResult:
    """Full results from a backtest run."""

    config: BacktestConfig
    total_pnl: float = 0.0
    total_trades: int = 0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    calmar_ratio: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_duration_days: int = 0
    profit_factor: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    avg_hold_bars: float = 0.0
    total_commission: float = 0.0
    total_slippage: float = 0.0
    equity_curve: list[float] = field(default_factory=list)
    drawdown_curve: list[float] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)
    elapsed_ms: float = 0.0


# ---------------------------------------------------------------------------
# Internal position tracker
# ---------------------------------------------------------------------------

@dataclass
class _OpenPosition:
    symbol: str
    side: str
    quantity: int
    entry_price: float
    entry_time: int
    entry_bar: int


# ---------------------------------------------------------------------------
# Backtest Engine
# ---------------------------------------------------------------------------

class BacktestEngine:
    """Event-driven backtesting engine with realistic Indian market fills."""

    def __init__(self, dsn: str = "") -> None:
        self._dsn = dsn

    async def run(self, config: BacktestConfig) -> BacktestResult:
        """Execute a full backtest.

        Steps:
        1. Load historical candles from TimescaleDB
        2. Instantiate strategy from registry
        3. Replay candles as ticks through strategy.on_tick()
        4. On signal -> simulate fill with slippage + fees
        5. Track positions, equity curve
        6. Compute performance metrics
        """
        t0 = time.monotonic()
        logger.info(
            "Backtest starting: %s on %s (%s to %s, capital=%.0f)",
            config.strategy_name,
            config.symbols,
            config.start_date,
            config.end_date,
            config.initial_capital,
        )

        # ── 1. Load data (parallel across symbols) ────────────────────
        loader = DataLoader(dsn=self._dsn)
        await loader.connect()

        start_ts = int(datetime.fromisoformat(config.start_date).timestamp() * 1000) if config.start_date else 0
        end_ts = int(datetime.fromisoformat(config.end_date).timestamp() * 1000) if config.end_date else now_ms()

        candle_lists = await asyncio.gather(
            *[loader.load_candles(sym, start_ts, end_ts, "1m") for sym in config.symbols]
        )
        all_candles: list[HistoricalCandle] = []
        for candles in candle_lists:
            all_candles.extend(candles)
        await loader.close()

        # Sort by timestamp for event-driven replay
        all_candles.sort(key=lambda c: c.timestamp)
        logger.info("Loaded %d candles for replay", len(all_candles))

        if not all_candles:
            return BacktestResult(config=config, elapsed_ms=(time.monotonic() - t0) * 1000)

        # ── 2. Instantiate strategy ───────────────────────────────────
        strategy_cls = STRATEGY_REGISTRY.get(config.strategy_name)
        if strategy_cls is None:
            raise ValueError(f"Unknown strategy: {config.strategy_name}. Available: {list(STRATEGY_REGISTRY.keys())}")

        from chetak_models import StrategyConfig as SC
        strategy = strategy_cls()
        strat_config = SC(
            strategy_id=f"bt_{config.strategy_name}",
            name=config.strategy_name,
            strategy_type=config.strategy_name,
            symbols=config.symbols,
            params=config.strategy_params,
        )
        strategy.on_start(strat_config)

        # ── 3. Setup execution ────────────────────────────────────────
        sim_exec = SimulatedExecution(
            slippage_bps=config.slippage_bps,
            fee_pct=config.flat_commission_pct if not config.use_indian_cost_model else 0.0,
        )
        cost_model = IndianTransactionCostModel() if config.use_indian_cost_model else None

        # ── 4. Replay loop ────────────────────────────────────────────
        # Equity curve: ~8 bytes per entry. 1M candles ≈ 8MB -- acceptable
        # for backtest. For live paper trading, use deque(maxlen=50_000).
        capital = Decimal(str(config.initial_capital))
        equity_curve: list[float] = [float(capital)]
        open_positions: dict[str, _OpenPosition] = {}
        trades: list[Trade] = []
        total_commission = Decimal("0")
        total_slippage = Decimal("0")

        from chetak_models import NormalizedTick

        for bar_idx, candle in enumerate(all_candles):
            tick = NormalizedTick(
                symbol=candle.symbol,
                price=candle.close,
                volume=candle.volume,
                timestamp=candle.timestamp,
                bid=candle.low,
                ask=candle.high,
            )

            signal = strategy.on_tick(tick)

            if signal is not None:
                sym = signal.symbol
                sig_type = signal.signal_type

                # ── Close existing opposite position ──────────────────
                if sym in open_positions:
                    pos = open_positions[sym]
                    should_close = (
                        (pos.side == "BUY" and sig_type == SignalType.SELL) or
                        (pos.side == "SELL" and sig_type == SignalType.BUY)
                    )
                    if should_close:
                        fill = sim_exec.execute(sym, "sell" if pos.side == "BUY" else "buy", pos.quantity, candle.close, candle.timestamp)
                        d_fill_price = Decimal(str(fill.fill_price))
                        d_entry_price = Decimal(str(pos.entry_price))
                        d_qty = Decimal(str(pos.quantity))
                        d_fees = (
                            Decimal(str(cost_model.calculate(fill.fill_price, pos.quantity, pos.side)))
                            if cost_model else Decimal(str(fill.fees))
                        )
                        d_direction = Decimal("1") if pos.side == "BUY" else Decimal("-1")
                        gross = (d_fill_price - d_entry_price) * d_qty * d_direction
                        net = gross - d_fees
                        capital += net
                        total_commission += d_fees
                        total_slippage += Decimal(str(fill.slippage)) * d_qty

                        trades.append(Trade(
                            entry_time=pos.entry_time, exit_time=candle.timestamp,
                            symbol=sym, side=pos.side, quantity=pos.quantity,
                            entry_price=pos.entry_price, exit_price=fill.fill_price,
                            pnl=float(round(net, 2)), gross_pnl=float(round(gross, 2)),
                            commission=float(round(d_fees, 2)), slippage=round(fill.slippage, 4),
                            hold_bars=bar_idx - pos.entry_bar,
                        ))
                        del open_positions[sym]

                # ── Open new position ─────────────────────────────────
                if sym not in open_positions:
                    side = "BUY" if sig_type == SignalType.BUY else "SELL"
                    if side == "SELL" and not config.allow_short:
                        pass  # skip short
                    else:
                        qty = min(config.max_position_size, int(float(capital) * 0.1 / max(candle.close, 1)))
                        if qty > 0:
                            fill = sim_exec.execute(sym, side.lower(), qty, candle.close, candle.timestamp)
                            d_entry_fee = Decimal(str(cost_model.calculate(fill.fill_price, qty, side))) if cost_model else Decimal(str(fill.fees))
                            capital -= d_entry_fee
                            total_commission += d_entry_fee

                            open_positions[sym] = _OpenPosition(
                                symbol=sym, side=side, quantity=qty,
                                entry_price=fill.fill_price,
                                entry_time=candle.timestamp, entry_bar=bar_idx,
                            )

            # Mark to market for equity curve (float for charting)
            mtm_value = capital
            for pos in open_positions.values():
                if pos.symbol == candle.symbol:
                    d_close = Decimal(str(candle.close))
                    d_entry = Decimal(str(pos.entry_price))
                    d_dir = Decimal("1") if pos.side == "BUY" else Decimal("-1")
                    unrealized = (d_close - d_entry) * Decimal(str(pos.quantity)) * d_dir
                    mtm_value += unrealized
            equity_curve.append(float(mtm_value))

        # ── Force close remaining positions ───────────────────────────
        last_candle = all_candles[-1] if all_candles else None
        for sym, pos in list(open_positions.items()):
            if last_candle:
                price = last_candle.close
                d_price = Decimal(str(price))
                d_entry = Decimal(str(pos.entry_price))
                d_qty = Decimal(str(pos.quantity))
                d_direction = Decimal("1") if pos.side == "BUY" else Decimal("-1")
                gross = (d_price - d_entry) * d_qty * d_direction
                d_fees = Decimal(str(cost_model.calculate(price, pos.quantity, pos.side))) if cost_model else d_price * d_qty * Decimal("0.0003")
                net = gross - d_fees
                capital += net
                total_commission += d_fees
                trades.append(Trade(
                    entry_time=pos.entry_time, exit_time=last_candle.timestamp,
                    symbol=sym, side=pos.side, quantity=pos.quantity,
                    entry_price=pos.entry_price, exit_price=price,
                    pnl=float(round(net, 2)), gross_pnl=float(round(gross, 2)),
                    commission=float(round(d_fees, 2)), slippage=0.0,
                    hold_bars=len(all_candles) - pos.entry_bar,
                ))
        equity_curve.append(float(capital))

        # ── 5. Compute metrics ────────────────────────────────────────
        trade_dicts = [{"pnl": t.pnl} for t in trades]
        perf = PerformanceCalculator.calculate(trade_dicts, equity_curve)

        # Sortino
        sortino = _compute_sortino(equity_curve)
        # Calmar
        calmar = _compute_calmar(equity_curve, perf.max_drawdown, config.start_date, config.end_date)
        # Drawdown duration
        dd_duration = _max_drawdown_duration(equity_curve)
        # Drawdown curve
        dd_curve = _drawdown_curve(equity_curve)

        elapsed = (time.monotonic() - t0) * 1000

        result = BacktestResult(
            config=config,
            total_pnl=float(round(capital - Decimal(str(config.initial_capital)), 2)),
            total_trades=len(trades),
            win_rate=perf.win_rate,
            sharpe_ratio=perf.sharpe_ratio,
            sortino_ratio=round(sortino, 3),
            calmar_ratio=round(calmar, 3),
            max_drawdown=perf.max_drawdown,
            max_drawdown_duration_days=dd_duration,
            profit_factor=perf.profit_factor,
            avg_win=perf.avg_win,
            avg_loss=perf.avg_loss,
            avg_hold_bars=round(sum(t.hold_bars for t in trades) / max(len(trades), 1), 1),
            total_commission=float(round(total_commission, 2)),
            total_slippage=float(round(total_slippage, 2)),
            equity_curve=equity_curve,
            drawdown_curve=dd_curve,
            trades=trades,
            elapsed_ms=round(elapsed, 1),
        )

        logger.info(
            "Backtest complete: %d trades, PnL=%.2f, Sharpe=%.3f, MaxDD=%.2f%%, elapsed=%.0fms",
            len(trades), result.total_pnl, result.sharpe_ratio, result.max_drawdown, elapsed,
        )
        return result


# ---------------------------------------------------------------------------
# Helper metric functions
# ---------------------------------------------------------------------------

def _compute_sortino(equity_curve: list[float], risk_free_rate: float = 0.06) -> float:
    if len(equity_curve) < 2:
        return 0.0
    returns = [(equity_curve[i] - equity_curve[i - 1]) / equity_curve[i - 1]
               for i in range(1, len(equity_curve)) if equity_curve[i - 1] != 0]
    if not returns:
        return 0.0
    daily_rf = risk_free_rate / 252
    downside = [max(0, daily_rf - r) ** 2 for r in returns]
    downside_std = math.sqrt(sum(downside) / len(downside))
    mean_ret = sum(returns) / len(returns)
    return (mean_ret - daily_rf) / downside_std * math.sqrt(252) if downside_std > 0 else 0.0


def _compute_calmar(equity_curve: list[float], max_dd_pct: float, start: str, end: str) -> float:
    if max_dd_pct == 0 or not start or not end:
        return 0.0
    try:
        years = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).days / 365.25
        if years <= 0 or len(equity_curve) < 2:
            return 0.0
        total_return = (equity_curve[-1] - equity_curve[0]) / equity_curve[0]
        annual_return = total_return / years
        return annual_return / (max_dd_pct / 100)
    except Exception:
        return 0.0


def _max_drawdown_duration(equity_curve: list[float]) -> int:
    if not equity_curve:
        return 0
    peak = equity_curve[0]
    max_duration = 0
    current_duration = 0
    for val in equity_curve:
        if val >= peak:
            peak = val
            current_duration = 0
        else:
            current_duration += 1
            max_duration = max(max_duration, current_duration)
    return max_duration


def _drawdown_curve(equity_curve: list[float]) -> list[float]:
    if not equity_curve:
        return []
    peak = equity_curve[0]
    dd = []
    for val in equity_curve:
        if val > peak:
            peak = val
        dd.append(round((peak - val) / peak * 100 if peak > 0 else 0, 2))
    return dd
