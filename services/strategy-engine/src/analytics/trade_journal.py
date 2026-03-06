"""Trade Journal -- records every signal->order->fill->exit cycle.

Tracks:
  * Entry/exit prices and timestamps
  * Holding time
  * Slippage (signal price vs fill price)
  * Per-trade metrics: R-multiple, MAE, MFE
  * Signal metadata for post-hoc analysis
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class JournalEntryState(str, Enum):
    """Trade lifecycle states."""
    SIGNAL = "signal"
    ORDER = "order"
    FILLED = "filled"
    CLOSED = "closed"
    CANCELLED = "cancelled"


@dataclass
class JournalEntry:
    """Complete record of a trade's lifecycle."""
    journal_id: str
    strategy_id: str
    symbol: str
    side: str
    state: JournalEntryState = JournalEntryState.SIGNAL

    # Signal phase
    signal_time: int = 0
    signal_price: float = 0.0
    signal_type: str = ""
    signal_confidence: float = 0.0
    signal_metadata: dict = field(default_factory=dict)

    # Order phase
    order_time: int = 0
    order_price: float = 0.0
    order_quantity: int = 0
    order_type: str = ""

    # Fill phase
    fill_time: int = 0
    fill_price: float = 0.0
    fill_quantity: int = 0
    fill_fees: float = 0.0

    # Exit phase
    exit_time: int = 0
    exit_price: float = 0.0
    exit_reason: str = ""

    # Mark-to-market tracking
    high_water_mark: float = 0.0  # Best unrealized P&L (MFE)
    low_water_mark: float = 0.0   # Worst unrealized P&L (MAE)
    stop_loss: float = 0.0

    @property
    def entry_slippage(self) -> float:
        """Slippage from signal price to fill price (bps)."""
        if self.signal_price <= 0 or self.fill_price <= 0:
            return 0.0
        return abs(self.fill_price - self.signal_price) / self.signal_price * 10_000

    @property
    def holding_time_sec(self) -> float:
        if self.fill_time <= 0 or self.exit_time <= 0:
            return 0.0
        return (self.exit_time - self.fill_time) / 1000.0

    @property
    def pnl(self) -> float:
        if self.fill_price <= 0 or self.exit_price <= 0:
            return 0.0
        if self.side == "BUY":
            return (self.exit_price - self.fill_price) * self.fill_quantity - self.fill_fees
        return (self.fill_price - self.exit_price) * self.fill_quantity - self.fill_fees

    @property
    def return_pct(self) -> float:
        if self.fill_price <= 0:
            return 0.0
        if self.side == "BUY":
            return ((self.exit_price - self.fill_price) / self.fill_price) * 100
        return ((self.fill_price - self.exit_price) / self.fill_price) * 100

    @property
    def r_multiple(self) -> float:
        """R-multiple: trade P&L / initial risk (stop distance)."""
        if self.stop_loss <= 0 or self.fill_price <= 0:
            return 0.0
        risk = abs(self.fill_price - self.stop_loss) * self.fill_quantity
        if risk <= 0:
            return 0.0
        return self.pnl / risk

    @property
    def mae(self) -> float:
        """Maximum Adverse Excursion (worst unrealized loss during trade)."""
        return self.low_water_mark

    @property
    def mfe(self) -> float:
        """Maximum Favorable Excursion (best unrealized gain during trade)."""
        return self.high_water_mark

    def to_dict(self) -> dict:
        return {
            "journal_id": self.journal_id,
            "strategy_id": self.strategy_id,
            "symbol": self.symbol,
            "side": self.side,
            "state": self.state.value,
            "signal_price": self.signal_price,
            "fill_price": self.fill_price,
            "exit_price": self.exit_price,
            "quantity": self.fill_quantity,
            "pnl": round(self.pnl, 2),
            "return_pct": round(self.return_pct, 2),
            "r_multiple": round(self.r_multiple, 2),
            "entry_slippage_bps": round(self.entry_slippage, 1),
            "holding_time_sec": round(self.holding_time_sec, 1),
            "mae": round(self.mae, 2),
            "mfe": round(self.mfe, 2),
            "exit_reason": self.exit_reason,
        }


class TradeJournal:
    """Records complete trade lifecycle for analysis.

    Usage::

        journal = TradeJournal()
        jid = journal.record_signal(strategy_id, symbol, signal)
        journal.record_fill(jid, fill)
        journal.update_mtm(jid, current_price)
        journal.record_exit(jid, exit_price, reason)
    """

    def __init__(self) -> None:
        self._entries: dict[str, JournalEntry] = {}
        self._completed: list[JournalEntry] = []
        self._counter: int = 0
        # Index: (strategy_id, symbol) -> active journal_id
        self._active_by_symbol: dict[tuple[str, str], str] = {}

    def record_signal(
        self,
        strategy_id: str,
        symbol: str,
        side: str,
        signal_price: float,
        signal_type: str = "",
        confidence: float = 0.0,
        metadata: dict | None = None,
    ) -> str:
        """Record a new signal. Returns journal_id."""
        self._counter += 1
        jid = f"j-{self._counter}-{int(time.time() * 1000)}"
        entry = JournalEntry(
            journal_id=jid,
            strategy_id=strategy_id,
            symbol=symbol,
            side=side,
            state=JournalEntryState.SIGNAL,
            signal_time=int(time.time() * 1000),
            signal_price=signal_price,
            signal_type=signal_type,
            signal_confidence=confidence,
            signal_metadata=metadata or {},
        )
        self._entries[jid] = entry
        self._active_by_symbol[(strategy_id, symbol)] = jid
        return jid

    def record_order(
        self, journal_id: str, price: float, quantity: int, order_type: str = "",
    ) -> None:
        """Record order submission."""
        entry = self._entries.get(journal_id)
        if entry is None:
            return
        entry.state = JournalEntryState.ORDER
        entry.order_time = int(time.time() * 1000)
        entry.order_price = price
        entry.order_quantity = quantity
        entry.order_type = order_type

    def record_fill(
        self,
        journal_id: str,
        fill_price: float,
        quantity: int,
        fees: float = 0.0,
        stop_loss: float = 0.0,
    ) -> None:
        """Record order fill."""
        entry = self._entries.get(journal_id)
        if entry is None:
            return
        entry.state = JournalEntryState.FILLED
        entry.fill_time = int(time.time() * 1000)
        entry.fill_price = fill_price
        entry.fill_quantity = quantity
        entry.fill_fees = fees
        entry.stop_loss = stop_loss

    def record_fill_by_symbol(
        self,
        strategy_id: str,
        symbol: str,
        fill_price: float,
        quantity: int,
        fees: float = 0.0,
    ) -> str | None:
        """Record fill by symbol lookup. Returns journal_id or None."""
        jid = self._active_by_symbol.get((strategy_id, symbol))
        if jid:
            self.record_fill(jid, fill_price, quantity, fees)
        return jid

    def update_mtm(self, journal_id: str, current_price: float) -> None:
        """Update mark-to-market for MAE/MFE tracking."""
        entry = self._entries.get(journal_id)
        if entry is None or entry.state != JournalEntryState.FILLED:
            return

        if entry.side == "BUY":
            unrealized = (current_price - entry.fill_price) * entry.fill_quantity
        else:
            unrealized = (entry.fill_price - current_price) * entry.fill_quantity

        if unrealized > entry.high_water_mark:
            entry.high_water_mark = unrealized
        if unrealized < entry.low_water_mark:
            entry.low_water_mark = unrealized

    def record_exit(
        self, journal_id: str, exit_price: float, reason: str = "",
    ) -> JournalEntry | None:
        """Record trade exit. Moves entry to completed list."""
        entry = self._entries.pop(journal_id, None)
        if entry is None:
            return None

        entry.state = JournalEntryState.CLOSED
        entry.exit_time = int(time.time() * 1000)
        entry.exit_price = exit_price
        entry.exit_reason = reason
        self._completed.append(entry)

        # Clean up index
        key = (entry.strategy_id, entry.symbol)
        if self._active_by_symbol.get(key) == journal_id:
            del self._active_by_symbol[key]

        logger.info(
            "[%s] Trade closed: %s %s pnl=%.2f R=%.2f reason=%s",
            entry.strategy_id,
            entry.symbol,
            entry.side,
            entry.pnl,
            entry.r_multiple,
            reason,
        )
        return entry

    def record_exit_by_symbol(
        self, strategy_id: str, symbol: str, exit_price: float, reason: str = "",
    ) -> JournalEntry | None:
        """Record exit by symbol lookup."""
        jid = self._active_by_symbol.get((strategy_id, symbol))
        if jid:
            return self.record_exit(jid, exit_price, reason)
        return None

    def get_active_trades(self) -> list[JournalEntry]:
        return list(self._entries.values())

    def get_completed_trades(
        self, strategy_id: str | None = None,
    ) -> list[JournalEntry]:
        if strategy_id:
            return [e for e in self._completed if e.strategy_id == strategy_id]
        return list(self._completed)

    def get_trade_count(self) -> int:
        return len(self._completed)

    async def flush_to_redis(self, redis_manager, db: int = 2) -> int:
        """Flush completed trades to Redis stream for persistence/replay.

        Key: journal:{strategy_id}:{date} -> Redis stream, trimmed to 10K entries/day.
        Returns count flushed.
        """
        import json
        from datetime import datetime, timedelta, timezone

        IST = timezone(timedelta(hours=5, minutes=30))
        date_str = datetime.now(IST).strftime("%Y-%m-%d")
        flushed = 0

        try:
            r = await redis_manager.get(db)
            for entry in self._completed:
                stream_key = f"journal:{entry.strategy_id}:{date_str}"
                try:
                    await r.xadd(
                        stream_key,
                        {
                            "journal_id": entry.journal_id,
                            "symbol": entry.symbol,
                            "side": entry.side,
                            "state": entry.state.value,
                            "signal_price": str(entry.signal_price),
                            "fill_price": str(entry.fill_price),
                            "exit_price": str(entry.exit_price),
                            "quantity": str(entry.fill_quantity),
                            "pnl": str(round(entry.pnl, 2)),
                            "exit_reason": entry.exit_reason,
                            "signal_type": entry.signal_type,
                            "confidence": str(entry.signal_confidence),
                            "metadata": json.dumps(entry.signal_metadata),
                        },
                        maxlen=10_000,
                    )
                    flushed += 1
                except Exception:
                    logger.exception("Failed to flush journal entry %s", entry.journal_id)
                    break
            # Also flush active (open) trades
            for entry in self._entries.values():
                stream_key = f"journal:{entry.strategy_id}:{date_str}:active"
                try:
                    await r.xadd(
                        stream_key,
                        {
                            "journal_id": entry.journal_id,
                            "symbol": entry.symbol,
                            "side": entry.side,
                            "state": entry.state.value,
                            "signal_price": str(entry.signal_price),
                            "fill_price": str(entry.fill_price),
                            "quantity": str(entry.fill_quantity),
                        },
                        maxlen=1_000,
                    )
                    flushed += 1
                except Exception:
                    logger.exception("Failed to flush active entry %s", entry.journal_id)
        except Exception:
            logger.exception("Journal flush failed")

        logger.info("Journal flushed %d entries to Redis", flushed)
        return flushed

    async def flush_trade(self, trade_data: dict, redis_manager, *, db: int = 2) -> None:
        """Flush a single completed trade to Redis for crash safety."""
        try:
            import json

            r = await redis_manager.get(db)
            await r.rpush("trade_journal:buffer", json.dumps(trade_data, default=str))
        except Exception:
            logger.warning("Trade journal incremental flush failed")

    def reset_daily(self) -> None:
        """Clear completed entries for a fresh day. Keeps active trades."""
        self._completed.clear()
