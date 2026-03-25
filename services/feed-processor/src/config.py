"""Feed Processor configuration via Pydantic Settings.

All environment variables are prefixed with ``FEED_`` (e.g. ``FEED_GRPC_PORT``).
Broker-specific credentials use the broker name as prefix
(e.g. ``FYERS_ACCESS_TOKEN``).
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings

from chetak_config_common import ChetakBaseSettings


class FeedConfig(ChetakBaseSettings):
    """All feed-processor environment variables (Pod 4)."""

    # ── gRPC ──────────────────────────────────────────────────────────
    grpc_port: int = 50051
    grpc_max_workers: int = 4

    # ── Health / Metrics HTTP server ──────────────────────────────────
    metrics_port: int = 8001

    # ── Redis (DB 1 = tick streams) ───────────────────────────────────
    redis_url: str = "redis://pulse:6379/1"

    # ── Kafka ─────────────────────────────────────────────────────────
    kafka_bootstrap_servers: str = "herald:9092"
    kafka_topic_ticks: str = "market-data.ticks"
    kafka_topic_dlq: str = "market-data.dlq"
    kafka_partitions: int = 6
    kafka_linger_ms: int = 5
    kafka_batch_size: int = 65_536          # 64 KB
    kafka_compression: str = "lz4"

    # ── Feed tuning ───────────────────────────────────────────────────
    max_symbols: int = 500
    tick_buffer_size: int = 10_000          # per-component queue bound
    redis_batch_size: int = 50
    redis_batch_window_ms: int = 5          # max wait before flushing

    # ── Broker toggles ────────────────────────────────────────────────
    fyers_enabled: bool = False
    zerodha_enabled: bool = False
    upstox_enabled: bool = False
    shoonya_enabled: bool = False

    # ── Environment ───────────────────────────────────────────────────
    environment: str = "development"
    log_level: str = "INFO"

    model_config = {"env_prefix": "FEED_", "env_file": ".env", "extra": "ignore"}


class FyersCredentials(BaseSettings):
    """Fyers SDK credentials (env prefix: ``FYERS_``).

    If ``access_token`` is empty but ``fy_id`` / ``totp_key`` / ``pin`` are
    set, the auto-login flow will generate a fresh token at startup.
    """

    access_token: str = ""
    client_id: str = ""
    secret_key: str = ""
    fy_id: str = ""
    totp_key: str = ""
    pin: str = ""
    redirect_uri: str = "https://www.google.com"
    app_type: str = "100"
    litemode: bool = False  # True = LTP-only updates (~50% less bandwidth)

    model_config = {"env_prefix": "FYERS_"}


class ZerodhaCredentials(BaseSettings):
    """Zerodha KiteConnect credentials (env prefix: ``ZERODHA_``)."""

    api_key: str = ""
    access_token: str = ""
    api_secret: str = ""

    model_config = {"env_prefix": "ZERODHA_"}


class UpstoxCredentials(BaseSettings):
    """Upstox SDK credentials (env prefix: ``UPSTOX_``).

    ``api_key`` and ``api_secret`` are required for the OAuth token
    exchange.  ``access_token`` is populated after a successful OAuth flow
    or automatically via the headless TOTP auto-login when ``mobile_number``,
    ``password``, ``pin``, and ``totp_secret`` are all set.
    """

    access_token: str = ""
    api_key: str = ""
    api_secret: str = ""
    api_version: str = "2.0"

    # Auto-login credentials (headless TOTP flow, like Fyers)
    mobile_number: str = ""
    password: str = ""
    pin: str = ""
    totp_secret: str = ""
    redirect_uri: str = "https://www.google.com"

    model_config = {"env_prefix": "UPSTOX_"}


class ShoonyaCredentials(BaseSettings):
    """Shoonya / Finvasia credentials (env prefix: ``SHOONYA_``)."""

    user_id: str = ""
    password: str = ""
    vendor_code: str = ""
    api_secret: str = ""
    totp_secret: str = ""
    imei: str = Field(default="abc1234")

    model_config = {"env_prefix": "SHOONYA_"}
