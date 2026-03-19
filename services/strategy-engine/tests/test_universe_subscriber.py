"""Tests for universe subscriber (brain reads L1 rankings).

QCLAW: Q-Adapter layer test.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.data.universe_subscriber import UniverseSubscriber


class TestUniverseSubscriber:
    def test_default_empty(self) -> None:
        sub = UniverseSubscriber()
        assert sub.top_symbols == []
        assert not sub.has_rankings

    def test_default_symbols(self) -> None:
        sub = UniverseSubscriber(default_symbols=["A", "B"])
        assert sub.top_symbols == ["A", "B"]
        assert sub.has_rankings

    @pytest.mark.asyncio()
    async def test_refresh_loads_top20(self) -> None:
        """Should load top-20 from Redis."""
        sub = UniverseSubscriber()
        top20 = [f"NSE:SYM_{i}" for i in range(20)]

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(side_effect=[
            json.dumps(top20),  # universe:top20:*
            None,  # universe:ranked:*
        ])
        mock_manager = MagicMock()
        mock_manager.get = AsyncMock(return_value=mock_redis)

        result = await sub.refresh(mock_manager, redis_db=3)
        assert result is True
        assert len(sub.top_symbols) == 20
        assert sub.has_rankings

    @pytest.mark.asyncio()
    async def test_refresh_returns_false_when_unchanged(self) -> None:
        """Second refresh with same data returns False."""
        sub = UniverseSubscriber()
        top20 = ["A", "B", "C"]

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(side_effect=[
            json.dumps(top20), None,
            json.dumps(top20), None,
        ])
        mock_manager = MagicMock()
        mock_manager.get = AsyncMock(return_value=mock_redis)

        r1 = await sub.refresh(mock_manager)
        r2 = await sub.refresh(mock_manager)
        assert r1 is True
        assert r2 is False  # No change

    @pytest.mark.asyncio()
    async def test_refresh_handles_missing_key(self) -> None:
        """Should return False if no rankings in Redis."""
        sub = UniverseSubscriber()
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value=None)
        mock_manager = MagicMock()
        mock_manager.get = AsyncMock(return_value=mock_redis)

        result = await sub.refresh(mock_manager)
        assert result is False

    def test_get_alpha_score(self) -> None:
        sub = UniverseSubscriber()
        sub._full_rankings = [
            {"symbol": "NSE:A", "alpha_score": 0.95},
            {"symbol": "NSE:B", "alpha_score": 0.80},
        ]
        assert sub.get_alpha_score("NSE:A") == 0.95
        assert sub.get_alpha_score("NSE:B") == 0.80
        assert sub.get_alpha_score("NSE:C") is None

    def test_reset(self) -> None:
        sub = UniverseSubscriber(default_symbols=["A"])
        sub._full_rankings = [{"symbol": "A", "alpha_score": 1.0}]
        sub.reset()
        assert sub.top_symbols == []
        assert not sub.has_rankings

    @pytest.mark.asyncio()
    async def test_refresh_loads_full_rankings(self) -> None:
        """Should load full rankings for alpha score lookup."""
        sub = UniverseSubscriber()
        top20 = ["NSE:A", "NSE:B"]
        rankings = [
            {"symbol": "NSE:A", "alpha_score": 0.95, "rank": 1},
            {"symbol": "NSE:B", "alpha_score": 0.80, "rank": 2},
        ]

        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(side_effect=[
            json.dumps(top20),
            json.dumps(rankings),
        ])
        mock_manager = MagicMock()
        mock_manager.get = AsyncMock(return_value=mock_redis)

        await sub.refresh(mock_manager)
        assert sub.get_alpha_score("NSE:A") == 0.95
