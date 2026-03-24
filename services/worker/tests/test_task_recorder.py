"""Tests for pipeline task execution recorder.

Tests the record-building logic and signal handler behavior.
The actual Redis write is mocked since tests don't have a Redis instance.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import orjson


class TestBuildRecord:
    """Tests for _build_record (pure function, no I/O)."""

    def test_completed_record(self) -> None:
        from src.tasks.task_recorder import _build_record

        raw = _build_record(
            "worker.sync_instruments",
            "abc-123",
            status="completed",
            duration_ms=3400.123,
            result_summary={"symbols": 52341},
        )
        record = orjson.loads(raw)

        assert record["task_name"] == "worker.sync_instruments"
        assert record["task_id"] == "abc-123"
        assert record["status"] == "completed"
        assert record["duration_ms"] == 3400.1
        assert record["result_summary"] == {"symbols": 52341}
        assert record["error"] is None
        assert record["skip_reason"] is None
        assert isinstance(record["timestamp_ms"], int)
        assert record["timestamp_ms"] > 0

    def test_failed_record(self) -> None:
        from src.tasks.task_recorder import _build_record

        raw = _build_record(
            "worker.health_check",
            "def-456",
            status="failed",
            error="ConnectionRefused: Redis unavailable",
        )
        record = orjson.loads(raw)

        assert record["status"] == "failed"
        assert "ConnectionRefused" in record["error"]

    def test_skipped_record(self) -> None:
        from src.tasks.task_recorder import _build_record

        raw = _build_record(
            "worker.eod_settlement",
            "ghi-789",
            status="skipped",
            skip_reason="holiday",
        )
        record = orjson.loads(raw)

        assert record["status"] == "skipped"
        assert record["skip_reason"] == "holiday"

    def test_revoked_record(self) -> None:
        from src.tasks.task_recorder import _build_record

        raw = _build_record("worker.train_model", "jkl-012", status="revoked")
        record = orjson.loads(raw)

        assert record["status"] == "revoked"

    def test_empty_summary(self) -> None:
        from src.tasks.task_recorder import _build_record

        raw = _build_record("t", "id", status="completed")
        record = orjson.loads(raw)

        assert record["result_summary"] == {}

    def test_error_truncation(self) -> None:
        from src.tasks.task_recorder import _build_record

        # Error text longer than 500 chars should still be accepted
        # (truncation happens in signal handler, not _build_record)
        long_error = "x" * 1000
        raw = _build_record("t", "id", status="failed", error=long_error)
        record = orjson.loads(raw)

        assert record["error"] == long_error


class TestWriteRecord:
    """Tests for _write_record (Redis I/O, mocked)."""

    def test_write_calls_redis(self) -> None:
        """_write_record pushes to Redis and sets TTL."""
        from src.tasks.task_recorder import _build_record, _write_record

        mock_redis = AsyncMock()
        mock_redis.rpush = AsyncMock()
        mock_redis.expire = AsyncMock()
        mock_redis.aclose = AsyncMock()

        record = _build_record("test.task", "id-1", status="completed")

        with patch("src.db.get_redis", new_callable=AsyncMock, return_value=mock_redis):
            _write_record(record)

        mock_redis.rpush.assert_called_once()
        mock_redis.expire.assert_called_once()
        mock_redis.aclose.assert_called_once()

    def test_write_failure_is_silent(self) -> None:
        """Redis write failure does not raise."""
        from src.tasks.task_recorder import _build_record, _write_record

        record = _build_record("test.task", "id-2", status="completed")

        with patch("src.db.get_redis", new_callable=AsyncMock, side_effect=Exception("no redis")):
            # Should not raise
            _write_record(record)


class TestSignalHandlers:
    """Tests for Celery signal handler functions."""

    def test_on_task_postrun_completed(self) -> None:
        """Postrun handler builds a completed record."""
        from src.tasks.task_recorder import on_task_postrun

        sender = MagicMock()
        sender.name = "worker.sync_instruments"

        with patch("src.tasks.task_recorder._write_record") as mock_write:
            on_task_postrun(
                sender=sender,
                task_id="abc-123",
                retval={"symbols": 100},
                state="SUCCESS",
            )

        mock_write.assert_called_once()
        record = orjson.loads(mock_write.call_args[0][0])
        assert record["task_name"] == "worker.sync_instruments"
        assert record["status"] == "completed"
        assert record["result_summary"]["symbols"] == 100

    def test_on_task_postrun_none_sender_ignored(self) -> None:
        """Postrun handler ignores None sender."""
        from src.tasks.task_recorder import on_task_postrun

        with patch("src.tasks.task_recorder._write_record") as mock_write:
            on_task_postrun(sender=None, task_id="x", retval=None, state="SUCCESS")

        mock_write.assert_not_called()

    def test_on_task_postrun_non_dict_retval(self) -> None:
        """Non-dict return values are stringified."""
        from src.tasks.task_recorder import on_task_postrun

        sender = MagicMock()
        sender.name = "worker.health_check"

        with patch("src.tasks.task_recorder._write_record") as mock_write:
            on_task_postrun(
                sender=sender,
                task_id="def-456",
                retval="all good",
                state="SUCCESS",
            )

        record = orjson.loads(mock_write.call_args[0][0])
        assert record["result_summary"]["result"] == "all good"

    def test_on_task_failure(self) -> None:
        """Failure handler records error text."""
        from src.tasks.task_recorder import on_task_failure

        sender = MagicMock()
        sender.name = "worker.train_model"

        with patch("src.tasks.task_recorder._write_record") as mock_write:
            on_task_failure(
                sender=sender,
                task_id="ghi-789",
                exception=ValueError("bad input"),
            )

        record = orjson.loads(mock_write.call_args[0][0])
        assert record["status"] == "failed"
        assert "bad input" in record["error"]
        assert record["task_name"] == "worker.train_model"

    def test_on_task_failure_none_sender_ignored(self) -> None:
        """Failure handler ignores None sender."""
        from src.tasks.task_recorder import on_task_failure

        with patch("src.tasks.task_recorder._write_record") as mock_write:
            on_task_failure(sender=None, task_id="x", exception=ValueError("err"))

        mock_write.assert_not_called()

    def test_on_task_revoked(self) -> None:
        """Revoked handler records revocation."""
        from src.tasks.task_recorder import on_task_revoked

        sender = MagicMock()
        sender.name = "worker.auto_backtest"
        request = MagicMock()
        request.id = "jkl-012"

        with patch("src.tasks.task_recorder._write_record") as mock_write:
            on_task_revoked(sender=sender, request=request, terminated=False)

        record = orjson.loads(mock_write.call_args[0][0])
        assert record["status"] == "revoked"
        assert record["task_id"] == "jkl-012"
        assert record["task_name"] == "worker.auto_backtest"

    def test_on_task_postrun_large_dict_retval_truncated(self) -> None:
        """Large dict return values are truncated to 20 keys."""
        from src.tasks.task_recorder import on_task_postrun

        sender = MagicMock()
        sender.name = "worker.big_result"

        big_retval = {f"key_{i}": i for i in range(50)}

        with patch("src.tasks.task_recorder._write_record") as mock_write:
            on_task_postrun(
                sender=sender,
                task_id="big-1",
                retval=big_retval,
                state="SUCCESS",
            )

        record = orjson.loads(mock_write.call_args[0][0])
        assert len(record["result_summary"]) <= 20
