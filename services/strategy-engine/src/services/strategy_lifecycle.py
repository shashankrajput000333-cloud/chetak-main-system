"""Strategy lifecycle service — deploy, undeploy, and create strategies.

Extracted from StrategyExecutionEngine.deploy_strategy(),
undeploy_strategy(), and _create_strategy().
"""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from chetak_config_common.logging import get_logger

from ..metrics import ACTIVE_STRATEGIES, STRATEGY_STATE
from ..models import StrategyConfig, StrategyState
from ..positions.exit_manager import ExitConfig, ExitManager
from ..positions.position_manager import PositionManager
from ..positions.trailing_stop import StopConfig, TrailingStopManager
from ..strategies import STRATEGY_REGISTRY

if TYPE_CHECKING:
    from ..lifecycle.health_monitor import HealthMonitor
    from ..positions.portfolio_state import PortfolioState
    from ..strategies.base import BaseStrategy

logger = get_logger(__name__)


class StrategyLifecycleService:
    """Manages strategy deploy/undeploy lifecycle.

    All dict parameters are references to the same objects owned by the engine.
    """

    def __init__(
        self,
        *,
        strategies: dict[str, BaseStrategy],
        strategy_configs: dict[str, StrategyConfig],
        strategy_states: dict[str, StrategyState],
        symbol_index: dict[str, list[str]],
        position_managers: dict[str, PositionManager],
        trailing_stops: dict[str, TrailingStopManager],
        exit_managers: dict[str, ExitManager],
        portfolio: PortfolioState,
        health_monitor: HealthMonitor,
        strategy_tasks: dict[str, list[asyncio.Task]],
        dep_registry: dict[str, object],
    ) -> None:
        self._strategies = strategies
        self._strategy_configs = strategy_configs
        self._strategy_states = strategy_states
        self._symbol_index = symbol_index
        self._position_managers = position_managers
        self._trailing_stops = trailing_stops
        self._exit_managers = exit_managers
        self._portfolio = portfolio
        self._health_monitor = health_monitor
        self._strategy_tasks = strategy_tasks
        self._dep_registry = dep_registry

    def _create_strategy(self, cls: type[BaseStrategy]) -> BaseStrategy:
        """Instantiate a strategy, injecting any declared dependencies."""
        required = getattr(cls, "required_deps", ())
        if not required:
            return cls()
        kwargs = {}
        for dep_name in required:
            dep = self._dep_registry.get(dep_name)
            if dep is None:
                raise ValueError(
                    f"Strategy {cls.__name__} requires '{dep_name}' "
                    f"but it is not in the engine dep registry"
                )
            kwargs[dep_name] = dep
        return cls(**kwargs)

    async def deploy(self, config: StrategyConfig) -> None:
        """Deploy a strategy instance."""
        sid = config.strategy_id
        strategy_type = config.strategy_type

        cls = STRATEGY_REGISTRY.get(strategy_type)
        if cls is None:
            raise ValueError(f"Unknown strategy type: {strategy_type}")

        strategy = self._create_strategy(cls)
        strategy.on_start(config)

        pm = PositionManager(
            strategy_id=sid,
            max_position_size=config.max_position_size,
            risk_budget=config.risk_budget,
            sizing_method=config.params.get("sizing_method", "simple"),
            sizing_params=config.params.get("sizing_params", {}),
        )
        tsm = TrailingStopManager(StopConfig())

        exit_cfg = ExitConfig(
            target_pct=config.params.get("target_pct", 2.0),
            enable_target=config.params.get("enable_target", True),
            max_hold_seconds=config.params.get("max_hold_seconds", 0),
            enable_time_exit=config.params.get("enable_time_exit", False),
        )
        em = ExitManager(exit_cfg)

        self._strategies[sid] = strategy
        self._strategy_configs[sid] = config
        self._strategy_states[sid] = StrategyState.ACTIVE
        self._position_managers[sid] = pm
        self._trailing_stops[sid] = tsm
        self._exit_managers[sid] = em
        self._portfolio.register(sid, pm)

        self._strategy_tasks[sid] = []
        for sym in config.symbols:
            self._symbol_index.setdefault(sym, []).append(sid)
        self._health_monitor.register(sid)

        ACTIVE_STRATEGIES.inc()
        STRATEGY_STATE.labels(strategy_id=sid).set(1)
        logger.info("Deployed strategy: %s (%s)", sid, strategy_type)

    async def undeploy(self, strategy_id: str) -> None:
        """Stop and remove a strategy instance, cancelling all background tasks."""
        tasks = self._strategy_tasks.pop(strategy_id, [])
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        strategy = self._strategies.pop(strategy_id, None)
        if strategy:
            strategy.on_stop()
        config = self._strategy_configs.pop(strategy_id, None)
        if config:
            for sym in config.symbols:
                sids = self._symbol_index.get(sym, [])
                if strategy_id in sids:
                    sids.remove(strategy_id)
                if not sids:
                    self._symbol_index.pop(sym, None)
        self._strategy_states[strategy_id] = StrategyState.STOPPED
        self._position_managers.pop(strategy_id, None)
        self._trailing_stops.pop(strategy_id, None)
        self._exit_managers.pop(strategy_id, None)
        self._portfolio.unregister(strategy_id)
        self._health_monitor.unregister(strategy_id)

        ACTIVE_STRATEGIES.dec()
        STRATEGY_STATE.labels(strategy_id=strategy_id).set(0)
        logger.info("Undeployed strategy: %s (cancelled %d tasks)", strategy_id, len(tasks))
