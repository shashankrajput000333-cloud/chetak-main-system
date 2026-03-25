"""Backend configuration (Pod 5) via Pydantic Settings.

All environment variables prefixed with BACKEND_ (e.g. BACKEND_DATABASE_URL).
Extends ChetakBaseSettings for shared Redis/Kafka/Postgres config.
"""
from __future__ import annotations

from pydantic import AliasChoices, Field, model_validator

from chetak_config_common.base import ChetakBaseSettings


class BackendConfig(ChetakBaseSettings):
    """Pod 5 configuration."""

    # Broker config JSON path (reads CHETAK_CONFIG_PATH or BACKEND_CONFIG_PATH)
    config_path: str = Field(
        default="config.json",
        validation_alias=AliasChoices("CHETAK_CONFIG_PATH", "BACKEND_CONFIG_PATH"),
    )
    # Database
    database_url: str = "postgresql+asyncpg://chetak:change-me-local@vault:5432/trading_db"
    db_pool_min: int = 5
    db_pool_max: int = 20
    db_command_timeout: float = 30.0
    db_statement_cache_size: int = 100
    # Auth
    jwt_secret: str = "change-me-in-production"
    jwt_previous_secret: str = ""  # Set during key rotation to accept old tokens
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 15
    jwt_refresh_days: int = 7
    trading_pin: str = "1234"
    auth_admin_users: str = "admin"
    auth_viewer_users: str = "viewer"
    session_revoke_channel: str = "auth:session_revoked"
    csrf_enforce: bool = True
    csrf_cookie_name: str = "csrf_token"
    csrf_header_name: str = "X-CSRF-Token"
    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    # Feed processor gRPC
    feed_grpc_host: str = "scout"
    feed_grpc_port: int = 50051
    # Event Sourcing (Kafka)
    kafka_event_topic_orders: str = "trading.events.orders"
    kafka_event_topic_positions: str = "trading.events.positions"
    event_publishing_enabled: bool = True
    # Engine
    engine_redis_channel: str = "orders:new"
    order_transport: str = "pubsub"  # "pubsub" or "stream"
    # Simulation service (arena) URL for paper trading proxy
    arena_url: str = "http://arena:8003"
    # Environment
    environment: str = "development"
    log_level: str = "INFO"
    # OpenTelemetry
    otlp_endpoint: str = ""
    otlp_service_name: str = "chetak-backend"
    otlp_insecure: bool = True
    tracing_enabled: bool = False

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> BackendConfig:
        if self.environment.lower() == "production":
            if self.jwt_secret in {"change-me-in-production", "change-me-local-jwt"}:
                raise ValueError("BACKEND_JWT_SECRET must be set to a strong value in production")
            if self.trading_pin == "1234":
                raise ValueError("BACKEND_TRADING_PIN must not use default value in production")
        return self

    model_config = {"env_prefix": "BACKEND_", "env_file": ".env", "extra": "ignore"}
