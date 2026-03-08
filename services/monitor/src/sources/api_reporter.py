from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from src.protocols import Event

logger = logging.getLogger(__name__)

_AUTH_PATH = "/api/v1/auth/login"


class ApiReporter:
    """Polls Chetak HTTP APIs for portfolio, health, strategy, and risk data."""

    def __init__(
        self,
        forge_url: str,
        scout_url: str,
        brain_url: str,
        api_user: str,
        api_password: str,
        *,
        portfolio_interval: float = 60.0,
        dashboard_interval: float = 300.0,
        top_strategies: int = 5,
        show_positions: bool = True,
    ) -> None:
        self._forge = forge_url.rstrip("/")
        self._scout = scout_url.rstrip("/")
        self._brain = brain_url.rstrip("/")
        self._user = api_user
        self._password = api_password
        self._portfolio_interval = portfolio_interval
        self._dashboard_interval = dashboard_interval
        self._top_strategies = top_strategies
        self._show_positions = show_positions
        self._token: str | None = None
        self._accumulator: Any = None
        self._tasks: list[asyncio.Task[None]] = []
        self._client: httpx.AsyncClient | None = None

    def set_accumulator(self, acc: Any) -> None:
        """Wire the DigestAccumulator from TelegramSink."""
        self._accumulator = acc

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        self._client = httpx.AsyncClient(timeout=10.0)
        self._tasks = [
            asyncio.create_task(
                self._portfolio_loop(queue), name="api-portfolio"
            ),
            asyncio.create_task(
                self._dashboard_loop(queue), name="api-dashboard"
            ),
        ]
        logger.info("API reporter started")

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks.clear()
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        logger.info("API reporter stopped")

    # -- Auth ---------------------------------------------------------------

    async def _ensure_auth(self) -> None:
        """Obtain JWT token from forge."""
        if self._client is None:
            return
        try:
            resp = await self._client.post(
                f"{self._forge}{_AUTH_PATH}",
                json={"username": self._user, "password": self._password},
            )
            resp.raise_for_status()
            data = resp.json()
            self._token = data.get("access_token") or data.get("token")
        except Exception:
            logger.warning("Auth failed", exc_info=True)

    def _auth_headers(self) -> dict[str, str]:
        if self._token:
            return {"Authorization": f"Bearer {self._token}"}
        return {}

    async def _api_get(self, path: str) -> dict[str, Any] | list[Any] | None:
        """GET from forge with auth, retry once on 401."""
        if self._client is None:
            return None
        url = f"{self._forge}/api/v1{path}"
        try:
            resp = await self._client.get(url, headers=self._auth_headers())
            if resp.status_code == 401:
                await self._ensure_auth()
                resp = await self._client.get(url, headers=self._auth_headers())
            resp.raise_for_status()
            return resp.json()
        except Exception:
            logger.warning("API GET %s failed", path, exc_info=True)
            return None

    async def _service_get(self, base_url: str, path: str) -> dict[str, Any] | None:
        """Plain GET for scout/brain (no auth)."""
        if self._client is None:
            return None
        try:
            resp = await self._client.get(f"{base_url}{path}")
            resp.raise_for_status()
            return resp.json()
        except Exception:
            logger.warning("Service GET %s%s failed", base_url, path, exc_info=True)
            return None

    # -- Poll loops ---------------------------------------------------------

    async def _portfolio_loop(self, queue: asyncio.Queue[Event]) -> None:
        await asyncio.sleep(5)  # initial delay for services to boot
        while True:
            await self._poll_portfolio(queue)
            await asyncio.sleep(self._portfolio_interval)

    async def _dashboard_loop(self, queue: asyncio.Queue[Event]) -> None:
        await asyncio.sleep(10)
        while True:
            await self._poll_health(queue)
            await self._poll_strategies(queue)
            await self._poll_risk(queue)
            await self._poll_simulation(queue)
            await self._poll_brokers(queue)
            await self._poll_data(queue)
            await asyncio.sleep(self._dashboard_interval)

    # -- Poll methods -------------------------------------------------------

    async def _poll_portfolio(self, queue: asyncio.Queue[Event]) -> None:
        pnl = await self._api_get("/trading/live-pnl")
        positions = await self._api_get("/trading/positions")
        if pnl is None and positions is None:
            return
        data: dict[str, Any] = {
            "total_pnl": (pnl or {}).get("total_pnl", 0),
            "positions": (positions or {}).get("positions", positions or []),
        }
        event: Event = {
            "type": "portfolio",
            "tier": "",
            "timestamp": time.time(),
            "data": data,
        }
        await queue.put(event)
        if self._accumulator is not None:
            self._accumulator.portfolio = data

    async def _poll_health(self, queue: asyncio.Queue[Event]) -> None:
        scout = await self._service_get(self._scout, "/status")
        brain = await self._service_get(self._brain, "/status")
        dash = await self._api_get("/dashboard/summary")
        data: dict[str, Any] = {
            "scout": scout or {},
            "brain": brain or {},
            "dashboard": dash or {},
        }
        event: Event = {
            "type": "health",
            "tier": "",
            "timestamp": time.time(),
            "data": data,
        }
        await queue.put(event)
        if self._accumulator is not None:
            self._accumulator.system = data

    async def _poll_strategies(self, queue: asyncio.Queue[Event]) -> None:
        result = await self._api_get("/analytics/by-strategy")
        if result is None:
            return
        items = result if isinstance(result, list) else result.get("strategies", [])
        sorted_items = sorted(items, key=lambda s: s.get("pnl", 0), reverse=True)
        top = sorted_items[: self._top_strategies]
        data: dict[str, Any] = {"strategies": top}
        await queue.put({
            "type": "strategy_board",
            "tier": "",
            "timestamp": time.time(),
            "data": data,
        })
        if self._accumulator is not None:
            self._accumulator.strategies = data

    async def _poll_risk(self, queue: asyncio.Queue[Event]) -> None:
        var_data = await self._api_get("/risk/var")
        conc = await self._api_get("/risk/concentration")
        margin = await self._api_get("/reporting/margin")
        data: dict[str, Any] = {
            "var": var_data or {},
            "concentration": conc or {},
            "margin": margin or {},
        }
        await queue.put({
            "type": "risk_summary",
            "tier": "",
            "timestamp": time.time(),
            "data": data,
        })
        if self._accumulator is not None:
            self._accumulator.risk = data

    async def _poll_simulation(self, queue: asyncio.Queue[Event]) -> None:
        sessions = await self._api_get("/paper-trading/sessions")
        backtests = await self._api_get("/backtest/list")
        if sessions is None and backtests is None:
            return
        await queue.put({
            "type": "sim_status",
            "tier": "",
            "timestamp": time.time(),
            "data": {"sessions": sessions or [], "backtests": backtests or []},
        })

    async def _poll_brokers(self, queue: asyncio.Queue[Event]) -> None:
        result = await self._api_get("/brokers/")
        if result is None:
            return
        await queue.put({
            "type": "broker_health",
            "tier": "",
            "timestamp": time.time(),
            "data": {"brokers": result if isinstance(result, list) else [result]},
        })

    async def _poll_data(self, queue: asyncio.Queue[Event]) -> None:
        result = await self._api_get("/market-data/status")
        if result is None:
            return
        await queue.put({
            "type": "data_pipeline",
            "tier": "",
            "timestamp": time.time(),
            "data": result if isinstance(result, dict) else {"status": result},
        })
