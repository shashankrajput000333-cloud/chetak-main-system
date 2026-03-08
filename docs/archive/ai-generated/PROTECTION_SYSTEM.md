> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Comprehensive Protection System

## Overview

Multi-layered protection system designed to prevent losses, ensure system stability, and comply with SEBI/NSE trading regulations. The system uses a **3-layer architecture** with defense-in-depth principles.

---

## Architecture: 3-Layer Protection

```
┌─────────────────────────────────────────────────────────────────┐
│ Layer 1: Pre-Trade Validator (Pod 6, Strategy Engine)          │
│ - Signal-time validation before order generation               │
│ - Fast, in-memory checks (< 5ms latency)                       │
└─────────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────────┐
│ Layer 2: Real-Time Monitor (Pod 6, Continuous)                 │
│ - Portfolio-level monitoring during trading                    │
│ - P&L tracking, drawdown, exposure limits                      │
│ - Circuit breaker: 0=healthy, 1=warning, 2=breach              │
└─────────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────────┐
│ Layer 3: Pre-Submission Guard (Pod 5, OMS)                     │
│ - Final validation before broker submission                    │
│ - Composable RiskPipeline with pluggable RiskCheck ABCs        │
│ - Idempotency, lot size, circuit limit validation              │
└─────────────────────────────────────────────────────────────────┘
```

---

## ✅ IMPLEMENTED PROTECTIONS

### Layer 1: Pre-Trade Validator

**Location**: `services/strategy-engine/src/engine.py`

**Features**:
- **Max position size per symbol**: Prevents over-concentration
- **Max order value**: ₹500,000 per order
- **Price deviation check**: ≤ 5% from LTP (Last Traded Price)
- **Total exposure cap**: ₹2,000,000 per strategy
- **Duplicate detection**: 1-second window to prevent accidental re-submissions

**Code Example**:
```python
async def _validate_signal_risk(self, signal: Signal) -> bool:
    """Layer 1 validation before order generation"""
    # Position size check
    current_position = self._positions.get(signal.symbol, 0)
    if abs(current_position + signal.quantity) > MAX_POSITION_SIZE:
        return False

    # Order value check
    if abs(signal.quantity * signal.price) > 500_000:
        return False

    # Price deviation check
    ltp = await self._get_ltp(signal.symbol)
    if abs(signal.price - ltp) / ltp > 0.05:
        return False

    return True
```

---

### Layer 2: Real-Time Monitor

**Location**: `services/strategy-engine/src/engine.py` (continuous monitoring loop)

**Features**:
- **Daily P&L limit**: ₹50,000 per strategy (auto-disable on breach)
- **Max drawdown**: 10% portfolio drawdown limit
- **Exposure limit**: ₹2,000,000 per strategy
- **Circuit breaker states**:
  - `0` = Healthy (all checks pass)
  - `1` = Warning (approaching limits, send alerts)
  - `2` = Breach (halt trading, cancel pending orders)

**Monitoring Frequency**: Every tick update, P&L recalculated on fills

**Code Example**:
```python
async def _check_circuit_breaker(self) -> int:
    """Layer 2 monitoring: returns 0/1/2"""
    pnl = self._calculate_daily_pnl()
    if pnl < -50_000:
        return 2  # Breach
    elif pnl < -40_000:
        return 1  # Warning

    drawdown = self._calculate_drawdown()
    if drawdown > 0.10:
        return 2  # Breach

    return 0  # Healthy
```

---

### Layer 3: Pre-Submission Guard

**Location**: `services/backend/src/oms/risk/` + `services/backend/src/oms/risk_layer3.py`

**Architecture**:
- **`RiskCheck` ABC**: Base class for composable risk checks
- **`RiskPipeline`**: Chains multiple `RiskCheck` instances
- **Pluggable design**: Add new checks via registration without modifying core OMS

**Implemented Checks**:

#### 1. Daily Order Count Check
```python
class DailyOrderCountCheck(RiskCheck):
    """Reject if user exceeds 1,000 orders/day"""
    async def check(self, order: Order) -> RiskCheckResult:
        count = await self.repo.get_daily_order_count(order.user_id)
        if count >= 1000:
            return RiskCheckResult(passed=False, reason="Daily order limit exceeded")
        return RiskCheckResult(passed=True)
```

#### 2. Max Order Value Check
```python
class MaxOrderValueCheck(RiskCheck):
    """Reject if order value > ₹500,000"""
    async def check(self, order: Order) -> RiskCheckResult:
        value = order.quantity * order.price
        if value > 500_000:
            return RiskCheckResult(passed=False, reason="Order value too high")
        return RiskCheckResult(passed=True)
```

#### 3. Duplicate Order Prevention
```python
class DuplicateOrderCheck(RiskCheck):
    """Uses idempotency_key to detect duplicates"""
    async def check(self, order: Order) -> RiskCheckResult:
        exists = await self.repo.check_idempotency_key(order.idempotency_key)
        if exists:
            return RiskCheckResult(passed=False, reason="Duplicate order")
        return RiskCheckResult(passed=True)
```

#### 4. Lot Size Validation
**Location**: `services/backend/src/oms/risk/lot_size_check.py`
```python
class LotSizeCheck(RiskCheck):
    """F&O orders must be multiples of lot size"""
    async def check(self, order: Order) -> RiskCheckResult:
        instrument = await self.repo.get_instrument(order.symbol)
        if instrument.segment == "FO":
            if order.quantity % instrument.lot_size != 0:
                return RiskCheckResult(passed=False, reason="Invalid lot size")
        return RiskCheckResult(passed=True)
```

#### 5. Circuit Limit Check
**Location**: `services/backend/src/oms/risk/circuit_check.py`
```python
class CircuitLimitCheck(RiskCheck):
    """Reject orders if symbol is in circuit limit (upper/lower freeze)"""
    async def check(self, order: Order) -> RiskCheckResult:
        circuit_status = await self.repo.get_circuit_status(order.symbol)
        if circuit_status in ("upper_circuit", "lower_circuit"):
            return RiskCheckResult(passed=False, reason=f"Symbol in {circuit_status}")
        return RiskCheckResult(passed=True)
```

**Usage**:
```python
# Compose checks in pipeline
pipeline = RiskPipeline([
    DailyOrderCountCheck(),
    MaxOrderValueCheck(),
    DuplicateOrderCheck(),
    LotSizeCheck(),
    CircuitLimitCheck(),
])

result = await pipeline.run(order)
if not result.passed:
    raise RiskViolationError(result.reason)
```

---

### Kill Switch ✅

**Location**: `services/backend/src/oms/kill_switch.py`

**Features**:
- **Activation**: `await kill_switch.activate(reason="manual stop")`
- **Effects**:
  - Cancels all pending orders
  - Blocks new order submissions
  - Can be scoped to: `strategy` / `engine` / `system` level
- **Thread-safe**: Uses `asyncio.Lock` to prevent race conditions
- **Audit trail**: All activations logged to `audit_log` table

**Code Example**:
```python
class KillSwitch:
    def __init__(self):
        self._active = False
        self._lock = asyncio.Lock()

    async def activate(self, reason: str, scope: str = "system"):
        async with self._lock:
            self._active = True
            await self._cancel_all_pending_orders(scope)
            await self._audit_log(f"Kill switch activated: {reason}")

    async def is_active(self) -> bool:
        return self._active
```

**API Endpoint**: `POST /api/v1/oms/kill-switch/activate`

---

### Position Reconciliation ✅

**Location**: `services/backend/src/oms/reconciliation.py`

**Features**:
- **`ReconciliationEngine` class**: Compares internal positions with broker positions
- **Auto-sync**: Celery task `sync_positions` runs every 5 minutes during market hours
- **Discrepancy detection**: Alerts on mismatches, optionally auto-corrects
- **Broker support**: Zerodha, Finvasia, AliceBlue (via broker adapters)

**Code Example**:
```python
class ReconciliationEngine:
    async def reconcile(self, user_id: int):
        internal_positions = await self.repo.get_positions(user_id)
        broker_positions = await self.broker.get_positions(user_id)

        discrepancies = self._compare_positions(internal_positions, broker_positions)

        if discrepancies:
            await self._alert_discrepancies(discrepancies)
            if self.config.auto_correct:
                await self._sync_positions(discrepancies)
```

**Celery Task**:
```python
@celery.task
def sync_positions():
    """Run every 5 minutes during market hours"""
    if not is_market_hours():
        return

    engine = ReconciliationEngine()
    for user_id in active_users:
        await engine.reconcile(user_id)
```

---

### Slippage Monitoring ✅

**Location**: `services/backend/src/oms/slippage_monitor.py`

**Models**:
1. **`VolumeSlippageModel`**: Time-of-day adjusted slippage estimation
2. **`MarketImpactModel`**: Almgren-Chriss square-root impact model

**Features**:
- **Pre-trade estimation**: Predict slippage before order placement
- **Post-trade measurement**: Actual slippage vs. benchmark (arrival price or VWAP)
- **Alert threshold**: 50 bps (basis points)
- **Metrics**:
  - `slippage_bps = (fill_price - benchmark_price) / benchmark_price * 10000`
  - Alerts sent via Telegram/email if > 50 bps

**Code Example**:
```python
class VolumeSlippageModel:
    def estimate(self, order: Order, market_data: MarketData) -> Decimal:
        """Estimate slippage based on volume and time-of-day"""
        adv = market_data.average_daily_volume
        order_fraction = order.quantity / adv

        # Higher slippage during volatile hours (9:15-9:45, 15:00-15:30)
        time_factor = self._get_time_factor(datetime.now().time())

        return order_fraction * time_factor * market_data.volatility
```

**Alert Example**:
```
⚠️ High Slippage Alert
Symbol: RELIANCE
Expected: 2450.00
Filled: 2453.50
Slippage: 143 bps (threshold: 50 bps)
```

---

### Market Hours Protection ✅

**Location**: `packages/chetak-models/src/chetak_models/market_calendar.py`

**Features**:
- **`IndianMarketCalendar` class**: NSE holidays 2024-2026
- **Trading hours**: 09:15 - 15:30 (equity), 09:15 - 23:30 (futures)
- **Methods**:
  - `is_trading_day(date) -> bool`: Check if NSE is open
  - `is_market_hours(datetime) -> bool`: Check if within trading hours
  - `is_expiry_day(date, segment) -> bool`: Check monthly/weekly expiry
  - `next_trading_day(date) -> date`: Skip weekends/holidays

**Code Example**:
```python
class IndianMarketCalendar:
    HOLIDAYS_2025 = [
        date(2025, 1, 26),  # Republic Day
        date(2025, 3, 14),  # Holi
        date(2025, 8, 15),  # Independence Day
        # ... (full list in code)
    ]

    def is_trading_day(self, dt: date) -> bool:
        if dt.weekday() >= 5:  # Saturday/Sunday
            return False
        return dt not in self.HOLIDAYS_2025

    def is_market_hours(self, dt: datetime) -> bool:
        if not self.is_trading_day(dt.date()):
            return False
        return time(9, 15) <= dt.time() <= time(15, 30)
```

**Usage in OMS**:
```python
if not calendar.is_market_hours(datetime.now()):
    raise OrderRejectedError("Market is closed")
```

---

### Audit Trail ✅

**Location**: `services/backend/src/core/audit.py`

**Features**:
- **Append-only `audit_log` table**: PostgreSQL with PL/pgSQL trigger (SEBI compliance)
- **Logged events**:
  - Order placement, modification, cancellation
  - Fill updates
  - Risk check violations
  - Kill switch activations
  - Position reconciliation discrepancies
- **Immutable**: Records cannot be modified (enforced by DB trigger)
- **API**: `GET /api/v1/audit-log?user_id=123&start_date=2025-01-01`

**Schema**:
```sql
CREATE TABLE audit_log (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_id INT,
    action VARCHAR(50) NOT NULL,
    details JSONB NOT NULL,
    ip_address INET,
    session_id VARCHAR(64)
);

-- Prevent updates/deletes
CREATE TRIGGER prevent_audit_modification
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION raise_exception();
```

**Code Example**:
```python
async def log_audit_event(action: str, details: dict, user_id: int = None):
    await db.execute(
        "INSERT INTO audit_log (user_id, action, details) VALUES ($1, $2, $3)",
        user_id, action, json.dumps(details)
    )
```

---

### Rate Limiting ✅

**Location**: `services/backend/src/core/rate_limit.py`

**Algorithm**: Token bucket (Redis-backed, in-memory fallback)

**Limits** (configurable):
- **Per-user**: 100 requests/minute
- **Per-endpoint**: 1000 requests/minute (global)
- **Order placement**: 10 orders/minute per user

**Code Example**:
```python
class RateLimiter:
    async def check_rate_limit(self, user_id: int, endpoint: str) -> bool:
        key = f"rate_limit:{user_id}:{endpoint}"
        current = await redis.get(key)

        if current and int(current) >= LIMIT:
            return False

        await redis.incr(key)
        await redis.expire(key, 60)  # 1 minute window
        return True
```

**FastAPI Middleware**:
```python
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    user_id = get_user_id_from_token(request)
    if not await rate_limiter.check_rate_limit(user_id, request.url.path):
        return JSONResponse({"error": "Rate limit exceeded"}, status_code=429)
    return await call_next(request)
```

---

### Risk Policies (Configurable Limits) ✅

**Location**: `services/backend/src/repositories/risk_policies.py`

**Database Table**: `risk_policies`

**Schema**:
```sql
CREATE TABLE risk_policies (
    id SERIAL PRIMARY KEY,
    scope VARCHAR(20) NOT NULL,  -- 'global', 'strategy', 'symbol'
    scope_id VARCHAR(50),  -- NULL for global, strategy_id or symbol for others
    policy_type VARCHAR(50) NOT NULL,  -- 'max_position_size', 'max_exposure', etc.
    limit_value DECIMAL(20, 2) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Features**:
- **Global policies**: Apply to all users/strategies
- **Strategy-specific policies**: Override global for specific strategy
- **Symbol-specific policies**: Override for specific instruments
- **Hot-reloadable**: Changes take effect without restart

**Code Example**:
```python
# Set global max position size
await repo.set_policy(scope="global", policy_type="max_position_size", value=1_000_000)

# Override for high-volatility strategy
await repo.set_policy(
    scope="strategy",
    scope_id="momentum_v2",
    policy_type="max_position_size",
    value=500_000
)

# Fetch policy with fallback chain: symbol → strategy → global
limit = await repo.get_policy("max_position_size", symbol="RELIANCE", strategy_id="momentum_v2")
```

---

## 🔜 PLANNED PROTECTIONS (Not Yet Implemented)

### 1. Volatility Protection

**Goal**: Auto-disable trading during extreme volatility

**Design**:
```python
class VolatilityProtection(RiskCheck):
    async def check(self, order: Order) -> RiskCheckResult:
        # Fetch historical volatility (30-day rolling)
        hist_vol = await self.repo.get_volatility(order.symbol, days=30)

        # Fetch current intraday volatility
        current_vol = await self.repo.get_intraday_volatility(order.symbol)

        # Reject if current > 2x historical
        if current_vol > hist_vol * 2:
            return RiskCheckResult(passed=False, reason="High volatility detected")

        return RiskCheckResult(passed=True)
```

**Trigger**: Auto-disable strategy if volatility > 2x average

---

### 2. Liquidity Checks

**Goal**: Prevent trading in illiquid instruments

**Design**:
```python
class LiquidityProtection(RiskCheck):
    async def check(self, order: Order) -> RiskCheckResult:
        market_data = await self.repo.get_market_data(order.symbol)

        # Check average daily volume
        if market_data.avg_daily_volume < 100_000:
            return RiskCheckResult(passed=False, reason="Insufficient liquidity")

        # Check order book depth
        if not await self._check_order_book_depth(order):
            return RiskCheckResult(passed=False, reason="Insufficient order book depth")

        # Check bid-ask spread
        spread_bps = (market_data.ask - market_data.bid) / market_data.ltp * 10000
        if spread_bps > 50:  # > 50 bps
            return RiskCheckResult(passed=False, reason="Wide bid-ask spread")

        return RiskCheckResult(passed=True)
```

**Metrics**:
- Minimum ADV (Average Daily Volume): 100,000 shares
- Max bid-ask spread: 50 bps
- Minimum order book depth: Order should not consume > 10% of top 3 levels

---

### 3. Correlation Limits

**Goal**: Prevent excessive correlated positions

**Design**:
```python
class CorrelationProtection(RiskCheck):
    async def check(self, order: Order) -> RiskCheckResult:
        positions = await self.repo.get_all_positions(order.user_id)

        # Fetch correlation matrix (updated daily)
        corr_matrix = await self.repo.get_correlation_matrix()

        # Calculate portfolio correlation with new position
        new_portfolio_corr = self._calculate_correlation(positions + [order], corr_matrix)

        # Reject if average correlation > 0.7
        if new_portfolio_corr > 0.7:
            return RiskCheckResult(passed=False, reason="Excessive portfolio correlation")

        return RiskCheckResult(passed=True)
```

**Metrics**:
- Max average portfolio correlation: 0.7
- Max sector exposure: 30% of portfolio

---

### 4. Cooldown Periods

**Goal**: Prevent rapid trading after losses

**Design**:
```python
class CooldownProtection(RiskCheck):
    async def check(self, order: Order) -> RiskCheckResult:
        recent_pnl = await self.repo.get_pnl(order.user_id, hours=1)

        if recent_pnl < -10_000:
            last_order_time = await self.repo.get_last_order_time(order.user_id)
            cooldown_ends = last_order_time + timedelta(minutes=15)

            if datetime.now() < cooldown_ends:
                return RiskCheckResult(
                    passed=False,
                    reason=f"Cooldown until {cooldown_ends.strftime('%H:%M')}"
                )

        return RiskCheckResult(passed=True)
```

**Rules**:
- Loss > ₹10,000 in 1 hour → 15-minute cooldown
- Loss > ₹25,000 in 1 day → 1-hour cooldown

---

### 5. Emergency Stop Loss

**Goal**: Auto-square-off all positions on portfolio breach

**Design**:
```python
class EmergencyStopLoss:
    async def trigger(self, user_id: int, reason: str):
        """Auto square-off all positions"""
        positions = await self.repo.get_positions(user_id)

        for position in positions:
            # Place market order to close
            order = Order(
                symbol=position.symbol,
                side="SELL" if position.quantity > 0 else "BUY",
                quantity=abs(position.quantity),
                order_type="MARKET",
                tag=f"EMERGENCY_EXIT_{reason}"
            )
            await self.oms.submit_order(order)

        await self.audit_log(f"Emergency stop loss triggered: {reason}")
```

**Triggers**:
- Portfolio loss > ₹100,000 in 1 day
- Drawdown > 15%
- Manual user request

---

## Protection Flow Diagram

### Complete Order Lifecycle with 3-Layer Protection

```
User/Strategy
     ↓
┌────────────────────────────────────────────────────────────┐
│ Layer 1: Pre-Trade Validator (Strategy Engine)            │
│ ┌────────────────────────────────────────────────────────┐ │
│ │ • Max position size per symbol                         │ │
│ │ • Max order value (₹500K)                              │ │
│ │ • Price deviation from LTP (≤ 5%)                      │ │
│ │ • Total exposure cap (₹2M)                             │ │
│ │ • Duplicate detection (1s window)                      │ │
│ └────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────┘
     ↓ (Signal passes Layer 1)
┌────────────────────────────────────────────────────────────┐
│ Layer 2: Real-Time Monitor (Continuous)                   │
│ ┌────────────────────────────────────────────────────────┐ │
│ │ • Daily P&L limit (₹50K/strategy)                      │ │
│ │ • Max drawdown (10% portfolio)                         │ │
│ │ • Exposure limit (₹2M/strategy)                        │ │
│ │ • Circuit breaker: 0=OK, 1=Warning, 2=Breach           │ │
│ └────────────────────────────────────────────────────────┘ │
│    ↓ (if breach, halt strategy)                            │
│    ↓ (if warning, send alert)                              │
└────────────────────────────────────────────────────────────┘
     ↓ (Order generated)
┌────────────────────────────────────────────────────────────┐
│ Layer 3: Pre-Submission Guard (OMS Gateway)               │
│ ┌────────────────────────────────────────────────────────┐ │
│ │ RiskPipeline (composable checks):                      │ │
│ │  • DailyOrderCountCheck (≤ 1,000 orders/day)           │ │
│ │  • MaxOrderValueCheck (≤ ₹500K)                        │ │
│ │  • DuplicateOrderCheck (idempotency_key)               │ │
│ │  • LotSizeCheck (F&O multiples)                        │ │
│ │  • CircuitLimitCheck (upper/lower freeze)              │ │
│ │  • Kill Switch Check (is_active?)                      │ │
│ └────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────┘
     ↓ (All checks pass)
Broker API
     ↓
┌────────────────────────────────────────────────────────────┐
│ Post-Trade Monitoring                                      │
│  • Position Reconciliation (every 5 min)                   │
│  • Slippage Monitoring (alert if > 50 bps)                 │
│  • Audit Trail (append-only logging)                       │
└────────────────────────────────────────────────────────────┘
```

---

## Configuration

### Protection Settings (YAML)

**Location**: `config/protection.yml` (per environment)

```yaml
protection:
  # Layer 1: Pre-Trade Validator
  layer1:
    max_position_size_per_symbol: 1000000
    max_order_value: 500000
    max_price_deviation_percent: 5.0
    total_exposure_cap: 2000000
    duplicate_detection_window_seconds: 1

  # Layer 2: Real-Time Monitor
  layer2:
    daily_pnl_limit: 50000
    max_drawdown_percent: 10.0
    exposure_limit: 2000000
    circuit_breaker:
      warning_threshold_pnl: 40000
      breach_threshold_pnl: 50000

  # Layer 3: Pre-Submission Guard
  layer3:
    max_daily_order_count: 1000
    max_order_value: 500000
    enable_lot_size_check: true
    enable_circuit_limit_check: true
    enable_duplicate_check: true

  # Kill Switch
  kill_switch:
    enabled: true
    scopes: ["strategy", "engine", "system"]

  # Reconciliation
  reconciliation:
    position_sync_interval_minutes: 5
    order_sync_interval_minutes: 1
    auto_correct_discrepancies: false  # Manual review required

  # Slippage Monitoring
  slippage:
    alert_threshold_bps: 50
    use_arrival_price_benchmark: true

  # Market Hours
  market_hours:
    enforce_trading_hours: true
    enforce_trading_days: true

  # Rate Limiting
  rate_limit:
    requests_per_minute_per_user: 100
    orders_per_minute_per_user: 10

  # Audit
  audit:
    enable_audit_trail: true
    retention_days: 2555  # 7 years (SEBI requirement)
```

---

## Monitoring & Alerts

### Protection Trigger Notifications

**Channels**: Telegram, Email, SMS (via `services/worker/src/notifications/`)

**Alert Levels**:
- **INFO**: Layer 1 validation passed, Layer 2 healthy
- **WARNING**: Layer 2 warning state (approaching limits)
- **ERROR**: Layer 3 rejection, kill switch activated
- **CRITICAL**: Emergency stop loss triggered

**Example Telegram Alert**:
```
🔴 CRITICAL: Layer 2 Breach
Strategy: momentum_v2
P&L: -₹52,340 (limit: -₹50,000)
Action: Strategy halted, pending orders cancelled
Time: 2025-01-15 14:32:15
```

**Dashboard**: Real-time protection status at `/dashboard/risk`

---

## Implementation Roadmap

### ✅ Phase 1: Core Protections (COMPLETED)
1. Layer 1 Pre-Trade Validator
2. Layer 2 Real-Time Monitor
3. Layer 3 Pre-Submission Guard
4. Kill Switch
5. Position Reconciliation
6. Slippage Monitoring
7. Market Hours Protection
8. Audit Trail
9. Rate Limiting
10. Risk Policies (DB-backed)

### 🔜 Phase 2: Enhanced Protections (Q2 2025)
11. Volatility Protection
12. Liquidity Checks
13. Correlation Limits
14. Cooldown Periods
15. Emergency Stop Loss

### 🔜 Phase 3: Advanced Protections (Q3 2025)
16. Predictive risk models (ML-based)
17. Real-time Greeks monitoring (options)
18. Adaptive limit adjustment (based on performance)
19. Multi-broker failover coordination
20. Regulatory compliance auto-checker (SEBI updates)

---

## Testing

### Unit Tests

**Location**: `services/backend/tests/unit/oms/risk/`

**Coverage**:
- Layer 1: `test_pre_trade_validator.py`
- Layer 2: `test_real_time_monitor.py`
- Layer 3: `test_risk_pipeline.py`, `test_lot_size_check.py`, `test_circuit_check.py`
- Kill Switch: `test_kill_switch.py`
- Reconciliation: `test_reconciliation_engine.py`

### Integration Tests

**Location**: `services/backend/tests/integration/oms/`

**Scenarios**:
- Order rejected by Layer 1 → ensure no DB write
- Order rejected by Layer 3 → ensure audit log entry
- Kill switch activation → ensure all pending orders cancelled
- Position reconciliation → simulate broker discrepancy

### Load Tests

**Location**: `tests/load/protection_load_test.py`

**Scenarios**:
- 1,000 orders/minute → verify rate limiter
- Simultaneous Layer 2 breach across 10 strategies → verify isolation
- Kill switch under high load → verify cancellation latency < 500ms

---

## Best Practices

1. **Defense in Depth**: Never rely on single layer; all 3 layers are critical
2. **Fail Safe**: Default to rejection if any check is uncertain (e.g., Redis down → reject)
3. **Audit Everything**: Every rejection must be logged with reason
4. **Test Regularly**: Weekly dry-run of kill switch, monthly reconciliation audit
5. **Monitor Continuously**: Real-time dashboards, alerts on anomalies
6. **Update Limits**: Review limits quarterly based on strategy performance
7. **User Education**: Document all protections in user-facing docs

---

## Compliance

### SEBI Requirements

- **Audit Trail**: 7-year retention (2555 days) ✅
- **Position Limits**: Per-client position reporting ✅
- **Risk Management**: Pre-trade risk checks mandatory ✅
- **Order Book**: Timestamped order lifecycle ✅

### NSE Requirements

- **Lot Size Validation**: F&O orders must be multiples ✅
- **Circuit Limit**: Reject orders in circuit freeze ✅
- **Market Hours**: Trading only during NSE hours ✅

---

**This comprehensive protection system ensures maximum safety, regulatory compliance, and capital preservation!**
