"""Common Pydantic settings shared across all pods."""

from pydantic_settings import BaseSettings


class ChetakBaseSettings(BaseSettings):
    """Base configuration for Chetak services.

    Subclasses should add service-specific fields and set model_config
    with env_prefix (e.g. ENGINE_, FEED_, OMS_).
    """

    # Redis (Pod 2)
    redis_url: str = "redis://redis:6379"
    redis_celery_db: int = 0
    redis_tick_db: int = 1
    redis_session_db: int = 2
    redis_cache_db: int = 3
    redis_ml_db: int = 4
    redis_oms_db: int = 5

    # Kafka (Pod 3)
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_ticks_topic: str = "market-data.ticks"
    kafka_signals_topic: str = "strategy.signals"
    kafka_risk_topic: str = "risk.events"

    # TimescaleDB (Pod 1)
    postgres_url: str = "postgresql://chetak:change-me-local@timescaledb:5432/trading_db"

    # Health / metrics
    metrics_port: int = 8000

    model_config = {"env_prefix": "CHETAK_", "extra": "ignore"}
