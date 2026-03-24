"""DatabaseReader -- read strategy configs and risk policies from TimescaleDB.

Provides async methods to load configuration at engine startup and
periodically refresh policies.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import asyncpg

from chetak_risk_common.policy import RiskPolicy, RiskThresholds

from ..models import StrategyConfig

logger = logging.getLogger(__name__)


class DatabaseReader:
    """Read strategy configs and risk policies from TimescaleDB.

    Usage::

        reader = DatabaseReader(dsn="postgresql://...")
        await reader.connect()
        strategies = await reader.load_strategies()
        policies = await reader.load_risk_policies()
        await reader.close()
    """

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        """Create asyncpg pool with JSONB codec."""

        async def _init_conn(conn: asyncpg.Connection) -> None:
            await conn.set_type_codec(
                "jsonb",
                encoder=json.dumps,
                decoder=json.loads,
                schema="pg_catalog",
            )

        self._pool = await asyncpg.create_pool(
            self._dsn,
            min_size=1,
            max_size=4,
            command_timeout=30,
            init=_init_conn,
        )
        logger.info("DatabaseReader connected to TimescaleDB")

    async def close(self) -> None:
        """Close pool."""
        if self._pool:
            await self._pool.close()
            self._pool = None
            logger.info("DatabaseReader pool closed")

    async def load_strategies(self) -> list[StrategyConfig]:
        """Load enabled strategies from the strategies table."""
        if self._pool is None:
            raise RuntimeError("DatabaseReader not connected")

        query = """
            SELECT strategy_id, strategy_type, name, parameters, constraints
            FROM strategies
            WHERE is_active = TRUE
        """
        rows = await self._pool.fetch(query)

        configs: list[StrategyConfig] = []
        for row in rows:
            raw_params = row["parameters"] or {}
            raw_constraints = row["constraints"] or {}
            params = json.loads(raw_params) if isinstance(raw_params, str) else dict(raw_params)
            constraints = json.loads(raw_constraints) if isinstance(raw_constraints, str) else dict(raw_constraints)
            symbols = params.get("symbols", constraints.get("symbols", []))
            if isinstance(symbols, str):
                symbols = [s.strip() for s in symbols.split(",") if s.strip()]

            config = StrategyConfig(
                strategy_id=row["strategy_id"],
                name=row["name"] or row["strategy_id"],
                strategy_type=row["strategy_type"],
                symbols=symbols,
                params=params,
                risk_budget=params.get("risk_budget", 20_000.0),
                max_position_size=int(params.get("max_position_size", 100)),
                enabled=True,
            )
            configs.append(config)

        logger.info("Loaded %d strategies from database", len(configs))
        return configs

    async def load_risk_policies(self) -> list[RiskPolicy]:
        """Load active risk policies from the risk_policies table."""
        if self._pool is None:
            raise RuntimeError("DatabaseReader not connected")

        query = """
            SELECT scope, scope_id,
                   max_position_size, max_drawdown_pct, max_loss_per_trade,
                   daily_loss_limit, max_price_deviation_pct, max_exposure_inr,
                   duplicate_order_window_ms,
                   rate_limit_per_sec, global_rate_limit_per_sec,
                   per_broker_rate_limit_per_sec, max_order_value_inr,
                   max_concurrent_orders,
                   enforce_market_hours, market_open_time, market_close_time,
                   market_hours_buffer_min, kill_switch_enabled
            FROM risk_policies
            WHERE is_active = TRUE
        """
        rows = await self._pool.fetch(query)

        policies: list[RiskPolicy] = []
        for row in rows:
            row_dict: dict[str, Any] = dict(row)
            engine = RiskThresholds(
                max_position_size=row_dict.get("max_position_size", 1000),
                max_drawdown_pct=row_dict.get("max_drawdown_pct", 5.0),
                max_loss_per_trade=row_dict.get("max_loss_per_trade", 5000.0),
                daily_loss_limit=row_dict.get("daily_loss_limit", 25000.0),
                max_price_deviation_pct=row_dict.get("max_price_deviation_pct", 5.0),
                max_exposure_inr=row_dict.get("max_exposure_inr", 2_000_000.0),
                duplicate_order_window_ms=row_dict.get(
                    "duplicate_order_window_ms", 1000
                ),
            )
            policy = RiskPolicy(
                scope=row_dict.get("scope", "global"),
                scope_id=row_dict.get("scope_id"),
                engine=engine,
                rate_limit_per_sec=row_dict.get("rate_limit_per_sec", 10),
                global_rate_limit_per_sec=row_dict.get("global_rate_limit_per_sec", 20),
                per_broker_rate_limit_per_sec=row_dict.get(
                    "per_broker_rate_limit_per_sec", 5
                ),
                max_order_value_inr=row_dict.get("max_order_value_inr", 500_000.0),
                max_concurrent_orders=row_dict.get("max_concurrent_orders", 100),
                enforce_market_hours=row_dict.get("enforce_market_hours", True),
                market_open_time=str(row_dict.get("market_open_time", "09:15:00")),
                market_close_time=str(row_dict.get("market_close_time", "15:30:00")),
                market_hours_buffer_min=row_dict.get("market_hours_buffer_min", 5),
                kill_switch_enabled=row_dict.get("kill_switch_enabled", True),
            )
            policies.append(policy)

        logger.info("Loaded %d risk policies from database", len(policies))
        return policies
