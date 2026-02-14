"""Risk policy configuration matching the risk_policies DDL.

Source: IMPLEMENTATION_BLUEPRINT.md DDL, DOMAIN_ANALYSIS.md R3
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class RiskLevel(str, Enum):
    """Risk severity levels."""

    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"
    HALTED = "halted"


@dataclass(slots=True)
class RiskThresholds:
    """Engine-side risk thresholds (Pod 6 Layer 1-2)."""

    max_position_size: int = 1000
    max_drawdown_pct: float = 5.0
    max_loss_per_trade: float = 5000.0
    daily_loss_limit: float = 25000.0
    max_price_deviation_pct: float = 5.0
    max_exposure_inr: float = 2_000_000.0
    duplicate_order_window_ms: int = 1000


@dataclass(slots=True)
class RiskPolicy:
    """Unified risk policy loaded from the risk_policies table.

    Both Pod 5 (OMS Layer 3) and Pod 6 (Engine Layer 1-2) load from
    this structure every 60 seconds via PolicyLoader.
    """

    scope: str = "global"               # 'global', 'strategy', 'symbol'
    scope_id: str | None = None         # strategy_id or symbol (None for global)

    # Engine-side (Pod 6)
    engine: RiskThresholds | None = None

    # OMS-side (Pod 5 Layer 3)
    rate_limit_per_sec: int = 10
    global_rate_limit_per_sec: int = 20
    per_broker_rate_limit_per_sec: int = 5
    max_order_value_inr: float = 500_000.0
    max_concurrent_orders: int = 100

    # Market hours
    enforce_market_hours: bool = True
    market_open_time: str = "09:15:00"
    market_close_time: str = "15:30:00"
    market_hours_buffer_min: int = 5

    # Kill switch
    kill_switch_enabled: bool = True

    is_active: bool = True

    def __post_init__(self) -> None:
        if self.engine is None:
            self.engine = RiskThresholds()
