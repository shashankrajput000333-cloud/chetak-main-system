"""Shared infrastructure config for Chetak Trading Platform."""

from chetak_config_common.base import ChetakBaseSettings
from chetak_config_common.health import create_health_router
from chetak_config_common.metrics import (
    API_LATENCY_BUCKETS,
    ORDER_LATENCY_BUCKETS,
    TICK_LATENCY_BUCKETS,
    create_api_latency,
    create_error_counter,
    create_order_counter,
    create_order_latency,
    create_tick_counter,
    create_tick_latency,
)
from chetak_config_common.logging import configure_logging, get_logger
from chetak_config_common.registry import Registry
from chetak_config_common.retry import async_retry, retry_call
from chetak_config_common.tracing import (
    configure_tracing,
    instrument_fastapi,
    instrument_redis,
    trace_span,
)

__all__ = [
    "ChetakBaseSettings",
    "create_health_router",
    # Metrics
    "TICK_LATENCY_BUCKETS",
    "ORDER_LATENCY_BUCKETS",
    "API_LATENCY_BUCKETS",
    "create_tick_counter",
    "create_tick_latency",
    "create_order_counter",
    "create_order_latency",
    "create_api_latency",
    "create_error_counter",
    # Tracing
    "configure_tracing",
    "trace_span",
    "instrument_fastapi",
    "instrument_redis",
    # Logging
    "configure_logging",
    "get_logger",
    # Registry
    "Registry",
    # Retry
    "async_retry",
    "retry_call",
]
