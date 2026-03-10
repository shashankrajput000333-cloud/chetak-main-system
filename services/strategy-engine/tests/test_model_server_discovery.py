"""Tests for ModelServer model discovery + challenger loading.

Verifies:
- discover_model_types() scans Redis for ml:model:*:champion keys
- discover_model_types() falls back to defaults when no keys found
- load_models() uses dynamic discovery when using default model types
- load_challengers() populates _challengers from Redis
- load_challengers() handles empty scan gracefully
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_redis(
    champion_keys: list[str] | None = None,
    challenger_keys: list[str] | None = None,
    get_returns: dict[str, bytes | None] | None = None,
) -> MagicMock:
    """Create a mock Redis with scan_iter and GET support.

    Parameters
    ----------
    champion_keys:
        Keys returned when scanning ``ml:model:*:champion``.
    challenger_keys:
        Keys returned when scanning ``ml:model:*:challenger``.
    get_returns:
        Dict mapping key patterns to return values for ``GET``.
    """
    mock_redis = AsyncMock()
    mock_redis.ping = AsyncMock()

    all_keys: dict[str, list[bytes]] = {
        "ml:model:*:champion": [],
        "ml:model:*:challenger": [],
    }
    if champion_keys:
        all_keys["ml:model:*:champion"] = [k.encode() for k in champion_keys]
    if challenger_keys:
        all_keys["ml:model:*:challenger"] = [k.encode() for k in challenger_keys]

    async def _scan_iter(match: str = "*", **kwargs):
        for key in all_keys.get(match, []):
            yield key

    mock_redis.scan_iter = _scan_iter

    if get_returns:
        async def _get(key: str | bytes):
            key_str = key.decode() if isinstance(key, bytes) else key
            for pattern, value in get_returns.items():
                if pattern in key_str:
                    return value
            return None

        mock_redis.get = AsyncMock(side_effect=_get)
    else:
        mock_redis.get = AsyncMock(return_value=None)

    return mock_redis


def _make_simple_model() -> MagicMock:
    """Create a simple model-like object for inference."""
    model = MagicMock()
    model.predict_proba = MagicMock(return_value=np.array([[0.3, 0.5, 0.2]]))
    return model


# ---------------------------------------------------------------------------
# Tests: discover_model_types
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_discover_model_types_scans_redis() -> None:
    """Scan finds champion keys -> returns extracted model types."""
    mock_redis = _make_mock_redis(
        champion_keys=[
            "ml:model:lightgbm_signal_reliance:champion",
            "ml:model:xgboost_signal_tcs:champion",
            "ml:model:lightgbm_signal_nifty:champion",
        ],
    )

    with patch("src.ml.model_server.Redis") as MockRedis:
        MockRedis.from_url = MagicMock(return_value=mock_redis)

        from src.ml.model_server import ModelServer

        server = ModelServer(redis_url="redis://fake:6379/4")
        server._redis = mock_redis

        discovered = await server.discover_model_types()

    assert len(discovered) == 3
    assert "lightgbm_signal_reliance" in discovered
    assert "xgboost_signal_tcs" in discovered
    assert "lightgbm_signal_nifty" in discovered


@pytest.mark.asyncio()
async def test_discover_model_types_fallback_default() -> None:
    """Empty scan -> falls back to default model types."""
    mock_redis = _make_mock_redis(champion_keys=[])

    with patch("src.ml.model_server.Redis") as MockRedis:
        MockRedis.from_url = MagicMock(return_value=mock_redis)

        from src.ml.model_server import ModelServer

        server = ModelServer(redis_url="redis://fake:6379/4")
        server._redis = mock_redis

        discovered = await server.discover_model_types()

    assert discovered == ["xgboost_signal_nifty"]


@pytest.mark.asyncio()
async def test_discover_model_types_no_redis() -> None:
    """No Redis connection -> returns default model types."""
    from src.ml.model_server import ModelServer

    server = ModelServer(redis_url="redis://fake:6379/4")
    server._redis = None

    discovered = await server.discover_model_types()
    assert discovered == ["xgboost_signal_nifty"]


# ---------------------------------------------------------------------------
# Tests: load_models with discovery
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_load_models_uses_discovery() -> None:
    """load_models() with default types discovers and loads dynamically."""
    import orjson

    meta_bytes = orjson.dumps({
        "version": "20260310T120000",
        "serialization_format": "pickle",
    })

    mock_redis = _make_mock_redis(
        champion_keys=[
            "ml:model:lightgbm_signal_reliance:champion",
        ],
        get_returns={
            ":champion": b"fake_model_bytes",
            ":meta": meta_bytes,
        },
    )

    fake_model = _make_simple_model()

    with (
        patch("src.ml.model_server.Redis") as MockRedis,
        patch.object(
            __import__("src.ml.model_server", fromlist=["ModelServer"]).ModelServer,
            "_deserialize",
            return_value=fake_model,
        ),
    ):
        MockRedis.from_url = MagicMock(return_value=mock_redis)

        from src.ml.model_server import ModelServer

        server = ModelServer(redis_url="redis://fake:6379/4")
        server._redis = mock_redis

        # Patch load_challengers to avoid second scan
        server.load_challengers = AsyncMock()

        await server.load_models()

    assert "lightgbm_signal_reliance" in server._models
    assert server._model_versions.get("lightgbm_signal_reliance") == "20260310T120000"


# ---------------------------------------------------------------------------
# Tests: load_challengers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_load_challengers_loads_from_redis() -> None:
    """Challenger keys in Redis -> _challengers populated."""
    import orjson

    meta_bytes = orjson.dumps({
        "version": "challenger-v1",
        "serialization_format": "pickle",
    })

    mock_redis = _make_mock_redis(
        challenger_keys=[
            "ml:model:xgboost_signal_reliance:challenger",
        ],
        get_returns={
            ":challenger": b"fake_challenger_bytes",
            ":meta": meta_bytes,
        },
    )

    fake_model = _make_simple_model()

    with (
        patch("src.ml.model_server.Redis") as MockRedis,
        patch.object(
            __import__("src.ml.model_server", fromlist=["ModelServer"]).ModelServer,
            "_deserialize",
            return_value=fake_model,
        ),
    ):
        MockRedis.from_url = MagicMock(return_value=mock_redis)

        from src.ml.model_server import ModelServer

        server = ModelServer(redis_url="redis://fake:6379/4")
        server._redis = mock_redis

        await server.load_challengers()

    assert "xgboost_signal_reliance" in server._challengers
    assert server._challenger_versions.get("xgboost_signal_reliance") == "challenger-v1"


@pytest.mark.asyncio()
async def test_load_challengers_handles_empty() -> None:
    """No challenger keys in Redis -> _challengers stays empty."""
    mock_redis = _make_mock_redis(challenger_keys=[])

    with patch("src.ml.model_server.Redis") as MockRedis:
        MockRedis.from_url = MagicMock(return_value=mock_redis)

        from src.ml.model_server import ModelServer

        server = ModelServer(redis_url="redis://fake:6379/4")
        server._redis = mock_redis

        await server.load_challengers()

    assert len(server._challengers) == 0
