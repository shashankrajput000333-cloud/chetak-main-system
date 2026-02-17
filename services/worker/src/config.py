"""Worker configuration (Pod 7) via ChetakBaseSettings."""
from __future__ import annotations
from chetak_config_common.base import ChetakBaseSettings


class WorkerConfig(ChetakBaseSettings):
    database_url: str = "postgresql+asyncpg://chetak:change-me-local@timescaledb:5432/trading_db"
    redis_url: str = "redis://redis:6379"
    kafka_bootstrap: str = "kafka:9092"
    kafka_group_id: str = "chetak-worker"
    kafka_tick_topic: str = "market-data.ticks"
    batch_size: int = 5000
    batch_timeout_seconds: float = 5.0
    ml_model_prefix: str = "ml:model"
    ml_redis_db: int = 4
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    metrics_port: int = 9100
    model_config = {"env_prefix": "WORKER_", "env_file": ".env", "extra": "ignore"}
