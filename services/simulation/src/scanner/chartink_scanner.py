"""Chartink scanner integration. Fetches alerts from Chartink API.

Runs during market hours (09:15-15:30 IST) on configurable intervals.
Filters results by volume, score, and technical criteria.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

# Rate limit: 1 request per second
_MIN_REQUEST_INTERVAL = 1.0


@dataclass
class ScanResult:
    """Single scan result from Chartink or technical screener."""

    symbol: str
    scan_name: str
    score: float = 0.0
    volume: int = 0
    price: float = 0.0
    change_pct: float = 0.0
    metadata: dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class ChartinkScanner:
    """Chartink API scanner integration."""

    def __init__(self, api_url: str = "https://chartink.com/screener/process") -> None:
        self.api_url = api_url
        self._last_request_time: float = 0.0

    async def _rate_limit(self) -> None:
        """Enforce minimum interval between requests."""
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < _MIN_REQUEST_INTERVAL:
            await asyncio.sleep(_MIN_REQUEST_INTERVAL - elapsed)
        self._last_request_time = time.monotonic()

    async def _get_csrf_token(self, client: httpx.AsyncClient) -> str:
        """Fetch CSRF token from Chartink screener page."""
        resp = await client.get("https://chartink.com/screener")
        resp.raise_for_status()
        # Extract csrf-token from meta tag
        text = resp.text
        token_marker = 'name="csrf-token" content="'
        idx = text.find(token_marker)
        if idx == -1:
            raise ValueError("CSRF token not found in Chartink page")
        start = idx + len(token_marker)
        end = text.find('"', start)
        return text[start:end]

    async def scan(self, scan_clause: str) -> list[ScanResult]:
        """Run a Chartink scan and return filtered results.

        Args:
            scan_clause: Chartink scan query string

        Returns:
            List of ScanResult matching the scan criteria
        """
        logger.info("Running Chartink scan")
        await self._rate_limit()

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
            "Referer": "https://chartink.com/screener",
        }

        async with httpx.AsyncClient(
            headers=headers,
            follow_redirects=True,
            timeout=30.0,
        ) as client:
            # Get CSRF token from session
            try:
                csrf_token = await self._get_csrf_token(client)
            except Exception:
                logger.exception("Failed to get CSRF token from Chartink")
                return []

            # POST scan request
            for attempt in range(3):
                try:
                    resp = await client.post(
                        self.api_url,
                        data={"scan_clause": scan_clause},
                        headers={"X-Csrf-Token": csrf_token},
                    )
                    if resp.status_code == 429:
                        wait = 2 ** (attempt + 1)
                        logger.warning("Chartink rate limited, waiting %ds", wait)
                        await asyncio.sleep(wait)
                        continue
                    if resp.status_code >= 500:
                        wait = 2 ** attempt
                        logger.warning("Chartink server error %d, retrying in %ds", resp.status_code, wait)
                        await asyncio.sleep(wait)
                        continue
                    resp.raise_for_status()
                    break
                except httpx.HTTPError:
                    if attempt == 2:
                        logger.exception("Chartink scan failed after retries")
                        return []
                    await asyncio.sleep(2 ** attempt)
            else:
                return []

            # Parse response
            try:
                data = resp.json()
            except Exception:
                logger.error("Failed to parse Chartink response as JSON")
                return []

            results: list[ScanResult] = []
            for row in data.get("data", []):
                try:
                    results.append(ScanResult(
                        symbol=str(row.get("nsecode", row.get("symbol", ""))),
                        scan_name="chartink_custom",
                        score=float(row.get("per_chg", 0.0)),
                        volume=int(float(row.get("volume", 0))),
                        price=float(row.get("close", 0.0)),
                        change_pct=float(row.get("per_chg", 0.0)),
                        metadata={"sr": row.get("sr", ""), "name": row.get("stock_name", "")},
                    ))
                except (ValueError, TypeError):
                    continue

            logger.info("Chartink scan returned %d results", len(results))
            return results


class TechnicalScreener:
    """Technical screening engine. Runs conditions against Chartink scan clauses."""

    def __init__(self) -> None:
        self._scanner = ChartinkScanner()

    async def screen_breakouts(self, symbols: list[str] | None = None) -> list[ScanResult]:
        """Screen for breakout patterns: price > 20-day high with volume surge."""
        clause = (
            "( {cash} ( latest close > latest max( 20 , latest close ) "
            "and latest volume > 1.5 * latest sma( volume, 20 ) ) )"
        )
        results = await self._scanner.scan(clause)
        if symbols:
            symbol_set = set(symbols)
            results = [r for r in results if r.symbol in symbol_set]
        for r in results:
            r.scan_name = "breakout_20d"
        return results

    async def screen_volume_spikes(self, symbols: list[str] | None = None) -> list[ScanResult]:
        """Screen for unusual volume activity: volume > 2x 20-day average."""
        clause = (
            "( {cash} ( latest volume > 2 * latest sma( volume, 20 ) "
            "and latest close > 50 ) )"
        )
        results = await self._scanner.scan(clause)
        if symbols:
            symbol_set = set(symbols)
            results = [r for r in results if r.symbol in symbol_set]
        for r in results:
            r.scan_name = "volume_spike_2x"
        return results
