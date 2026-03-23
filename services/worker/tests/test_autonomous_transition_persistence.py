"""Tests for autonomous transition persistence — worker drain + DB write."""
from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest

from src.tasks.fill_persistence import (
    _write_transition_to_db,
)


def _sample_fields() -> dict:
    """Sample Redis Stream fields (all string values)."""
    return {
        "manager": "adaptive_risk",
        "entity_id": "global",
        "from_state": "normal",
        "to_state": "cautious",
        "trigger": "vol_spike",
        "reason": "annualized vol > 25%",
        "actor": "autonomous:adaptive_risk",
        "timestamp_ms": "1711200000000",
        "metrics_snapshot": orjson.dumps({"annualized_vol": 0.28}).decode(),
        "guards_evaluated": orjson.dumps(["vol_threshold"]).decode(),
        "guards_passed": orjson.dumps(["vol_threshold"]).decode(),
    }


def _make_pool() -> MagicMock:
    """Create mock asyncpg pool."""
    conn = AsyncMock()
    conn.execute = AsyncMock()

    acq = AsyncMock()
    acq.__aenter__ = AsyncMock(return_value=conn)
    acq.__aexit__ = AsyncMock(return_value=None)

    pool = MagicMock()
    pool.acquire = MagicMock(return_value=acq)
    return pool, conn


class TestWriteTransitionToDB:
    @pytest.mark.asyncio
    async def test_inserts_all_fields(self) -> None:
        """All transition fields should be passed to INSERT."""
        pool, conn = _make_pool()
        fields = _sample_fields()

        await _write_transition_to_db(pool, fields)

        conn.execute.assert_called_once()
        call_args = conn.execute.call_args.args
        sql = call_args[0]
        assert "INSERT INTO autonomous_transitions" in sql
        assert call_args[1] == "adaptive_risk"       # manager
        assert call_args[2] == "global"               # entity_id
        assert call_args[3] == "normal"               # from_state
        assert call_args[4] == "cautious"             # to_state
        assert call_args[5] == "vol_spike"            # trigger
        assert call_args[6] == "annualized vol > 25%" # reason
        assert call_args[7] == "autonomous:adaptive_risk"  # actor

    @pytest.mark.asyncio
    async def test_timestamp_converted_to_datetime(self) -> None:
        """Epoch ms should be converted to TIMESTAMPTZ datetime."""
        pool, conn = _make_pool()
        fields = _sample_fields()

        await _write_transition_to_db(pool, fields)

        call_args = conn.execute.call_args.args
        ts = call_args[11]  # $11 = timestamp
        assert isinstance(ts, datetime)
        assert ts.tzinfo is not None  # Must be timezone-aware

    @pytest.mark.asyncio
    async def test_metrics_snapshot_is_jsonb(self) -> None:
        """metrics_snapshot should be serialized as JSON string for JSONB column."""
        pool, conn = _make_pool()
        fields = _sample_fields()

        await _write_transition_to_db(pool, fields)

        call_args = conn.execute.call_args.args
        metrics = call_args[8]  # $8 = metrics_snapshot
        parsed = orjson.loads(metrics)
        assert parsed["annualized_vol"] == 0.28

    @pytest.mark.asyncio
    async def test_guards_are_text_arrays(self) -> None:
        """guards_evaluated and guards_passed should be Python lists (TEXT[] columns)."""
        pool, conn = _make_pool()
        fields = _sample_fields()

        await _write_transition_to_db(pool, fields)

        call_args = conn.execute.call_args.args
        guards_eval = call_args[9]   # $9 = guards_evaluated
        guards_pass = call_args[10]  # $10 = guards_passed
        assert isinstance(guards_eval, list)
        assert isinstance(guards_pass, list)
        assert guards_eval == ["vol_threshold"]

    @pytest.mark.asyncio
    async def test_malformed_json_defaults_to_empty(self) -> None:
        """Invalid JSON in metrics/guards should default to empty."""
        pool, conn = _make_pool()
        fields = _sample_fields()
        fields["metrics_snapshot"] = "INVALID_JSON{"
        fields["guards_evaluated"] = "NOT_JSON"
        fields["guards_passed"] = ""

        await _write_transition_to_db(pool, fields)

        call_args = conn.execute.call_args.args
        metrics = orjson.loads(call_args[8])
        assert metrics == {}
        assert call_args[9] == []  # guards_evaluated
        assert call_args[10] == []  # guards_passed

    @pytest.mark.asyncio
    async def test_zero_timestamp_uses_now(self) -> None:
        """timestamp_ms=0 should default to current time."""
        pool, conn = _make_pool()
        fields = _sample_fields()
        fields["timestamp_ms"] = "0"

        await _write_transition_to_db(pool, fields)

        call_args = conn.execute.call_args.args
        ts = call_args[11]
        assert isinstance(ts, datetime)
        # Should be very recent (within last 10 seconds)
        assert (datetime.now(UTC) - ts).total_seconds() < 10


class TestStreamNameContract:
    """Verify stream name matches between brain publisher and worker consumer."""

    def test_stream_name_matches_publisher(self) -> None:
        """Worker stream name must match brain's TransitionPersistPublisher."""
        from src.tasks.fill_persistence import _STREAM_TRANSITIONS

        assert _STREAM_TRANSITIONS == "autonomous:transitions:persist"
