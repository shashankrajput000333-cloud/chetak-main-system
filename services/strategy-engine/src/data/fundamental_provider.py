"""Fundamental data provider for strategy DI.

Fetches company fundamentals from the backend API and caches in-memory
with daily refresh.  Returns ``None`` on errors so strategies degrade
gracefully when fundamentals are unavailable.
"""

from __future__ import annotations

import logging
import time

import httpx

logger = logging.getLogger(__name__)

# Refresh fundamentals cache once per day (seconds)
_CACHE_TTL = 86_400


class FundamentalDataProvider:
    """Provides fundamental data to strategies via DI.

    Usage::

        provider = FundamentalDataProvider(base_url="http://forge:8000")
        await provider.refresh()              # pre-populate on startup
        data = await provider.get("RELIANCE") # cached dict or None
    """

    def __init__(self, base_url: str = "http://forge:8000") -> None:
        self._base_url = base_url.rstrip("/")
        self._cache: dict[str, dict] = {}
        self._last_refresh: float = 0.0
        self._client: httpx.AsyncClient | None = None

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self._client

    async def get(self, symbol: str) -> dict | None:
        """Return cached fundamental data for *symbol*, or ``None``."""
        # Check if cache needs refresh
        if time.monotonic() - self._last_refresh > _CACHE_TTL:
            await self.refresh()

        return self._cache.get(symbol)

    async def refresh(self) -> None:
        """Refresh the in-memory cache from the backend API."""
        try:
            client = await self._ensure_client()
            # Fetch list of known symbols from cache keys (or a dedicated endpoint)
            # For now, refresh symbols already in cache + any new ones are fetched on-demand
            symbols = list(self._cache.keys())
            for sym in symbols:
                await self._fetch_one(client, sym)
            self._last_refresh = time.monotonic()
            logger.info("Fundamental cache refreshed (%d symbols)", len(symbols))
        except Exception:
            logger.warning("Fundamental cache refresh failed", exc_info=True)

    async def _fetch_one(self, client: httpx.AsyncClient, symbol: str) -> dict | None:
        """Fetch a single symbol's fundamentals from backend API."""
        url = f"{self._base_url}/api/v1/market-data/fundamentals/{symbol}"
        try:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                self._cache[symbol] = data
                return data
            if resp.status_code == 404:
                return None
            logger.warning("Fundamentals API returned %d for %s", resp.status_code, symbol)
            return None
        except Exception:
            logger.warning("Failed to fetch fundamentals for %s", symbol, exc_info=True)
            return None

    async def get_or_fetch(self, symbol: str) -> dict | None:
        """Get from cache, or fetch from API if not cached."""
        cached = self._cache.get(symbol)
        if cached is not None:
            return cached
        client = await self._ensure_client()
        return await self._fetch_one(client, symbol)

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
