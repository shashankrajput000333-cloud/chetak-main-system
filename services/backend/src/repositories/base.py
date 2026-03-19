"""Abstract repository interfaces -- the contract between Logic and Adapter.

Logic layer code imports these ABCs only.  Concrete implementations live in
``postgres.py`` (or any other adapter).  Dependency injection wires them at
application startup.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

__all__ = [
    "OrderRepository", "StrategyRepository", "UserRepository",
    "BacktestResultRepository", "WalkForwardResultRepository",
    "PaperTradingSessionRepository", "MonteCarloResultRepository",
    "RiskSnapshotRepository", "PerformanceReportRepository",
    "TradeLogRepository", "MarginSnapshotRepository", "FillRepository",
    "InstrumentRecord", "InstrumentRepository",
    "FundamentalDataRecord", "FundamentalDataRepository",
    "BulkRepository",
]


# ---------------------------------------------------------------------------
# Domain DTOs (pure data, no infra)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OrderRecord:
    """Flat representation of a persisted order."""

    order_id: str
    symbol: str
    side: str
    quantity: int
    price_paisa: int
    order_type: str = "MARKET"
    status: str = "new"
    user_id: str = ""
    strategy_id: str = ""
    broker_order_id: str = ""
    created_at: int = 0
    updated_at: int = 0


@dataclass(frozen=True, slots=True)
class StrategyRecord:
    """Flat representation of a persisted strategy config."""

    strategy_id: str
    name: str
    strategy_type: str
    symbols: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    risk_budget: float = 50_000.0
    max_position_size: int = 100
    created_at: int = 0
    updated_at: int = 0


@dataclass(frozen=True, slots=True)
class UserRecord:
    """Flat representation of a persisted user."""

    user_id: str
    username: str
    email: str
    role: str = "trader"
    hashed_password: str = ""
    trading_pin_hash: str = ""
    created_at: int = 0


# ---------------------------------------------------------------------------
# Repository ABCs
# ---------------------------------------------------------------------------


class OrderRepository(ABC):
    """Interface for order persistence."""

    @abstractmethod
    async def insert(self, order: OrderRecord) -> None:
        """Persist a new order."""
        ...

    @abstractmethod
    async def get_by_id(self, order_id: str) -> OrderRecord | None:
        """Retrieve an order by its ID."""
        ...

    @abstractmethod
    async def list_orders(
        self,
        *,
        symbol: str | None = None,
        status: str | None = None,
        user_id: str | None = None,
        limit: int = 100,
    ) -> list[OrderRecord]:
        """List orders with optional filters."""
        ...

    @abstractmethod
    async def update_status(self, order_id: str, status: str) -> None:
        """Update the status of an order."""
        ...

    @abstractmethod
    async def get_by_ids(self, order_ids: list[str]) -> list[OrderRecord]:
        """Batch-fetch orders by multiple IDs (prevents N+1)."""
        ...

    @abstractmethod
    async def count_active_by_symbol(self, symbol: str) -> int:
        """Count active (non-terminal) orders for a symbol (risk pre-check)."""
        ...


class StrategyRepository(ABC):
    """Interface for strategy config persistence."""

    @abstractmethod
    async def insert(self, strategy: StrategyRecord) -> None:
        """Persist a new strategy config."""
        ...

    @abstractmethod
    async def get_by_id(self, strategy_id: str) -> StrategyRecord | None:
        """Retrieve a strategy by its ID."""
        ...

    @abstractmethod
    async def list_strategies(self, *, enabled: bool | None = None) -> list[StrategyRecord]:
        """List all strategies, optionally filtered by enabled state."""
        ...

    @abstractmethod
    async def update(self, strategy_id: str, **fields: Any) -> None:
        """Update specific fields of a strategy."""
        ...

    @abstractmethod
    async def delete(self, strategy_id: str) -> None:
        """Delete a strategy by ID."""
        ...


class UserRepository(ABC):
    """Interface for user persistence."""

    @abstractmethod
    async def insert(self, user: UserRecord) -> None:
        """Persist a new user."""
        ...

    @abstractmethod
    async def get_by_id(self, user_id: str) -> UserRecord | None:
        """Retrieve a user by ID."""
        ...

    @abstractmethod
    async def get_by_username(self, username: str) -> UserRecord | None:
        """Retrieve a user by username (for auth)."""
        ...

    @abstractmethod
    async def update(self, user_id: str, **fields: Any) -> None:
        """Update specific fields of a user."""
        ...


# ---------------------------------------------------------------------------
# Stream 2 DTOs
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BacktestResultRecord:
    """Persisted backtest result."""

    id: int = 0
    result_uid: str = ""
    strategy_name: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    equity_curve: list[Any] = field(default_factory=list)
    trades: list[Any] = field(default_factory=list)
    status: str = "pending"
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class WalkForwardResultRecord:
    """Persisted walk-forward result."""

    id: int = 0
    result_uid: str = ""
    strategy_name: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    windows: list[Any] = field(default_factory=list)
    aggregated_metrics: dict[str, Any] = field(default_factory=dict)
    status: str = "pending"
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class PaperTradingSessionRecord:
    """Persisted paper trading session."""

    id: int = 0
    session_uid: str = ""
    strategy_name: str = ""
    symbols: list[str] = field(default_factory=list)
    status: str = "created"
    portfolio: dict[str, Any] = field(default_factory=dict)
    initial_capital: float = 1_000_000.0
    started_at: datetime | None = None
    stopped_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class MonteCarloResultRecord:
    """Persisted Monte Carlo result."""

    id: int = 0
    result_uid: str = ""
    backtest_id: int | None = None
    config: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] = field(default_factory=dict)
    status: str = "pending"
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class RiskSnapshotRecord:
    """Persisted risk snapshot."""

    id: int = 0
    snapshot_uid: str = ""
    timestamp: datetime | None = None
    var_result: dict[str, Any] = field(default_factory=dict)
    stress_result: dict[str, Any] = field(default_factory=dict)
    concentration: dict[str, Any] = field(default_factory=dict)
    correlations: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PerformanceReportRecord:
    """Persisted performance report."""

    id: int = 0
    report_uid: str = ""
    period: str = ""
    attribution: dict[str, Any] = field(default_factory=dict)
    monthly: dict[str, Any] = field(default_factory=dict)
    by_strategy: dict[str, Any] = field(default_factory=dict)
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class TradeLogRecord:
    """Persisted trade log entry."""

    id: int = 0
    order_id: str = ""
    trade_id: str = ""
    timestamp: datetime | None = None
    symbol: str = ""
    exchange: str = "NSE"
    segment: str = "EQ"
    side: str = ""
    quantity: int = 0
    fill_price: float = 0.0
    order_type: str = "MARKET"
    status: str = ""
    strategy_id: str = ""
    strategy_name: str = ""
    total_charges: float = 0.0
    net_value: float = 0.0
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class MarginSnapshotRecord:
    """Persisted margin snapshot."""

    id: int = 0
    timestamp: datetime | None = None
    broker: str = ""
    total_available: float = 0.0
    total_used: float = 0.0
    utilization_pct: float = 0.0
    by_strategy: dict[str, Any] = field(default_factory=dict)
    by_segment: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FillRecord:
    """Persisted fill entry."""

    id: int = 0
    fill_id: str = ""
    order_id: str = ""
    strategy_id: str = ""
    symbol: str = ""
    side: str = ""
    quantity: int = 0
    price_paisa: int = 0
    timestamp: datetime | None = None
    broker_fill_id: str = ""


@dataclass(frozen=True, slots=True)
class InstrumentRecord:
    """Instrument master record (NSE equity + F&O)."""

    instrument_id: int = 0
    symbol: str = ""
    exchange: str = "NSE"
    segment: str = "EQ"
    lot_size: int = 1
    tick_size: float = 0.05
    circuit_limit_pct: float = 20.0
    expiry_date: datetime | None = None
    strike_price: float | None = None
    option_type: str | None = None
    sector: str = ""
    isin: str = ""
    is_active: bool = True


# ---------------------------------------------------------------------------
# Stream 2 Repository ABCs
# ---------------------------------------------------------------------------


class BacktestResultRepository(ABC):
    """Interface for backtest result persistence."""

    @abstractmethod
    async def save(self, dto: BacktestResultRecord) -> int: ...

    @abstractmethod
    async def get_by_uid(self, uid: str) -> BacktestResultRecord | None: ...

    @abstractmethod
    async def list_recent(self, limit: int = 20) -> list[BacktestResultRecord]: ...


class WalkForwardResultRepository(ABC):
    """Interface for walk-forward result persistence."""

    @abstractmethod
    async def save(self, dto: WalkForwardResultRecord) -> int: ...

    @abstractmethod
    async def get_by_uid(self, uid: str) -> WalkForwardResultRecord | None: ...

    @abstractmethod
    async def list_recent(self, limit: int = 20) -> list[WalkForwardResultRecord]: ...


class PaperTradingSessionRepository(ABC):
    """Interface for paper trading session persistence."""

    @abstractmethod
    async def save(self, dto: PaperTradingSessionRecord) -> int: ...

    @abstractmethod
    async def get_by_uid(self, uid: str) -> PaperTradingSessionRecord | None: ...

    @abstractmethod
    async def update_status(self, session_uid: str, status: str, portfolio: dict | None = None) -> None: ...

    @abstractmethod
    async def list_sessions(self, status: str | None = None, limit: int = 20) -> list[PaperTradingSessionRecord]: ...


class MonteCarloResultRepository(ABC):
    """Interface for Monte Carlo result persistence."""

    @abstractmethod
    async def save(self, dto: MonteCarloResultRecord) -> int: ...

    @abstractmethod
    async def get_by_uid(self, uid: str) -> MonteCarloResultRecord | None: ...

    @abstractmethod
    async def list_recent(self, limit: int = 20) -> list[MonteCarloResultRecord]: ...


class RiskSnapshotRepository(ABC):
    """Interface for risk snapshot persistence."""

    @abstractmethod
    async def save(self, dto: RiskSnapshotRecord) -> int: ...

    @abstractmethod
    async def get_by_uid(self, uid: str) -> RiskSnapshotRecord | None: ...

    @abstractmethod
    async def list_recent(self, limit: int = 20) -> list[RiskSnapshotRecord]: ...


class PerformanceReportRepository(ABC):
    """Interface for performance report persistence."""

    @abstractmethod
    async def save(self, dto: PerformanceReportRecord) -> int: ...

    @abstractmethod
    async def get_by_uid(self, uid: str) -> PerformanceReportRecord | None: ...

    @abstractmethod
    async def list_recent(self, limit: int = 20) -> list[PerformanceReportRecord]: ...


class TradeLogRepository(ABC):
    """Interface for trade log persistence."""

    @abstractmethod
    async def insert(self, dto: TradeLogRecord) -> int: ...

    @abstractmethod
    async def list_trades(
        self, *, symbol: str | None = None, strategy_id: str | None = None, limit: int = 100,
    ) -> list[TradeLogRecord]: ...

    @abstractmethod
    async def aggregate_monthly_pnl(self) -> list[dict]: ...

    @abstractmethod
    async def aggregate_by_strategy(self) -> list[dict]: ...


class MarginSnapshotRepository(ABC):
    """Interface for margin snapshot persistence."""

    @abstractmethod
    async def insert(self, dto: MarginSnapshotRecord) -> int: ...

    @abstractmethod
    async def list_recent(self, limit: int = 20) -> list[MarginSnapshotRecord]: ...


class FillRepository(ABC):
    """Interface for fill persistence."""

    @abstractmethod
    async def insert(self, dto: FillRecord) -> int: ...

    @abstractmethod
    async def get_by_order_id(self, order_id: str) -> list[FillRecord]: ...

    @abstractmethod
    async def get_by_order_ids(self, order_ids: list[str]) -> dict[str, list[FillRecord]]:
        """Batch-fetch fills for multiple orders (prevents N+1)."""
        ...

    @abstractmethod
    async def list_recent(self, limit: int = 50) -> list[FillRecord]: ...


class InstrumentRepository(ABC):
    """Interface for instrument master data."""

    @abstractmethod
    async def get_by_symbol(
        self, symbol: str, exchange: str = "NSE", segment: str = "EQ",
    ) -> InstrumentRecord | None: ...

    @abstractmethod
    async def get_fo_instrument(
        self,
        symbol: str,
        expiry_date: datetime,
        strike_price: float | None = None,
        option_type: str | None = None,
    ) -> InstrumentRecord | None: ...

    @abstractmethod
    async def list_active(
        self, *, segment: str | None = None, limit: int = 500,
    ) -> list[InstrumentRecord]: ...

    @abstractmethod
    async def upsert(self, record: InstrumentRecord) -> int: ...


# ---------------------------------------------------------------------------
# Fundamental Data
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FundamentalDataRecord:
    """Persisted fundamental data for a symbol."""

    id: int = 0
    symbol: str = ""
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    market_cap: float | None = None
    sector: str = ""
    industry: str = ""
    earnings_date: datetime | None = None
    dividend_yield: float | None = None
    eps: float | None = None
    book_value: float | None = None
    face_value: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    updated_at: datetime | None = None


class FundamentalDataRepository(ABC):
    """Interface for fundamental data persistence."""

    @abstractmethod
    async def get_by_symbol(self, symbol: str) -> FundamentalDataRecord | None: ...

    @abstractmethod
    async def get_sector_peers(self, sector: str, limit: int = 20) -> list[FundamentalDataRecord]: ...

    @abstractmethod
    async def upsert(self, record: FundamentalDataRecord) -> int: ...

    @abstractmethod
    async def list_all(self, limit: int = 500) -> list[FundamentalDataRecord]: ...


# ---------------------------------------------------------------------------
# Bulk Operations
# ---------------------------------------------------------------------------


class BulkRepository(ABC):
    """Interface for high-throughput bulk operations.

    Implementations should use the most efficient path available
    (e.g. asyncpg ``copy_records_to_table`` for PostgreSQL).
    """

    @abstractmethod
    async def bulk_insert(
        self,
        table: str,
        columns: list[str],
        records: list[tuple[Any, ...]],
    ) -> int:
        """Insert multiple rows in a single round-trip.

        Returns the number of rows inserted.
        """
        ...

    @abstractmethod
    async def bulk_upsert(
        self,
        table: str,
        columns: list[str],
        records: list[tuple[Any, ...]],
        conflict_columns: list[str],
    ) -> int:
        """Upsert multiple rows (INSERT ... ON CONFLICT DO UPDATE).

        Returns the number of rows affected.
        """
        ...
