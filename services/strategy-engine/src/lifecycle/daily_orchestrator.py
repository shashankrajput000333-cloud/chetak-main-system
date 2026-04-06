"""Daily Lifecycle Orchestrator -- automates the full trading day lifecycle.

Schedule (IST):
    06:00  Pre-market: Reset daily state, reload strategies & risk from DB
    09:10  Pre-open: Warm up indicators, update tick subscriptions
    09:15  Market open: Activate strategies, begin tick processing
    15:15  EOD: Record daily PnL, square-off all positions
    15:30  Post-market: Deactivate strategies, stop ticks, publish daily report
    22:00  Overnight: Log daily summary, clean up buffers

Replaces manual start/stop with a timer-based state machine.
Uses asyncio scheduling with IST timezone awareness.
Publishes lifecycle events to Kafka for audit trail.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta
from datetime import time as dt_time
from enum import Enum
from typing import TYPE_CHECKING, Any

from chetak_config_common.clock import IST
from chetak_infra_common import InstrumentSyncer
from chetak_models.market_calendar import IndianMarketCalendar, MarketCalendar

from ..communication.db_reader import DatabaseReader
from ..lifecycle.warmup import WarmupManager

if TYPE_CHECKING:
    from ..engine import StrategyExecutionEngine
    from ..models import StrategyConfig

logger = logging.getLogger(__name__)

class MarketPhase(str, Enum):
    """Trading day phases."""
    OVERNIGHT = "overnight"
    PRE_MARKET = "pre_market"
    PRE_OPEN = "pre_open"
    MARKET_OPEN = "market_open"
    EOD = "eod"
    POST_MARKET = "post_market"


# IST schedule boundaries
_SCHEDULE: list[tuple[dt_time, MarketPhase]] = [
    (dt_time(6, 0), MarketPhase.PRE_MARKET),
    (dt_time(9, 10), MarketPhase.PRE_OPEN),
    (dt_time(9, 15), MarketPhase.MARKET_OPEN),
    (dt_time(15, 15), MarketPhase.EOD),
    (dt_time(15, 30), MarketPhase.POST_MARKET),
    (dt_time(22, 0), MarketPhase.OVERNIGHT),
]


def _ist_now() -> datetime:
    return datetime.now(IST)


def _current_phase() -> MarketPhase:
    """Determine current market phase based on IST time."""
    now = _ist_now().time()
    phase = MarketPhase.OVERNIGHT
    for boundary, p in _SCHEDULE:
        if now >= boundary:
            phase = p
    return phase


def _seconds_until(target: dt_time) -> float:
    """Seconds from now until ``target`` IST time today (or tomorrow if past)."""
    now = _ist_now()
    target_dt = now.replace(
        hour=target.hour, minute=target.minute, second=0, microsecond=0,
    )
    if target_dt <= now:
        target_dt += timedelta(days=1)
    return (target_dt - now).total_seconds()


class DailyOrchestrator:
    """Automates the full trading day lifecycle as an async state machine.

    Usage::

        orch = DailyOrchestrator(engine)
        asyncio.create_task(orch.run())
    """

    def __init__(
        self,
        engine: StrategyExecutionEngine,
        calendar: MarketCalendar | None = None,
    ) -> None:
        self._engine = engine
        self._phase = MarketPhase.OVERNIGHT
        self._cancel_event = asyncio.Event()
        self._callbacks: dict[MarketPhase, list] = {p: [] for p in MarketPhase}
        self._calendar: MarketCalendar = calendar or IndianMarketCalendar()
        self._intraday_sync_task: asyncio.Task | None = None

    def on_phase(self, phase: MarketPhase, callback) -> None:
        """Register a callback for a specific market phase transition."""
        self._callbacks[phase].append(callback)

    @property
    def current_phase(self) -> MarketPhase:
        return self._phase

    async def run(self) -> None:
        """Main orchestration loop. Blocks until cancelled."""
        self._phase = _current_phase()
        logger.info("Daily orchestrator started — current phase: %s", self._phase.value)

        # Run the current phase handler on startup so that mid-phase restarts
        # still execute setup logic (e.g. pre_market halt clearing).
        try:
            await self._on_phase_change(self._phase)
        except Exception:
            logger.exception("Error running startup phase handler: %s", self._phase.value)

        while not self._cancel_event.is_set():
            new_phase = _current_phase()

            if new_phase != self._phase:
                old = self._phase
                self._phase = new_phase
                logger.warning(
                    "=== Market phase transition: %s -> %s ===",
                    old.value, new_phase.value,
                )
                await self._on_phase_change(new_phase)

            # Sleep until the next phase boundary
            wait = self._seconds_until_next_transition()
            if wait > 0:
                try:
                    await asyncio.wait_for(
                        self._cancel_event.wait(), timeout=min(wait, 60.0),
                    )
                    break
                except TimeoutError:
                    pass

    async def _on_phase_change(self, phase: MarketPhase) -> None:
        """Execute actions for a phase transition."""
        try:
            if phase == MarketPhase.PRE_MARKET:
                await self._pre_market()
            elif phase == MarketPhase.PRE_OPEN:
                await self._pre_open()
            elif phase == MarketPhase.MARKET_OPEN:
                await self._market_open()
            elif phase == MarketPhase.EOD:
                await self._eod()
            elif phase == MarketPhase.POST_MARKET:
                await self._post_market()
            elif phase == MarketPhase.OVERNIGHT:
                await self._overnight()
        except Exception:
            logger.exception("Error in phase %s handler", phase.value)

        # Run registered callbacks
        for cb in self._callbacks.get(phase, []):
            try:
                result = cb()
                if asyncio.iscoroutine(result):
                    await result
            except Exception:
                logger.exception("Phase callback error: %s", phase.value)

        await self._publish_lifecycle_event(phase)

    # ── Phase Handlers ────────────────────────────────────────────────

    async def _pre_market(self) -> None:
        """06:00 IST: Reset daily state, reload strategies & risk from DB."""
        logger.info("PRE-MARKET: Initialising for trading day")
        engine = self._engine

        # Each step is individually wrapped so one failure doesn't cascade.

        # 1. Reset daily counters
        try:
            engine._eod_handler.reset_daily()
            engine.portfolio.reset_daily()
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset daily counters")

        # 2. Reset health monitor (allow fresh restarts/day)
        try:
            engine.health_monitor.reset_daily()
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset health monitor")

        # 3. Reset performance tracker daily counters
        try:
            for sid in list(engine._strategies):
                engine.performance_tracker.reset_daily(sid)
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset performance tracker")

        # 4. Resume kill switch — only auto-clear system-issued halts.
        #    Risk-based halts (daily_loss_limit, max_drawdown) require manual
        #    operator override to prevent cascading day-over-day losses.
        try:
            _SAFE_HALT_REASONS = {"system:shutdown", "eod", "system:post_market", ""}

            def _is_safe_halt(reason: str) -> bool:
                """Check if halt reason is safe to auto-clear at pre-market."""
                if reason in _SAFE_HALT_REASONS:
                    return True
                # Health monitor pauses are transient — auto-clear daily
                if reason.startswith("Health monitor:"):
                    return True
                return False

            if engine.kill_switch.is_engine_halted():
                reason = engine.kill_switch.halt_reason
                if _is_safe_halt(reason):
                    engine.kill_switch.resume_engine()
                    logger.info("Kill switch auto-cleared (reason=%s)", reason)
                else:
                    logger.warning(
                        "Kill switch NOT auto-cleared — requires manual override (reason=%s)",
                        reason,
                    )
            for sid in list(engine.kill_switch.halted_strategies):
                strat_reason = engine.kill_switch.strategy_halt_reason(sid)
                if _is_safe_halt(strat_reason):
                    engine.kill_switch.resume_strategy(sid)
                    logger.info("Strategy %s kill switch auto-cleared (reason=%s)", sid, strat_reason)
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset kill switch")

        # 5. Reset ML monitors
        try:
            engine._drift_monitor.reset()
            engine._anomaly_detector.reset()
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset ML monitors")

        # 5a. Reset statistical validator (daily reset of chi-squared tracking)
        try:
            engine._stat_validator.reset()
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset stat validator")

        # 5b. Reset regime detector and correlation monitor (E3, E6)
        try:
            engine._regime_detector.reset()
            engine._correlation_monitor.reset()
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset regime/correlation monitors")

        # 5b2. Reset sector rotation detector (Phase 3)
        try:
            engine._sector_rotation.reset()
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset sector rotation")

        # 5b3. Reset MWCB monitor (Phase 4)
        try:
            engine._mwcb_monitor.reset()
        except Exception:
            logger.exception("PRE-MARKET: Failed to reset MWCB monitor")

        # 5c. Load drift reference for DriftMonitor activation
        try:
            from ..ml.drift_reference_loader import DriftReferenceLoader
            loader = DriftReferenceLoader()
            ref = await loader.load(engine._redis_manager, db=engine._config.redis_session_db)
            if ref is not None and ref.shape[0] >= DriftReferenceLoader.MIN_SAMPLES:
                engine._drift_monitor.set_reference(ref)
                logger.info("DriftMonitor activated: reference=%s", ref.shape)
            else:
                logger.info(
                    "DriftMonitor inactive: insufficient reference data (%s)",
                    ref.shape if ref is not None else "None",
                )
        except Exception:
            logger.exception("PRE-MARKET: DriftMonitor reference load failed")

        # 6. Clear stale indicator cache
        try:
            engine._indicator_cache.clear()
        except Exception:
            logger.exception("PRE-MARKET: Failed to clear indicator cache")

        # 7. Clear pre-trade duplicate tracker
        try:
            engine._pre_trade._dup_check._recent_keys.clear()
        except Exception:
            logger.exception("PRE-MARKET: Failed to clear duplicate tracker")

        # 8. Reload strategies from DB (hot-swap: deploy new, undeploy removed)
        try:
            db_reader = DatabaseReader(dsn=engine._config.database_url)
            await db_reader.connect()
            try:
                db_configs = await db_reader.load_strategies()
                await self._sync_strategies(db_configs)

                # 8b. Load previous-day OHLC for daily-data strategies
                try:
                    all_syms = list({s for cfg in db_configs for s in cfg.symbols})
                    engine._daily_ohlc_provider.reset()
                    await engine._daily_ohlc_provider.load(db_reader._pool, all_syms)
                    logger.info("DailyOHLC loaded for %d symbols", len(all_syms))
                except Exception:
                    logger.exception("PRE-MARKET: DailyOHLC load failed -- gap/pivot strategies degrade gracefully")

                # 9. Reload risk policies
                policies = await db_reader.load_risk_policies()
                for policy in policies:
                    if policy.scope == "global":
                        engine._pre_trade.max_position_size = policy.engine.max_position_size
                        engine._pre_trade.max_order_value = policy.max_order_value_inr
                        engine._pre_trade.max_price_deviation_pct = policy.engine.max_price_deviation_pct
                        engine._pre_trade.max_exposure = policy.engine.max_exposure_inr
                        logger.info("Refreshed global risk policy from DB")
                        break
            finally:
                await db_reader.close()
        except Exception:
            logger.exception("PRE-MARKET: DB reload failed — using existing state")

        # 10. Start IdentityService (centralized broker token management)
        if engine._identity_service._refreshers:
            try:
                await engine._identity_service.start()
                logger.info(
                    "IdentityService started (%d broker refreshers)",
                    len(engine._identity_service._refreshers),
                )
            except Exception:
                logger.exception("PRE-MARKET: IdentityService startup failed")
        else:
            logger.info("IdentityService skipped -- no broker refreshers registered (manual auth mode)")

        # 11. Run daily instrument sync (MDaaS pipeline)
        try:
            syncer = InstrumentSyncer(redis_manager=engine._redis_manager)
            # Register broker sources if available
            # (real implementations will register actual broker fetchers)
            results = await syncer.sync_all()
            logger.info("Instrument sync complete: %s", results)
        except Exception:
            logger.exception("PRE-MARKET: Instrument sync failed — using cached data")

        # 12. Refresh fundamental data cache
        try:
            await engine._fundamental_provider.refresh()
        except Exception:
            logger.warning("PRE-MARKET: Fundamental data refresh failed")

        # 13. Restore ML accuracy from Redis (P0-5: persistence across restarts)
        try:
            r = await engine._redis_manager.get(4)  # ML Redis DB
            await engine._model_server.restore_accuracy(r)
        except Exception:
            logger.warning("PRE-MARKET: ML accuracy restore failed — starting fresh")

        # 14. Refresh L1 universe rankings from Redis DB 3
        try:
            updated = await engine._universe_subscriber.refresh(
                engine._redis_manager, redis_db=3,
            )
            if updated:
                logger.info("PRE-MARKET: Universe rankings loaded (%d symbols)",
                            len(engine._universe_subscriber.top_symbols))
        except Exception:
            logger.warning("PRE-MARKET: Universe ranking refresh failed — L1 gate uses defaults")

        # 14b. Auto-promote disabled→shadow if L1 model now has rankings
        try:
            if (
                engine._pyramid_mode_manager.mode == "disabled"
                and engine._universe_subscriber.has_rankings
            ):
                new_mode = engine._pyramid_mode_manager.on_model_trained()
                if new_mode:
                    engine._signal_service._alpha_pyramid_mode = new_mode
                    logger.info("PRE-MARKET: Pyramid auto-promoted to '%s'", new_mode)
        except Exception:
            logger.warning("PRE-MARKET: Pyramid auto-promotion check failed")

        # 14c. Evaluate autonomous strategy health (re-enable checks)
        try:
            for sid, health_mgr in engine._strategy_health_managers.items():
                health_mgr.evaluate()
        except Exception:
            logger.warning("PRE-MARKET: Autonomous health evaluation failed")

        # 14d. Evaluate autonomous risk regime
        try:
            engine._adaptive_risk_manager.evaluate()
        except Exception:
            logger.warning("PRE-MARKET: Autonomous risk evaluation failed")

        # 14e. Force-publish risk multipliers to Redis after evaluation
        try:
            pub = getattr(engine, "_risk_multiplier_publisher", None)
            if pub is not None:
                await pub.publish(engine._adaptive_risk_manager, force=True)
        except Exception:
            logger.warning("PRE-MARKET: Risk multiplier publish failed")

        # 15. Reset multi-TF candle buffers for new trading day
        try:
            engine._live_multi_tf_computer.reset()
        except Exception:
            logger.warning("PRE-MARKET: Multi-TF computer reset failed")

        logger.info(
            "PRE-MARKET complete: %d strategies, kill_switch=%s",
            engine.active_strategy_count,
            "OK" if not engine.kill_switch.is_engine_halted() else "HALTED",
        )

    async def _sync_strategies(self, db_configs: list[StrategyConfig]) -> None:
        """Deploy new strategies, undeploy removed ones."""
        engine = self._engine
        db_ids = {c.strategy_id for c in db_configs}
        current_ids = set(engine._strategy_configs.keys())

        # Undeploy strategies removed from DB
        for sid in current_ids - db_ids:
            logger.info("Undeploying strategy removed from DB: %s", sid)
            await engine.undeploy_strategy(sid)

        # Deploy new strategies
        for cfg in db_configs:
            if cfg.strategy_id not in current_ids:
                try:
                    await engine.deploy_strategy(cfg)
                    logger.info("Deployed new strategy from DB: %s", cfg.strategy_id)
                except Exception:
                    logger.exception("Failed to deploy strategy: %s", cfg.strategy_id)

    async def _pre_open(self) -> None:
        """09:10 IST: Warm up indicators, update tick subscriptions."""
        logger.info("PRE-OPEN: Warming up strategies")
        engine = self._engine

        # 1. Warm up all deployed strategies with historical candles
        try:
            warmup = WarmupManager(db_url=engine._config.database_url)
            results = await warmup.warmup_all(
                engine._strategies, engine._strategy_configs,
                indicator_engine=engine._shared_indicators,
            )
            for sid, syms in results.items():
                total = sum(syms.values())
                if total > 0:
                    logger.info("Warmed up %s: %d candles across %d symbols", sid, total, len(syms))
        except Exception:
            logger.exception("PRE-OPEN: Warm-up failed — starting cold")

        # 2. Update tick subscriptions (handles symbol changes from pre-market reload)
        all_symbols: list[str] = []
        for cfg in engine._strategy_configs.values():
            all_symbols.extend(cfg.symbols)

        # 2a. Merge universe rankings (fallback if autopilot hasn't updated DB)
        try:
            universe_symbols = engine._universe_subscriber.top_symbols
            if universe_symbols:
                all_symbols.extend(universe_symbols)
                logger.info(
                    "PRE-OPEN: Merged %d universe symbols into active set",
                    len(universe_symbols),
                )
        except Exception:
            logger.warning("PRE-OPEN: Universe symbol merge failed", exc_info=True)

        all_symbols = list(set(all_symbols))

        if engine._grpc_consumer:
            engine._grpc_consumer.update_symbols(all_symbols)
            logger.info("Updated tick subscriptions: %d symbols", len(all_symbols))
        else:
            await engine.start_tick_consumer(all_symbols)
            logger.info("Started tick consumer: %d symbols", len(all_symbols))

        # 2b. Publish active symbols for scout dynamic subscription
        try:
            import orjson

            r = await engine._redis_manager.get(2)
            active_symbols_json = orjson.dumps(list(set(all_symbols))).decode()
            await r.set("engine:active_symbols", active_symbols_json)
            await r.publish("engine:symbols_updated", active_symbols_json)
            logger.info(
                "Published engine:active_symbols (%d symbols) for scout",
                len(set(all_symbols)),
            )
        except Exception:
            logger.warning("Failed to publish active symbols", exc_info=True)

        # 3. Position recovery (in case of overnight restart)
        try:
            await engine._recover_positions()
        except Exception:
            logger.warning("PRE-OPEN: Position recovery failed")

        logger.info(
            "PRE-OPEN complete: %d strategies, %d symbols",
            engine.active_strategy_count,
            len(all_symbols),
        )

    async def _market_open(self) -> None:
        """09:15 IST: Activate strategies, begin tick processing."""
        from ..models import StrategyState
        engine = self._engine
        already_active = sum(
            1 for s in engine._strategy_states.values()
            if s == StrategyState.ACTIVE
        )
        logger.info(
            "MARKET_OPEN phase handler: starting (%d strategies already active)",
            already_active,
        )

        # 1. Set all deployed strategies to ACTIVE
        for sid in list(engine._strategies):
            if engine._strategy_states.get(sid) != StrategyState.ACTIVE:
                engine._strategy_states[sid] = StrategyState.ACTIVE
                logger.info("Activated strategy: %s", sid)

        # 1b. Clear pre-market health monitor halts (deadlock prevention).
        #     Health monitor halts strategies when no valid ticks flow during
        #     pre-market (bid>ask rejection).  Tick evaluation skips halted
        #     strategies, so heartbeat() never fires and recovery never
        #     triggers.  We break this deadlock here at market open.
        try:
            _SAFE_HALT_REASONS = {"system:shutdown", "eod", "system:post_market", ""}

            def _is_safe_halt(reason: str) -> bool:
                if reason in _SAFE_HALT_REASONS:
                    return True
                if reason.startswith("Health monitor:"):
                    return True
                return False

            if engine.kill_switch.is_engine_halted():
                reason = engine.kill_switch.halt_reason
                if _is_safe_halt(reason):
                    engine.kill_switch.resume_engine()
                    logger.info("MARKET OPEN: Engine kill switch auto-cleared (reason=%s)", reason)

            for sid in list(engine.kill_switch.halted_strategies):
                strat_reason = engine.kill_switch.strategy_halt_reason(sid)
                if _is_safe_halt(strat_reason):
                    engine.kill_switch.resume_strategy(sid)
                    logger.info("MARKET OPEN: Strategy %s kill switch auto-cleared (reason=%s)", sid, strat_reason)
        except Exception:
            logger.exception("MARKET OPEN: Failed to clear kill switch halts")

        # 1c. Reset health monitor levels AND refresh heartbeats so the
        #     monitor doesn't immediately re-halt strategies.
        try:
            if hasattr(engine, '_health_monitor'):
                engine._health_monitor.reset_daily()
                # Refresh heartbeats for all strategies so the 30s timeout
                # doesn't fire before the first tick arrives.
                for sid in list(engine._strategies):
                    engine._health_monitor.heartbeat(sid)
                logger.info("MARKET OPEN: Health monitor reset + heartbeats refreshed")
        except Exception:
            logger.exception("MARKET OPEN: Failed to reset health monitor")

        # 2. Fresh heartbeat for dead man switch
        engine.kill_switch.heartbeat()

        # 2b. Set Nifty opening price on MWCB monitor from Redis tick
        if engine._mwcb_monitor is not None:
            try:
                r = await engine._redis_manager.get(1)  # Ticks DB
                tick_data = await r.get("ticks:NSE:NIFTY50-INDEX")
                if tick_data:
                    import orjson
                    nifty = orjson.loads(tick_data)
                    opening = float(nifty.get("ltp", 0))
                    if opening > 0:
                        engine._mwcb_monitor.set_opening_price(opening)
                        logger.info("MWCB opening price set: %.2f", opening)
            except Exception:
                logger.warning(
                    "Failed to set MWCB opening price — first tick fallback active",
                    exc_info=True,
                )

        # 3. Start Tier 3 Intraday Position Sync (15 min polling loop)
        if self._intraday_sync_task is None or self._intraday_sync_task.done():
            self._intraday_sync_task = asyncio.create_task(
                self._intraday_rectifier_loop(), name="intraday-sync-loop"
            )

        logger.info(
            "MARKET_OPEN phase handler: complete (%d strategies active, health_monitor reset, intraday_sync started)",
            engine.active_strategy_count,
        )

    async def _intraday_rectifier_loop(self) -> None:
        """Runs every 15 minutes during MARKET_OPEN. Acts as the Tier 3 Sync."""
        logger.info("Intraday rectifier loop started (15m interval)")
        interval_seconds = 15 * 60  # 15 minutes
        try:
            while self._phase in (MarketPhase.MARKET_OPEN, MarketPhase.EOD):
                await asyncio.sleep(interval_seconds)
                logger.info("Running scheduled intraday position sync...")
                try:
                    # Run auto-rectification checking in-memory state vs broker state
                    await self._engine._rectifier.run_all_strategies()
                except Exception:
                    logger.exception("Error during scheduled intraday sync")
        except asyncio.CancelledError:
            logger.info("Intraday rectifier loop cancelled")
        finally:
            self._intraday_sync_task = None

    async def _eod(self) -> None:
        """15:15 IST: Record daily PnL, square off all positions."""
        logger.info("EOD: Recording daily performance and triggering square-off")
        engine = self._engine

        # 1. Record end-of-day PnL for Sharpe ratio BEFORE squareoff changes positions
        for sid, pm in engine._position_managers.items():
            daily_pnl = float(pm.daily_realized_pnl)
            engine.performance_tracker.end_of_day(sid, daily_pnl)

        # 1b. Save daily snapshots to Redis (E4: Performance Persistence)
        for sid, pm in engine._position_managers.items():
            try:
                perf = engine.performance_tracker._get_or_create(sid)
                await engine._performance_store.save_daily(sid, perf.to_dict())
            except Exception:
                logger.exception("EOD: Failed to save daily snapshot for %s", sid)

        # 1c. Champion/challenger auto-promotion (B2)
        try:
            if hasattr(engine._model_server, "check_promotion"):
                for model_type in getattr(engine._model_server, "_model_types", []):
                    promoted = engine._model_server.check_promotion(model_type)
                    if promoted:
                        logger.info("Model promoted: %s challenger -> champion", model_type)
        except Exception:
            logger.exception("EOD: Champion/challenger promotion failed")

        # 2. Execute squareoff (existing logic)
        if not engine._eod_handler._squared_off_today:
            await engine._eod_handler.execute_squareoff(engine)
            engine._eod_handler._squared_off_today = True

        # 3. Autonomous pyramid mode evaluation
        try:
            pmm = engine._pyramid_mode_manager
            # Record today's total PnL for mode regression detection
            total_pnl = sum(
                pm.total_realized_pnl for pm in engine._position_managers.values()
            )
            pmm.record_daily_pnl(total_pnl)

            # Evaluate transition (shadow→active, active→shadow)
            new_mode = pmm.evaluate_transition()
            if new_mode != engine._signal_service._alpha_pyramid_mode:
                engine._signal_service._alpha_pyramid_mode = new_mode
                logger.info(
                    "EOD: Pyramid mode auto-transitioned to '%s' (reason: %s)",
                    new_mode, pmm.state.transition_reason,
                )
        except Exception:
            logger.warning("EOD: Pyramid mode evaluation failed")

        # 4. Autonomous strategy health — record daily returns and evaluate
        try:
            for sid, pm in engine._position_managers.items():
                if sid in engine._strategy_health_managers:
                    strategy_pnl = pm.total_realized_pnl
                    engine._strategy_health_managers[sid].record_daily_return(strategy_pnl)
        except Exception:
            logger.warning("EOD: Autonomous health recording failed")

        # 5. Autonomous risk regime — record market return
        try:
            # Use aggregate portfolio return as proxy for market vol
            total_pnl = sum(
                pm.total_realized_pnl for pm in engine._position_managers.values()
            )
            base_capital = engine._adaptive_sizer.base_capital
            if base_capital > 0:
                daily_return = total_pnl / base_capital
                engine._adaptive_risk_manager.record_daily_return(daily_return)
        except Exception:
            logger.warning("EOD: Autonomous risk recording failed")

        # 6. Autonomous model lifecycle — evaluate daily
        try:
            for model_type, mlm in engine._model_lifecycle_managers.items():
                mlm.evaluate_daily()
        except Exception:
            logger.warning("EOD: Autonomous model lifecycle evaluation failed")

    async def _post_market(self) -> None:
        """15:30 IST: Deactivate strategies, stop ticks, publish daily report."""
        logger.info("POST-MARKET: Winding down")
        engine = self._engine

        # 1. Deactivate all strategies
        from ..models import StrategyState
        for sid in list(engine._strategies):
            engine._strategy_states[sid] = StrategyState.PAUSED

        # 1b. Stop Intraday Sync loop
        if self._intraday_sync_task and not self._intraday_sync_task.done():
            self._intraday_sync_task.cancel()

        # 2. Stop tick consumer (no ticks after market close)
        if engine._grpc_consumer:
            await engine._grpc_consumer.stop()
            engine._grpc_consumer = None
            logger.info("Tick consumer stopped")

        # 3. Publish daily performance summary to Redis
        try:
            date_str = _ist_now().strftime("%Y-%m-%d")
            snapshots = engine.performance_tracker.snapshot_all()
            if snapshots:
                r = await engine._redis_manager.get(engine._config.redis_session_db)
                await r.set(
                    f"engine:daily_report:{date_str}",
                    json.dumps(snapshots),
                    ex=86400 * 7,  # Keep 7 days
                )
                logger.info("Published daily report: %d strategies", len(snapshots))
        except Exception:
            logger.exception("POST-MARKET: Failed to publish daily report")

        # 4. Flush trade journal to Redis (E5: Trade Journal)
        try:
            flushed = await engine._trade_journal.flush_to_redis(
                engine._redis_manager, db=engine._config.redis_session_db,
            )
            logger.info("POST-MARKET: Flushed %d journal entries", flushed)
            engine._trade_journal.reset_daily()
        except Exception:
            logger.exception("POST-MARKET: Journal flush failed")

        # 5. Save all performance data to Redis (E4: Performance Persistence)
        try:
            await engine._performance_store.save_all(engine.performance_tracker)
        except Exception:
            logger.exception("POST-MARKET: Failed to save performance data")

        # 5c. Save ML accuracy counters to Redis (P0-5: persistence)
        try:
            r = await engine._redis_manager.get(4)  # ML Redis DB
            await engine._model_server.save_accuracy(r)
            logger.info("POST-MARKET: Saved ML accuracy counters")
        except Exception:
            logger.exception("POST-MARKET: ML accuracy save failed")

        # 5b. Save drift reference for next trading day
        try:
            from ..ml.drift_reference_loader import DriftReferenceLoader
            loader = DriftReferenceLoader()
            buf = engine._drift_monitor._buffer
            if buf and len(buf) >= DriftReferenceLoader.MIN_SAMPLES:
                import numpy as np
                features = np.array(buf, dtype=np.float32)
                await loader.save(engine._redis_manager, features, db=engine._config.redis_session_db)
                logger.info("POST-MARKET: Saved drift reference (%d samples)", len(buf))
            else:
                logger.info(
                    "POST-MARKET: Skipped drift reference save (buffer=%d, min=%d)",
                    len(buf) if buf else 0, DriftReferenceLoader.MIN_SAMPLES,
                )
        except Exception:
            logger.exception("POST-MARKET: Drift reference save failed")

        # 5. Run position reconciliation + auto-rectification
        try:
            reports = await engine._rectifier.run_all_strategies()
            for sid, report in reports.items():
                if report.discrepancies_found > 0:
                    logger.warning(
                        "POST-MARKET rectification %s: %d discrepancies, %d corrected",
                        sid, report.discrepancies_found, report.corrections_applied,
                    )
        except Exception:
            logger.exception("POST-MARKET: Position rectification failed")

        # 5. Stop IdentityService (only if it was started)
        try:
            if engine._identity_service._refresh_task is not None:
                await engine._identity_service.stop()
        except Exception:
            logger.exception("POST-MARKET: IdentityService stop failed")

        logger.info("POST-MARKET complete")

    async def _overnight(self) -> None:
        """22:00 IST: Overnight maintenance and summary."""
        logger.info("OVERNIGHT: Running maintenance")
        engine = self._engine

        # 1. Log daily summary
        perf = engine.performance_tracker.get_all_performances()
        total_trades = sum(p.total_trades for p in perf.values())
        total_pnl = sum(p.total_pnl for p in perf.values())
        logger.info(
            "DAILY SUMMARY: %d strategies, %d trades, PnL=%.2f",
            len(perf), total_trades, total_pnl,
        )

        # 2. Clear shared indicator buffers (will be re-warmed at pre-open)
        engine._shared_indicators.reset()

        # 3. Clear daily OHLC cache
        try:
            engine._daily_ohlc_provider.reset()
        except Exception:
            logger.exception("OVERNIGHT: DailyOHLC reset failed")

        logger.info("OVERNIGHT complete")

    # ── Lifecycle Event Publishing ────────────────────────────────────

    async def _publish_lifecycle_event(self, phase: MarketPhase) -> None:
        """Publish a lifecycle phase-change event to Kafka."""
        event: dict[str, Any] = {
            "event": "lifecycle_phase_change",
            "phase": phase.value,
            "timestamp": int(_ist_now().timestamp() * 1000),
            "active_strategies": self._engine.active_strategy_count,
        }
        # Publish to Kafka if producer is available
        producer = self._engine._kafka_producer
        if producer is not None:
            try:
                await producer.publish_risk_event(event)
            except Exception:
                logger.warning("Failed to publish lifecycle event to Kafka")
        logger.info("Lifecycle event: %s", event)

    # ── Utilities ─────────────────────────────────────────────────────

    def _seconds_until_next_transition(self) -> float:
        """Seconds until the next phase boundary."""
        now = _ist_now().time()
        for boundary, _ in _SCHEDULE:
            if boundary > now:
                return _seconds_until(boundary)
        # All boundaries past -- next is tomorrow's first
        return _seconds_until(_SCHEDULE[0][0])

    def cancel(self) -> None:
        """Cancel the orchestrator loop."""
        self._cancel_event.set()
