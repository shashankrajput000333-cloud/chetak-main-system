# Strategy Engine Architecture Upgrade -- Technical Specification

> **Date:** 2026-02-17 | **Pod:** 6 (Strategy Engine) | **Version:** 2.1.0
> **Status:** Implemented | **Tests:** 157 passing (102 new)

---

## Table of Contents

1. [Overview](#overview)
2. [P0: Critical Fixes](#p0-critical-fixes)
3. [P1: Self-Running / Autonomous Engine](#p1-self-running--autonomous-engine)
4. [P2: Execution & Analytics Improvements](#p2-execution--analytics-improvements)
5. [P3: New Feature Modules](#p3-new-feature-modules)
6. [Testing Strategy](#testing-strategy)
7. [Data Flow Diagrams](#data-flow-diagrams)

---

## Overview

This upgrade transforms the Strategy Engine from a manually-operated tick processor into a self-running autonomous trading system. The changes span 18 items across 4 priority levels:

| Priority | Items | Category |
|----------|-------|----------|
| P0 | 4 | Critical bug fixes and code deduplication |
| P1 | 4 | Autonomous engine lifecycle and self-healing |
| P2 | 5 | Execution improvements and analytics |
| P3 | 5 | New feature modules |

**Files Created:** 13 new | **Files Modified:** 12 | **Files Deleted:** 1

### Architecture After Upgrade

```
┌─────────────────────────────────────────────────────────────────────┐
│  Strategy Execution Engine (Pod 6) v2.1                             │
│                                                                     │
│  ┌────────────┐  ┌─────────────┐  ┌──────────┐  ┌───────────────┐ │
│  │ Tick        │→ │ Shared      │→ │ Strategy │→ │ Risk Checks   │ │
│  │ Consumer    │  │ Indicator   │  │ Evaluate │  │ (Pre/RT/Kill) │ │
│  │ (gRPC)      │  │ Engine      │  │ + Stops  │  │ + Health Mon  │ │
│  └────────────┘  └─────────────┘  └──────────┘  └───────┬───────┘ │
│                                                           │         │
│  ┌────────────┐  ┌─────────────┐  ┌──────────┐  ┌───────▼───────┐ │
│  │ Daily       │  │ Strategy    │  │ Position │  │ Order         │ │
│  │ Orchestrator│  │ Scheduler   │  │ Manager  │  │ Publisher     │ │
│  │ (IST phases)│  │ (auto-deploy│  │ (adv.    │  │ (live/paper)  │ │
│  └────────────┘  │  VIX/expiry)│  │  sizing) │  └───────────────┘ │
│                   └─────────────┘  └──────────┘                     │
│  ┌────────────┐  ┌─────────────┐  ┌──────────┐  ┌───────────────┐ │
│  │ Warm-Up     │  │ A/B Tester  │  │ Perf     │  │ Trade         │ │
│  │ Manager     │  │             │  │ Tracker  │  │ Journal       │ │
│  └────────────┘  └─────────────┘  └──────────┘  └───────────────┘ │
│  ┌────────────┐  ┌─────────────┐  ┌──────────┐                     │
│  │ Correlation │  │ ChartInk    │  │ ML Auto- │                     │
│  │ Monitor     │  │ Scanner     │  │ Rotation │                     │
│  └────────────┘  └─────────────┘  └──────────┘                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## P0: Critical Fixes

### P0.1: EOD Implementation Consolidation

**Problem:** Two competing EOD implementations existed — `eod_manager.py` (standalone) and `positions/eod_handler.py` (scheduler-based). Both partially implemented; neither had pending order cancellation.

**Solution:** Merged all functionality into `positions/eod_handler.py`. Deleted `eod_manager.py`.

**File:** `services/strategy-engine/src/positions/eod_handler.py`

```python
class EODHandler:
    """Manages end-of-day position square-off and session cleanup."""

    async def execute_squareoff(self, engine) -> dict:
        """Execute the EOD square-off: cancel pending, close all, cleanup."""
        # Step 0: Cancel pending (unfilled) orders via OMS cancel channel
        cancelled_count = await self._cancel_pending_orders(engine)
        # Step 1: Close all open positions
        for sid, pm in list(engine._position_managers.items()):
            for pos in pm.open_positions:
                exit_side = OrderSide.SELL if pos.side == OrderSide.BUY else OrderSide.BUY
                order = OrderRequest(
                    strategy_id=sid,
                    symbol=pos.symbol,
                    side=exit_side,
                    quantity=abs(pos.current_qty),
                    price=pos.last_price or pos.avg_entry_price,
                    order_type=OrderType.MARKET,
                    tag="eod_squareoff",
                )
                await engine.publish_order(order)
        # Step 2: Reset daily counters
        self._cleanup_session(engine)
```

**Pending Order Cancellation** uses Redis pub/sub to the OMS (Pod 5):

```python
async def _cancel_pending_orders(self, engine) -> int:
    """Publish cancel_all to orders:cancel Redis channel."""
    cancel_channel = "orders:cancel"
    for sid in list(engine._strategy_configs.keys()):
        payload = orjson.dumps({
            "action": "cancel_all",
            "strategy_id": sid,
            "reason": "eod_squareoff",
            "timestamp": int(_ist_now().timestamp() * 1000),
        })
        await publisher._redis.publish(cancel_channel, payload)
```

**Redis Pub/Sub Pattern** (verified via [redis-py docs](https://github.com/redis/redis-py)):

```python
# Publisher (EODHandler in Pod 6):
await redis.publish("orders:cancel", payload)

# Subscriber (OMS in Pod 5):
pubsub = redis.pubsub()
await pubsub.subscribe("orders:cancel")
async for message in pubsub.listen():
    if message["type"] == "message":
        data = orjson.loads(message["data"])
        # Cancel all pending orders for data["strategy_id"]
```

---

### P0.2: ML Strategy DI Pattern

**Problem:** `engine.py:deploy_strategy()` had a hardcoded `if config.strategy_type == "ml_signal"` check to inject `ModelServer`. Adding new strategies requiring dependencies would require modifying the engine.

**Solution:** Convention-based DI using `required_deps` class attribute.

**Strategy side:**

```python
# services/strategy-engine/src/strategies/ml_signal.py
class MLSignalStrategy(BaseStrategy):
    required_deps: tuple[str, ...] = ("model_server",)

    def __init__(self, model_server: ModelServer | None = None) -> None:
        super().__init__()
        self._model_server = model_server
```

**Engine side:**

```python
# services/strategy-engine/src/engine.py
class StrategyExecutionEngine:
    def __init__(self, config):
        # DI registry
        self._dep_registry = {"model_server": self._model_server}

    def _create_strategy(self, cls: type[BaseStrategy]) -> BaseStrategy:
        """Create strategy instance with DI for required dependencies."""
        required = getattr(cls, "required_deps", ())
        if not required:
            return cls()
        kwargs = {}
        for dep_name in required:
            dep = self._dep_registry.get(dep_name)
            if dep is None:
                raise ValueError(
                    f"Strategy {cls.__name__} requires '{dep_name}' "
                    f"but it is not in the dependency registry"
                )
            kwargs[dep_name] = dep
        return cls(**kwargs)
```

**Adding a new strategy with dependencies:**

```python
@register_strategy("my_new_strategy")
class MyNewStrategy(BaseStrategy):
    required_deps = ("model_server", "some_service")

    def __init__(self, model_server=None, some_service=None):
        ...
```

---

### P0.3: Silent Data Loss Metrics

**Problem:** Both `grpc_tick_consumer.py` and `order_publisher.py` silently dropped data when queues were full (`except asyncio.QueueFull: pass`).

**Solution:** Added Prometheus metrics and warning logs.

**Metrics defined** (verified via [prometheus-client docs](https://github.com/prometheus/client_python)):

```python
# services/strategy-engine/src/metrics.py
from prometheus_client import Counter, Gauge

TICKS_DROPPED = Counter(
    "engine_ticks_dropped_total",
    "Number of ticks dropped due to full queue",
)
FILLS_DROPPED = Counter(
    "engine_fills_dropped_total",
    "Number of fills dropped due to full queue",
)
TICK_QUEUE_SIZE = Gauge(
    "engine_tick_queue_size",
    "Current size of the tick processing queue",
)
FILL_QUEUE_SIZE = Gauge(
    "engine_fill_queue_size",
    "Current size of the fill processing queue",
)
```

**Usage in tick consumer:**

```python
# grpc_tick_consumer.py
try:
    tick_queue.put_nowait(tick)
    TICKS_RECEIVED.inc()
except asyncio.QueueFull:
    TICKS_DROPPED.inc()
    logger.warning(
        "Tick queue full -- tick dropped: %s @ %.2f",
        tick.symbol, tick.price,
    )
```

---

## P1: Self-Running / Autonomous Engine

### P1.1: Daily Lifecycle Orchestrator

**File:** `services/strategy-engine/src/lifecycle/daily_orchestrator.py`

Automates the full trading day as a state machine with 6 IST-based phases:

```
06:00 IST  ──▶ PRE_MARKET   (load strategies, warm-up indicators, health checks)
09:10 IST  ──▶ PRE_OPEN     (subscribe symbols, start tick consumer)
09:15 IST  ──▶ MARKET_OPEN  (begin tick processing, activate strategies)
15:15 IST  ──▶ EOD          (square-off positions, cancel pending orders)
15:30 IST  ──▶ POST_MARKET  (flush Kafka, publish daily reports)
22:00 IST  ──▶ OVERNIGHT    (ML training trigger, update risk policies)
```

```python
class MarketPhase(str, Enum):
    OVERNIGHT = "overnight"
    PRE_MARKET = "pre_market"
    PRE_OPEN = "pre_open"
    MARKET_OPEN = "market_open"
    EOD = "eod"
    POST_MARKET = "post_market"

PHASE_SCHEDULE: list[tuple[dt_time, MarketPhase]] = [
    (dt_time(6, 0), MarketPhase.PRE_MARKET),
    (dt_time(9, 10), MarketPhase.PRE_OPEN),
    (dt_time(9, 15), MarketPhase.MARKET_OPEN),
    (dt_time(15, 15), MarketPhase.EOD),
    (dt_time(15, 30), MarketPhase.POST_MARKET),
    (dt_time(22, 0), MarketPhase.OVERNIGHT),
]

class DailyOrchestrator:
    async def run(self) -> None:
        """Background loop that transitions phases based on IST time."""
        while not self._cancel_event.is_set():
            new_phase = self._determine_phase()
            if new_phase != self._current_phase:
                await self._transition(new_phase)
            await asyncio.sleep(10)  # check every 10s
```

**Timezone handling:**

```python
IST = timezone(timedelta(hours=5, minutes=30))

def _ist_now() -> datetime:
    return datetime.now(IST)
```

---

### P1.2: Self-Healing Health Monitor

**File:** `services/strategy-engine/src/lifecycle/health_monitor.py`

Implements a 5-level graduated response system for strategy health:

```
HEALTHY(0) ──▶ WARNING(1) ──▶ THROTTLED(2) ──▶ PAUSED(3) ──▶ HALTED(4)
    │              │                │               │              │
    │         log warning      log + slow       kill_switch    undeploy +
    │                          tick eval        halt strategy  auto-restart
    └──────────────────────────────────────────────────────────────┘
                    Recovery path (error window resets)
```

**Configuration:**

```python
@dataclass
class HealthConfig:
    warn_errors: int = 3        # errors/60s to trigger WARNING
    throttle_errors: int = 5    # errors/60s to trigger THROTTLED
    pause_errors: int = 10      # errors/60s to trigger PAUSED
    halt_errors: int = 20       # errors/60s to trigger HALTED
    heartbeat_timeout: float = 30.0
    auto_restart_enabled: bool = True
    max_restarts_per_day: int = 3
    restart_cooldown_sec: float = 30.0
```

**Auto-restart flow:**

```python
async def _auto_restart(self, strategy_id: str) -> None:
    """Undeploy, wait, and redeploy with fresh state."""
    await asyncio.sleep(self._config.restart_cooldown_sec)
    strat_config = self._engine._strategy_configs.get(strategy_id)
    await self._engine.undeploy_strategy(strategy_id)
    # Reset health state
    health.error_count = 0
    health.level = HealthLevel.HEALTHY
    self._engine.kill_switch.resume_strategy(strategy_id)
    await self._engine.deploy_strategy(strat_config)
```

**Integration with engine tick loop:**

```python
# engine.py: _evaluate_tick()
try:
    signal = strategy.on_tick(tick)
    self._health_monitor.heartbeat(strategy_id)  # success
except Exception:
    self._health_monitor.record_error(strategy_id)  # failure
```

---

### P1.3: Strategy Performance Tracker

**File:** `services/strategy-engine/src/analytics/performance_tracker.py`

Per-strategy analytics computed from completed trades:

| Metric | Formula | Description |
|--------|---------|-------------|
| Win Rate | `winning_trades / total_trades` | Fraction of profitable trades |
| Avg Win/Loss | `gross_profit / winning_trades` | Mean P&L for winners/losers |
| Profit Factor | `gross_profit / gross_loss` | Ratio of gains to losses |
| Expectancy | `total_pnl / total_trades` | Expected P&L per trade |
| Sharpe Ratio | `(mean_return / std_return) * sqrt(252)` | Annualized risk-adjusted return |
| Max Drawdown | `peak_pnl - current_pnl` | Worst peak-to-trough decline |
| Signal Accuracy | `profitable_signals / total_signals` | % signals that led to profit |

```python
class PerformanceTracker:
    def record_trade(self, trade: TradeRecord) -> None:
        perf = self._get_or_create(trade.strategy_id)
        perf.total_trades += 1
        perf.total_pnl += trade.pnl
        if trade.is_winner:
            perf.winning_trades += 1
            perf.gross_profit += trade.pnl
        else:
            perf.losing_trades += 1
            perf.gross_loss += abs(trade.pnl)
        # Drawdown tracking
        if perf.total_pnl > perf.peak_pnl:
            perf.peak_pnl = perf.total_pnl
        current_dd = perf.peak_pnl - perf.total_pnl
        if current_dd > perf.max_drawdown:
            perf.max_drawdown = current_dd

    def end_of_day(self, strategy_id: str, daily_pnl: float) -> None:
        """Append daily return for rolling Sharpe calculation."""
        perf = self._get_or_create(strategy_id)
        perf.daily_returns.append(daily_pnl)  # deque(maxlen=252)
```

**Sharpe Ratio** (annualized, risk-free rate = 0):

```python
@property
def sharpe_ratio(self) -> float:
    if len(self.daily_returns) < 2:
        return 0.0
    returns = list(self.daily_returns)
    mean = sum(returns) / len(returns)
    variance = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    std = math.sqrt(variance)
    if std == 0:
        return 0.0
    return (mean / std) * math.sqrt(252)  # annualize
```

---

### P1.4: Strategy Warm-Up System

**File:** `services/strategy-engine/src/lifecycle/warmup.py`

Replays historical candles through strategies before live trading to populate indicator state (EMA, RSI, Bollinger Bands).

```python
class WarmupManager:
    DEFAULT_WARMUP_CANDLES = 200

    async def warmup_strategy(
        self, strategy_id: str, strategy, symbols: list[str],
    ) -> None:
        for symbol in symbols:
            candles = await self._load_candles(symbol, self._candle_count)
            for candle in candles:
                tick = NormalizedTick(
                    symbol=symbol,
                    timestamp=int(candle.timestamp.timestamp() * 1000),
                    price=candle.close,
                    volume=candle.volume,
                )
                strategy.on_tick(tick)  # populates indicator buffers
```

**Data source:** TimescaleDB `candles_1m` table via asyncpg:

```sql
SELECT timestamp, open, high, low, close, volume
FROM candles_1m
WHERE symbol = $1
ORDER BY timestamp DESC
LIMIT $2
```

---

## P2: Execution & Analytics Improvements

### P2.1: Shared IndicatorEngine (Deduplication)

**Problem:** Each of the 5 built-in strategies created its own `IndicatorEngine()`, computing indicators redundantly for shared symbols.

**Solution:** Engine owns a single `IndicatorEngine`. Pre-computes once per tick, injects via `strategy._indicator_state`.

**Engine side:**

```python
# engine.py
class StrategyExecutionEngine:
    def __init__(self, config):
        self._shared_indicators = IndicatorEngine()
        self._indicator_cache: dict[str, dict[str, float]] = {}

    async def _evaluate_tick(self, tick):
        # Compute once per tick
        shared_indicators = self._shared_indicators.on_tick(tick) or {}
        self._indicator_cache[tick.symbol] = shared_indicators

        for strategy_id, strategy in relevant_strategies:
            strategy._indicator_state = shared_indicators  # inject
            signal = strategy.on_tick(tick)
```

**Strategy side (backward-compatible):**

```python
# ema_crossover.py (and all other strategies)
def on_tick(self, tick: NormalizedTick) -> Signal | None:
    # Use injected shared indicators, fall back to local engine
    indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
    if not indicators:
        return None
    # ... rest of strategy logic unchanged
```

---

### P2.2: Advanced Position Sizing

**File:** `services/strategy-engine/src/positions/position_manager.py`

Integrates sizing algorithms from `packages/chetak-strategies/src/chetak_strategies/position_sizing.py`.

| Method | Description | When to Use |
|--------|-------------|-------------|
| `simple` | `risk_budget / price` | Default, no stop info |
| `fixed_fractional` | Risk fixed % of capital using stop distance | When stop-loss is known |
| `kelly` | Kelly criterion from historical win rate | High-frequency, stable edge |
| `half_kelly` | Conservative half-Kelly (f*/2) | Same edge, less variance |
| `volatility_adjusted` | ATR-based sizing (2*ATR stop) | Volatility-aware |

```python
class PositionManager:
    def __init__(self, ..., sizing_method="simple", sizing_params=None):
        self._sizing_method = sizing_method
        self._sizing_params = sizing_params or {}

    def calculate_quantity(self, symbol: str, price: float, atr: float = 0.0) -> int:
        if self._sizing_method == "fixed_fractional":
            risk_pct = self._sizing_params.get("risk_pct", 1.0)
            stop_distance = atr * 2 if atr > 0 else self._sizing_params.get("stop_distance", price * 0.02)
            qty = fixed_fractional(self.risk_budget, risk_pct, stop_distance)
        elif self._sizing_method == "kelly":
            fraction = kelly_criterion(self._win_rate, self._avg_win, self._avg_loss)
            qty = int(float(fraction) * self.risk_budget / price)
        elif self._sizing_method == "volatility_adjusted":
            risk_per_trade = self._sizing_params.get("risk_per_trade", self.risk_budget * 0.01)
            qty = volatility_adjusted(atr, risk_per_trade) if atr > 0 else int(self.risk_budget / price)
        else:
            qty = int(self.risk_budget / price)
        return max(0, min(available, qty))
```

**Configuration via StrategyConfig.params:**

```python
StrategyConfig(
    strategy_id="momentum_1",
    strategy_type="momentum_intraday",
    symbols=["NSE:RELIANCE-EQ"],
    params={
        "sizing_method": "volatility_adjusted",
        "sizing_params": {"risk_per_trade": 1000.0},
    },
)
```

---

### P2.3: Paper Trading Mode

**Files:** `config.py`, `order_publisher.py`, `engine.py`

Simulates order fills without connecting to Redis/OMS.

```python
# config.py
@dataclass
class EngineConfig:
    paper_mode: bool = False
    paper_slippage_bps: float = 5.0  # basis points
```

```python
# order_publisher.py
class OrderPublisher:
    async def publish_order(self, order: OrderRequest) -> None:
        if self._paper_mode:
            await self._simulate_fill(order)
            return
        # ... normal Redis publish

    async def _simulate_fill(self, order: OrderRequest) -> None:
        slip_factor = self._paper_slippage_bps / 10_000
        if order.side == OrderSide.BUY:
            fill_price = order.price * (1 + slip_factor)  # worse for buyer
        else:
            fill_price = order.price * (1 - slip_factor)  # worse for seller
        fill = OrderFill(
            order_id=f"paper-{self._paper_order_counter}",
            strategy_id=order.strategy_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            fill_price=fill_price,
            timestamp=int(time.time() * 1000),
        )
        self.fill_queue.put_nowait(fill)  # feeds back into engine
```

---

### P2.4: Trade Journal

**File:** `services/strategy-engine/src/analytics/trade_journal.py`

Records the complete lifecycle of every trade for post-hoc analysis:

```
SIGNAL → ORDER → FILLED → (MTM updates) → CLOSED
```

**Key metrics per trade:**

| Metric | Description |
|--------|-------------|
| Entry Slippage | `abs(fill_price - signal_price) / signal_price * 10000` (bps) |
| R-Multiple | `pnl / (abs(fill_price - stop_loss) * quantity)` |
| MAE | Maximum Adverse Excursion (worst unrealized loss) |
| MFE | Maximum Favorable Excursion (best unrealized gain) |

```python
# Full lifecycle example:
journal = TradeJournal()
jid = journal.record_signal("ema_1", "NSE:REL", "BUY", 100.0, confidence=0.8)
journal.record_order(jid, price=100.0, quantity=10, order_type="LIMIT")
journal.record_fill(jid, fill_price=100.05, quantity=10, fees=5.0, stop_loss=95.0)

# During trade — update on each tick:
journal.update_mtm(jid, current_price=105.0)  # tracks MFE
journal.update_mtm(jid, current_price=98.0)   # tracks MAE

# On exit:
completed = journal.record_exit(jid, exit_price=110.0, reason="target")
# completed.pnl = (110 - 100.05) * 10 - 5 = 94.5
# completed.r_multiple = 94.5 / (|100.05 - 95| * 10) = 1.87
```

---

## P3: New Feature Modules

### P3.1: Centralized Stop Manager

**File:** `services/strategy-engine/src/risk/stop_manager.py`

5 stop types, all managed centrally:

| Type | Description | Key Parameters |
|------|-------------|----------------|
| `FIXED` | Price-level stop | `stop_price` |
| `TRAILING_PCT` | Trail by % from peak | `trail_pct` |
| `TRAILING_ATR` | Trail by N*ATR from peak | `trail_atr_mult`, requires ATR feed |
| `TIME_BASED` | Exit after N seconds | `max_hold_seconds`, `entry_time` |
| `CHANDELIER` | ATR trail from highest high | `trail_atr_mult`, same as ATR trailing |

```python
mgr = StopManager()
# Add a 2% trailing stop for a long position:
mgr.add_stop(StopOrder(
    strategy_id="ema_1",
    symbol="NSE:RELIANCE-EQ",
    side="BUY",
    stop_type=StopType.TRAILING_PCT,
    trail_pct=2.0,
    highest_price=entry_price,
))

# On each tick:
signal = mgr.check(tick, strategy_id="ema_1", atr=current_atr)
if signal:
    # signal.signal_type == SignalType.SELL
    # signal.metadata == {"stop_type": "trailing_pct", "stop_price": ..., "trigger_price": ...}
```

**Trailing logic (long position):**

```python
@staticmethod
def _check_trailing_pct(stop: StopOrder, price: float) -> bool:
    stop.highest_price = max(stop.highest_price, price)        # never decreases
    stop.current_stop = stop.highest_price * (1 - stop.trail_pct / 100)
    return price <= stop.current_stop  # True = triggered
```

---

### P3.2: ML Model Auto-Rotation (Champion/Challenger)

**File:** `services/strategy-engine/src/ml/model_server.py` (enhanced)

Runs new models in shadow mode alongside the champion, automatically promoting when accuracy improves.

```
Champion (live)  ──▶ predict(features) ──▶ signals to order pipeline
                         ↕
Challenger (shadow) ──▶ predict(features) ──▶ accuracy tracked, no orders
                         ↕
                   After N predictions with higher accuracy ──▶ auto-promote
```

```python
class ModelServer:
    def predict_with_challenger(self, features: dict) -> tuple[dict, dict]:
        """Run both champion and challenger inference."""
        champion_scores = self.predict(features)
        challenger_scores = {}
        for name, model in self._challengers.items():
            score = self._run_inference(name, model, features)
            challenger_scores[name] = score
        return champion_scores, challenger_scores

    def record_outcome(self, model_name: str, predicted_direction: float, actual_direction: float):
        """Track prediction accuracy for promotion decisions."""
        correct = (predicted_direction > 0) == (actual_direction > 0)
        self._accuracy_tracker[model_name].append(1.0 if correct else 0.0)

    def check_promotion(self) -> str | None:
        """Promote challenger if accuracy exceeds champion after threshold predictions."""
        for name, accuracy_log in self._accuracy_tracker.items():
            if len(accuracy_log) >= self._auto_promote_threshold:
                challenger_acc = sum(accuracy_log) / len(accuracy_log)
                champion_acc = sum(self._champion_accuracy) / max(len(self._champion_accuracy), 1)
                if challenger_acc > champion_acc:
                    self._promote(name)
                    return name
        return None
```

---

### P3.3: Strategy Correlation Monitor

**File:** `services/strategy-engine/src/analytics/correlation_monitor.py`

Computes rolling Pearson correlation between strategy signal streams to detect risk concentration.

```python
class CorrelationMonitor:
    def __init__(self, window=100, alert_threshold=0.8):
        self._signals: dict[str, deque[float]] = {}  # +1/-1/0 per tick

    def record_signal(self, strategy_id: str, direction: float) -> None:
        """Record: +1 (buy), -1 (sell), 0 (hold)."""

    def compute_correlations(self) -> list[CorrelationPair]:
        """Pairwise Pearson correlation between all strategy pairs."""

    def diversification_score(self) -> float:
        """0 (fully correlated) to 1 (fully diversified)."""
        pairs = self.compute_correlations()
        avg_abs_corr = sum(abs(p.correlation) for p in pairs) / len(pairs)
        return max(0.0, 1.0 - avg_abs_corr)
```

**Pearson implementation** (pure Python, no numpy dependency):

```python
@staticmethod
def _pearson(x: list[float], y: list[float]) -> float:
    n = min(len(x), len(y))
    if n < 5:
        return 0.0
    x, y = x[-n:], y[-n:]
    mean_x = sum(x) / n
    mean_y = sum(y) / n
    cov = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, y))
    var_x = sum((xi - mean_x) ** 2 for xi in x)
    var_y = sum((yi - mean_y) ** 2 for yi in y)
    denom = math.sqrt(var_x * var_y)
    return cov / denom if denom != 0 else 0.0
```

---

### P3.4: ChartInk Auto-Scanner

**File:** `services/strategy-engine/src/external/chartink_scanner.py`

HTTP scraper that fetches ChartInk scanner results at 9:20 AM IST and injects them into `ChartInk920Strategy`.

```python
class ChartInkScanner:
    async def fetch_scan_results(self) -> list[str]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                self._scan_url,
                data={"scan_clause": self._scan_condition},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            data = response.json()
            # ChartInk returns {"dataList": [{"nsecode": "RELIANCE"}, ...]}
            symbols = [f"NSE:{item['nsecode']}-EQ"
                       for item in data.get("dataList", [])[:self._max_stocks]
                       if item.get("nsecode")]
            return symbols

    def _inject_into_strategies(self, engine, symbols):
        for sid, strategy in engine._strategies.items():
            if hasattr(strategy, "set_scan_results"):
                strategy.set_scan_results(symbols)
```

---

### P3.5: A/B Testing Framework

**File:** `services/strategy-engine/src/lifecycle/ab_tester.py`

Deploys two strategy variants; version A runs live, version B runs in shadow mode. Compares after N days and auto-undeploys the loser.

```python
@dataclass
class ABTestConfig:
    test_id: str
    strategy_type: str
    symbols: list[str]
    variant_a_id: str          # live version
    variant_a_params: dict
    variant_b_id: str          # shadow version
    variant_b_params: dict
    duration_days: int = 5
    min_trades: int = 20
    comparison_metric: str = "sharpe_ratio"  # or "total_pnl", "win_rate"
```

**Evaluation logic:**

```python
async def _evaluate_test(self, test_id):
    # Get performance from PerformanceTracker
    perf_a = tracker.get_performance(config.variant_a_id)
    perf_b = tracker.get_performance(config.variant_b_id)

    a_value = getattr(perf_a, metric, 0.0)
    b_value = getattr(perf_b, metric, 0.0)

    # Check minimum trade count
    if b_value > a_value and b_enough_trades:
        result.winner = "B"
    else:
        result.winner = "A"

    # Undeploy losing variant
    loser_id = config.variant_b_id if result.winner == "A" else config.variant_a_id
    await self._engine.undeploy_strategy(loser_id)
```

---

## Testing Strategy

### Test Coverage Summary

| Test File | Tests | Module(s) Covered |
|-----------|-------|-------------------|
| `test_performance_tracker.py` | 21 | TradeRecord, StrategyPerformance, PerformanceTracker |
| `test_trade_journal.py` | 18 | JournalEntry, TradeJournal |
| `test_stop_manager.py` | 16 | StopManager, all 5 stop types |
| `test_correlation_monitor.py` | 14 | CorrelationMonitor, Pearson |
| `test_health_monitor.py` | 13 | StrategyHealth, HealthMonitor |
| `test_position_sizing.py` | 12 | PositionManager sizing methods |
| `test_integration.py` | 5 | Engine deploy/undeploy, tick flow |
| `test_positions.py` | 8 | PositionManager fills, MTM |
| `test_risk.py` | 6 | KillSwitch, PreTradeValidator |
| `test_pre_trade_validator.py` | 11 | All 5 pre-trade checks |
| `test_strategies.py` | 5 | EMA crossover, BaseStrategy |
| `test_shared_types.py` | 13 | Type identity from shared packages |
| **Total** | **157** | All tests passing (1.00s) |

### Test Patterns Used

- **Unit tests** for pure data classes (TradeRecord, JournalEntry, StopOrder)
- **Behavioral tests** for stateful managers (PerformanceTracker, TradeJournal, StopManager)
- **Mock-based tests** for engine-dependent modules (HealthMonitor with `MagicMock` engine)
- **Timing-safe tests** using `time.monotonic()` offsets rather than `time.sleep()`

---

## Data Flow Diagrams

### Tick Processing Flow (Updated)

```
gRPC Tick ──▶ SharedIndicatorEngine.on_tick() ──▶ indicator_cache[symbol]
                                                       │
                      ┌────────────────────────────────┤
                      ▼                                ▼
              Strategy._indicator_state         StopManager.check()
                      │                                │
                      ▼                                ▼
              strategy.on_tick(tick)              Exit signal?
                      │                                │
                      ▼                                │
              Signal or None ◄─────────────────────────┘
                      │
                      ▼
              PreTradeValidator.validate()
                      │
                      ▼
              OrderPublisher.publish_order() ──▶ Redis (live) or simulate_fill (paper)
                      │
                      ▼
              PerformanceTracker.record_trade() ← on fill with position close
              TradeJournal.record_*()
              HealthMonitor.heartbeat()
```

### Daily Lifecycle Flow

```
06:00 ──▶ PRE_MARKET ──▶ WarmupManager ──▶ HealthMonitor.run()
          │                                      │
09:10 ──▶ PRE_OPEN ──▶ StrategyScheduler ──▶ deploy strategies
          │                                      │
09:15 ──▶ MARKET_OPEN ──▶ tick processing loop
          │                                      │
15:15 ──▶ EOD ──▶ EODHandler.execute_squareoff()
          │           │── cancel pending orders
          │           │── close all positions
          │           └── reset daily counters
15:30 ──▶ POST_MARKET ──▶ PerformanceTracker.end_of_day()
          │                 └── publish to Kafka
22:00 ──▶ OVERNIGHT ──▶ ML training trigger
```

---

## Phase 4: Infrastructure Hardening

### 4.1 Multi-Timeframe Indicator Support

**Config** (`config.py`):
```python
indicator_timeframes: list[str] = ["1m", "5m", "15m"]
```

Engine creates shared `IndicatorEngine` with configured timeframes. On-demand access:
```python
engine.get_timeframe_indicators("NSE:REL", "5m")
# Returns: {"ema_9_5m": 1850.5, "rsi_14_5m": 62.3, ...}
```

### 4.2 Strategy Parameter Optimizer

**File**: `src/optimization/param_optimizer.py`

```python
optimizer = ParamOptimizer(strategy_cls=EMACrossover, fitness_metric="sharpe_ratio")
optimizer.add_param("ema_fast", values=[5, 9, 12, 15])
optimizer.add_param("ema_slow", values=[21, 26, 50])
results = optimizer.grid_search(historical_ticks, max_combinations=10_000)
# results[0].params = {"ema_fast": 9, "ema_slow": 21}, sharpe=2.1
```

Supports grid search (exhaustive) and random search (n_trials). Evaluates by replaying ticks through strategy and pairing BUY/SELL signals for PnL.

### 4.3 Custom Strategy Sandbox Hardening

**File**: `src/strategies/custom.py` — Three-layer defense:

1. **Import restrictions**: 30+ forbidden modules (os, subprocess, pickle, http, sqlite3, etc.)
2. **Builtin removal**: 12 dangerous builtins (exec, eval, compile, open, globals, etc.)
3. **AST analysis**: Detects `__class__`, `__base__`, `__subclasses__`, `__globals__` escape patterns; 50KB code size limit

### 4.4 Dynamic gRPC Symbol Subscription

**File**: `src/communication/grpc_tick_consumer.py`

```python
await consumer.subscribe(["NSE:TCS", "NSE:INFY"])   # add symbols
await consumer.unsubscribe(["NSE:TCS"])               # remove symbols
consumer.update_symbols(["NSE:HDFC", "NSE:ICICI"])    # replace all
```

Uses `_reconnect_event` to signal soft reconnect with 0.1s backoff (vs exponential for errors). No-op if symbols unchanged.
