"""Tick evaluation service — runs the main tick loop and dispatches to strategies.

Extracted from StrategyExecutionEngine.run() and _evaluate_tick().
"""
from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import numpy as np

from chetak_config_common.tracing import trace_span

from ..models import NormalizedTick, StrategyState

if TYPE_CHECKING:
    from chetak_strategies.regime import RegimeDetector, SectorRotationDetector
    from chetak_strategies.risk import CorrelationRiskMonitor

    from ..lifecycle.health_monitor import HealthMonitor
    from ..ml.drift_monitor import DriftMonitor
    from ..positions.exit_manager import ExitManager
    from ..positions.position_manager import PositionManager
    from ..positions.trailing_stop import TrailingStopManager
    from ..risk.anomaly_detector import AnomalyDetector
    from ..risk.kill_switch import KillSwitch
    from ..risk.realtime_monitor import RealTimeMonitor
    from ..signal_pipeline.indicator_engine import IndicatorEngine
    from ..strategies.base import BaseStrategy
    from .mwcb_monitor import MWCBMonitor
    from .regime_publisher import RegimeStatePublisher
    from .signal_service import SignalService

from chetak_config_common.logging import get_logger

logger = get_logger(__name__)


class TickEvaluationService:
    """Runs the main tick loop and evaluates strategies per tick.

    All dict parameters are references to the same objects owned by the engine.
    """

    def __init__(
        self,
        *,
        strategies: dict[str, BaseStrategy],
        strategy_states: dict[str, StrategyState],
        symbol_index: dict[str, list[str]],
        position_managers: dict[str, PositionManager],
        trailing_stops: dict[str, TrailingStopManager],
        exit_managers: dict[str, ExitManager],
        shared_indicators: IndicatorEngine,
        indicator_cache: dict[str, dict[str, float]],
        kill_switch: KillSwitch,
        realtime_monitor: RealTimeMonitor,
        health_monitor: HealthMonitor,
        drift_monitor: DriftMonitor,
        anomaly_detector: AnomalyDetector,
        regime_detector: RegimeDetector,
        correlation_monitor: CorrelationRiskMonitor,
        signal_service: SignalService,
        redis_manager=None,
        redis_db: int = 2,
        sector_rotation: SectorRotationDetector | None = None,
        regime_publisher: RegimeStatePublisher | None = None,
        mwcb_monitor: MWCBMonitor | None = None,
        daily_ohlc_provider=None,
        meta_labeler=None,
    ) -> None:
        self._strategies = strategies
        self._strategy_states = strategy_states
        self._symbol_index = symbol_index
        self._position_managers = position_managers
        self._trailing_stops = trailing_stops
        self._exit_managers = exit_managers
        self._shared_indicators = shared_indicators
        self._indicator_cache = indicator_cache
        self._kill_switch = kill_switch
        self._realtime_monitor = realtime_monitor
        self._health_monitor = health_monitor
        self._drift_monitor = drift_monitor
        self._anomaly_detector = anomaly_detector
        self._regime_detector = regime_detector
        self._correlation_monitor = correlation_monitor
        self._signal_service = signal_service
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._last_pnl_publish: float = 0.0
        self._risk_multiplier_publisher = None
        self._sector_rotation = sector_rotation
        self._regime_publisher = regime_publisher
        self._mwcb_monitor = mwcb_monitor
        self._daily_ohlc_provider = daily_ohlc_provider
        self._meta_labeler = meta_labeler
        self._sector_phases: dict[str, str] = {}

    async def _publish_daily_pnl(self) -> None:
        """Publish aggregate daily P&L to Redis (throttled to every 5s).

        OMS reads ``engine:daily_pnl`` key for defense-in-depth daily loss guard.
        """
        if self._redis_manager is None:
            return
        now = time.monotonic()
        if now - self._last_pnl_publish < 5.0:
            return
        try:
            total_pnl = sum(
                pm.daily_realized_pnl + pm.total_unrealized_pnl
                for pm in self._position_managers.values()
            )
            r = await self._redis_manager.get(self._redis_db)
            await r.set("engine:daily_pnl", str(total_pnl), ex=30)
            self._last_pnl_publish = now
        except Exception:
            logger.warning("Failed to publish daily P&L to Redis", exc_info=True)

    async def _publish_risk_multipliers(self) -> None:
        """Publish adaptive risk multipliers to Redis (throttled to every 30s).

        Tuple of ``(RiskMultiplierPublisher, AdaptiveRiskManager)`` must be
        set on ``_risk_multiplier_publisher`` by the engine at startup.
        """
        if self._risk_multiplier_publisher is None:
            return
        try:
            publisher, manager = self._risk_multiplier_publisher
            await publisher.publish(manager)
        except Exception:
            logger.warning("Failed to publish risk multipliers", exc_info=True)

    async def run(
        self,
        tick_queue: asyncio.Queue[NormalizedTick],
        shutdown_event: asyncio.Event,
    ) -> None:
        """Main tick processing loop. Blocks until shutdown."""
        from ..metrics import TICKS_RECEIVED

        logger.info("Entering tick evaluation loop...")

        while not shutdown_event.is_set():
            try:
                # Load Shedding: drain stale ticks when queue is backing up.
                if tick_queue.qsize() > 100:
                    dropped = 0
                    last_ticks: dict[str, NormalizedTick] = {}
                    while tick_queue.qsize() > 10:
                        try:
                            shed_tick = tick_queue.get_nowait()
                            last_ticks[shed_tick.symbol] = shed_tick
                            dropped += 1
                        except asyncio.QueueEmpty:
                            break
                    # MTM update on shed ticks so risk monitors see current prices
                    for _sym, last in last_ticks.items():
                        for pm in self._position_managers.values():
                            pm.mark_to_market(last)
                    if dropped > 0:
                        from ..metrics import TICKS_DROPPED
                        TICKS_DROPPED.inc(dropped)

                tick = await asyncio.wait_for(
                    tick_queue.get(), timeout=1.0
                )
            except TimeoutError:
                self._kill_switch.heartbeat()
                continue
            except asyncio.CancelledError:
                break

            self._kill_switch.heartbeat()
            TICKS_RECEIVED.inc()

            if not self._realtime_monitor.check_portfolio():
                continue

            # Publish aggregate P&L to Redis for OMS daily loss guard
            await self._publish_daily_pnl()

            # Publish adaptive risk multipliers to Redis for OMS
            await self._publish_risk_multipliers()

            try:
                await self._evaluate_tick(tick)
            except Exception:
                logger.critical("CRITICAL: Unhandled exception in tick evaluation", exc_info=True)

    async def _evaluate_tick(self, tick: NormalizedTick) -> None:
        """Evaluate strategies subscribed to this tick's symbol (O(1) lookup)."""
        from ..metrics import STRATEGY_EVAL_LATENCY, TICK_EVAL_LATENCY

        start = time.monotonic()

        with trace_span("evaluate_tick", {"symbol": tick.symbol, "price": tick.price}):
            # First-tick fallback: set MWCB opening price if not yet set
            if (
                self._mwcb_monitor is not None
                and self._mwcb_monitor._opening_price is None
                and "NIFTY" in tick.symbol
                and "BANK" not in tick.symbol
            ):
                self._mwcb_monitor.set_opening_price(tick.price)
                logger.info("MWCB opening price set from first tick: %.2f", tick.price)

            # MWCB check — halt all strategy eval during market-wide circuit breaker
            if self._mwcb_monitor and "NIFTY" in tick.symbol and "BANK" not in tick.symbol:
                try:
                    mwcb = self._mwcb_monitor.on_tick(
                        tick.price,
                        datetime.fromtimestamp(tick.timestamp / 1000, tz=UTC),
                    )
                    if mwcb.is_halted:
                        return  # Skip all strategy eval during MWCB halt
                except Exception:
                    logger.exception("MWCB monitor error for %s", tick.symbol)

            # Shared indicators — isolated so a crash doesn't kill all strategies
            try:
                shared_indicators = self._shared_indicators.on_tick(tick) or {}
            except Exception:
                logger.exception("Shared indicator error for %s — using empty", tick.symbol)
                shared_indicators = {}
            self._indicator_cache[tick.symbol] = shared_indicators

            # Regime detection — isolated
            try:
                current_regime = self._regime_detector.on_tick(
                    tick.symbol, tick.price, tick.volume,
                )
            except Exception:
                logger.exception("Regime detector error for %s", tick.symbol)
                from chetak_strategies.regime import MarketRegime
                current_regime = MarketRegime.LOW_VOL_RANGE

            # Sector rotation — feed tick price to detector (isolated)
            if self._sector_rotation is not None:
                try:
                    phase = self._sector_rotation.on_tick(tick.symbol, tick.price)
                    if phase is not None:
                        prev = self._sector_phases.get(tick.symbol)
                        self._sector_phases[tick.symbol] = phase.value
                        if phase.value != prev and self._regime_publisher is not None:
                            try:
                                await self._regime_publisher.publish_sector(
                                    tick.symbol, phase.value,
                                )
                            except Exception:
                                logger.exception(
                                    "Sector phase publish error for %s", tick.symbol,
                                )
                except Exception:
                    logger.exception("Sector rotation error for %s", tick.symbol)

            # Regime state publishing to Redis (isolated)
            if self._regime_publisher is not None:
                try:
                    hurst = self._regime_detector.get_hurst(tick.symbol)
                    confidence = self._regime_detector.get_regime_confidence(tick.symbol)
                    await self._regime_publisher.publish_regime(
                        tick.symbol, current_regime.value, confidence, hurst,
                    )
                except Exception:
                    logger.exception("Regime publisher error for %s", tick.symbol)

            try:
                self._correlation_monitor.update(tick.symbol, tick.price)
            except Exception:
                logger.exception("Correlation monitor error for %s", tick.symbol)

            # ML safety checks — isolated
            ml_penalty = 1.0
            try:
                features = self._extract_features(tick, shared_indicators)
                drift_penalty = self._drift_monitor.observe(features.astype(np.float32))
                anomaly_penalty = self._anomaly_detector.check(features, symbol=tick.symbol)
                if not (0.0 <= drift_penalty <= 1.0):
                    drift_penalty = 0.0
                if not (0.0 <= anomaly_penalty <= 1.0):
                    anomaly_penalty = 0.0
                ml_penalty = min(drift_penalty, anomaly_penalty)
            except Exception:
                logger.exception("ML safety check error for %s — defaulting ml_penalty=1.0", tick.symbol)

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

            pm = self._position_managers.get(sid)
            if pm:
                pm.mark_to_market(tick)
                if not self._realtime_monitor.check_strategy(sid, pm):
                    continue

                pending_exits: list[tuple] = []

                tsm = self._trailing_stops.get(sid)
                if tsm:
                    for pos in pm.open_positions:
                        if pos.symbol == tick.symbol:
                            exit_signal = tsm.update(pos, tick)
                            if exit_signal:
                                pending_exits.append((exit_signal, sid))

                em = self._exit_managers.get(sid)
                if em:
                    for pos in pm.open_positions:
                        if pos.symbol == tick.symbol:
                            exit_signal = em.check_exits(pos, tick)
                            if exit_signal:
                                pending_exits.append((exit_signal, sid))

            strategy._indicator_state = shared_indicators
            strategy._current_regime = current_regime
            strategy._current_sector_phase = self._sector_phases.get(tick.symbol)

            # Inject previous-day OHLC for daily-data strategies
            if self._daily_ohlc_provider is not None:
                strategy._daily_ohlc = self._daily_ohlc_provider.get(tick.symbol)

            # Regime-aware parameter adjustment
            try:
                hurst = self._regime_detector.get_hurst(tick.symbol)
                strategy.adjust_for_regime(current_regime, hurst)
            except Exception:
                logger.exception("Regime adjustment error for %s/%s", sid, tick.symbol)

            if not pending_exits:
                try:
                    signal = strategy.on_tick(tick)
                    self._health_monitor.heartbeat(sid)
                except Exception:
                    logger.exception("Strategy %s error on tick", sid)
                    self._health_monitor.record_error(sid)
                    continue

                if signal is not None:
                    # MetaLabeler gate — filter signals via secondary ML model
                    if self._meta_labeler is not None and self._meta_labeler.is_active:
                        meta_result = self._meta_labeler.evaluate(
                            signal=signal,
                            features=self._extract_features(tick, shared_indicators),
                            regime=(
                                current_regime.value
                                if hasattr(current_regime, "value")
                                else str(current_regime)
                            ),
                            strategy_win_rate=0.5,
                            volatility=0.0,
                        )
                        if not meta_result.should_trade:
                            continue
                    await self._signal_service.handle_signal(signal, sid, ml_penalty=ml_penalty)
            else:
                self._health_monitor.heartbeat(sid)

            for exit_sig, exit_sid in pending_exits:
                try:
                    await self._signal_service.handle_signal(exit_sig, exit_sid)
                except Exception:
                    logger.exception("Exit signal handling error: strategy=%s symbol=%s", exit_sid, exit_sig.symbol)

            STRATEGY_EVAL_LATENCY.labels(strategy_id=sid).observe(
                time.monotonic() - strat_start
            )

        TICK_EVAL_LATENCY.observe(time.monotonic() - start)

    @staticmethod
    def _extract_features(
        tick: NormalizedTick, indicators: dict[str, float],
    ) -> np.ndarray:
        """Extract feature vector from tick + indicators for ML safety checks.

        Uses normalized/relative features so the anomaly detector works
        correctly across multiple symbols with different price levels.
        Raw price and volume are excluded (captured by relative features).
        """
        price = tick.price or 1.0
        ema_fast = indicators.get("ema_fast", price)
        ema_slow = indicators.get("ema_slow", price)
        atr = indicators.get("atr_14", 0.0)
        features = [
            indicators.get("rsi_14", 50.0),
            indicators.get("macd_histogram", 0.0),
            indicators.get("bb_bandwidth", 0.0),
            (atr / price * 100) if price > 0 else 0.0,  # ATR as % of price
            ((ema_fast - ema_slow) / ema_slow * 100) if ema_slow > 0 else 0.0,  # EMA spread %
            indicators.get("volume_ratio", 1.0),
            indicators.get("price_change_pct", 0.0),
            indicators.get("volatility", 0.0),
        ]

        # ATR-normalized features (scale-invariant)
        if atr > 0:
            ema_9 = indicators.get("ema_9", price)
            sma_20 = indicators.get("sma_20", price)
            sma_50 = indicators.get("sma_50", price)
            vwap = indicators.get("vwap", price)
            features.append((ema_9 - sma_20) / atr)
            features.append((price - sma_50) / atr)
            features.append((price - vwap) / atr)
            features.append(indicators.get("sma_20_slope_5", 0.0))
            features.append(indicators.get("ema_9_slope_5", 0.0))
        else:
            features.extend([0.0, 0.0, 0.0, 0.0, 0.0])

        return np.array(features, dtype=np.float64)
