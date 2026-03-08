from __future__ import annotations

import asyncio
import logging
import re
import time

import httpx

from src.protocols import Event, StateStore

logger = logging.getLogger(__name__)

_COUNTER_RE = re.compile(r"^(\w+)\s+([\d.eE+\-]+)", re.MULTILINE)

_TARGET_COUNTERS = frozenset({
    "engine_signals_generated_total",
    "engine_signals_rejected_total",
})

_MAX_EVENTS_PER_CYCLE = 5


def _parse_counters(text: str) -> dict[str, float]:
    """Extract and sum Prometheus counter values (handles labeled lines)."""
    totals: dict[str, float] = {}
    for match in _COUNTER_RE.finditer(text):
        name = match.group(1)
        if name in _TARGET_COUNTERS:
            try:
                val = float(match.group(2))
            except ValueError:
                continue
            totals[name] = totals.get(name, 0.0) + val
    return totals


class MetricsScraper:
    """Scrapes Prometheus /metrics endpoint for signal counters."""

    def __init__(
        self,
        brain_url: str,
        state: StateStore,
        *,
        poll_interval: float = 5.0,
        pipeline_interval: float = 60.0,
    ) -> None:
        self._brain = brain_url.rstrip("/")
        self._state = state
        self._poll_interval = poll_interval
        self._pipeline_interval = pipeline_interval
        self._task: asyncio.Task[None] | None = None
        self._last_pipeline_emit: float = 0.0

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        self._task = asyncio.create_task(
            self._poll_loop(queue), name="metrics-scraper"
        )
        logger.info("Metrics scraper started (interval=%.0fs)", self._poll_interval)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("Metrics scraper stopped")

    async def _poll_loop(self, queue: asyncio.Queue[Event]) -> None:
        while True:
            try:
                await self._scrape(queue)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Metrics scrape failed", exc_info=True)
            await asyncio.sleep(self._poll_interval)

    async def _scrape(self, queue: asyncio.Queue[Event]) -> None:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{self._brain}/metrics")
            resp.raise_for_status()
            text = resp.text

        counters = _parse_counters(text)
        now = time.time()

        # Detect new rejections
        rejected = counters.get("engine_signals_rejected_total", 0.0)
        prev_str = await self._state.get("metrics:rejected")
        prev_rejected = float(prev_str) if prev_str is not None else 0.0

        if rejected > prev_rejected:
            delta = int(rejected - prev_rejected)
            for _ in range(min(delta, _MAX_EVENTS_PER_CYCLE)):
                await queue.put({
                    "type": "signal_rejected",
                    "tier": "",
                    "timestamp": now,
                    "data": {"total": rejected, "delta": delta},
                })

        await self._state.set("metrics:rejected", str(rejected))

        # Periodic pipeline summary
        if now - self._last_pipeline_emit >= self._pipeline_interval:
            generated = counters.get("engine_signals_generated_total", 0.0)
            await queue.put({
                "type": "signal_pipeline",
                "tier": "",
                "timestamp": now,
                "data": {
                    "generated_total": generated,
                    "rejected_total": rejected,
                },
            })
            self._last_pipeline_emit = now
