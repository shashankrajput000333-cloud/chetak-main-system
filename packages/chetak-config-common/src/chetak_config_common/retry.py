"""Shared async retry utilities for Chetak services.

Replaces 10+ hand-rolled retry/backoff implementations across the codebase
with a single, configurable utility.

Usage as decorator::

    from chetak_config_common.retry import async_retry

    @async_retry(max_retries=3, base_delay=0.1, retryable=(ConnectionError,))
    async def connect_to_broker():
        ...

Usage as inline helper::

    from chetak_config_common.retry import retry_call

    result = await retry_call(
        connect_to_broker,
        max_retries=3,
        base_delay=0.5,
    )
"""
from __future__ import annotations

import asyncio
import functools
import logging
import random
from collections.abc import Callable
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Default retryable exceptions (transient network/IO errors)
DEFAULT_RETRYABLE: tuple[type[BaseException], ...] = (
    ConnectionError,
    TimeoutError,
    OSError,
    asyncio.TimeoutError,
)


def async_retry(
    *,
    max_retries: int = 3,
    base_delay: float = 0.1,
    max_delay: float = 30.0,
    retryable: tuple[type[BaseException], ...] = DEFAULT_RETRYABLE,
    jitter: bool = True,
    on_retry: Callable[[int, Exception, float], Any] | None = None,
) -> Callable:
    """Decorator: retry an async function with exponential backoff.

    Args:
        max_retries: Maximum retry attempts (total calls = max_retries + 1).
        base_delay: Initial delay in seconds before first retry.
        max_delay: Cap on the backoff delay in seconds.
        retryable: Tuple of exception types that trigger a retry.
        jitter: Add random jitter (0-25%) to avoid thundering herd.
        on_retry: Optional callback(attempt, exception, delay) called before
                  each retry sleep.

    Returns:
        Decorated async function with retry logic.
    """

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await retry_call(
                fn,
                args=args,
                kwargs=kwargs,
                max_retries=max_retries,
                base_delay=base_delay,
                max_delay=max_delay,
                retryable=retryable,
                jitter=jitter,
                on_retry=on_retry,
            )

        return wrapper

    return decorator


async def retry_call(
    fn: Callable[..., Any],
    *,
    args: tuple[Any, ...] = (),
    kwargs: dict[str, Any] | None = None,
    max_retries: int = 3,
    base_delay: float = 0.1,
    max_delay: float = 30.0,
    retryable: tuple[type[BaseException], ...] = DEFAULT_RETRYABLE,
    jitter: bool = True,
    on_retry: Callable[[int, Exception, float], Any] | None = None,
) -> Any:
    """Call an async function with retry and exponential backoff.

    Args:
        fn: Async callable to invoke.
        args: Positional arguments for fn.
        kwargs: Keyword arguments for fn.
        max_retries: Maximum retry attempts.
        base_delay: Initial backoff delay in seconds.
        max_delay: Maximum backoff delay in seconds.
        retryable: Exception types that trigger a retry.
        jitter: Add random jitter to backoff.
        on_retry: Optional callback(attempt, exception, delay).

    Returns:
        Return value of fn.

    Raises:
        The last exception if all retries are exhausted.
    """
    kwargs = kwargs or {}
    last_exc: BaseException | None = None

    for attempt in range(max_retries + 1):
        try:
            return await fn(*args, **kwargs)
        except retryable as exc:
            last_exc = exc
            if attempt >= max_retries:
                logger.error(
                    "%s failed after %d retries: %s",
                    fn.__qualname__,
                    max_retries,
                    exc,
                )
                raise
            delay = _compute_delay(attempt, base_delay, max_delay, jitter)
            if on_retry is not None:
                on_retry(attempt + 1, exc, delay)
            else:
                logger.warning(
                    "%s attempt %d/%d failed (%s), retrying in %.3fs",
                    fn.__qualname__,
                    attempt + 1,
                    max_retries + 1,
                    exc,
                    delay,
                )
            await asyncio.sleep(delay)

    # Should not reach here, but satisfy type checker
    assert last_exc is not None
    raise last_exc  # pragma: no cover


def _compute_delay(
    attempt: int,
    base_delay: float,
    max_delay: float,
    jitter: bool,
) -> float:
    """Compute exponential backoff delay with optional jitter."""
    delay = min(base_delay * (2**attempt), max_delay)
    if jitter:
        delay *= 1.0 + random.uniform(0, 0.25)  # noqa: S311
    return delay
