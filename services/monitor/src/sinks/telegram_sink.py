from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any

from src.protocols import Event

# -- Dispatch rule sets ----------------------------------------------------

_IMMEDIATE_TYPES: frozenset[str] = frozenset({
    "kill_switch", "error", "heartbeat_lost",
    "daily_loss_alert", "otr_alert", "margin_alert",
    "strategy_halt", "strategy_resume",
})

_DIGEST_TYPES: frozenset[str] = frozenset({
    "portfolio", "strategy_board", "risk_summary",
    "system_health", "ml_retrain", "pnl_update",
})

_BATCHED_TYPES: frozenset[str] = frozenset({
    "signal", "fill", "rejection", "regime_change",
    "ml_decision", "anomaly", "drift", "correlation_alert",
    "heartbeat", "connection_status", "token_refresh",
    "instruments_updated", "config_update",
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
        elif t == "system_health":
            self.system = d
        self.recent.append(event)


# -- Formatting ------------------------------------------------------------

def _truncate(text: str, limit: int = _MAX_MSG_LEN) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def format_telegram(event: Event) -> str:
    """Markdown-formatted single event for Telegram."""
    d = event["data"]
    t = event["type"]

    match t:
        case "signal":
            return (
                f"*NEW SIGNAL*\n"
                f"{d.get('side','?')} {d.get('symbol','?')} qty={d.get('quantity',0)} "
                f"@ {d.get('price',0):.2f}\n"
                f"Strategy: `{d.get('strategy_id','?')}`"
            )
        case "fill":
            return (
                f"*FILL* {d.get('side','?')} {d.get('symbol','?')} "
                f"qty={d.get('quantity',0)} @ {d.get('price',0):.2f}\n"
                f"Order: `{d.get('order_id','?')}`"
            )
        case "kill_switch":
            return (
                f"*KILL SWITCH ACTIVATED*\n"
                f"Source: {d.get('source','?')}\n"
                f"Reason: {d.get('reason','?')}"
            )
        case "error":
            return f"*ERROR* `{d.get('service','?')}`: {d.get('message','?')}"
        case "heartbeat_lost":
            return f"*HEARTBEAT LOST* `{d.get('service','?')}`"
        case "daily_loss_alert":
            return f"*DAILY LOSS ALERT* {d.get('loss',0):+,.2f}"
        case "otr_alert":
            return f"*OTR ALERT* ratio={d.get('ratio',0):.1f}"
        case "margin_alert":
            return f"*MARGIN ALERT* used={d.get('used_pct',0):.0f}%"
        case "regime_change":
            return f"*REGIME* {d.get('old','?')} -> {d.get('new','?')}"
        case _:
            return _truncate(f"*{t.upper()}*\n{d}")

    return _truncate(text)  # type: ignore[unreachable]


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
        sections.append(
            f"*RISK*\nOTR: {acc.risk.get('otr',0):.1f} | "
            f"Margin: {acc.risk.get('margin_pct',0):.0f}%"
        )

    if acc.system is not None:
        sections.append(
            f"*SYSTEM*\nCPU: {acc.system.get('cpu',0):.0f}% | "
            f"Mem: {acc.system.get('mem',0):.0f}%"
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

    async def _send(self, text: str) -> None:
        if self._bot is None or not self._limiter.can_send():
            return
        await self._bot.send_message(
            chat_id=self._chat_id,
            text=_truncate(text),
            parse_mode="Markdown",
        )
        self._limiter.record_send()

    async def _digest_loop(self) -> None:
        while True:
            await asyncio.sleep(self._digest_interval)
            digest = compose_digest(self._accumulator)
            await self._send(digest)
            self._flush_batch()

    def _flush_batch(self) -> None:
        self._batch_buffer.clear()

    async def close(self) -> None:
        if self._digest_task is not None:
            self._digest_task.cancel()
            try:
                await self._digest_task
            except asyncio.CancelledError:
                pass
        if self._batch_buffer:
            combined = "\n".join(self._batch_buffer[-10:])
            await self._send(combined)
        await self._send("_Hawkeye monitor offline_")
