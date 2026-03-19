"""Concrete BacktestService — proxy to simulation engine (arena)."""
from __future__ import annotations

import logging
from typing import Any

from ...core.error_handling import ExternalServiceError, NotFoundError

logger = logging.getLogger(__name__)

# Arena URL (overridden via config)
_ARENA_BASE = "http://arena:8003"


class BacktestServiceImpl:
    """Proxy service for arena (simulation engine).

    Uses httpx for async forwarding.  The httpx import is lazy to avoid
    importing infrastructure at module level.
    """

    def __init__(self, arena_base_url: str = _ARENA_BASE, timeout: float = 120.0) -> None:
        self._base_url = arena_base_url
        self._timeout = timeout

    async def run_backtest(self, config: dict[str, Any]) -> dict[str, Any]:
        return await self._forward("POST", "/backtest/run", json_body=config, timeout=self._timeout)

    async def get_result(self, result_id: str) -> dict[str, Any]:
        result = await self._forward("GET", f"/backtest/results/{result_id}")
        if not result:
            raise NotFoundError("Backtest result", result_id)
        return result

    async def list_results(self) -> list[dict[str, Any]]:
        result = await self._forward("GET", "/backtest/list")
        return result if isinstance(result, list) else []

    async def _forward(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        """Forward request to arena with standardized error handling."""
        import httpx

        url = f"{self._base_url}{path}"
        try:
            async with httpx.AsyncClient(timeout=timeout or self._timeout) as client:
                if method == "POST":
                    resp = await client.post(url, json=json_body)
                else:
                    resp = await client.get(url)

                if resp.status_code >= 500:
                    raise ExternalServiceError("arena", f"Arena returned {resp.status_code}")
                resp.raise_for_status()
                return resp.json()

        except httpx.ConnectError:
            raise ExternalServiceError("arena", "Arena service is not reachable")
        except httpx.TimeoutException:
            raise ExternalServiceError("arena", "Arena request timed out")
