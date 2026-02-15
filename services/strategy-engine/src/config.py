"""Pod 6: Strategy Engine configuration via Pydantic Settings."""

from pydantic_settings import BaseSettings


class EngineConfig(BaseSettings):
    """Strategy Engine + Risk Manager + ML Inference configuration."""

    # gRPC connection to Feed Processor (Pod 4)
    feed_grpc_host: str = "feed-processor"
    feed_grpc_port: int = 50051

    # Database (TimescaleDB)
    database_url: str = "postgresql://chetak:chetak@timescaledb:5432/trading_db"

    # Kafka
    kafka_bootstrap: str = "kafka:9092"

    # Redis connection (Pod 2)
    redis_url: str = "redis://redis:6379"
    redis_tick_db: int = 1
    redis_session_db: int = 2
    redis_ml_db: int = 4

    # Order publishing
    order_channel: str = "orders:new"
    fill_channel: str = "orders:fill"

    # Risk limits
    max_position_size: int = 1000
    max_order_value: float = 500_000.0
    max_price_deviation_pct: float = 5.0
    daily_loss_limit: float = 50_000.0
    max_drawdown_pct: float = 10.0
    max_exposure: float = 2_000_000.0
    kill_switch_heartbeat_timeout_sec: int = 120

    # ML inference
    ml_inference_enabled: bool = True
    ml_confidence_threshold: float = 0.6

    # Metrics
    metrics_port: int = 8002

    model_config = {"env_prefix": "ENGINE_"}
