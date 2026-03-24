"""Signal service — handles signal processing, order construction, and publishing.

Extracted from StrategyExecutionEngine._handle_signal() and publish_order().
"""
from __future__ import annotations

import time as _time
from typing import TYPE_CHECKING

from chetak_config_common.logging import get_logger
from chetak_config_common.tracing import trace_span

from ..metrics import SIGNALS_GENERATED, SIGNALS_REJECTED
from ..models import OrderRequest, StrategyConfig

# Cooldown period (seconds) after a publish failure (e.g. insufficient capital).
# Prevents the same strategy×symbol from spamming rejected orders every tick.
_PUBLISH_FAIL_COOLDOWN_SEC = 60.0

if TYPE_CHECKING:
    from chetak_strategies.regime import RegimeDetector
    from chetak_strategies.risk import CorrelationRiskMonitor

    from ..analytics.performance_tracker import PerformanceTracker
    from ..analytics.stat_validator import StrategyStatValidator
    from ..analytics.trade_journal import TradeJournal
    from ..communication.ml_state_publisher import MlStatePublisher
    from ..communication.order_publisher import OrderPublisher
    from ..positions.adaptive_sizer import AdaptiveSizer
    from ..positions.portfolio_state import PortfolioState
    from ..positions.position_manager import PositionManager
    from ..risk.pre_trade_validator import PreTradeValidator
    from ..signal_pipeline.signal_aggregator import SignalAggregator
    from ..strategies.base import BaseStrategy

logger = get_logger(__name__)


class SignalService:
    """Processes signals: generates orders, applies sizing, risk checks, publishes.

    All dict parameters are references to the same objects owned by the engine.
    """

    def __init__(
        self,
        *,
        strategies: dict[str, BaseStrategy],
        strategy_configs: dict[str, StrategyConfig],
        position_managers: dict[str, PositionManager],
        portfolio: PortfolioState,
        pre_trade: PreTradeValidator,
        performance_tracker: PerformanceTracker,
        adaptive_sizer: AdaptiveSizer,
        regime_detector: RegimeDetector,
        correlation_monitor: CorrelationRiskMonitor,
        trade_journal: TradeJournal,
        indicator_cache: dict[str, dict[str, float]],
        universe_subscriber: object | None = None,
        alpha_pyramid_mode: str = "disabled",
        l1_alpha_threshold: float = 0.3,
        stat_validator: StrategyStatValidator | None = None,
        signal_aggregator: SignalAggregator | None = None,
    ) -> None:
        self._strategies = strategies
        self._strategy_configs = strategy_configs
        self._position_managers = position_managers
        self._portfolio = portfolio
        self._pre_trade = pre_trade
        self._performance_tracker = performance_tracker
        self._adaptive_sizer = adaptive_sizer
        self._regime_detector = regime_detector
        self._correlation_monitor = correlation_monitor
        self._trade_journal = trade_journal
        self._indicator_cache = indicator_cache
        self._universe_subscriber = universe_subscriber
        self._alpha_pyramid_mode = alpha_pyramid_mode
        self._l1_alpha_threshold = l1_alpha_threshold
        self._stat_validator = stat_validator
        self._signal_aggregator = signal_aggregator
        self._order_publisher: OrderPublisher | None = None
        self._ml_publisher: MlStatePublisher | None = None
        # Cooldown tracker: maps "strategy_id:symbol" → expiry timestamp.
        # Prevents signal spam after publish failures (e.g. insufficient capital).
        self._publish_cooldowns: dict[str, float] = {}

    def set_order_publisher(self, publisher: OrderPublisher) -> None:
        """Late-bind the order publisher (created in engine.start())."""
        self._order_publisher = publisher

    def set_ml_publisher(self, publisher: MlStatePublisher) -> None:
        """Late-bind the ML state publisher (created in engine.start())."""
        self._ml_publisher = publisher

    async def handle_signal(
        self, signal, strategy_id: str, *, ml_penalty: float = 1.0,
    ) -> None:
        """Process a signal: generate order -> risk check -> publish."""
        with trace_span("handle_signal", {
            "strategy_id": strategy_id,
            "signal_type": signal.signal_type.value,
            "symbol": signal.symbol,
        }):
            if ml_penalty < 0.5:
                SIGNALS_REJECTED.labels(
                    strategy_id=strategy_id,
                    reason="ml_safety",
                ).inc()
                return

            # Publish-failure cooldown: suppress repeat signals after rejection
            cooldown_key = f"{strategy_id}:{signal.symbol}"
            cooldown_expiry = self._publish_cooldowns.get(cooldown_key, 0.0)
            if _time.monotonic() < cooldown_expiry:
                return  # silently suppress — already counted as rejected

            # L1 Universe Gate: alpha_score scales final confidence
            _l1_alpha = 1.0
            if (
                self._alpha_pyramid_mode != "disabled"
                and self._universe_subscriber is not None
                and hasattr(self._universe_subscriber, "has_rankings")
                and self._universe_subscriber.has_rankings
            ):
                raw_alpha = self._universe_subscriber.get_alpha_score(signal.symbol)
                if raw_alpha is not None:
                    _l1_alpha = raw_alpha
                    if self._alpha_pyramid_mode == "active" and _l1_alpha < self._l1_alpha_threshold:
                        SIGNALS_REJECTED.labels(
                            strategy_id=strategy_id,
                            reason="l1_alpha_gate",
                        ).inc()
                        logger.debug(
                            "Signal rejected by L1 gate: %s alpha=%.4f < %.4f",
                            signal.symbol, _l1_alpha, self._l1_alpha_threshold,
                        )
                        return
                elif self._alpha_pyramid_mode == "active":
                    _l1_alpha = 0.5  # halve confidence for unranked symbols

            SIGNALS_GENERATED.labels(
                strategy_id=strategy_id,
                signal_type=signal.signal_type.value,
            ).inc()

            strategy = self._strategies.get(strategy_id)
            if strategy is None:
                return

            order = strategy.on_signal(signal)
            if order is None:
                return

            config = self._strategy_configs.get(strategy_id)
            order = self._stamp_algo_id(order, config)

            # Track penalty components for inference recording
            _regime_penalty = 1.0
            _corr_penalty = 1.0
            _stat_penalty = 1.0
            _combined_penalty = ml_penalty

            pm = self._position_managers.get(strategy_id)
            if pm and order.quantity == 0:
                cached = self._indicator_cache.get(signal.symbol, {})
                atr = cached.get("atr_14", 0.0)

                perf = self._performance_tracker._get_or_create(strategy_id)
                snap = self._portfolio.snapshot()
                total_pnl = snap.total_realized_pnl + pm.total_unrealized_pnl
                peak = max(snap.peak_pnl, total_pnl)
                dd = max(0.0, peak - total_pnl)
                dd_pct = (dd / peak * 100) if peak > 0 else 0.0

                # Get current position for this symbol
                current_pos = pm.get_position(signal.symbol)
                current_qty = current_pos.current_qty if current_pos else 0

                # Compute live equity (starting capital + realized PnL)
                current_equity = self._adaptive_sizer.base_capital + snap.total_realized_pnl

                qty = self._adaptive_sizer.compute(
                    price=float(signal.price),
                    atr=atr,
                    win_rate=perf.win_rate,
                    avg_win=perf.avg_win,
                    avg_loss=perf.avg_loss,
                    current_drawdown_pct=dd_pct,
                    max_position_size=config.max_position_size if config else 0,
                    current_position=current_qty,
                    current_equity=current_equity,
                )

                # Combine all penalties multiplicatively, apply single floor.
                # Prevents cascading int() truncation from zeroing quantity.
                combined_penalty = 1.0

                # Opt-in aggregator: blend rule confidence + ML confidence
                # into a single score instead of treating them as separate
                # multiplicative penalties.  Falls back to default behaviour
                # when aggregator is None (ENGINE_USE_AGGREGATOR=false).
                if self._signal_aggregator is not None and ml_penalty < 1.0:
                    _blended = self._signal_aggregator.combine_confidence(
                        rule_confidence=getattr(signal, "confidence", 1.0),
                        ml_confidence=ml_penalty,
                    )
                    combined_penalty *= _blended
                elif ml_penalty < 1.0:
                    combined_penalty *= ml_penalty

                signal_regime = self._regime_detector.get_regime(signal.symbol)
                static_affinity = getattr(strategy, "regime_affinity", {}).get(signal_regime, 0.5)

                # Adaptive factor: auto-tighten if win-rate < 0.3 in this regime
                regime_win_rate = self._performance_tracker.get_regime_win_rate(
                    strategy_id, signal_regime,
                )
                if regime_win_rate is not None and regime_win_rate < 0.3:
                    adaptive_factor = max(0.1, regime_win_rate)
                elif regime_win_rate is not None and regime_win_rate > 0.7:
                    adaptive_factor = min(1.3, 0.7 + regime_win_rate)
                else:
                    adaptive_factor = 1.0

                _regime_penalty = static_affinity * adaptive_factor
                if _regime_penalty < 1.0:
                    combined_penalty *= _regime_penalty

                current_positions = {
                    sid: [pos.symbol for pos in pm_.open_positions]
                    for sid, pm_ in self._position_managers.items()
                    if pm_.open_positions
                }
                corr_penalty = self._correlation_monitor.get_penalty(
                    signal.symbol, current_positions,
                )
                _corr_penalty = corr_penalty
                if corr_penalty < 1.0:
                    combined_penalty *= corr_penalty

                # Statistical validation gate (chi-squared vs random)
                if self._stat_validator is not None:
                    _stat_penalty = self._stat_validator.get_multiplier(strategy_id)
                    if _stat_penalty < 1.0:
                        combined_penalty *= _stat_penalty

                # L1 alpha scaling (universe model output)
                if _l1_alpha < 1.0:
                    combined_penalty *= _l1_alpha

                _combined_penalty = combined_penalty

                if combined_penalty < 1.0 and qty > 0:
                    qty = max(1, int(qty * combined_penalty))

                if qty <= 0:
                    return

                # Build decision context for audit trail + UI visibility
                base_qty = qty  # pre-penalty quantity for audit
                indicator_snapshot = {
                    k: round(v, 6) for k, v in cached.items()
                    if isinstance(v, (int, float))
                }
                decision_context: dict[str, object] = {
                    "signal_confidence": round(getattr(signal, "confidence", 0.0), 4),
                    "signal_type": signal.signal_type.value,
                    "indicators": indicator_snapshot,
                    "ml_score": round(ml_penalty, 4),
                    "ml_abstained": getattr(signal, "_ml_abstained", False),
                    "regime": signal_regime.value if hasattr(signal_regime, "value") else str(signal_regime),
                    "regime_affinity": round(static_affinity, 4),
                    "anomaly_distance": getattr(signal, "_anomaly_distance", None),
                    "drift_psi": getattr(signal, "_drift_psi", None),
                    "correlation_penalty": round(_corr_penalty, 4),
                    "stat_penalty": round(_stat_penalty, 4),
                    "l1_alpha": round(_l1_alpha, 4),
                    "sizing": {
                        "base_qty": base_qty,
                        "ml_penalty": round(ml_penalty, 4),
                        "regime_penalty": round(_regime_penalty, 4),
                        "correlation_penalty": round(_corr_penalty, 4),
                        "stat_penalty": round(_stat_penalty, 4),
                        "combined_penalty": round(combined_penalty, 4),
                        "final_qty": qty,
                    },
                }

                # Merge with any existing upstream metadata (preserves algo_id context etc.)
                existing_meta = order.metadata or {}
                merged_metadata = {**existing_meta, "decision_context": decision_context}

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
                    product_type=order.product_type,
                    metadata=merged_metadata,
                )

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

            self._trade_journal.record_signal(
                strategy_id=strategy_id,
                symbol=signal.symbol,
                side=signal.signal_type.value if hasattr(signal.signal_type, "value") else str(signal.signal_type),
                signal_price=float(signal.price),
                signal_type=signal.signal_type.value if hasattr(signal.signal_type, "value") else str(signal.signal_type),
                confidence=getattr(signal, "confidence", 0.0),
                metadata={"regime": self._regime_detector.get_regime(signal.symbol).value},
            )

            # Publish inference record for ML Dashboard
            if self._ml_publisher:
                try:
                    await self._ml_publisher.record_inference(
                        strategy_id=strategy_id,
                        symbol=signal.symbol,
                        signal_type=signal.signal_type.value if hasattr(signal.signal_type, "value") else str(signal.signal_type),
                        model_score=getattr(signal, "confidence", 0.0),
                        anomaly_penalty=ml_penalty,
                        drift_penalty=ml_penalty,
                        regime_penalty=_regime_penalty,
                        correlation_penalty=_corr_penalty,
                        final_confidence=_combined_penalty,
                        quantity=order.quantity,
                    )
                except Exception:
                    logger.debug("ML inference record publish failed", exc_info=True)

            if self._order_publisher:
                published = await self._order_publisher.publish_order(order)
                if not published:
                    SIGNALS_REJECTED.labels(
                        strategy_id=strategy_id,
                        reason="publish_failed",
                    ).inc()
                    # Set cooldown to prevent signal spam on repeated failures
                    self._publish_cooldowns[cooldown_key] = (
                        _time.monotonic() + _PUBLISH_FAIL_COOLDOWN_SEC
                    )

    async def publish_order(self, order: OrderRequest) -> bool:
        """Publish an order (e.g. EOD squareoff) with pre-trade validation.

        Returns True if published, False if rejected by risk checks.
        """
        config = self._strategy_configs.get(order.strategy_id)
        order = self._stamp_algo_id(order, config)

        if order.tag not in ("eod_squareoff",):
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
            published = await self._order_publisher.publish_order(order)
            if not published:
                SIGNALS_REJECTED.labels(
                    strategy_id=order.strategy_id,
                    reason="publish_failed",
                ).inc()
                return False
        return True

    @staticmethod
    def _stamp_algo_id(order: OrderRequest, config) -> OrderRequest:
        """Stamp algo_id from strategy config onto order (SEBI compliance)."""
        if config is None:
            if not order.algo_id:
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
                    algo_id="LEGACY_MANUAL",
                    product_type=order.product_type,
                    metadata=order.metadata,
                )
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
            product_type=order.product_type,
            metadata=order.metadata,
        )
