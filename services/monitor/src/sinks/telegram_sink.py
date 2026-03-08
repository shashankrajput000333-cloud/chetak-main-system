from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any

from src.protocols import Event

# -- Dispatch rule sets ----------------------------------------------------

_IMMEDIATE_TYPES: frozenset[str] = frozenset({
    "kill_switch", "strategy_halt", "strategy_resume",
    "ml_penalty_crossing", "signal_rejected", "ack_rejected",
})

_DIGEST_TYPES: frozenset[str] = frozenset({
    "portfolio", "strategy_board", "risk_summary",
    "health", "broker_health", "ml_decision",
})

_MAX_MSG_LEN = 4000


# -- Rate limiter ----------------------------------------------------------

class RateLimiter:
    """Sliding-window rate limiter (per minute)."""

    def __init__(self, max_per_minute: int) -> None:
        self._limit = max_per_minute
        self._timestamps: deque[float] = deque()

    def can_send(self) -> bool:
        self._purge()
        return len(self._timestamps) < self._limit

    def record_send(self) -> None:
        self._timestamps.append(time.monotonic())

    def _purge(self) -> None:
        cutoff = time.monotonic() - 60.0
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()


# -- Digest accumulator ----------------------------------------------------

class DigestAccumulator:
    """Stores latest snapshots and recent events for periodic digest."""

    def __init__(self, max_recent: int = 20) -> None:
        self.portfolio: dict[str, Any] | None = None
        self.strategies: dict[str, Any] | None = None
        self.risk: dict[str, Any] | None = None
        self.ml: dict[str, Any] | None = None
        self.system: dict[str, Any] | None = None
        self.recent: deque[Event] = deque(maxlen=max_recent)

    def ingest(self, event: Event) -> None:
        t = event["type"]
        d = event["data"]
        if t == "portfolio":
            self.portfolio = d
        elif t == "strategy_board":
            self.strategies = d
        elif t == "risk_summary":
            self.risk = d
        elif t == "ml_decision":
            self.ml = d
        elif t == "health":
            self.system = d
        self.recent.append(event)


# -- Formatting ------------------------------------------------------------

def _truncate(text: str, limit: int = _MAX_MSG_LEN) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Convert string/int/float to float safely."""
    if val is None:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def format_telegram(event: Event) -> str:
    """Markdown-formatted single event for Telegram."""
    d = event["data"]
    t = event["type"]

    match t:
        case "signal":
            return (
                f"*NEW SIGNAL*\n"
                f"{d.get('side','?')} {d.get('symbol','?')} qty={d.get('quantity',0)} "
                f"@ {_safe_float(d.get('price')):.2f}\n"
                f"Strategy: `{d.get('strategy_id','?')}`"
            )
        case "fill":
            return (
                f"*FILL* {d.get('side','?')} {d.get('symbol','?')} "
                f"qty={d.get('fill_qty', d.get('quantity', 0))} "
                f"@ {_safe_float(d.get('fill_price', d.get('price'))):.2f}\n"
                f"Order: `{d.get('order_id','?')}`"
            )
        case "kill_switch":
            return (
                f"*KILL SWITCH ACTIVATED*\n"
                f"Source: {d.get('source','?')}\n"
                f"Reason: {d.get('reason','?')}"
            )
        case "ack_rejected":
            return f"*ORDER REJECTED* `{d.get('order_id','?')}` {d.get('reason', d.get('message', '?'))}"
        case "signal_rejected":
            return f"*SIGNAL REJECTED* delta={d.get('delta',0)}"
        case "ml_penalty_crossing":
            return f"*ML PENALTY BELOW 0.5* {_safe_float(d.get('old')):.2f} -> {_safe_float(d.get('new')):.2f}"
        case "regime_change":
            return f"*REGIME* {d.get('old','?')} -> {d.get('new','?')}"
        case _:
            return _truncate(f"*{t.upper()}*\n{d}")


def compose_digest(acc: DigestAccumulator) -> str:
    """Build composite Telegram dashboard message."""
    sections: list[str] = ["*CHETAK DASHBOARD*\n"]

    if acc.portfolio is not None:
        pnl = acc.portfolio.get("total_pnl", 0)
        n = len(acc.portfolio.get("positions", []))
        sections.append(f"*PORTFOLIO*\nTotal PnL: {pnl:+,.2f} | Positions: {n}")

    if acc.strategies is not None:
        items = acc.strategies.get("strategies", [])[:5]
        lines = [f"*STRATEGIES* (top {len(items)})"]
        for s in items:
            lines.append(f"  {s.get('id','?')}: {s.get('pnl',0):+,.2f}")
        sections.append("\n".join(lines))

    if acc.risk is not None:
        var_data = acc.risk.get("var", {})
        margin_data = acc.risk.get("margin", {})
        sections.append(
            f"*RISK*\nVaR95: {_safe_float(var_data.get('var_95')):+,.0f} | "
            f"Margin: {_safe_float(margin_data.get('used_pct')):.0f}%"
        )

    if acc.system is not None:
        scout_ok = bool(acc.system.get("scout"))
        brain_ok = bool(acc.system.get("brain"))
        sections.append(
            f"*SYSTEM*\nScout: {'up' if scout_ok else 'down'} | "
            f"Brain: {'up' if brain_ok else 'down'}"
        )

    if acc.recent:
        recent_lines = ["*RECENT*"]
        for ev in list(acc.recent)[-5:]:
            recent_lines.append(f"  {ev['type']}: {ev['data']}")
        sections.append("\n".join(recent_lines))

    return _truncate("\n\n".join(sections))


# -- Telegram Sink ---------------------------------------------------------

class TelegramSink:
    """Sends events to Telegram via python-telegram-bot."""

    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        *,
        rate_limit: int = 20,
        digest_interval: float = 900.0,
    ) -> None:
        self._token = bot_token
        self._chat_id = chat_id
        self._limiter = RateLimiter(rate_limit)
        self._digest_interval = digest_interval
        self._accumulator = DigestAccumulator()
        self._batch_buffer: list[str] = []
        self._bot: Any = None
        self._digest_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        from telegram import Bot

        self._bot = Bot(token=self._token)
        self._digest_task = asyncio.create_task(self._digest_loop())

    async def emit(self, event: Event) -> None:
        t = event["type"]
        if t in _IMMEDIATE_TYPES:
            await self._send(format_telegram(event))
        elif t in _DIGEST_TYPES:
            self._accumulator.ingest(event)
        else:
            self._accumulator.ingest(event)
            self._batch_buffer.append(format_telegram(event))

    async def _send(self, text: str, *, force: bool = False) -> bool:
        """Send a message. Returns True if sent, False if queued/skipped."""
        if self._bot is None:
            return False
        if not force and not self._limiter.can_send():
            # Queue for next digest cycle instead of dropping
            self._batch_buffer.append(text)
            return False
        try:
            await self._bot.send_message(
                chat_id=self._chat_id,
                text=_truncate(text),
                parse_mode="Markdown",
            )
            self._limiter.record_send()
            return True
        except Exception:
            return False

    async def send_notification(self, text: str) -> None:
        """Public interface for sending ad-hoc notifications (e.g., online/offline)."""
        await self._send(text, force=True)

    @property
    def accumulator(self) -> DigestAccumulator:
        """Public access for wiring accumulator to API reporter."""
        return self._accumulator

    async def _digest_loop(self) -> None:
        while True:
            await asyncio.sleep(self._digest_interval)
            digest = compose_digest(self._accumulator)
            await self._send(digest, force=True)
            await self._flush_batch()

    async def _flush_batch(self) -> None:
        """Send accumulated batch messages, then clear buffer."""
        if not self._batch_buffer:
            return
        combined = "\n\n".join(self._batch_buffer[-10:])
        await self._send(combined, force=True)
        self._batch_buffer.clear()

    async def close(self) -> None:
        if self._digest_task is not None:
            self._digest_task.cancel()
            try:
                await self._digest_task
            except asyncio.CancelledError:
                pass
        await self._flush_batch()
        await self._send("_Hawkeye monitor offline_", force=True)
