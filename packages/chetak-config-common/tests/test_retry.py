"""Tests for async_retry decorator and retry_call helper."""
from __future__ import annotations

import asyncio

import pytest

from chetak_config_common.retry import (
    DEFAULT_RETRYABLE,
    _compute_delay,
    async_retry,
    retry_call,
)


# ── _compute_delay ─────────────────────────────────────────────────


class TestComputeDelay:
    def test_exponential_growth(self) -> None:
        d0 = _compute_delay(0, 0.1, 30.0, jitter=False)
        d1 = _compute_delay(1, 0.1, 30.0, jitter=False)
        d2 = _compute_delay(2, 0.1, 30.0, jitter=False)
        assert d0 == pytest.approx(0.1)
        assert d1 == pytest.approx(0.2)
        assert d2 == pytest.approx(0.4)

    def test_capped_at_max_delay(self) -> None:
        d = _compute_delay(20, 0.1, 5.0, jitter=False)
        assert d == 5.0

    def test_jitter_adds_up_to_25_percent(self) -> None:
        delays = [_compute_delay(0, 1.0, 30.0, jitter=True) for _ in range(100)]
        assert all(1.0 <= d <= 1.25 for d in delays)

    def test_no_jitter_exact(self) -> None:
        d = _compute_delay(3, 0.5, 30.0, jitter=False)
        assert d == pytest.approx(4.0)


# ── retry_call ─────────────────────────────────────────────────────


class TestRetryCall:
    @pytest.mark.asyncio
    async def test_success_on_first_try(self) -> None:
        calls = []

        async def ok():
            calls.append(1)
            return "done"

        result = await retry_call(ok, max_retries=3, base_delay=0.001)
        assert result == "done"
        assert len(calls) == 1

    @pytest.mark.asyncio
    async def test_success_after_failures(self) -> None:
        attempt = 0

        async def flaky():
            nonlocal attempt
            attempt += 1
            if attempt < 3:
                raise ConnectionError("conn refused")
            return "ok"

        result = await retry_call(flaky, max_retries=3, base_delay=0.001, jitter=False)
        assert result == "ok"
        assert attempt == 3

    @pytest.mark.asyncio
    async def test_raises_after_max_retries(self) -> None:
        async def always_fail():
            raise ConnectionError("down")

        with pytest.raises(ConnectionError, match="down"):
            await retry_call(always_fail, max_retries=2, base_delay=0.001, jitter=False)

    @pytest.mark.asyncio
    async def test_non_retryable_raises_immediately(self) -> None:
        calls = []

        async def bad():
            calls.append(1)
            raise ValueError("bad input")

        with pytest.raises(ValueError, match="bad input"):
            await retry_call(bad, max_retries=3, base_delay=0.001)
        assert len(calls) == 1  # No retry for ValueError

    @pytest.mark.asyncio
    async def test_custom_retryable(self) -> None:
        attempt = 0

        async def fail_with_value_error():
            nonlocal attempt
            attempt += 1
            if attempt < 2:
                raise ValueError("retry me")
            return "ok"

        result = await retry_call(
            fail_with_value_error,
            max_retries=3,
            base_delay=0.001,
            retryable=(ValueError,),
        )
        assert result == "ok"
        assert attempt == 2

    @pytest.mark.asyncio
    async def test_on_retry_callback(self) -> None:
        retry_log: list[tuple[int, str, float]] = []

        def on_retry(attempt: int, exc: Exception, delay: float) -> None:
            retry_log.append((attempt, str(exc), delay))

        attempt = 0

        async def flaky():
            nonlocal attempt
            attempt += 1
            if attempt < 3:
                raise OSError("oops")
            return "done"

        await retry_call(
            flaky,
            max_retries=3,
            base_delay=0.01,
            jitter=False,
            on_retry=on_retry,
        )
        assert len(retry_log) == 2
        assert retry_log[0][0] == 1
        assert retry_log[1][0] == 2

    @pytest.mark.asyncio
    async def test_passes_args_and_kwargs(self) -> None:
        async def add(a: int, b: int, extra: int = 0) -> int:
            return a + b + extra

        result = await retry_call(
            add,
            args=(1, 2),
            kwargs={"extra": 10},
            max_retries=0,
        )
        assert result == 13

    @pytest.mark.asyncio
    async def test_zero_retries_means_single_attempt(self) -> None:
        async def fail():
            raise ConnectionError("fail")

        with pytest.raises(ConnectionError):
            await retry_call(fail, max_retries=0, base_delay=0.001)


# ── async_retry decorator ─────────────────────────────────────────


class TestAsyncRetryDecorator:
    @pytest.mark.asyncio
    async def test_decorator_retries(self) -> None:
        attempt = 0

        @async_retry(max_retries=2, base_delay=0.001, jitter=False)
        async def flaky():
            nonlocal attempt
            attempt += 1
            if attempt < 2:
                raise TimeoutError("slow")
            return "ok"

        result = await flaky()
        assert result == "ok"
        assert attempt == 2

    @pytest.mark.asyncio
    async def test_decorator_exhausts_retries(self) -> None:
        @async_retry(max_retries=1, base_delay=0.001, jitter=False)
        async def always_fail():
            raise ConnectionError("dead")

        with pytest.raises(ConnectionError, match="dead"):
            await always_fail()

    @pytest.mark.asyncio
    async def test_decorator_preserves_function_name(self) -> None:
        @async_retry(max_retries=1, base_delay=0.001)
        async def my_function():
            return "hi"

        assert my_function.__name__ == "my_function"

    @pytest.mark.asyncio
    async def test_decorator_with_custom_exceptions(self) -> None:
        attempt = 0

        @async_retry(
            max_retries=2,
            base_delay=0.001,
            retryable=(KeyError,),
            jitter=False,
        )
        async def custom_fail():
            nonlocal attempt
            attempt += 1
            if attempt < 2:
                raise KeyError("missing")
            return "found"

        result = await custom_fail()
        assert result == "found"


# ── DEFAULT_RETRYABLE ─────────────────────────────────────────────


class TestDefaultRetryable:
    def test_includes_standard_network_errors(self) -> None:
        assert ConnectionError in DEFAULT_RETRYABLE
        assert TimeoutError in DEFAULT_RETRYABLE
        assert OSError in DEFAULT_RETRYABLE
        assert asyncio.TimeoutError in DEFAULT_RETRYABLE
