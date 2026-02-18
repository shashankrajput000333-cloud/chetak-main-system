"""Paper trading engine -- simulated execution against live tick data.

Uses the same BaseStrategy interface as the live Strategy Engine.
Subscribes to live tick streams from Redis (Pod 2).
Orders go to SimulatedOMS with realistic latency, slippage, and costs.

Architecture:
  Redis ticks -> NormalizedTick -> Strategy.on_tick() -> Signal ->
  SimulatedOMS (slippage + latency) -> VirtualPortfolio -> P&L tracking
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from chetak_infra_common import RedisManager
from chetak_models import NormalizedTick
from chetak_models.enums import OrderSide, SignalType
from chetak_strategies import STRATEGY_REGISTRY

from .simulated_oms import SimulatedOMS, SimulatedOMSConfig

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Portfolio models
# ---------------------------------------------------------------------------

@dataclass
class VirtualPosition:
    """Simulated position in paper trading."""

    symbol: str
    side: str  # BUY or SELL
    quantity: int = 0
    avg_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    total_fees: float = 0.0
    entry_time: float = 0.0
    last_update: float = 0.0


@dataclass
class VirtualPortfolio:
    """Paper trading portfolio state with full P&L tracking."""

    initial_capital: float = 1_000_000.0
    available_capital: float = 1_000_000.0
    positions: dict[str, VirtualPosition] = field(default_factory=dict)
    total_pnl: float = 0.0
    total_fees: float = 0.0
    trade_count: int = 0
    peak_equity: float = 0.0
    max_drawdown_pct: float = 0.0
    equity_history: list[tuple[float, float]] = field(default_factory=list)  # (timestamp, equity)

    @property
    def equity(self) -> float:
        unrealized = sum(p.unrealized_pnl for p in self.positions.values())
        return self.available_capital + unrealized

    def open_position(self, symbol: str, side: str, quantity: int, price: float) -> None:
        """Open a new position (convenience method for testing)."""
        cost = price * quantity
        self.available_capital -= cost
        self.positions[symbol] = VirtualPosition(
            symbol=symbol,
            side=side.upper(),
            quantity=quantity,
            avg_price=price,
            entry_time=time.time(),
            last_update=time.time(),
        )

    def update_price(self, symbol: str, price: float) -> None:
        """Update unrealized P&L for a position at a new market price."""
        pos = self.positions.get(symbol)
        if pos is None:
            return
        if pos.side == "BUY" or pos.side == "buy":
            pos.unrealized_pnl = (price - pos.avg_price) * pos.quantity
        else:
            pos.unrealized_pnl = (pos.avg_price - price) * pos.quantity
        pos.last_update = time.time()

    def close_position(self, symbol: str, price: float) -> float:
        """Close a position at the given price. Returns realized P&L."""
        pos = self.positions.get(symbol)
        if pos is None:
            return 0.0
        if pos.side == "BUY" or pos.side == "buy":
            pnl = (price - pos.avg_price) * pos.quantity
        else:
            pnl = (pos.avg_price - price) * pos.quantity
        self.available_capital += price * pos.quantity + pnl
        self.total_pnl += pnl
        self.trade_count += 1
        del self.positions[symbol]
        return pnl

    def record_equity(self) -> None:
        eq = self.equity
        self.equity_history.append((time.time(), eq))
        if eq > self.peak_equity:
            self.peak_equity = eq
        if self.peak_equity > 0:
            dd = (self.peak_equity - eq) / self.peak_equity * 100
            self.max_drawdown_pct = max(self.max_drawdown_pct, dd)


@dataclass
class PaperTradingResult:
    """Summary of a paper trading session."""

    session_id: str
    start_time: float
    end_time: float
    initial_capital: float
    final_equity: float
    total_pnl: float
    total_fees: float
    trade_count: int
    max_drawdown_pct: float
    positions: dict[str, dict]
    equity_history: list[tuple[float, float]]


# ---------------------------------------------------------------------------
# Paper Trading Engine
# ---------------------------------------------------------------------------

class PaperTradingEngine:
    """Paper trading engine with simulated OMS.

    Identical strategy execution to live (Strategy Engine), but with:
    - SimulatedOMS instead of real broker routing
    - Virtual portfolio tracking
    - Realistic slippage, latency, and cost modeling
    """

    def __init__(
        self,
        session_id: str = "",
        initial_capital: float = 1_000_000.0,
        oms_config: SimulatedOMSConfig | None = None,
        redis_url: str = "redis://pulse:6379",
        redis_tick_db: int = 1,
        redis_manager: RedisManager | None = None,
    ) -> None:
        self._session_id = session_id or f"paper_{int(time.time())}"
        self._redis_url = redis_url
        self._redis_tick_db = redis_tick_db
        self._redis_manager = redis_manager or RedisManager(base_url=redis_url)
        self._oms = SimulatedOMS(oms_config)
        self.portfolio = VirtualPortfolio(
            initial_capital=initial_capital,
            available_capital=initial_capital,
            peak_equity=initial_capital,
        )
        self._strategies: dict[str, object] = {}  # strategy_id -> strategy instance
        self._running = False
        self._tick_count = 0
        self._signal_count = 0
        self._redis = None
        self._tasks: list[asyncio.Task] = []

    async def start(
        self,
        strategy_name: str,
        strategy_params: dict,
        symbols: list[str],
    ) -> None:
        """Start paper trading.

        1. Connect to Redis tick streams
        2. Instantiate strategy
        3. Start tick evaluation loop
        """
        logger.info(
            "Paper trading starting: session=%s, strategy=%s, symbols=%s, capital=%.0f",
            self._session_id,
            strategy_name,
            symbols,
            self.portfolio.initial_capital,
        )

        # ── Instantiate strategy ──────────────────────────────────────
        strategy_cls = STRATEGY_REGISTRY.get(strategy_name)
        if strategy_cls is None:
            raise ValueError(f"Unknown strategy: {strategy_name}")

        strategy = strategy_cls()
        from chetak_models import StrategyConfig as SC
        strat_config = SC(
            strategy_id=f"paper_{strategy_name}",
            name=strategy_name,
            strategy_type=strategy_name,
            symbols=symbols,
            params=strategy_params,
        )
        strategy.on_start(strat_config)
        self._strategies[strategy_name] = strategy

        # ── Connect to Redis ──────────────────────────────────────────
        try:
            self._redis = await self._redis_manager.get(self._redis_tick_db)
            logger.info("Connected to Redis for paper trading ticks (db=%d)", self._redis_tick_db)
        except Exception as exc:
            logger.warning("Redis connection failed, paper trading will wait for manual ticks: %s", exc)
            self._redis = None

        self._running = True

        # ── Subscribe to tick channels ────────────────────────────────
        if self._redis:
            for sym in symbols:
                task = asyncio.create_task(self._subscribe_ticks(sym, strategy))
                self._tasks.append(task)

        # ── Equity recording task ─────────────────────────────────────
        self._tasks.append(asyncio.create_task(self._equity_recorder()))

    async def _subscribe_ticks(self, symbol: str, strategy) -> None:
        """Subscribe to Redis pub/sub for a single symbol's ticks."""
        if not self._redis:
            return
        try:
            pubsub = self._redis.pubsub()
            await pubsub.subscribe(f"ticks:{symbol}")
            async for message in pubsub.listen():
                if not self._running:
                    break
                if message["type"] != "message":
                    continue
                try:
                    data = json.loads(message["data"])
                    tick = NormalizedTick(
                        symbol=data.get("symbol", symbol),
                        price=float(data.get("price", 0)),
                        volume=int(data.get("volume", 0)),
                        timestamp=int(data.get("timestamp", time.time() * 1000)),
                        bid=float(data.get("bid", 0)),
                        ask=float(data.get("ask", 0)),
                    )
                    await self._process_tick(tick, strategy)
                except Exception:
                    logger.exception("Error processing tick for %s", symbol)
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Redis subscription error for %s", symbol)

    async def _process_tick(self, tick: NormalizedTick, strategy) -> None:
        """Process a single tick through the strategy."""
        self._tick_count += 1

        # Update unrealized P&L for existing positions
        sym = tick.symbol
        if sym in self.portfolio.positions:
            pos = self.portfolio.positions[sym]
            if pos.quantity > 0:
                if pos.side == "BUY":
                    pos.unrealized_pnl = (tick.price - pos.avg_price) * pos.quantity
                else:
                    pos.unrealized_pnl = (pos.avg_price - tick.price) * pos.quantity
                pos.last_update = time.time()

        # Evaluate strategy
        signal = strategy.on_tick(tick)
        if signal is None:
            return

        self._signal_count += 1
        await self._execute_signal(signal, tick)

    async def _execute_signal(self, signal, tick: NormalizedTick) -> None:
        """Execute a strategy signal through the simulated OMS."""
        sym = signal.symbol
        sig_type = signal.signal_type

        # ── Close opposite position first ─────────────────────────────
        if sym in self.portfolio.positions:
            pos = self.portfolio.positions[sym]
            should_close = (
                (pos.side == "BUY" and sig_type == SignalType.SELL) or
                (pos.side == "SELL" and sig_type == SignalType.BUY)
            )
            if should_close and pos.quantity > 0:
                close_side = "SELL" if pos.side == "BUY" else "BUY"
                order = await self._oms.submit(
                    sym, close_side, pos.quantity, tick.price, self.portfolio.available_capital,
                )
                if order.status in ("filled", "partial"):
                    pnl = (order.fill_price - pos.avg_price) * order.filled_qty
                    if pos.side == "SELL":
                        pnl = -pnl
                    net_pnl = pnl - order.fees
                    self.portfolio.available_capital += (order.fill_price * order.filled_qty) + net_pnl
                    self.portfolio.total_pnl += net_pnl
                    self.portfolio.total_fees += order.fees
                    self.portfolio.trade_count += 1
                    pos.realized_pnl += net_pnl
                    pos.quantity -= order.filled_qty
                    if pos.quantity <= 0:
                        del self.portfolio.positions[sym]

        # ── Open new position ─────────────────────────────────────────
        if sym not in self.portfolio.positions:
            side = "BUY" if sig_type == SignalType.BUY else "SELL"
            qty = min(500, int(self.portfolio.available_capital * 0.1 / max(tick.price, 1)))
            if qty > 0:
                order = await self._oms.submit(
                    sym, side, qty, tick.price, self.portfolio.available_capital,
                )
                if order.status in ("filled", "partial"):
                    cost = order.fill_price * order.filled_qty
                    if side == "BUY":
                        self.portfolio.available_capital -= cost
                    self.portfolio.total_fees += order.fees
                    self.portfolio.available_capital -= order.fees
                    self.portfolio.positions[sym] = VirtualPosition(
                        symbol=sym,
                        side=side,
                        quantity=order.filled_qty,
                        avg_price=order.fill_price,
                        total_fees=order.fees,
                        entry_time=time.time(),
                        last_update=time.time(),
                    )

    async def _equity_recorder(self) -> None:
        """Periodically record portfolio equity for drawdown tracking."""
        try:
            while self._running:
                self.portfolio.record_equity()
                await asyncio.sleep(5.0)
        except asyncio.CancelledError:
            pass

    async def process_manual_tick(self, tick: NormalizedTick) -> None:
        """Process a tick manually (for testing without Redis)."""
        if not self._strategies:
            return
        strategy = list(self._strategies.values())[0]
        await self._process_tick(tick, strategy)

    async def stop(self) -> PaperTradingResult:
        """Stop paper trading and return results."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

        await self._redis_manager.close_all()
        self._redis = None

        self.portfolio.record_equity()

        result = PaperTradingResult(
            session_id=self._session_id,
            start_time=self.portfolio.equity_history[0][0] if self.portfolio.equity_history else 0,
            end_time=time.time(),
            initial_capital=self.portfolio.initial_capital,
            final_equity=self.portfolio.equity,
            total_pnl=round(self.portfolio.total_pnl, 2),
            total_fees=round(self.portfolio.total_fees, 2),
            trade_count=self.portfolio.trade_count,
            max_drawdown_pct=round(self.portfolio.max_drawdown_pct, 2),
            positions={
                sym: {
                    "side": p.side,
                    "quantity": p.quantity,
                    "avg_price": p.avg_price,
                    "unrealized_pnl": round(p.unrealized_pnl, 2),
                    "realized_pnl": round(p.realized_pnl, 2),
                }
                for sym, p in self.portfolio.positions.items()
            },
            equity_history=self.portfolio.equity_history,
        )

        logger.info(
            "Paper trading stopped: session=%s, trades=%d, PnL=%.2f, MaxDD=%.2f%%, ticks=%d, signals=%d",
            self._session_id,
            result.trade_count,
            result.total_pnl,
            result.max_drawdown_pct,
            self._tick_count,
            self._signal_count,
        )
        return result

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def tick_count(self) -> int:
        return self._tick_count

    def get_status(self) -> dict:
        """Get current paper trading status."""
        return {
            "session_id": self._session_id,
            "running": self._running,
            "equity": round(self.portfolio.equity, 2),
            "available_capital": round(self.portfolio.available_capital, 2),
            "total_pnl": round(self.portfolio.total_pnl, 2),
            "total_fees": round(self.portfolio.total_fees, 2),
            "trade_count": self.portfolio.trade_count,
            "open_positions": len(self.portfolio.positions),
            "max_drawdown_pct": round(self.portfolio.max_drawdown_pct, 2),
            "tick_count": self._tick_count,
            "signal_count": self._signal_count,
        }
