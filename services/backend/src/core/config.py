"""Backend configuration (Pod 5) via Pydantic Settings.

All environment variables prefixed with BACKEND_ (e.g. BACKEND_DATABASE_URL).
Extends ChetakBaseSettings for shared Redis/Kafka/Postgres config.
"""
from __future__ import annotations

from chetak_config_common.base import ChetakBaseSettings


class BackendConfig(ChetakBaseSettings):
    """Pod 5 configuration."""

    # Database
    database_url: str = "postgresql://chetak:chetak@timescaledb:5432/trading_db"
    db_pool_min: int = 5
    db_pool_max: int = 20
    # Auth
    jwt_secret: str = "change-me-in-production"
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
    feed_grpc_host: str = "feed-processor"
    feed_grpc_port: int = 50051
    # Engine
    engine_redis_channel: str = "orders:new"
    # Environment
    environment: str = "development"
    log_level: str = "INFO"

    model_config = {"env_prefix": "BACKEND_", "env_file": ".env", "extra": "ignore"}
