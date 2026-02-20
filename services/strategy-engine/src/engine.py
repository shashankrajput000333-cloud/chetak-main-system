"""Strategy Execution Engine -- the orchestrator for Pod 6.

Wires together all components and runs the main tick evaluation loop::

    tick (from gRPC)
      -> strategy.on_tick(tick)          # evaluate strategy
      -> risk_manager.pre_trade_check()  # validate order
      -> order_publisher.publish()       # send to OMS
      -> position_manager.on_fill()      # update position (async)

Lifecycle:
    1. Load strategy configs
    2. Instantiate strategy instances
    3. Start gRPC consumer (Pod 4)
    4. Start order publisher (Redis to Pod 5)
    5. Enter tick loop
    6. On shutdown: stop all strategies, cancel pending orders
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import numpy as np
import structlog
from chetak_config_common.logging import configure_logging, get_logger
from chetak_config_common.tracing import configure_tracing, trace_span

from chetak_infra_common import RedisManager

from .communication.grpc_tick_consumer import GrpcTickConsumer
from .data.fundamental_provider import FundamentalDataProvider
from .communication.order_publisher import OrderPublisher
from .communication.position_reporter import PositionReporter
from .config import EngineConfig
from .metrics import (
    ACTIVE_STRATEGIES,
    ENGINE_INFO,
    SIGNALS_GENERATED,
    SIGNALS_REJECTED,
    STRATEGY_EVAL_LATENCY,
    STRATEGY_STATE,
    TICK_EVAL_LATENCY,
    TICKS_RECEIVED,
)
from .ml.drift_monitor import DriftMonitor
from .ml.model_server import ModelServer
from .models import NormalizedTick, OrderRequest, OrderSide, StrategyConfig, StrategyState
from .positions.adaptive_sizer import AdaptiveSizer
from .risk.anomaly_detector import AnomalyDetector
from .positions.portfolio_state import PortfolioState
from .positions.position_manager import PositionManager
from .positions.eod_handler import EODHandler
from .positions.exit_manager import ExitConfig, ExitManager
from .positions.trailing_stop import StopConfig, TrailingStopManager
from .analytics.performance_tracker import PerformanceTracker, TradeRecord
from .lifecycle.health_monitor import HealthConfig, HealthMonitor
from .risk.kill_switch import KillSwitch
from .risk.pre_trade_validator import PreTradeValidator
from .risk.realtime_monitor import RealTimeMonitor
from .signal_pipeline.indicator_engine import IndicatorEngine
from .strategies import STRATEGY_REGISTRY
from .strategies.base import BaseStrategy

logger = get_logger(__name__)


class StrategyExecutionEngine:
    """Top-level engine for Pod 6.

    Usage::

        engine = StrategyExecutionEngine(config)
        await engine.start()
        await engine.run()       # blocks until shutdown
        await engine.shutdown()
    """

    def __init__(self, config: EngineConfig) -> None:
        self._config = config

        # Strategy instances
        self._strategies: dict[str, BaseStrategy] = {}
        self._strategy_configs: dict[str, StrategyConfig] = {}
        self._strategy_states: dict[str, StrategyState] = {}
        # O(1) symbol -> strategy lookup index
        self._symbol_index: dict[str, list[str]] = {}

        # Shared indicator engine: computes indicators once per symbol per tick
        self._shared_indicators = IndicatorEngine(
            timeframes=config.indicator_timeframes,
        )
        # Cache indicators for current tick to avoid recomputation
        self._indicator_cache: dict[str, dict[str, float]] = {}

        # Position management (one per strategy)
        self._position_managers: dict[str, PositionManager] = {}
        self._trailing_stops: dict[str, TrailingStopManager] = {}
        self._exit_managers: dict[str, ExitManager] = {}
        self._portfolio = PortfolioState()

        # EOD handler
        self._eod_handler = EODHandler()
        self._eod_task: asyncio.Task | None = None

        # Performance tracking
        self._performance_tracker = PerformanceTracker()

        # Health monitoring
        self._health_monitor = HealthMonitor(self, HealthConfig())
        self._health_task: asyncio.Task | None = None

        # Risk (kill switch wired to emergency squareoff)
        self._kill_switch = KillSwitch(
            heartbeat_timeout_sec=config.kill_switch_heartbeat_timeout_sec,
            squareoff_callback=self._emergency_squareoff,
        )
        self._pre_trade = PreTradeValidator(
            max_position_size=config.max_position_size,
            max_order_value=config.max_order_value,
            max_price_deviation_pct=config.max_price_deviation_pct,
            max_exposure=config.max_exposure,
        )
        self._realtime_monitor = RealTimeMonitor(
            kill_switch=self._kill_switch,
            portfolio=self._portfolio,
            daily_loss_limit=config.daily_loss_limit,
            max_drawdown_pct=config.max_drawdown_pct,
            max_exposure=config.max_exposure,
        )

        # Shared Redis manager for all engine Redis needs
        self._redis_manager = RedisManager(base_url=config.redis_url.rsplit("/", 1)[0]
                                           if config.redis_url.count("/") > 2
                                           else config.redis_url)

        # ML
        self._model_server = ModelServer(
            redis_url=f"redis://pulse:6379/{config.redis_ml_db}",
            redis_manager=self._redis_manager,
            redis_db=config.redis_ml_db,
        )
        self._drift_monitor = DriftMonitor()
        self._anomaly_detector = AnomalyDetector()
        self._adaptive_sizer = AdaptiveSizer(
            max_drawdown_limit=config.max_drawdown_pct,
        )

        # Fundamental data (fetched from backend API, cached daily)
        self._fundamental_provider = FundamentalDataProvider(
            base_url="http://forge:8000",
        )

        # Communication
        self._tick_queue: asyncio.Queue[NormalizedTick] = asyncio.Queue(
            maxsize=10_000
        )
        self._grpc_consumer: GrpcTickConsumer | None = None
        self._order_publisher: OrderPublisher | None = None
        self._position_reporter: PositionReporter | None = None

        # Control
        self._shutdown_event = asyncio.Event()
        self._fill_task: asyncio.Task | None = None
        # Track background tasks per strategy for clean undeploy
        self._strategy_tasks: dict[str, list[asyncio.Task]] = {}

        # DI registry: strategies declare required_deps and engine injects them
        self._dep_registry: dict[str, object] = {
            "model_server": self._model_server,
            "fundamental_provider": self._fundamental_provider,
        }

    async def _emergency_squareoff(self) -> None:
        """Emergency squareoff triggered by kill switch."""
        logger.critical("EMERGENCY SQUAREOFF initiated by kill switch")
        try:
            await asyncio.wait_for(
                self._eod_handler.execute_squareoff(self),
                timeout=30.0,
            )
        except asyncio.TimeoutError:
            logger.critical("Emergency squareoff TIMED OUT after 30s")
        except Exception:
            logger.exception("Emergency squareoff failed")

    def _extract_features(
        self, tick: NormalizedTick, indicators: dict[str, float],
    ) -> np.ndarray:
        """Extract feature vector from tick + indicators for ML safety checks."""
        return np.array([
            tick.price,
            tick.volume,
            indicators.get("rsi_14", 50.0),
            indicators.get("macd_histogram", 0.0),
            indicators.get("bb_bandwidth", 0.0),
            indicators.get("atr_14", 0.0),
            indicators.get("ema_fast", tick.price),
            indicators.get("ema_slow", tick.price),
            indicators.get("volume_ratio", 1.0),
            indicators.get("price_change_pct", 0.0),
            indicators.get("volatility", 0.0),
        ], dtype=np.float64)

    async def _recover_positions(self) -> None:
        """Recover position state from Redis snapshots on restart.

        On engine restart, all in-memory positions are lost. This method
        queries the PositionReporter's Redis snapshots and rebuilds
        PositionManager state so the engine does not start with zero
        positions while the broker has open ones.

        Snapshot v1 (metadata only) logs a warning.
        Snapshot v2 (full position detail) restores positions into PositionManagers.
        """
        try:
            redis = await self._redis_manager.get(5, decode_responses=False)
            raw = await redis.get("engine:positions:snapshot")
            if raw is None:
                logger.info("No position snapshot found -- starting fresh")
                return

            import orjson
            snapshot = orjson.loads(raw)
            version = snapshot.get("version", 1)

            if version < 2:
                # v1 format: metadata only (position counts, exposure totals)
                strategies = snapshot.get("strategies", [])
                has_positions = any(
                    s.get("positions", 0) > 0 for s in strategies
                    if s.get("strategy_id", "") in self._position_managers
                )
                if has_positions:
                    logger.warning(
                        "v1 snapshot detected — cannot restore positions (metadata only). "
                        "Manual reconciliation with broker recommended."
                    )
                else:
                    logger.info("Position recovery: no open positions from previous session")
                return

            # v2 format: full position detail with entries
            total_restored = 0
            for strategy_data in snapshot.get("strategies", []):
                sid = strategy_data.get("strategy_id", "")
                pm = self._position_managers.get(sid)
                if pm is None:
                    continue
                positions = strategy_data.get("positions", [])
                if not positions:
                    continue
                count = pm.restore_positions(positions)
                total_restored += count
                logger.info("Positions restored: strategy=%s count=%d", sid, count)

            if total_restored > 0:
                logger.warning(
                    "POSITION RECOVERY: %d positions restored from snapshot. "
                    "Reconciliation with broker recommended.",
                    total_restored,
                )
            else:
                logger.info("Position recovery: no open positions from previous session")
        except Exception:
            logger.exception("Position recovery failed -- starting with empty positions")

    # ── Lifecycle ──────────────────────────────────────────────────────

    async def start(self) -> None:
        """Initialise all components."""
        # -- 1. Configure Observability first ----------------------------------
        configure_logging(service_name="chetak-strategy-engine", json_output=True)
        configure_tracing(service_name="chetak-strategy-engine")
        
        ENGINE_INFO.info(
            {
                "version": "2.0.0",
                "pod": "6",
                "environment": "production",
            }
        )

        # ML models
        if self._config.ml_inference_enabled:
            try:
                await self._model_server.load_models()
                await self._model_server.start_reload_listener()
            except Exception:
                logger.warning("ML model loading failed -- inference disabled")

        # Pre-populate fundamental data cache
        try:
            await self._fundamental_provider.refresh()
        except Exception:
            logger.warning("Fundamental data pre-fetch failed -- strategies will fetch on demand")

        # Order publisher
        self._order_publisher = OrderPublisher(
            redis_url=self._config.redis_url,
            order_channel=self._config.order_channel,
            fill_channel=self._config.fill_channel,
            paper_mode=self._config.paper_mode,
            paper_slippage_bps=self._config.paper_slippage_bps,
            redis_manager=self._redis_manager,
            redis_db=5,
        )
        if not self._config.paper_mode:
            await self._order_publisher.connect()
        else:
            logger.info("PAPER TRADING MODE -- orders will be simulated locally")

        # Start fill processor
        self._fill_task = asyncio.create_task(
            self._process_fills(), name="fill-processor"
        )

        # Position reporter
        self._position_reporter = PositionReporter(
            redis_url=self._config.redis_url,
            portfolio=self._portfolio,
            redis_manager=self._redis_manager,
            redis_db=5,
        )
        await self._position_reporter.start()

        # Recover position state from previous session (if any)
        await self._recover_positions()

        # EOD square-off scheduler
        self._eod_task = asyncio.create_task(
            self._eod_handler.schedule(self), name="eod-handler"
        )

        # Health monitor
        self._health_task = asyncio.create_task(
            self._health_monitor.run(), name="health-monitor"
        )

        logger.info("Strategy Execution Engine started")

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

    async def deploy_strategy(self, config: StrategyConfig) -> None:
        """Deploy a strategy instance.

        Strategies that declare ``required_deps`` (e.g. MLSignalStrategy) get
        their dependencies injected automatically from the engine's dep registry.
        """
        sid = config.strategy_id
        strategy_type = config.strategy_type

        cls = STRATEGY_REGISTRY.get(strategy_type)
        if cls is None:
            raise ValueError(f"Unknown strategy type: {strategy_type}")

        # DI: inject dependencies declared by the strategy class
        strategy = self._create_strategy(cls)

        strategy.on_start(config)

        # Create position manager with configurable sizing
        pm = PositionManager(
            strategy_id=sid,
            max_position_size=config.max_position_size,
            risk_budget=config.risk_budget,
            sizing_method=config.params.get("sizing_method", "simple"),
            sizing_params=config.params.get("sizing_params", {}),
        )
        tsm = TrailingStopManager(StopConfig())

        # Exit manager (target + time exits)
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
        # Build symbol -> strategy_id index for O(1) tick dispatch
        for sym in config.symbols:
            self._symbol_index.setdefault(sym, []).append(sid)
        # Register with health monitor
        self._health_monitor.register(sid)

        ACTIVE_STRATEGIES.inc()
        STRATEGY_STATE.labels(strategy_id=sid).set(1)
        logger.info("Deployed strategy: %s (%s)", sid, strategy_type)

    async def undeploy_strategy(self, strategy_id: str) -> None:
        """Stop and remove a strategy instance, cancelling all background tasks."""
        # Cancel all background tasks for this strategy
        tasks = self._strategy_tasks.pop(strategy_id, [])
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        strategy = self._strategies.pop(strategy_id, None)
        if strategy:
            strategy.on_stop()
        # Remove from symbol index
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

    async def start_tick_consumer(self, symbols: list[str]) -> None:
        """Start consuming ticks from Feed Processor (Pod 4)."""
        address = f"{self._config.feed_grpc_host}:{self._config.feed_grpc_port}"
        self._grpc_consumer = GrpcTickConsumer(address, symbols)
        await self._grpc_consumer.start(self._tick_queue)
        logger.info("gRPC tick consumer started: %s", address)

    # ── Main tick loop ─────────────────────────────────────────────────

    async def run(self) -> None:
        """Main tick processing loop.  Blocks until shutdown."""
        logger.info("Entering tick evaluation loop...")

        while not self._shutdown_event.is_set():
            try:
                # Load Shedding: If queue is backing up, drop stale ticks
                # 100 is an aggressive threshold for HFT; implies >100ms lag if processing take 1ms
                if self._tick_queue.qsize() > 100:
                    try:
                        _ = self._tick_queue.get_nowait()
                        from .metrics import TICKS_DROPPED
                        TICKS_DROPPED.inc()
                        # Log at INFO/WARNING only occasionally to avoid log spam? 
                        # For now, just increment metric.
                    except asyncio.QueueEmpty:
                        pass
                    continue

                tick = await asyncio.wait_for(
                    self._tick_queue.get(), timeout=1.0
                )
            except asyncio.TimeoutError:
                # Heartbeat even when no ticks
                self._kill_switch.heartbeat()
                continue
            except asyncio.CancelledError:
                break

            self._kill_switch.heartbeat()
            TICKS_RECEIVED.inc()

            # Portfolio-level risk check
            if not self._realtime_monitor.check_portfolio():
                continue  # engine halted

            try:
                await self._evaluate_tick(tick)
            except Exception:
                logger.critical("CRITICAL: Unhandled exception in tick evaluation", exc_info=True)
                # We do NOT raise here to keep the engine alive (resilience)
                # But we definitely log it as CRITICAL


    async def _evaluate_tick(self, tick: NormalizedTick) -> None:
        """Evaluate strategies subscribed to this tick's symbol (O(1) lookup)."""
        start = time.monotonic()

        with trace_span("evaluate_tick", {"symbol": tick.symbol, "price": tick.price}):
            # Compute shared indicators once per symbol per tick (dedup)
            shared_indicators = self._shared_indicators.on_tick(tick) or {}
            self._indicator_cache[tick.symbol] = shared_indicators

            # ML safety: drift + anomaly detection on feature vectors
            features = self._extract_features(tick, shared_indicators)
            drift_penalty = self._drift_monitor.observe(features.astype(np.float32))
            anomaly_penalty = self._anomaly_detector.check(features)
            ml_penalty = min(drift_penalty, anomaly_penalty)

            # Use symbol index for O(1) dispatch instead of iterating all strategies
            candidate_sids = self._symbol_index.get(tick.symbol, [])

        for sid in candidate_sids:
            strat_start = time.monotonic()
            strategy = self._strategies.get(sid)
            if strategy is None:
                continue
            if self._strategy_states.get(sid) != StrategyState.ACTIVE:
                continue
            if self._kill_switch.is_strategy_halted(sid):
                continue

            # Strategy-level risk check
            pm = self._position_managers.get(sid)
            if pm:
                pm.mark_to_market(tick)
                if not self._realtime_monitor.check_strategy(sid, pm):
                    continue

                # Check trailing stops
                tsm = self._trailing_stops.get(sid)
                if tsm:
                    for pos in pm.open_positions:
                        if pos.symbol == tick.symbol:
                            exit_signal = tsm.update(pos, tick)
                            if exit_signal:
                                await self._handle_signal(exit_signal, sid)

                # Check target/time exits
                em = self._exit_managers.get(sid)
                if em:
                    for pos in pm.open_positions:
                        if pos.symbol == tick.symbol:
                            exit_signal = em.check_exits(pos, tick)
                            if exit_signal:
                                await self._handle_signal(exit_signal, sid)

            # Evaluate strategy (inject shared indicators)
            strategy._indicator_state = shared_indicators
            try:
                signal = strategy.on_tick(tick)
                self._health_monitor.heartbeat(sid)
            except Exception:
                logger.exception("Strategy %s error on tick", sid)
                self._health_monitor.record_error(sid)
                continue

            if signal is not None:
                await self._handle_signal(signal, sid, ml_penalty=ml_penalty)

            STRATEGY_EVAL_LATENCY.labels(strategy_id=sid).observe(
                time.monotonic() - strat_start
            )

        TICK_EVAL_LATENCY.observe(time.monotonic() - start)

    @staticmethod
    def _stamp_algo_id(order: OrderRequest, config) -> OrderRequest:
        """Stamp algo_id from strategy config onto order (SEBI compliance)."""
        if config is None:
            return order
        return OrderRequest(
            strategy_id=order.strategy_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=order.price,
            order_type=order.order_type,
            stop_loss=order.stop_loss,
            target=order.target,
            trailing_stop_pct=order.trailing_stop_pct,
            broker_id=order.broker_id,
            idempotency_key=order.idempotency_key,
            tag=order.tag,
            algo_id=config.algo_id,
        )

    async def _handle_signal(
        self, signal, strategy_id: str, *, ml_penalty: float = 1.0,
    ) -> None:
        """Process a signal: generate order -> risk check -> publish."""
        with trace_span("handle_signal", {
            "strategy_id": strategy_id,
            "signal_type": signal.signal_type.value,
            "symbol": signal.symbol,
        }):
            # Reject signals when ML safety detects drift or anomaly
            if ml_penalty < 0.5:
                SIGNALS_REJECTED.labels(
                    strategy_id=strategy_id,
                    reason="ml_safety",
                ).inc()
                return

            SIGNALS_GENERATED.labels(
                strategy_id=strategy_id,
                signal_type=signal.signal_type.value,
            ).inc()

            strategy = self._strategies.get(strategy_id)
            if strategy is None:
                return

            # Convert signal to order
            order = strategy.on_signal(signal)
            if order is None:
                return

            # Stamp algo_id from strategy config (SEBI compliance)
            config = self._strategy_configs.get(strategy_id)
            order = self._stamp_algo_id(order, config)

            # Size the order using adaptive sizer (Kelly + vol + drawdown brake)
            pm = self._position_managers.get(strategy_id)
            if pm and order.quantity == 0:
                cached = self._indicator_cache.get(signal.symbol, {})
                atr = cached.get("atr_14", 0.0)

                # Get performance stats for adaptive sizing
                perf = self._performance_tracker._get_or_create(strategy_id)
                snap = self._portfolio.snapshot()
                dd_pct = (snap.drawdown / snap.peak_pnl * 100) if snap.peak_pnl > 0 else 0.0

                qty = self._adaptive_sizer.compute(
                    price=float(signal.price),
                    atr=atr,
                    win_rate=perf.win_rate,
                    avg_win=perf.avg_win,
                    avg_loss=perf.avg_loss,
                    current_drawdown_pct=dd_pct,
                    max_position_size=config.max_position_size if config else 0,
                )

                # Apply ML penalty: reduce quantity proportionally
                if ml_penalty < 1.0:
                    qty = int(qty * ml_penalty)

                if qty <= 0:
                    return
                order = OrderRequest(
                    strategy_id=order.strategy_id,
                    symbol=order.symbol,
                    side=order.side,
                    quantity=qty,
                    price=order.price,
                    order_type=order.order_type,
                    stop_loss=order.stop_loss,
                    target=order.target,
                    algo_id=order.algo_id,
                    trailing_stop_pct=order.trailing_stop_pct,
                    broker_id=order.broker_id,
                    idempotency_key=order.idempotency_key,
                    tag=order.tag,
                )

            # Pre-trade risk check
            current_pos = pm.get_position(signal.symbol) if pm else None
            current_qty = current_pos.current_qty if current_pos else 0
            exposure = pm.total_exposure if pm else 0.0
            ltp = signal.price

            result = self._pre_trade.validate(
                order, current_qty, exposure, ltp
            )
            if not result.approved:
                SIGNALS_REJECTED.labels(
                    strategy_id=strategy_id,
                    reason=result.check_name,
                ).inc()
                return

            # Publish to OMS
            if self._order_publisher:
                await self._order_publisher.publish_order(order)

    async def publish_order(self, order: OrderRequest) -> bool:
        """Publish an order (e.g. EOD squareoff) with pre-trade validation.

        Returns True if published, False if rejected by risk checks.
        """
        # Stamp algo_id from strategy config (SEBI compliance)
        config = self._strategy_configs.get(order.strategy_id)
        order = self._stamp_algo_id(order, config)

        pm = self._position_managers.get(order.strategy_id)
        current_pos = pm.get_position(order.symbol) if pm else None
        current_qty = current_pos.current_qty if current_pos else 0
        exposure = pm.total_exposure if pm else 0.0
        ltp = order.price

        result = self._pre_trade.validate(order, current_qty, exposure, ltp)
        if not result.approved:
            SIGNALS_REJECTED.labels(
                strategy_id=order.strategy_id,
                reason=result.check_name,
            ).inc()
            return False

        if self._order_publisher:
            await self._order_publisher.publish_order(order)
        return True

    # ── Fill processing ────────────────────────────────────────────────

    async def _process_fills(self) -> None:
        """Background task: process fills from OMS."""
        if self._order_publisher is None:
            return

        while not self._shutdown_event.is_set():
            try:
                fill = await asyncio.wait_for(
                    self._order_publisher.fill_queue.get(), timeout=1.0
                )
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Fill queue read error — retrying")
                continue

            try:
                with trace_span("process_fill", {
                    "strategy_id": fill.strategy_id,
                    "symbol": fill.symbol,
                    "fill_price": float(fill.fill_price),
                }):
                    pm = self._position_managers.get(fill.strategy_id)
                    if pm:
                        # Check if this fill closes a position (for trade recording)
                        pos_before = pm.get_position(fill.symbol)
                        had_position = pos_before is not None and pos_before.current_qty > 0
                        entry_price = float(pos_before.avg_entry_price) if pos_before else 0.0

                        pm.on_fill(fill)

                        # Record completed trade in performance tracker
                        pos_after = pm.get_position(fill.symbol)
                        position_closed = had_position and (
                            pos_after is None or pos_after.current_qty == 0
                        )
                        if position_closed and entry_price > 0:
                            exit_price = float(fill.fill_price)
                            if fill.side == OrderSide.SELL:
                                pnl = (exit_price - entry_price) * fill.quantity
                            else:
                                pnl = (entry_price - exit_price) * fill.quantity
                            self._performance_tracker.record_trade(
                                TradeRecord(
                                    strategy_id=fill.strategy_id,
                                    symbol=fill.symbol,
                                    side=fill.side.value,
                                    entry_price=entry_price,
                                    exit_price=exit_price,
                                    quantity=fill.quantity,
                                    entry_time=0,
                                    exit_time=fill.timestamp,
                                    pnl=pnl,
                                    fees=float(fill.fees),
                                )
                            )

                    strategy = self._strategies.get(fill.strategy_id)
                    if strategy:
                        strategy.on_fill(fill)
            except Exception:
                logger.exception(
                    "FILL PROCESSING ERROR: order=%s strategy=%s — fill discarded",
                    getattr(fill, "order_id", "?"), getattr(fill, "strategy_id", "?"),
                )

    # ── Shutdown ───────────────────────────────────────────────────────

    def request_shutdown(self) -> None:
        self._shutdown_event.set()

    async def shutdown(self) -> None:
        """Graceful shutdown: stop all components."""
        logger.info("Engine shutdown initiated")
        self._shutdown_event.set()

        # Stop health monitor
        self._health_monitor.cancel()
        if self._health_task:
            self._health_task.cancel()

        # Stop EOD handler
        self._eod_handler.cancel()
        if self._eod_task:
            self._eod_task.cancel()

        # Stop tick consumer
        if self._grpc_consumer:
            await self._grpc_consumer.stop()

        # Stop fill processor
        if self._fill_task:
            self._fill_task.cancel()

        # Stop all strategies
        for sid in list(self._strategies.keys()):
            await self.undeploy_strategy(sid)

        # Stop position reporter
        if self._position_reporter:
            await self._position_reporter.stop()

        # Close order publisher
        if self._order_publisher:
            await self._order_publisher.close()

        # Close ML
        await self._model_server.stop_reload_listener()
        await self._model_server.close()

        # Close fundamental provider HTTP client
        await self._fundamental_provider.close()

        # Close shared Redis connections
        await self._redis_manager.close_all()

        logger.info("Engine shutdown complete")

    # ── Config Hot Reload ────────────────────────────────────────────

    async def start_config_listener(self) -> None:
        """Subscribe to Redis config updates for live strategy param reload."""
        import json

        async def _listen() -> None:
            r = await self._redis_manager.get(self._config.redis_session_db)
            pubsub = r.pubsub()
            await pubsub.subscribe("config:strategy_updated")
            logger.info("Config hot reload listener started")
            try:
                async for message in pubsub.listen():
                    if message["type"] != "message":
                        continue
                    try:
                        data = json.loads(message["data"])
                        sid = data.get("strategy_id", "")
                        new_params = data.get("params", {})
                        if sid in self._strategies:
                            strategy = self._strategies[sid]
                            if hasattr(strategy, "on_config_update"):
                                strategy.on_config_update(new_params)
                            config = self._strategy_configs.get(sid)
                            if config:
                                config.params.update(new_params)
                            logger.info("Hot-reloaded config for %s", sid)
                    except Exception:
                        logger.exception("Config reload parse error")
            except asyncio.CancelledError:
                pass
            finally:
                await pubsub.unsubscribe("config:strategy_updated")

        task = asyncio.create_task(_listen(), name="config-hot-reload")
        # Track for cleanup on shutdown
        self._strategy_tasks.setdefault("__system__", []).append(task)

    # ── Queries ────────────────────────────────────────────────────────

    @property
    def active_strategy_count(self) -> int:
        return sum(
            1
            for s in self._strategy_states.values()
            if s == StrategyState.ACTIVE
        )

    @property
    def kill_switch(self) -> KillSwitch:
        return self._kill_switch

    @property
    def portfolio(self) -> PortfolioState:
        return self._portfolio

    @property
    def performance_tracker(self) -> PerformanceTracker:
        return self._performance_tracker

    @property
    def health_monitor(self) -> HealthMonitor:
        return self._health_monitor

    def get_timeframe_indicators(
        self, symbol: str, timeframe: str = "1m"
    ) -> dict[str, float]:
        """Get indicators for a specific symbol and timeframe on demand."""
        return self._shared_indicators.get_indicators(symbol, timeframe)

    @property
    def indicator_timeframes(self) -> list[str]:
        """Return configured indicator timeframes."""
        return self._config.indicator_timeframes
