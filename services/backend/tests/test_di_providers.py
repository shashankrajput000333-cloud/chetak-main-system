"""Verify new DI providers exist and return expected types."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException


def _make_request(**state_attrs):
    """Create mock request with given app.state attributes."""
    request = MagicMock()
    for key, val in state_attrs.items():
        setattr(request.app.state, key, val)
    return request


def _make_bare_request():
    """Create mock request with empty app.state (no attributes)."""
    request = MagicMock(spec=[])
    request.app = MagicMock()
    request.app.state = MagicMock(spec=[])
    return request


def test_get_oms_gateway_returns_gateway():
    from src.api.deps import get_oms_gateway
    gw = MagicMock(name="gateway")
    result = get_oms_gateway(_make_request(oms_gateway=gw))
    assert result is gw


def test_get_oms_gateway_returns_none_when_missing():
    from src.api.deps import get_oms_gateway
    result = get_oms_gateway(_make_bare_request())
    assert result is None


def test_get_redis_reader_returns_adapter():
    from src.api.deps import get_redis_reader
    result = get_redis_reader(_make_request(redis_manager=MagicMock()))
    assert result is not None


def test_get_redis_writer_returns_adapter():
    from src.api.deps import get_redis_writer
    result = get_redis_writer(_make_request(redis_manager=MagicMock()))
    assert result is not None


def test_get_redis_reader_returns_none_without_manager():
    from src.api.deps import get_redis_reader
    result = get_redis_reader(_make_bare_request())
    assert result is None


def test_get_broker_token_store_returns_dict():
    from src.api.deps import get_broker_token_store
    tokens = {"fyers": MagicMock()}
    result = get_broker_token_store(_make_request(broker_tokens=tokens))
    assert result is tokens


def test_get_broker_token_store_returns_empty_when_missing():
    from src.api.deps import get_broker_token_store
    result = get_broker_token_store(_make_bare_request())
    assert result == {}


def test_get_arena_client_returns_client():
    from src.api.deps import get_arena_client
    client = MagicMock(name="httpx_client")
    result = get_arena_client(_make_request(arena_client=client))
    assert result is client


def test_get_arena_client_raises_503_when_missing():
    from src.api.deps import get_arena_client
    with pytest.raises(HTTPException) as exc_info:
        get_arena_client(_make_bare_request())
    assert exc_info.value.status_code == 503
