"""Tests for universe ranking Celery tasks.

QCLAW: Q-Worker layer test.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio()
async def test_rank_universe_returns_top20() -> None:
    """Ranking should return top 20 symbols."""
    from src.tasks.universe_ranking_tasks import _async_rank_universe

    # Mock Redis to capture published data
    mock_redis = AsyncMock()
    mock_redis.set = AsyncMock()
    mock_redis.aclose = AsyncMock()

    with patch("redis.asyncio.from_url", return_value=mock_redis):
        result = await _async_rank_universe("premarket")

    assert result["status"] == "ranked"
    assert len(result["top20"]) == 20
    assert result["total_symbols"] == 200


@pytest.mark.asyncio()
async def test_rank_publishes_to_redis() -> None:
    """Ranking should publish to Redis DB 3."""
    from src.tasks.universe_ranking_tasks import _async_rank_universe

    mock_redis = AsyncMock()
    mock_redis.set = AsyncMock()
    mock_redis.aclose = AsyncMock()

    with patch("redis.asyncio.from_url", return_value=mock_redis):
        await _async_rank_universe("premarket")

    # Should have called set twice: universe:ranked:* and universe:top20:*
    assert mock_redis.set.call_count == 2
    keys = [call.args[0] for call in mock_redis.set.call_args_list]
    assert any("universe:ranked:" in k for k in keys)
    assert any("universe:top20:" in k for k in keys)


def test_intraday_skips_outside_market_hours() -> None:
    """Intraday task should skip outside 09:15-15:30 IST."""
    from datetime import datetime, timedelta, timezone
    from unittest.mock import MagicMock

    from src.tasks.universe_ranking_tasks import rank_universe_intraday

    IST = timezone(offset=timedelta(hours=5, minutes=30))

    # Mock time to 06:00 IST (before market)
    fake_now = datetime(2026, 3, 19, 6, 0, tzinfo=IST)
    mock_self = MagicMock()
    with patch("src.tasks.universe_ranking_tasks.datetime") as mock_dt:
        mock_dt.now.return_value = fake_now
        result = rank_universe_intraday(mock_self)

    assert result["status"] == "skipped"
