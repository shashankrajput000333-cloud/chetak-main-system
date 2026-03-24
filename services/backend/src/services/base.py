"""Service layer ABCs — pure Q-Logic contracts.

Every service ABC here has **ZERO** imports from ``redis``, ``asyncpg``,
``aiokafka``, ``httpx``, or any other infrastructure library.  Services
accept repository ABCs and protocol-typed adapters via constructor DI.

Naming convention: ``<Domain>Service`` (ABC) → ``<Domain>ServiceImpl``
(concrete, in ``services/impl/``).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol, runtime_checkable

# ---------------------------------------------------------------------------
# Adapter Protocols (infrastructure injected into services)
# ---------------------------------------------------------------------------


@runtime_checkable
class RedisReader(Protocol):
    """Read-only Redis access — injected into services that need cache reads."""

    async def get(self, db: int, key: str) -> str | None: ...
    async def hgetall(self, db: int, key: str) -> dict[str, str]: ...
    async def scan_keys(self, db: int, pattern: str) -> list[str]: ...
    async def lrange(self, db: int, key: str, start: int, stop: int) -> list[str]: ...
    async def smembers(self, db: int, key: str) -> set[str]: ...


@runtime_checkable
class RedisWriter(Protocol):
    """Write-side Redis access — for pub/sub and cache writes."""

    async def set(self, db: int, key: str, value: str, *, ttl: int | None = None) -> None: ...
    async def publish(self, db: int, channel: str, message: str) -> None: ...
    async def delete(self, db: int, key: str) -> None: ...


@runtime_checkable
class EventPublisher(Protocol):
    """Publishes domain events to the messaging layer (Kafka/Redis)."""

    async def publish(self, topic: str, payload: dict[str, Any]) -> None: ...


@runtime_checkable
class TaskDispatcher(Protocol):
    """Dispatches background tasks (Celery)."""

    def send_task(self, name: str, args: tuple = (), kwargs: dict | None = None, queue: str = "celery") -> str: ...


# ---------------------------------------------------------------------------
# Service Result DTOs (returned by services, consumed by mappers/endpoints)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StrategyDetail:
    """Service-level strategy representation."""

    strategy_id: str
    name: str
    strategy_type: str
    symbols: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    risk_budget: float = 20_000.0
    max_position_size: int = 100
    created_at: int = 0
    updated_at: int = 0


@dataclass(frozen=True, slots=True)
class PositionSummary:
    """Aggregated net position for a symbol."""

    symbol: str
    side: str
    quantity: int
    avg_price: float
    cost: float


@dataclass(frozen=True, slots=True)
class PnLSummary:
    """Per-strategy or per-trade PnL result."""

    strategy_id: str
    total_pnl: float
    trade_count: int
    win_count: int
    loss_count: int
    win_rate: float


@dataclass(frozen=True, slots=True)
class DrawdownResult:
    """Drawdown analysis result."""

    max_drawdown_pct: float
    current_drawdown_pct: float
    peak_value: float
    dates: list[str] = field(default_factory=list)
    underwater_curve: list[float] = field(default_factory=list)
    cumulative_pnl: list[float] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RollingMetrics:
    """Rolling performance metrics for different windows."""

    window_days: int
    sharpe: float
    sortino: float
    calmar: float
    total_return: float


@dataclass(frozen=True, slots=True)
class RegimeInfo:
    """Market regime snapshot."""

    regime: str
    confidence: float
    hurst: float
    updated_at: str = ""


@dataclass(frozen=True, slots=True)
class OTRStatus:
    """Order-to-Trade Ratio status."""

    ratio: float
    status: str  # "ok", "warning", "critical"
    orders: int = 0
    trades: int = 0


@dataclass(frozen=True, slots=True)
class SystemHealthResult:
    """Infrastructure health snapshot."""

    overall: str  # "healthy", "degraded", "down"
    database: bool
    redis: bool
    kafka: bool
    services: dict[str, bool] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class MlPipelineState:
    """ML pipeline status snapshot."""

    status: str
    models: list[dict[str, Any]] = field(default_factory=list)
    anomaly_symbols: dict[str, Any] = field(default_factory=dict)
    drift: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AllocationResult:
    """AutoPilot allocation summary."""

    total_budget: float
    active_capital: float
    cash: float
    entries: list[dict[str, Any]] = field(default_factory=list)
    by_strategy_type: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class JournalEntry:
    """Trade journal entry."""

    id: int
    user_id: str
    strategy_id: str = ""
    order_id: str = ""
    title: str = ""
    body: str = ""
    sentiment: str = "neutral"
    tags: list[str] = field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CandleData:
    """OHLCV candle data point."""

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int


# ---------------------------------------------------------------------------
# Service ABCs
# ---------------------------------------------------------------------------


class StrategyService(ABC):
    """Manages strategy CRUD, versioning, and hot-reload signaling."""

    @abstractmethod
    async def list_strategies(self, *, enabled: bool | None = None) -> list[StrategyDetail]: ...

    @abstractmethod
    async def get_strategy(self, strategy_id: str) -> StrategyDetail: ...

    @abstractmethod
    async def create_strategy(self, name: str, strategy_type: str, **kwargs: Any) -> StrategyDetail: ...

    @abstractmethod
    async def update_strategy(self, strategy_id: str, **fields: Any) -> StrategyDetail: ...

    @abstractmethod
    async def delete_strategy(self, strategy_id: str) -> None: ...

    @abstractmethod
    async def enable_strategy(self, strategy_id: str) -> StrategyDetail: ...

    @abstractmethod
    async def disable_strategy(self, strategy_id: str) -> StrategyDetail: ...

    @abstractmethod
    async def get_strategy_metrics(self, strategy_id: str) -> PnLSummary: ...

    @abstractmethod
    async def get_regime_performance(self, strategy_id: str) -> list[dict[str, Any]]: ...


class TradingService(ABC):
    """Order placement, position aggregation, live PnL."""

    @abstractmethod
    async def list_positions(self) -> list[PositionSummary]: ...

    @abstractmethod
    async def get_live_pnl(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_order_latency(self, order_id: str) -> dict[str, Any]: ...

    @abstractmethod
    async def get_order_decision(self, order_id: str) -> dict[str, Any]: ...

    @abstractmethod
    async def submit_manual_order(
        self, *, symbol: str, side: str, quantity: int,
        price: Decimal, order_type: str = "MARKET", user_id: str = "",
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def close_position(self, *, symbol: str, user_id: str = "") -> dict[str, Any]: ...

    @abstractmethod
    async def run_reconciliation(self) -> dict[str, Any]: ...


class RiskService(ABC):
    """Risk computations: VaR, stress testing, concentration, correlations."""

    @abstractmethod
    async def compute_var(self, **params: Any) -> dict[str, Any]: ...

    @abstractmethod
    async def run_stress_test(self, scenarios: list[dict[str, Any]]) -> dict[str, Any]: ...

    @abstractmethod
    async def get_concentration(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_correlations(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_regime(self) -> RegimeInfo: ...

    @abstractmethod
    async def get_otr(self) -> OTRStatus: ...

    @abstractmethod
    async def get_risk_metrics(self) -> dict[str, Any]: ...


class AnalyticsService(ABC):
    """Performance attribution, drawdown, rolling metrics, time-of-day analysis."""

    @abstractmethod
    async def get_attribution(self, **params: Any) -> dict[str, Any]: ...

    @abstractmethod
    async def get_monthly_pnl(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_by_strategy(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_drawdown(self) -> DrawdownResult: ...

    @abstractmethod
    async def get_rolling_metrics(self, windows: list[int] | None = None) -> list[RollingMetrics]: ...

    @abstractmethod
    async def get_returns_histogram(self, num_bins: int = 20) -> dict[str, Any]: ...

    @abstractmethod
    async def get_sentiment(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_fill_quality(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_correlation_risk(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_time_of_day(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_regime_equity_curve(
        self, strategy_id: str, days: int = 30,
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def get_tearsheet(
        self, strategy_id: str, start_date: str | None = None,
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def get_qq_plot(
        self, strategy_id: str, return_type: str = "daily",
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def get_strategy_funnel(
        self, strategy_id: str, days: int = 30,
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def get_yearly_returns(self, strategy_id: str) -> dict[str, Any]: ...

    @abstractmethod
    async def get_decision_audit(self, order_id: str) -> dict[str, Any]: ...


class MarketDataService(ABC):
    """OHLCV candles, gap detection, pipeline status, bhavcopy."""

    @abstractmethod
    async def get_candles(
        self, symbol: str, interval: str = "1m",
        start: str | None = None, end: str | None = None,
        limit: int = 5000,
    ) -> list[CandleData]: ...

    @abstractmethod
    async def detect_gaps(self, symbol: str, interval: str = "1m", date: str | None = None) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_pipeline_status(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_fundamentals(self, symbol: str) -> dict[str, Any]: ...

    @abstractmethod
    async def get_bhavcopy(self, date: str | None = None) -> dict[str, Any]: ...

    @abstractmethod
    async def get_premarket_scanner(self, date: str | None = None) -> dict[str, Any]: ...


class InstrumentService(ABC):
    """Instrument master search and lookup."""

    @abstractmethod
    async def search(self, q: str, exchange: str = "NSE", segment: str | None = None, limit: int = 50) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_metadata(self, symbol: str) -> dict[str, Any] | None:
        """Return instrument metadata for a specific symbol, or None if not found."""
        ...


class JournalService(ABC):
    """Trade journal CRUD with user isolation."""

    @abstractmethod
    async def list_entries(
        self, user_id: str, *, strategy_id: str | None = None,
        order_id: str | None = None, tag: str | None = None, limit: int = 100,
    ) -> list[JournalEntry]: ...

    @abstractmethod
    async def create_entry(self, user_id: str, **fields: Any) -> JournalEntry: ...

    @abstractmethod
    async def get_entry(self, entry_id: int, user_id: str) -> JournalEntry: ...

    @abstractmethod
    async def update_entry(self, entry_id: int, user_id: str, **fields: Any) -> JournalEntry: ...

    @abstractmethod
    async def delete_entry(self, entry_id: int, user_id: str) -> None: ...


class MLService(ABC):
    """ML pipeline monitoring: drift, anomaly, calibration, inference history."""

    @abstractmethod
    async def get_pipeline_status(self) -> MlPipelineState: ...

    @abstractmethod
    async def get_drift_status(self, strategy_id: str) -> dict[str, Any]: ...

    @abstractmethod
    async def get_inference_history(self, strategy_id: str, last_n: int = 50) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_anomaly_state(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_calibration(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_regime_state(self) -> dict[str, Any]: ...


class IntelligenceService(ABC):
    """AutoPilot: leaderboard, allocation, ML comparison, overrides."""

    @abstractmethod
    async def get_leaderboard(self, date: str | None = None) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_allocation(self, date: str | None = None) -> AllocationResult: ...

    @abstractmethod
    async def get_ml_comparison(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_autopilot_log(self, start: int = 0, limit: int = 50) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def create_override(self, strategy_type: str, symbol: str, allocation: float) -> dict[str, Any]: ...

    @abstractmethod
    async def get_config(self) -> dict[str, Any]: ...

    @abstractmethod
    async def update_config(self, **fields: Any) -> dict[str, Any]: ...


class SystemService(ABC):
    """System health, dashboard summary, pipeline observability."""

    @abstractmethod
    async def get_health(self) -> SystemHealthResult: ...

    @abstractmethod
    async def get_dashboard_summary(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_pipeline_status(self, date: str) -> dict[str, Any]: ...


class BacktestService(ABC):
    """Proxy to simulation engine (arena)."""

    @abstractmethod
    async def run_backtest(self, config: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    async def get_result(self, result_id: str) -> dict[str, Any]: ...

    @abstractmethod
    async def list_results(self) -> list[dict[str, Any]]: ...


# ---------------------------------------------------------------------------
# Alpha Pyramid Service ABCs
# ---------------------------------------------------------------------------


class AlphaReadService(ABC):
    """Reads alpha pyramid state — universe rankings, layer attribution."""

    @abstractmethod
    async def get_universe_rankings(self, limit: int = 20) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_layer_attribution(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_signal_pipeline_status(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_model_comparison(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_sector_heatmap(self) -> dict[str, Any]: ...


class FeatureStoreReadService(ABC):
    """Reads feature store state — freshness, coverage, versions."""

    @abstractmethod
    async def get_feature_status(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_feature_importance(self, model_version: str | None = None) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_feature_freshness(self) -> dict[str, Any]: ...


class ReconciliationReadService(ABC):
    """Reads alpha reconciliation data — backtest vs live comparison."""

    @abstractmethod
    async def get_reconciliation(self, days: int = 30) -> dict[str, Any]: ...

    @abstractmethod
    async def get_backtest_comparison(self) -> dict[str, Any]: ...

    @abstractmethod
    async def get_alpha_decay(self, strategy_id: str | None = None) -> dict[str, Any]: ...
