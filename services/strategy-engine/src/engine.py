"""Strategy Execution Engine -- thin facade for Pod 6.

Constructs all components and application services, then delegates to them.
The engine owns all shared mutable state (dicts); services receive references.

Lifecycle:
    1. Load strategy configs
    2. Instantiate strategy instances
    3. Start gRPC consumer (Pod 4)
    4. Start order publisher (Redis to Pod 5)
    5. Enter tick loop (delegated to TickEvaluationService)
    6. On shutdown: stop all strategies, cancel pending orders
"""

from __future__ import annotations

import asyncio
import time

import numpy as np

from chetak_config_common.logging import configure_logging, get_logger
from chetak_infra_common import IdentityService, RedisManager
from chetak_strategies.regime import RegimeDetector
from chetak_strategies.risk import CorrelationRiskMonitor

from .analytics.performance_store import PerformanceStore
from .analytics.performance_tracker import PerformanceTracker
from .analytics.stat_validator import StrategyStatValidator
from .analytics.trade_journal import TradeJournal
from .communication.grpc_tick_consumer import GrpcTickConsumer
from .communication.kafka_producer import KafkaEventProducer
from .communication.ml_state_publisher import MlStatePublisher
from .communication.order_publisher import OrderPublisher
from .communication.order_transport import PubSubTransport, StreamTransport
from .communication.position_reporter import PositionReporter
from .config import EngineConfig
from .data.daily_ohlc_provider import DailyOHLCProvider
from .data.fundamental_provider import FundamentalDataProvider
from .lifecycle.health_monitor import HealthConfig, HealthMonitor
from .metrics import (
    ENGINE_INFO,
)
from .ml.drift_monitor import DriftMonitor
from .ml.model_server import ModelServer
from .models import NormalizedTick, OrderRequest, StrategyConfig, StrategyState
from .positions.adaptive_sizer import AdaptiveSizer
from .positions.auto_rectifier import PositionRectifier
from .positions.eod_handler import EODHandler
from .positions.exit_manager import ExitManager
from .positions.portfolio_state import PortfolioState
from .positions.position_manager import PositionManager
from .positions.trailing_stop import TrailingStopManager
from .risk.anomaly_detector import AnomalyDetector
from .risk.kill_switch import KillSwitch
from .risk.pre_trade_validator import PreTradeValidator
from .risk.realtime_monitor import RealTimeMonitor
from .services.fill_processing import FillProcessingService
from .services.position_recovery import PositionRecoveryService
from .services.signal_service import SignalService
from .services.strategy_lifecycle import StrategyLifecycleService
from .services.tick_evaluation import TickEvaluationService
from .signal_pipeline.indicator_engine import IndicatorEngine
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

        # ── Shared mutable state (owned by engine, referenced by services) ──
        self._strategies: dict[str, BaseStrategy] = {}
        self._strategy_configs: dict[str, StrategyConfig] = {}
        self._strategy_states: dict[str, StrategyState] = {}
        self._symbol_index: dict[str, list[str]] = {}

        # Shared indicator engine
        self._shared_indicators = IndicatorEngine(
            timeframes=config.indicator_timeframes,
        )
        self._indicator_cache: dict[str, dict[str, float]] = {}

        # Position management
        self._position_managers: dict[str, PositionManager] = {}
        self._trailing_stops: dict[str, TrailingStopManager] = {}
        self._exit_managers: dict[str, ExitManager] = {}
        self._portfolio = PortfolioState()

        # EOD handler
        self._eod_handler = EODHandler()
        self._eod_task: asyncio.Task | None = None

        # Performance tracking
        self._performance_tracker = PerformanceTracker()

        # Statistical validation (chi-squared gate per strategy)
        self._stat_validator = StrategyStatValidator()

        # Health monitoring
        self._health_monitor = HealthMonitor(self, HealthConfig())
        self._health_task: asyncio.Task | None = None

        # Risk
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

        # Shared Redis manager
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
        self._anomaly_detector = AnomalyDetector(
            threshold_sigma=config.anomaly_threshold or None,
        )
        self._adaptive_sizer = AdaptiveSizer(
            base_capital=config.paper_capital if config.paper_mode else 1_000_000.0,
            max_drawdown_limit=config.max_drawdown_pct,
        )

        # Fundamental data
        self._fundamental_provider = FundamentalDataProvider(
            base_url="http://forge:8000",
        )

        # Previous-day OHLC for daily-data strategies (gap_and_go, pivot_bounce)
        self._daily_ohlc_provider = DailyOHLCProvider()

        # Kafka event producer (set by main.py after creation)
        self._kafka_producer: KafkaEventProducer | None = None

        # Communication
        self._tick_queue: asyncio.Queue[NormalizedTick] = asyncio.Queue(
            maxsize=10_000
        )
        self._grpc_consumer: GrpcTickConsumer | None = None
        self._order_publisher: OrderPublisher | None = None
        self._position_reporter: PositionReporter | None = None
        self._ml_state_publisher: MlStatePublisher | None = None

        # Control
        self._shutdown_event = asyncio.Event()
        self._fill_task: asyncio.Task | None = None
        self._strategy_tasks: dict[str, list[asyncio.Task]] = {}

        # Live multi-TF feature computer (shared across ML strategies)
        from .ml.live_multi_tf_computer import LiveMultiTFComputer
        self._live_multi_tf_computer = LiveMultiTFComputer()

        # L1 universe subscriber (reads alpha rankings from Redis DB 3)
        from .data.universe_subscriber import UniverseSubscriber
        self._universe_subscriber = UniverseSubscriber()

        # Autonomous pyramid mode manager (self-promoting disabled→shadow→active)
        from .ml.pyramid_mode_manager import PyramidModeManager
        self._pyramid_mode_manager = PyramidModeManager(
            initial_mode=self._config.alpha_pyramid_mode
            if hasattr(self._config, "alpha_pyramid_mode") else "disabled",
        )

        # Autonomous lifecycle management (event bus + managers)
        from chetak_config_common.autonomous import LifecycleEventBus
        self._lifecycle_bus = LifecycleEventBus()

        from .autonomous.adaptive_risk_manager import AdaptiveRiskManager
        self._adaptive_risk_manager = AdaptiveRiskManager(
            event_bus=self._lifecycle_bus,
        )

        # Per-strategy health managers — created in strategy_lifecycle.load_all_strategies()
        from .autonomous.strategy_health_manager import StrategyHealthManager
        self._strategy_health_managers: dict[str, StrategyHealthManager] = {}

        # P1: Model lifecycle managers (per model_type)
        from .autonomous.model_lifecycle_manager import ModelLifecycleManager
        self._model_lifecycle_managers: dict[str, ModelLifecycleManager] = {}

        # P1: Kill switch recovery manager (global, wraps existing kill switch)
        from .autonomous.kill_switch_recovery_manager import KillSwitchRecoveryManager
        self._kill_switch_recovery = KillSwitchRecoveryManager(
            event_bus=self._lifecycle_bus,
        )

        # Cross-manager event subscriptions:
        # KS recovery trigger -> adaptive risk goes DEFENSIVE
        self._lifecycle_bus.subscribe(
            "kill_switch_recovery_trigger",
            self._adaptive_risk_manager.on_kill_switch,
        )

        # Wire transition persistence (all managers → Redis Stream → worker → DB)
        self._transition_publisher = None
        if self._redis_manager is not None:
            from .communication.transition_persistence import TransitionPersistPublisher

            self._transition_publisher = TransitionPersistPublisher(
                self._redis_manager, db=3,
            )
            # Wire persist callback on all managers
            self._adaptive_risk_manager.set_persist_callback(
                self._transition_publisher.publish
            )
            self._kill_switch_recovery.set_persist_callback(
                self._transition_publisher.publish
            )
            # Per-strategy health managers get callback in load_all_strategies()

        # DI registry
        self._dep_registry: dict[str, object] = {
            "model_server": self._model_server,
            "fundamental_provider": self._fundamental_provider,
            "live_multi_tf_computer": self._live_multi_tf_computer,
            "universe_subscriber": self._universe_subscriber,
        }

        # IV Surface for options strategies (C7 — dormant activation)
        # scipy is optional — lazy import to avoid hard dependency
        try:
            from .risk.iv_surface import VolatilitySurface
            self._iv_surface: object = VolatilitySurface(
                underlying_symbol="NSE:NIFTY50-INDEX",
                expiry_date="",
                risk_free_rate=0.07,
            )
        except ImportError:
            self._iv_surface = None
        self._dep_registry["iv_surface"] = self._iv_surface

        # Identity Service
        self._identity_service = IdentityService(
            redis_manager=self._redis_manager,
            db_index=config.redis_session_db,
        )

        # Market regime detector (E3)
        self._regime_detector = RegimeDetector()

        # Sector rotation detector (Phase 3)
        from chetak_strategies.regime import SectorRotationDetector
        self._sector_rotation = SectorRotationDetector()

        # Trade journal (E5)
        self._trade_journal = TradeJournal()

        # Correlation risk monitor (E6)
        self._correlation_monitor = CorrelationRiskMonitor()

        # Fill quality scorer (B2)
        from .analytics.fill_quality_scorer import FillQualityScorer
        self._fill_quality_scorer = FillQualityScorer()

        # Performance persistence (E4)
        self._performance_store = PerformanceStore(
            redis_manager=self._redis_manager,
            db=config.redis_session_db,
        )

        # Regime state publisher (Phase 3)
        from .services.regime_publisher import RegimeStatePublisher
        self._regime_publisher = RegimeStatePublisher(
            redis_manager=self._redis_manager,
            redis_db=config.redis_session_db,
        )

        # MWCB monitor (Phase 4)
        from .services.mwcb_monitor import MWCBMonitor
        self._mwcb_monitor = MWCBMonitor()

        # Strategy scheduler (C2 — dormant activation)
        from .lifecycle.strategy_scheduler import StrategyScheduler
        self._strategy_scheduler = StrategyScheduler(self)

        # A/B Tester (C1 — dormant activation)
        from .lifecycle.ab_tester import ABTester
        self._ab_tester = ABTester(self)

        # Signal Aggregator (C3 — dormant activation, passthrough default)
        from .signal_pipeline.signal_aggregator import SignalAggregator
        self._signal_aggregator = SignalAggregator()

        # Chartink Scanner (C5 — dormant activation, publishes to Redis DB 3)
        from .external.chartink_scanner import ChartInkScanner
        self._chartink_scanner = ChartInkScanner(
            redis_manager=self._redis_manager,
        )

        # Position auto-rectifier
        self._rectifier = PositionRectifier(
            engine=self,
            redis_manager=self._redis_manager,
            db_index=config.redis_session_db,
        )

        # MetaLabeler — secondary ML signal gate (Q-Logic, zero infra)
        from .ml.meta_labeler import MetaLabeler
        self._meta_labeler = MetaLabeler()

        # ── Application Services ────────────────────────────────────────
        self._signal_service = SignalService(
            strategies=self._strategies,
            strategy_configs=self._strategy_configs,
            position_managers=self._position_managers,
            portfolio=self._portfolio,
            pre_trade=self._pre_trade,
            performance_tracker=self._performance_tracker,
            adaptive_sizer=self._adaptive_sizer,
            regime_detector=self._regime_detector,
            correlation_monitor=self._correlation_monitor,
            trade_journal=self._trade_journal,
            indicator_cache=self._indicator_cache,
            universe_subscriber=self._universe_subscriber,
            alpha_pyramid_mode=self._config.alpha_pyramid_mode if hasattr(self._config, "alpha_pyramid_mode") else "disabled",
            l1_alpha_threshold=self._config.l1_alpha_threshold if hasattr(self._config, "l1_alpha_threshold") else 0.3,
            stat_validator=self._stat_validator,
            signal_aggregator=self._signal_aggregator if self._config.use_aggregator else None,
        )

        self._tick_eval = TickEvaluationService(
            strategies=self._strategies,
            strategy_states=self._strategy_states,
            symbol_index=self._symbol_index,
            position_managers=self._position_managers,
            trailing_stops=self._trailing_stops,
            exit_managers=self._exit_managers,
            shared_indicators=self._shared_indicators,
            indicator_cache=self._indicator_cache,
            kill_switch=self._kill_switch,
            realtime_monitor=self._realtime_monitor,
            health_monitor=self._health_monitor,
            drift_monitor=self._drift_monitor,
            anomaly_detector=self._anomaly_detector,
            regime_detector=self._regime_detector,
            correlation_monitor=self._correlation_monitor,
            signal_service=self._signal_service,
            redis_manager=self._redis_manager,
            redis_db=config.redis_session_db,
            sector_rotation=self._sector_rotation,
            regime_publisher=self._regime_publisher,
            mwcb_monitor=self._mwcb_monitor,
            daily_ohlc_provider=self._daily_ohlc_provider,
            meta_labeler=self._meta_labeler,
        )

        # Wire risk multiplier publisher (engine → Redis DB 5 → OMS)
        if self._redis_manager is not None:
            from .communication.risk_multiplier_publisher import RiskMultiplierPublisher

            self._risk_multiplier_publisher = RiskMultiplierPublisher(
                self._redis_manager, oms_db=5
            )
            self._tick_eval._risk_multiplier_publisher = (
                self._risk_multiplier_publisher,
                self._adaptive_risk_manager,
            )

        self._fill_service = FillProcessingService(
            strategies=self._strategies,
            position_managers=self._position_managers,
            performance_tracker=self._performance_tracker,
            trade_journal=self._trade_journal,
            redis_manager=self._redis_manager,
            redis_session_db=config.redis_session_db,
            regime_detector=self._regime_detector,
            stat_validator=self._stat_validator,
        )

        self._lifecycle_service = StrategyLifecycleService(
            strategies=self._strategies,
            strategy_configs=self._strategy_configs,
            strategy_states=self._strategy_states,
            symbol_index=self._symbol_index,
            position_managers=self._position_managers,
            trailing_stops=self._trailing_stops,
            exit_managers=self._exit_managers,
            portfolio=self._portfolio,
            health_monitor=self._health_monitor,
            strategy_tasks=self._strategy_tasks,
            dep_registry=self._dep_registry,
        )

        self._recovery_service = PositionRecoveryService(
            position_managers=self._position_managers,
            redis_manager=self._redis_manager,
        )

    # ── Emergency squareoff (stays on engine — kill switch callback) ────

    async def _emergency_squareoff(self) -> None:
        """Emergency squareoff triggered by kill switch."""
        logger.critical("EMERGENCY SQUAREOFF initiated by kill switch")
        try:
            await asyncio.wait_for(
                self._eod_handler.execute_squareoff(self),
                timeout=30.0,
            )
        except TimeoutError:
            logger.critical("Emergency squareoff TIMED OUT after 30s")
            self._kill_switch.halt_engine(
                "system:squareoff_timeout",
                "Emergency squareoff timed out — manual intervention required",
            )
            logger.critical(
                "ENGINE LOCKED: squareoff_timeout – verify broker positions manually"
            )
        except Exception:
            logger.exception("Emergency squareoff failed")
            self._kill_switch.halt_engine(
                "system:squareoff_error",
                "Emergency squareoff raised exception — manual intervention required",
            )

    # ── Feature extraction (kept as static for backward compat) ────────

    @staticmethod
    def _extract_features(
        tick: NormalizedTick, indicators: dict[str, float],
    ) -> np.ndarray:
        """Extract feature vector from tick + indicators for ML safety checks."""
        return TickEvaluationService._extract_features(tick, indicators)

    # ── Lifecycle ──────────────────────────────────────────────────────

    async def start(self) -> None:
        """Initialise all components."""
        configure_logging(service_name="chetak-strategy-engine", json_output=True)
        # Tracing is configured in main.py — skip duplicate call here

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
                await self._model_server.start_expiry_listener()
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
            paper_capital=self._config.paper_capital,
            redis_manager=self._redis_manager,
            redis_db=5,
        )
        if not self._config.paper_mode:
            await self._order_publisher.connect()

            # Wire pluggable transport (opt-in via ENGINE_ORDER_TRANSPORT=stream)
            oms_redis = await self._redis_manager.get(5)
            if self._config.order_transport == "stream":
                transport = StreamTransport(oms_redis, stream_key="orders:stream")
                logger.info("Order transport: Redis Streams (at-least-once)")
            else:
                transport = PubSubTransport(oms_redis, channel=self._config.order_channel)
                logger.info("Order transport: Redis pub/sub (default)")
            self._order_publisher.set_transport(transport)
        else:
            # Paper mode: connect Redis for fill persistence (no OMS listeners)
            await self._order_publisher.connect_redis()
            logger.info("PAPER TRADING MODE -- orders will be simulated locally")

        # Wire order publisher to services that need it (late binding)
        self._signal_service.set_order_publisher(self._order_publisher)
        self._fill_service.set_order_publisher(self._order_publisher)

        # Start fill processor
        self._fill_task = asyncio.create_task(
            self._fill_service.run(self._shutdown_event), name="fill-processor"
        )

        # Position reporter
        self._position_reporter = PositionReporter(
            redis_url=self._config.redis_url,
            portfolio=self._portfolio,
            redis_manager=self._redis_manager,
            redis_db=5,
        )
        await self._position_reporter.start()

        # ML state publisher (Redis DB 2 for forge ML endpoints)
        self._ml_state_publisher = MlStatePublisher(
            redis_manager=self._redis_manager,
            redis_db=self._config.redis_session_db,
            anomaly_detector=self._anomaly_detector,
            drift_monitor=self._drift_monitor,
            model_server=self._model_server,
        )
        await self._ml_state_publisher.start()
        self._signal_service.set_ml_publisher(self._ml_state_publisher)

        # Recover position state from previous session
        await self._recovery_service.recover()

        # EOD square-off scheduler
        self._eod_task = asyncio.create_task(
            self._eod_handler.schedule(self), name="eod-handler"
        )

        # Health monitor
        self._health_task = asyncio.create_task(
            self._health_monitor.run(), name="health-monitor"
        )

        # Chartink 9:20 scanner task
        scanner_task = asyncio.create_task(
            self._chartink_scanner.schedule(self), name="chartink-scanner"
        )
        self._strategy_tasks.setdefault("__system__", []).append(scanner_task)

        logger.info("Strategy Execution Engine started")

    # ── Strategy deployment (delegates to lifecycle service) ───────────

    def _create_strategy(self, cls: type[BaseStrategy]) -> BaseStrategy:
        """Instantiate a strategy, injecting any declared dependencies."""
        return self._lifecycle_service._create_strategy(cls)

    async def deploy_strategy(self, config: StrategyConfig) -> None:
        """Deploy a strategy instance."""
        await self._lifecycle_service.deploy(config)

    async def undeploy_strategy(self, strategy_id: str) -> None:
        """Stop and remove a strategy instance."""
        await self._lifecycle_service.undeploy(strategy_id)

    # ── Tick consumer ─────────────────────────────────────────────────

    async def start_tick_consumer(self, symbols: list[str]) -> None:
        """Start consuming ticks from Feed Processor (Pod 4)."""
        address = f"{self._config.feed_grpc_host}:{self._config.feed_grpc_port}"
        self._grpc_consumer = GrpcTickConsumer(address, symbols)
        await self._grpc_consumer.start(self._tick_queue)
        logger.info("gRPC tick consumer started: %s", address)

    # ── Main tick loop (delegates to tick evaluation service) ──────────

    async def _evaluate_tick(self, tick: NormalizedTick) -> None:
        """Evaluate strategies for a single tick (delegated to tick evaluation service)."""
        await self._tick_eval._evaluate_tick(tick)

    async def run(self) -> None:
        """Main tick processing loop. Blocks until shutdown."""
        # Wire event loop for synchronous persist callbacks (fire() is sync)
        import asyncio

        if self._transition_publisher is not None:
            self._transition_publisher.set_loop(asyncio.get_running_loop())
        await self._tick_eval.run(self._tick_queue, self._shutdown_event)

    # ── Signal/order publishing (delegates to signal service) ─────────

    async def publish_order(self, order: OrderRequest) -> bool:
        """Publish an order with pre-trade validation."""
        return await self._signal_service.publish_order(order)

    @staticmethod
    def _stamp_algo_id(order: OrderRequest, config) -> OrderRequest:
        """Stamp algo_id from strategy config onto order (SEBI compliance)."""
        return SignalService._stamp_algo_id(order, config)

    # ── Position recovery (delegates to recovery service) ─────────────

    async def _recover_positions(self) -> None:
        """Recover position state from Redis snapshots on restart."""
        await self._recovery_service.recover()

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

        # Drain remaining fills
        if self._order_publisher:
            drain_deadline = time.monotonic() + 5.0
            drained = 0
            while time.monotonic() < drain_deadline:
                try:
                    fill = self._order_publisher.fill_queue.get_nowait()
                    pm = self._position_managers.get(fill.strategy_id)
                    if pm:
                        pm.on_fill(fill)
                    drained += 1
                except asyncio.QueueEmpty:
                    break
                except Exception:
                    logger.exception("Error draining fill during shutdown")
            if drained:
                logger.info("Drained %d remaining fills during shutdown", drained)

        # Stop fill processor
        if self._fill_task:
            self._fill_task.cancel()

        # Cancel system tasks (config hot reload listener, etc.)
        system_tasks = self._strategy_tasks.pop("__system__", [])
        for t in system_tasks:
            if not t.done():
                t.cancel()
        for t in system_tasks:
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass

        # Stop all strategies
        for sid in list(self._strategies.keys()):
            await self.undeploy_strategy(sid)

        # Stop ML state publisher
        if self._ml_state_publisher:
            await self._ml_state_publisher.stop()

        # Stop position reporter
        if self._position_reporter:
            await self._position_reporter.stop()

        # Close order publisher
        if self._order_publisher:
            await self._order_publisher.close()

        # Close ML
        await self._model_server.stop_reload_listener()
        await self._model_server.stop_expiry_listener()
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
                            _BOUNDS = {
                                "max_position_size": (1, 10000),
                                "base_capital": (1000, 100_000_000),
                                "max_drawdown_limit": (0.1, 50.0),
                                "target_risk_pct": (0.01, 10.0),
                            }
                            rejected = False
                            for key, (lo, hi) in _BOUNDS.items():
                                if key in new_params:
                                    val = new_params[key]
                                    if not isinstance(val, (int, float)) or val < lo or val > hi:
                                        logger.warning(
                                            "Config reload REJECTED for %s: %s=%s out of bounds [%s, %s]",
                                            sid, key, val, lo, hi,
                                        )
                                        rejected = True
                                        break
                            if rejected:
                                continue

                            strategy = self._strategies[sid]
                            if hasattr(strategy, "on_config_update"):
                                strategy.on_config_update(new_params)
                            config = self._strategy_configs.get(sid)
                            if config:
                                config.params.update(new_params)
                            logger.info("Hot-reloaded config for %s: %s", sid, list(new_params.keys()))
                    except Exception:
                        logger.exception("Config reload parse error")
            except asyncio.CancelledError:
                pass
            finally:
                await pubsub.unsubscribe("config:strategy_updated")

        task = asyncio.create_task(_listen(), name="config-hot-reload")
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
