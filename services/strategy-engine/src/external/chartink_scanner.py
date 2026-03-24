"""ChartInk Auto-Scanner -- fetch scanner results at 9:20 AM IST.

Automates the ChartInk scanner integration for the ChartInk920Strategy.
Fetches momentum scan results via HTTP and injects them into the strategy.

Usage::

    scanner = ChartInkScanner()
    asyncio.create_task(scanner.schedule(engine))
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from datetime import time as dt_time
from typing import TYPE_CHECKING

from chetak_config_common.clock import IST

if TYPE_CHECKING:
    from chetak_infra_common import RedisManager

    from ..engine import StrategyExecutionEngine

logger = logging.getLogger(__name__)

# Scan time: 9:20 AM IST (5 minutes after market open)
SCAN_TIME = dt_time(9, 20, 0)

# Default ChartInk scan URL (momentum stocks)
DEFAULT_SCAN_URL = "https://chartink.com/screener/process"

# Default scan condition (ChartInk scan clause)
DEFAULT_SCAN_CONDITION = (
    "( {57960} ( latest close > latest sma ( close,20 ) and "
    "latest volume > 1.5 * latest sma ( volume,20 ) and "
    "latest rsi ( 14 ) > 55 ) )"
)


def _ist_now() -> datetime:
    return datetime.now(IST)


class ChartInkScanner:
    """Fetch ChartInk scanner results and inject into ChartInk920Strategy.

    Usage::

        scanner = ChartInkScanner()
        asyncio.create_task(scanner.schedule(engine))
    """

    def __init__(
        self,
        scan_url: str = DEFAULT_SCAN_URL,
        scan_condition: str = DEFAULT_SCAN_CONDITION,
        max_stocks: int = 20,
        redis_manager: RedisManager | None = None,
    ) -> None:
        self._scan_url = scan_url
        self._scan_condition = scan_condition
        self._max_stocks = max_stocks
        self._cancel_event = asyncio.Event()
        self._last_scan_results: list[str] = []
        self._redis_manager = redis_manager

    async def schedule(self, engine: StrategyExecutionEngine) -> None:
        """Wait until 9:20 AM IST and fetch scanner results.

        Runs once per day. Call as asyncio.create_task(scanner.schedule(engine)).
        """
        while not self._cancel_event.is_set():
            now = _ist_now()
            target = now.replace(
                hour=SCAN_TIME.hour, minute=SCAN_TIME.minute, second=0, microsecond=0,
            )
            if now.time() >= SCAN_TIME:
                # Already past 9:20 today -- wait until tomorrow
                target += timedelta(days=1)

            wait = (target - now).total_seconds()
            if wait > 0:
                logger.info("ChartInk scan scheduled in %.0f seconds", wait)
                try:
                    await asyncio.wait_for(
                        self._cancel_event.wait(), timeout=wait,
                    )
                    break
                except TimeoutError:
                    pass

            # Fetch and inject
            symbols = await self.fetch_scan_results()
            if symbols:
                self._inject_into_strategies(engine, symbols)

            # Sleep until next day
            await asyncio.sleep(86400 - 600)  # ~23h50m

    async def fetch_scan_results(self) -> list[str]:
        """Fetch scanner results from ChartInk via HTTP POST.

        Returns list of NSE symbol strings.
        """
        try:
            import httpx
        except ImportError:
            logger.warning("httpx not available -- ChartInk scanner disabled")
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self._scan_url,
                    data={
                        "scan_clause": self._scan_condition,
                    },
                    headers={
                        "X-Csrf-Token": "",
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                )
                response.raise_for_status()
                data = response.json()

                # ChartInk returns {"dataList": [{"nsecode": "RELIANCE", ...}, ...]}
                data_list = data.get("dataList", [])
                symbols = []
                for item in data_list[: self._max_stocks]:
                    nse_code = item.get("nsecode", "")
                    if nse_code:
                        symbols.append(f"NSE:{nse_code}-EQ")

                self._last_scan_results = symbols
                logger.info(
                    "ChartInk scan complete: %d stocks found (top %d)",
                    len(data_list),
                    len(symbols),
                )
                await self._publish_to_redis(symbols)
                return symbols

        except Exception:
            logger.exception("ChartInk scan failed")
            return []

    def _inject_into_strategies(
        self, engine: StrategyExecutionEngine, symbols: list[str],
    ) -> None:
        """Inject scanner results into all ChartInk920Strategy instances."""
        for sid, strategy in engine._strategies.items():
            if hasattr(strategy, "set_scan_results"):
                strategy.set_scan_results(symbols)
                logger.info(
                    "Injected %d scanner symbols into %s", len(symbols), sid,
                )

    async def _publish_to_redis(self, symbols: list[str]) -> None:
        """Persist scan results to Redis DB 3 for cross-service visibility."""
        if not self._redis_manager or not symbols:
            return
        try:
            from datetime import date

            import orjson

            r = await self._redis_manager.get(3)  # Cache DB
            await r.set(
                f"scanner:chartink:{date.today().isoformat()}",
                orjson.dumps(symbols).decode(),
                ex=86400,
            )
            logger.info(
                "Published ChartInk scan results to Redis: %d symbols",
                len(symbols),
            )
        except Exception:
            logger.debug("Failed to publish ChartInk results to Redis", exc_info=True)

    @property
    def last_scan_results(self) -> list[str]:
        return list(self._last_scan_results)

    def cancel(self) -> None:
        self._cancel_event.set()
