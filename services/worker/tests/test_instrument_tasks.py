"""Tests for instrument sync task."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_sync_instruments_calls_sync_all():
    """Task calls InstrumentSyncer.sync_all() and returns results."""
    mock_syncer = MagicMock()
    mock_syncer.sync_all = AsyncMock(return_value={"fyers": 5000, "zerodha": 48000})

    with (
        patch("chetak_infra_common.RedisManager") as mock_rm_cls,
        patch("chetak_infra_common.instrument_sync.InstrumentSyncer") as mock_syncer_cls,
    ):
        mock_rm_cls.return_value = MagicMock()
        mock_syncer_cls.return_value = mock_syncer

        from src.tasks.instrument_tasks import _sync_instruments

        result = await _sync_instruments()

    assert result == {"fyers": 5000, "zerodha": 48000}
    mock_syncer.sync_all.assert_awaited_once()


@pytest.mark.asyncio
async def test_sync_instruments_empty_sources():
    """Task handles zero registered sources gracefully."""
    mock_syncer = MagicMock()
    mock_syncer.sync_all = AsyncMock(return_value={})

    with (
        patch("chetak_infra_common.RedisManager") as mock_rm_cls,
        patch("chetak_infra_common.instrument_sync.InstrumentSyncer") as mock_syncer_cls,
    ):
        mock_rm_cls.return_value = MagicMock()
        mock_syncer_cls.return_value = mock_syncer

        from src.tasks.instrument_tasks import _sync_instruments

        result = await _sync_instruments()

    assert result == {}
    mock_syncer.sync_all.assert_awaited_once()


@pytest.mark.asyncio
async def test_sync_instruments_redis_url_parsing():
    """RedisManager receives base URL with trailing DB stripped."""
    mock_syncer = MagicMock()
    mock_syncer.sync_all = AsyncMock(return_value={})

    with (
        patch("chetak_infra_common.RedisManager") as mock_rm_cls,
        patch("chetak_infra_common.instrument_sync.InstrumentSyncer") as mock_syncer_cls,
        patch.dict("os.environ", {"REDIS_URL": "redis://pulse:6379/0"}),
    ):
        mock_rm_cls.return_value = MagicMock()
        mock_syncer_cls.return_value = mock_syncer

        from src.tasks.instrument_tasks import _sync_instruments

        await _sync_instruments()

    # RedisManager should get base URL without /0
    mock_rm_cls.assert_called_once_with(base_url="redis://pulse:6379")


@pytest.mark.asyncio
async def test_sync_instruments_syncer_uses_db3():
    """InstrumentSyncer must be initialized with db_index=3."""
    mock_syncer = MagicMock()
    mock_syncer.sync_all = AsyncMock(return_value={})

    with (
        patch("chetak_infra_common.RedisManager") as mock_rm_cls,
        patch("chetak_infra_common.instrument_sync.InstrumentSyncer") as mock_syncer_cls,
    ):
        mock_rm_instance = MagicMock()
        mock_rm_cls.return_value = mock_rm_instance
        mock_syncer_cls.return_value = mock_syncer

        from src.tasks.instrument_tasks import _sync_instruments

        await _sync_instruments()

    mock_syncer_cls.assert_called_once_with(
        redis_manager=mock_rm_instance,
        db_index=3,
    )
