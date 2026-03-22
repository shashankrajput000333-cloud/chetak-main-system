# services/feed-processor/tests/test_tick_enrichment.py
"""Tests for tick enrichment in the processing pipeline."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from chetak_config_common.clock import now_ms
from src.models import NormalizedTick
from src.processing.instrument_metadata_cache import InstrumentMetadata


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 2500.0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=now_ms(),
        price=price,
        volume=100000,
        broker="test",
    )


class TestTickEnrichment:
    @pytest.mark.asyncio
    async def test_enriches_instrument_type(self) -> None:
        """Tick gets instrument_type from cache before validation."""
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._last_prices = {}
        p._max_price_deviation_pct = 20.0
        p._instrument_cache = MagicMock()
        p._instrument_cache.get = AsyncMock(
            return_value=InstrumentMetadata(
                symbol="NSE:RELIANCE",
                exchange="NSE",
                instrument_type="EQ",
                lot_size=1,
                prev_close=2450.0,
            )
        )

        tick = _make_tick()
        enriched = await p._enrich_tick(tick)
        assert enriched.instrument_type == "EQ"
        assert enriched.exchange == "NSE"
        assert enriched.prev_close == 2450.0

    @pytest.mark.asyncio
    async def test_enrichment_preserves_original_fields(self) -> None:
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._instrument_cache = MagicMock()
        p._instrument_cache.get = AsyncMock(
            return_value=InstrumentMetadata(
                symbol="NSE:TCS",
                exchange="NSE",
                instrument_type="EQ",
            )
        )

        tick = _make_tick(symbol="NSE:TCS", price=3500.0)
        enriched = await p._enrich_tick(tick)
        assert enriched.symbol == "NSE:TCS"
        assert enriched.price == 3500.0
        assert enriched.volume == 100000

    @pytest.mark.asyncio
    async def test_enrichment_cache_miss_returns_unenriched(self) -> None:
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._instrument_cache = MagicMock()
        p._instrument_cache.get = AsyncMock(return_value=None)

        tick = _make_tick()
        enriched = await p._enrich_tick(tick)
        assert enriched.instrument_type == ""  # default

    @pytest.mark.asyncio
    async def test_enrichment_no_cache_returns_original(self) -> None:
        from src.processing.processor import OptimizedFeedProcessor

        p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        p._instrument_cache = None

        tick = _make_tick()
        enriched = await p._enrich_tick(tick)
        assert enriched is tick  # same object, no enrichment
