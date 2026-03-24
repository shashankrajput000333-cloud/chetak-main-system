"""Shared infrastructure config for Chetak Trading Platform."""

from chetak_config_common.base import ChetakBaseSettings
from chetak_config_common.clock import (
    IST,
    MARKET_CLOSE_IST,
    MARKET_OPEN_IST,
    EpochMs,
    elapsed_ns,
    epoch_ms_to_utc,
    floor_to_interval,
    iso_to_epoch_ms,
    now_ms,
    now_utc,
    parse_iso_utc,
    reset_clock,
    set_clock,
    to_ist_date_str,
    to_ist_datetime_str,
    trading_day_bucket_sql,
    trading_day_end_ms,
    trading_day_start_ms,
    utc_to_epoch_ms,
)
from chetak_config_common.health import create_health_router
from chetak_config_common.logging import configure_logging, get_logger
from chetak_config_common.metrics import (
    API_LATENCY_BUCKETS,
    ORDER_LATENCY_BUCKETS,
    TICK_LATENCY_BUCKETS,
)
from chetak_config_common.registry import Registry
from chetak_config_common.retry import async_retry, retry_call
from chetak_config_common.tracing import (
    configure_tracing,
    instrument_fastapi,
    instrument_redis,
    trace_span,
)
from chetak_config_common.trading_defaults import TRADING_DEFAULTS, TradingDefaults

__all__ = [
    "ChetakBaseSettings",
    "create_health_router",
    # Clock (canonical timestamp utilities)
    "EpochMs",
    "IST",
    "MARKET_OPEN_IST",
    "MARKET_CLOSE_IST",
    "now_ms",
    "now_utc",
    "elapsed_ns",
    "epoch_ms_to_utc",
    "utc_to_epoch_ms",
    "parse_iso_utc",
    "iso_to_epoch_ms",
    "to_ist_date_str",
    "to_ist_datetime_str",
    "floor_to_interval",
    "trading_day_start_ms",
    "trading_day_end_ms",
    "trading_day_bucket_sql",
    "set_clock",
    "reset_clock",
    # Metrics (bucket constants only -- per-service metrics define their own names)
    "TICK_LATENCY_BUCKETS",
    "ORDER_LATENCY_BUCKETS",
    "API_LATENCY_BUCKETS",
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
    # Trading defaults
    "TradingDefaults",
    "TRADING_DEFAULTS",
]
