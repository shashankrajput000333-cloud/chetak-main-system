"""Pod 6: Strategy Engine configuration via ChetakBaseSettings."""
from __future__ import annotations

from chetak_config_common.base import ChetakBaseSettings


class EngineConfig(ChetakBaseSettings):
    """Strategy Engine + Risk Manager + ML Inference configuration.

    Inherits Redis, Kafka, Postgres, and metrics_port defaults from
    ChetakBaseSettings.  Override via ENGINE_ env prefix.
    """

    # gRPC connection to Feed Processor (Pod 4)
    feed_grpc_host: str = "scout"
    feed_grpc_port: int = 50051

    # Kafka -- engine-specific override of base field
    kafka_bootstrap: str = "herald:9092"

    # Order publishing (Redis channels)
    order_channel: str = "orders:new"
    fill_channel: str = "orders:fill"
    order_transport: str = "pubsub"  # "pubsub" or "stream"

    # Risk limits
    max_position_size: int = 5
    max_order_value: float = 5_000.0
    max_price_deviation_pct: float = 5.0
    daily_loss_limit: float = 50_000.0
    max_drawdown_pct: float = 10.0
    max_exposure: float = 10_000.0
    kill_switch_heartbeat_timeout_sec: int = 120

    # ML inference
    ml_inference_enabled: bool = True
    ml_confidence_threshold: float = 0.6

    # Anomaly detection (0.0 = auto-compute from chi-squared p99 for feature dims)
    anomaly_threshold: float = 0.0

    # Alpha Pyramid (L1 universe gating)
    alpha_pyramid_mode: str = "disabled"  # "disabled" | "shadow" | "active" | starts disabled, auto-promotes via PyramidModeManager
    universe_poll_interval: int = 900     # seconds between universe refresh (15 min)
    l1_alpha_threshold: float = 0.3       # minimum alpha_score to pass L1 gate

    # Signal aggregator (opt-in: blends rule + ML confidence before sizing)
    use_aggregator: bool = False

    # Multi-timeframe indicators
    indicator_timeframes: list[str] = ["1m", "5m", "15m"]

    # Paper trading
    paper_mode: bool = False
    paper_slippage_bps: float = 5.0  # simulated slippage in basis points
    paper_capital: float = 20_000.0  # starting capital for paper mode

    # Metrics (override base default of 8000)
    metrics_port: int = 8002

    @property
    def database_url(self) -> str:
        """Alias for postgres_url (backward compatibility)."""
        return self.postgres_url

    model_config = {"env_prefix": "ENGINE_"}
