"""Fill processing service — background task that processes fills from OMS.

Extracted from StrategyExecutionEngine._process_fills().
"""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from chetak_analytics_common.fill_math import realized_pnl as _realized_pnl
from chetak_config_common.clock import now_ms
from chetak_config_common.logging import get_logger
from chetak_config_common.tracing import trace_span

from ..models import OrderSide

if TYPE_CHECKING:
    from chetak_infra_common import RedisManager
    from chetak_strategies.regime import RegimeDetector

    from ..analytics.performance_tracker import PerformanceTracker
    from ..analytics.stat_validator import StrategyStatValidator
    from ..analytics.trade_journal import TradeJournal
    from ..communication.order_publisher import OrderPublisher
    from ..positions.position_manager import PositionManager
    from ..strategies.base import BaseStrategy

logger = get_logger(__name__)


class FillProcessingService:
    """Processes fills from the OMS fill queue.

    All dict parameters are references to the same objects owned by the engine.
    """

    MAX_RESTARTS = 5  # After this many consecutive crashes, halt supervisor

    def __init__(
        self,
        *,
        strategies: dict[str, BaseStrategy],
        position_managers: dict[str, PositionManager],
        performance_tracker: PerformanceTracker,
        trade_journal: TradeJournal,
        redis_manager: RedisManager,
        redis_session_db: int,
        regime_detector: RegimeDetector | None = None,
        stat_validator: StrategyStatValidator | None = None,
    ) -> None:
        self._strategies = strategies
        self._position_managers = position_managers
        self._performance_tracker = performance_tracker
        self._trade_journal = trade_journal
        self._redis_manager = redis_manager
        self._redis_session_db = redis_session_db
        self._regime_detector = regime_detector
        self._stat_validator = stat_validator
        self._order_publisher: OrderPublisher | None = None

    def set_order_publisher(self, publisher: OrderPublisher) -> None:
        """Late-bind the order publisher (created in engine.start())."""
        self._order_publisher = publisher

    async def run(self, shutdown_event: asyncio.Event) -> None:
        """Supervised fill processing — restarts on unexpected crash.

        If the inner loop exits due to an unhandled exception (not
        CancelledError), the supervisor restarts after a 1-second cooldown.
        Halts after ``MAX_RESTARTS`` consecutive crashes to avoid masking
        underlying bugs with infinite restart loops (C-07 fix).
        """
        if self._order_publisher is None:
            return

        restarts = 0
        while not shutdown_event.is_set():
            try:
                await self._fill_loop(shutdown_event)
                break  # Clean exit (shutdown or cancelled)
            except asyncio.CancelledError:
                break
            except Exception:
                restarts += 1
                if restarts >= self.MAX_RESTARTS:
                    logger.critical(
                        "Fill processing exceeded MAX_RESTARTS=%d — halting",
                        self.MAX_RESTARTS,
                    )
                    break
                logger.critical(
                    "Fill processing loop crashed (restart #%d/%d) — restarting in 1s",
                    restarts, self.MAX_RESTARTS,
                    exc_info=True,
                )
                try:
                    await asyncio.sleep(1.0)
                except asyncio.CancelledError:
                    break

    async def _fill_loop(self, shutdown_event: asyncio.Event) -> None:
        """Inner fill processing loop."""
        from ..analytics.performance_tracker import TradeRecord

        assert self._order_publisher is not None

        while not shutdown_event.is_set():
            try:
                fill = await asyncio.wait_for(
                    self._order_publisher.fill_queue.get(), timeout=1.0
                )
            except TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Fill queue read error — retrying")
                continue

            try:
                ts = now_ms()
                if fill.timestamp > ts + 5000:
                    logger.warning("Fill timestamp in future: %d (now=%d)", fill.timestamp, ts)
                elif fill.timestamp < ts - 60_000:
                    logger.warning("Stale fill timestamp: %d (%.1fs old)", fill.timestamp, (ts - fill.timestamp) / 1000)

                with trace_span("process_fill", {
                    "strategy_id": fill.strategy_id,
                    "symbol": fill.symbol,
                    "fill_price": float(fill.fill_price),
                }):
                    pm = self._position_managers.get(fill.strategy_id)
                    if pm:
                        pos_before = pm.get_position(fill.symbol)
                        had_position = pos_before is not None and pos_before.current_qty > 0
                        before_qty = pos_before.current_qty if pos_before else 0
                        before_side = pos_before.side if pos_before else None
                        entry_price = float(pos_before.avg_entry_price) if pos_before else 0.0

                        pm.on_fill(fill)

                        pos_after = pm.get_position(fill.symbol)
                        after_qty = pos_after.current_qty if pos_after else 0
                        position_closed = had_position and (
                            pos_after is None
                            or after_qty == 0
                            or pos_after.side != before_side
                        )
                        # Record PnL on full close, side flip, or partial reduction
                        position_partial = (
                            had_position
                            and not position_closed
                            and after_qty < before_qty
                        )
                        if (position_closed or position_partial) and entry_price > 0:
                            close_qty = before_qty - after_qty if not position_closed else before_qty
                            exit_price = float(fill.fill_price)
                            is_long = before_side == OrderSide.BUY
                            pnl = float(_realized_pnl(
                                pos_before.avg_entry_price, fill.fill_price,
                                close_qty, is_long,
                                fees=fill.fees,
                            ))
                            self._performance_tracker.record_trade(
                                TradeRecord(
                                    strategy_id=fill.strategy_id,
                                    symbol=fill.symbol,
                                    side=fill.side.value,
                                    entry_price=entry_price,
                                    exit_price=exit_price,
                                    quantity=close_qty,
                                    entry_time=0,
                                    exit_time=fill.timestamp,
                                    pnl=pnl,
                                    fees=float(fill.fees),
                                )
                            )

                            # Update paper capital tracker with realized P&L
                            if hasattr(self._order_publisher, "record_paper_pnl"):
                                self._order_publisher.record_paper_pnl(float(pnl))

                            # Persist trade completion to Redis Stream for DB writer
                            await self._persist_trade_log(
                                fill=fill,
                                entry_price=entry_price,
                                exit_price=exit_price,
                                quantity=close_qty,
                                pnl=pnl,
                            )

                            # Record regime outcome for adaptive penalty learning
                            try:
                                if self._regime_detector is not None:
                                    current_regime = self._regime_detector.get_regime(
                                        fill.symbol,
                                    )
                                    self._performance_tracker.record_regime_outcome(
                                        fill.strategy_id,
                                        current_regime,
                                        win=(pnl > 0),
                                    )
                            except Exception:
                                logger.debug(
                                    "Regime outcome recording failed",
                                    exc_info=True,
                                )

                            # Record stat validation outcome (chi-squared gate)
                            try:
                                if self._stat_validator is not None:
                                    direction = 1 if before_side == OrderSide.BUY else -1
                                    self._stat_validator.record_outcome(
                                        fill.strategy_id,
                                        signal_direction=direction,
                                        actual_return=pnl,
                                    )
                            except Exception:
                                logger.debug(
                                    "Stat validator outcome recording failed",
                                    exc_info=True,
                                )

                    self._trade_journal.record_fill_by_symbol(
                        strategy_id=fill.strategy_id,
                        symbol=fill.symbol,
                        fill_price=float(fill.fill_price),
                        quantity=fill.quantity,
                        fees=float(fill.fees),
                    )

                    # Incremental trade journal flush (Task 16)
                    if position_closed or position_partial:
                        try:
                            if hasattr(self._trade_journal, "flush_trade"):
                                await self._trade_journal.flush_trade(
                                    {"strategy_id": fill.strategy_id, "symbol": fill.symbol, "pnl": pnl},
                                    self._redis_manager,
                                    db=self._redis_session_db,
                                )
                        except Exception:
                            logger.debug("Trade journal flush failed", exc_info=True)

                    strategy = self._strategies.get(fill.strategy_id)
                    if strategy:
                        strategy.on_fill(fill)
            except Exception as e:
                logger.critical(
                    "FILL PROCESSING ERROR: order=%s strategy=%s — routing to DLQ",
                    getattr(fill, "order_id", "?"), getattr(fill, "strategy_id", "?"),
                    exc_info=True,
                )
                try:
                    r = await self._redis_manager.get(self._redis_session_db)
                    await r.xadd("engine:fill_dlq", {
                        "order_id": getattr(fill, "order_id", ""),
                        "strategy_id": getattr(fill, "strategy_id", ""),
                        "symbol": getattr(fill, "symbol", ""),
                        "fill_price": str(getattr(fill, "fill_price", "")),
                        "quantity": str(getattr(fill, "quantity", "")),
                        "timestamp": str(getattr(fill, "timestamp", "")),
                        "error": str(e),
                    }, maxlen=10000)
                except Exception:
                    logger.exception("Failed to write fill to DLQ — fill is lost")

    async def _persist_trade_log(
        self,
        *,
        fill,
        entry_price: float,
        exit_price: float,
        quantity: int,
        pnl: float,
    ) -> None:
        """Publish trade completion to Redis Stream for async DB persistence.

        Fire-and-forget — failure must NOT block the fill processing path.
        The worker drains ``trade_log:persist`` and writes to the trade_log table.
        """
        try:
            r = await self._redis_manager.get(self._redis_session_db)
            strategy = self._strategies.get(fill.strategy_id)
            strategy_name = getattr(strategy, "name", fill.strategy_id) if strategy else fill.strategy_id
            await r.xadd(
                "trade_log:persist",
                {
                    "order_id": fill.order_id,
                    "timestamp": str(fill.timestamp),
                    "symbol": fill.symbol,
                    "side": fill.side.value if hasattr(fill.side, "value") else str(fill.side),
                    "quantity": str(quantity),
                    "entry_price": str(entry_price),
                    "exit_price": str(exit_price),
                    "strategy_id": fill.strategy_id,
                    "strategy_name": strategy_name,
                    "fees": str(float(fill.fees)),
                    "pnl": str(pnl),
                    "fill_source": "PAPER",
                },
                maxlen=100_000,
                approximate=True,
            )
        except Exception:
            logger.warning("Trade log stream publish failed (non-blocking)", exc_info=True)
