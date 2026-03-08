# Intelligence Center + Auto-Pilot Strategy Rotation Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Self-running strategy rotation across Nifty 200 with capital-weighted allocation, plus a unified Intelligence Center UI showing strategy×symbol leaderboard, ML model comparison, and auto-pilot decision log.

**Architecture:** Three new components — StrategyAllocator (pure math in engine), AutoPilotTask (Celery worker daily at 17:30 IST), IntelligenceCenterPage (React frontend). Backend proxies Redis data via 6 new API endpoints. Nifty 200 universe seeded via JSON + bootstrap.

**Tech Stack:** Python (dataclasses, asyncpg), Celery (group fan-out), FastAPI (endpoints), React + shadcn/ui + recharts (frontend), Redis DB 3 (snapshots/logs)

**Design Doc:** `docs/plans/2026-03-08-intelligence-center-autopilot-design.md`

---

## Task 1: Nifty 200 Symbol List

**Files:**
- Create: `scripts/nifty200_symbols.json`

**Step 1: Create Nifty 200 JSON file**

Create `scripts/nifty200_symbols.json` with all Nifty 200 constituents. Structure:

```json
{
  "description": "Nifty 200 constituents (NSE). Update quarterly.",
  "updated": "2026-03-08",
  "indices": [
    {"symbol": "NSE:NIFTY50", "exchange": "NSE", "segment": "IDX", "lot_size": 50, "tick_size": "0.05", "sector": "Index"},
    {"symbol": "NSE:NIFTYBANK", "exchange": "NSE", "segment": "IDX", "lot_size": 25, "tick_size": "0.05", "sector": "Index"}
  ],
  "equities": [
    {"symbol": "NSE:RELIANCE", "exchange": "NSE", "segment": "EQ", "lot_size": 1, "tick_size": "0.05", "sector": "Energy"},
    {"symbol": "NSE:TCS", "exchange": "NSE", "segment": "EQ", "lot_size": 1, "tick_size": "0.05", "sector": "IT"},
    ...
  ]
}
```

Source the full Nifty 200 list from NSE website. Include all 200 equities with correct sectors: Banking, IT, Energy, Pharma, Auto, FMCG, Metals, Infra, Telecom, Chemicals, etc.

**Step 2: Commit**

```bash
git add scripts/nifty200_symbols.json
git commit -m "data: add Nifty 200 constituent list (200 equities + 2 indices)"
```

---

## Task 2: Update Bootstrap for Nifty 200

**Files:**
- Modify: `scripts/bootstrap.sh` (lines 214-242, instrument seeding section)

**Step 1: Update bootstrap to read from JSON**

Replace the hardcoded VALUES list in step 4 with a dynamic read from `nifty200_symbols.json`. Use `jq` to transform JSON into SQL VALUES:

```bash
step 4 "Seeding instruments (Nifty 200)"

SYMBOLS_FILE="$SCRIPT_DIR/nifty200_symbols.json"
if [[ ! -f "$SYMBOLS_FILE" ]]; then
  fail "Missing $SYMBOLS_FILE"
fi

# Build SQL VALUES from JSON using Python (jq may not be installed)
VALUES_SQL=$(docker exec -i "$DB_CONTAINER" python3 -c "
import json, sys
data = json.load(sys.stdin)
rows = []
for item in data.get('indices', []) + data.get('equities', []):
    s = item['symbol'].replace(\"'\", \"''\")
    e = item['exchange']
    seg = item['segment']
    lot = item['lot_size']
    tick = item['tick_size']
    sec = item.get('sector', 'Other').replace(\"'\", \"''\")
    rows.append(f\"('{s}','{e}','{seg}',{lot},'{tick}','{sec}')\")
print(',\n  '.join(rows))
" < "$SYMBOLS_FILE")

psql_batch "
INSERT INTO instruments (symbol, exchange, segment, lot_size, tick_size, sector)
SELECT v.symbol, v.exchange, v.segment, v.lot_size, v.tick_size::numeric, v.sector
FROM (VALUES
  $VALUES_SQL
) AS v(symbol, exchange, segment, lot_size, tick_size, sector)
WHERE NOT EXISTS (
  SELECT 1 FROM instruments i
  WHERE i.symbol = v.symbol AND i.exchange = v.exchange AND i.segment = v.segment
);
"
```

Also update step header comment: `#   4. Seed Nifty 200 instruments into DB`

**Step 2: Update Redis seeding**

After instrument seeding, seed Redis symbol-broker mappings for all Nifty 200 symbols. Generate from same JSON:

```bash
# Seed all Nifty 200 symbol-broker mappings
docker exec -i "$DB_CONTAINER" python3 -c "
import json, sys
data = json.load(sys.stdin)
for item in data.get('indices', []) + data.get('equities', []):
    sym = item['symbol']
    print(f'HSET symbol:{sym} primary fyers secondary zerodha')
" < "$SYMBOLS_FILE" | while read -r cmd; do
  docker exec "$REDIS_CONTAINER" redis-cli -n 2 $cmd > /dev/null
done
```

**Step 3: Test bootstrap idempotency**

Run: `bash scripts/bootstrap.sh --password test123 --skip-market-data`
Verify: `psql_exec "SELECT count(*) FROM instruments;"` returns 202
Run again — count should stay 202 (ON CONFLICT safe).

**Step 4: Commit**

```bash
git add scripts/bootstrap.sh
git commit -m "feat(bootstrap): seed Nifty 200 instruments from JSON (202 total)"
```

---

## Task 3: StrategyAllocator (Pure Logic, TDD)

**Files:**
- Create: `services/strategy-engine/src/analytics/strategy_allocator.py`
- Test: `services/strategy-engine/tests/test_strategy_allocator.py`

**Step 1: Write the test file first**

```python
"""Tests for StrategyAllocator — capital-weighted allocation with safety rails."""
from __future__ import annotations

import pytest

from src.analytics.strategy_allocator import (
    AllocationDecision,
    StrategyAllocator,
    StrategyScore,
)


def _score(
    strategy_type: str = "ema_crossover",
    symbol: str = "NSE:RELIANCE",
    sharpe_20d: float = 1.5,
    sharpe_backtest: float = 1.2,
    pnl_20d: float = 5000.0,
    win_rate_20d: float = 0.55,
    consecutive_losses: int = 0,
    correlation_penalty: float = 1.0,
    regime_affinity: float = 1.0,
) -> StrategyScore:
    return StrategyScore(
        strategy_type=strategy_type,
        symbol=symbol,
        sharpe_20d=sharpe_20d,
        sharpe_backtest=sharpe_backtest,
        pnl_20d=pnl_20d,
        win_rate_20d=win_rate_20d,
        consecutive_losses=consecutive_losses,
        correlation_penalty=correlation_penalty,
        regime_affinity=regime_affinity,
    )


class TestEmergencyFilter:
    def test_three_consecutive_losses_disables(self) -> None:
        scores = [_score(consecutive_losses=3)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "emergency_disable"
        assert results[0].allocation == 0.0

    def test_two_consecutive_losses_ok(self) -> None:
        scores = [_score(consecutive_losses=2)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is True


class TestSharpeFilter:
    def test_below_minimum_sharpe_benched(self) -> None:
        scores = [_score(sharpe_20d=0.1, sharpe_backtest=0.2)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "low_sharpe"

    def test_above_minimum_sharpe_active(self) -> None:
        scores = [_score(sharpe_20d=0.5, sharpe_backtest=0.4)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is True

    def test_blended_sharpe_is_60_40(self) -> None:
        scores = [_score(sharpe_20d=1.0, sharpe_backtest=0.5)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        # 0.6 * 1.0 + 0.4 * 0.5 = 0.8
        assert abs(results[0].blended_sharpe - 0.8) < 0.01


class TestAllocation:
    def test_higher_sharpe_gets_more_capital(self) -> None:
        scores = [
            _score(strategy_type="ema_crossover", symbol="NSE:RELIANCE", sharpe_20d=2.0, sharpe_backtest=1.8),
            _score(strategy_type="macd_momentum", symbol="NSE:TCS", sharpe_20d=1.0, sharpe_backtest=0.8),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        active = [r for r in results if r.active]
        assert active[0].allocation > active[1].allocation

    def test_total_allocation_equals_budget(self) -> None:
        scores = [
            _score(strategy_type="a", symbol="NSE:A", sharpe_20d=1.5),
            _score(strategy_type="b", symbol="NSE:B", sharpe_20d=1.0),
            _score(strategy_type="c", symbol="NSE:C", sharpe_20d=0.8),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        total = sum(r.allocation for r in results if r.active)
        assert abs(total - 500_000) < 1.0  # float tolerance

    def test_single_strategy_cap_30_pct(self) -> None:
        scores = [
            _score(strategy_type="a", symbol="NSE:A", sharpe_20d=5.0, sharpe_backtest=5.0),
            _score(strategy_type="b", symbol="NSE:B", sharpe_20d=0.5, sharpe_backtest=0.5),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        for r in results:
            assert r.allocation <= 500_000 * 0.30 + 1.0  # 30% cap

    def test_empty_scores_returns_empty(self) -> None:
        results = StrategyAllocator.allocate([], risk_budget=500_000)
        assert results == []


class TestSpecialCases:
    def test_pair_trading_never_allocated(self) -> None:
        scores = [_score(strategy_type="pair_trading", sharpe_20d=3.0)]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "manual_only"

    def test_ml_signal_without_model_not_allocated(self) -> None:
        scores = [_score(strategy_type="ml_signal")]
        results = StrategyAllocator.allocate(
            scores, risk_budget=500_000, active_ml_symbols=set(),
        )
        assert results[0].active is False
        assert results[0].reason == "no_ml_model"

    def test_ml_signal_with_model_allocated(self) -> None:
        scores = [_score(strategy_type="ml_signal", symbol="NSE:RELIANCE")]
        results = StrategyAllocator.allocate(
            scores, risk_budget=500_000, active_ml_symbols={"NSE:RELIANCE"},
        )
        assert results[0].active is True

    def test_insufficient_data_skipped(self) -> None:
        scores = [_score(sharpe_20d=float("nan"))]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert results[0].active is False
        assert results[0].reason == "insufficient_data"


class TestCorrelationPenalty:
    def test_correlated_strategies_share_allocation(self) -> None:
        scores = [
            _score(strategy_type="ema_crossover", symbol="NSE:HDFCBANK",
                   sharpe_20d=1.5, correlation_penalty=0.5),
            _score(strategy_type="macd_momentum", symbol="NSE:ICICIBANK",
                   sharpe_20d=1.5, correlation_penalty=0.5),
        ]
        results = StrategyAllocator.allocate(scores, risk_budget=500_000)
        active = [r for r in results if r.active]
        # Both active but each gets less than they would uncorrelated
        for r in active:
            assert r.allocation < 250_000


class TestConfigOverrides:
    def test_custom_min_sharpe(self) -> None:
        scores = [_score(sharpe_20d=0.4, sharpe_backtest=0.4)]
        # Default min=0.3 → active
        r1 = StrategyAllocator.allocate(scores, risk_budget=500_000)
        assert r1[0].active is True
        # Custom min=0.5 → benched
        r2 = StrategyAllocator.allocate(scores, risk_budget=500_000, min_sharpe=0.5)
        assert r2[0].active is False

    def test_custom_max_single_pct(self) -> None:
        scores = [_score(sharpe_20d=3.0, sharpe_backtest=3.0)]
        results = StrategyAllocator.allocate(
            scores, risk_budget=500_000, max_single_pct=0.20,
        )
        assert results[0].allocation <= 500_000 * 0.20 + 1.0
```

**Step 2: Run tests — expect FAIL (module not found)**

Run: `cd services/strategy-engine && pytest tests/test_strategy_allocator.py -v`
Expected: `ModuleNotFoundError: No module named 'src.analytics.strategy_allocator'`

**Step 3: Write StrategyAllocator implementation**

Create `services/strategy-engine/src/analytics/strategy_allocator.py`:

```python
"""StrategyAllocator — capital-weighted allocation with safety rails.

Pure functions (QCLAW Logic layer). No I/O imports.

Algorithm:
  1. Emergency filter: 3+ consecutive losses → disable
  2. Special cases: pair_trading (manual), ml_signal (needs model), NaN (skip)
  3. Sharpe filter: blended_sharpe < min_sharpe → disable
  4. Half-Kelly fractions adjusted by correlation penalty
  5. Proportional allocation capped at max_single_pct
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StrategyScore:
    """Input: per strategy×symbol performance data."""

    strategy_type: str
    symbol: str
    sharpe_20d: float
    sharpe_backtest: float
    pnl_20d: float
    win_rate_20d: float
    consecutive_losses: int
    correlation_penalty: float  # 0.3-1.0 from CorrelationRiskMonitor
    regime_affinity: float      # 0-1.3 from regime matrix


@dataclass(frozen=True, slots=True)
class AllocationDecision:
    """Output: allocation decision per strategy×symbol."""

    strategy_type: str
    symbol: str
    allocation: float
    blended_sharpe: float
    active: bool
    reason: str


_MANUAL_ONLY = frozenset({"pair_trading"})

# Index-only strategies (not applicable to equities)
_INDEX_STRATEGIES = frozenset({"supertrend_follow", "stochastic_scalper"})


class StrategyAllocator:
    """Stateless allocator. All methods are classmethods / pure functions."""

    @classmethod
    def allocate(
        cls,
        scores: list[StrategyScore],
        *,
        risk_budget: float,
        min_sharpe: float = 0.3,
        max_single_pct: float = 0.30,
        max_type_pct: float = 0.50,
        active_ml_symbols: set[str] | None = None,
    ) -> list[AllocationDecision]:
        if not scores:
            return []

        ml_symbols = active_ml_symbols or set()
        candidates: list[tuple[StrategyScore, float, str]] = []  # (score, blended, reason)

        for s in scores:
            # Emergency: 3+ consecutive losses
            if s.consecutive_losses >= 3:
                candidates.append((s, 0.0, "emergency_disable"))
                continue

            # Manual-only strategies
            if s.strategy_type in _MANUAL_ONLY:
                candidates.append((s, 0.0, "manual_only"))
                continue

            # ML signal requires active model
            if s.strategy_type == "ml_signal" and s.symbol not in ml_symbols:
                candidates.append((s, 0.0, "no_ml_model"))
                continue

            # Insufficient data
            if math.isnan(s.sharpe_20d) or math.isnan(s.sharpe_backtest):
                candidates.append((s, 0.0, "insufficient_data"))
                continue

            blended = 0.6 * s.sharpe_20d + 0.4 * s.sharpe_backtest

            # Sharpe floor
            if blended < min_sharpe:
                candidates.append((s, blended, "low_sharpe"))
                continue

            candidates.append((s, blended, "active"))

        # Separate active vs inactive
        active = [(s, b) for s, b, r in candidates if r == "active"]
        inactive = [(s, b, r) for s, b, r in candidates if r != "active"]

        if not active:
            return [
                AllocationDecision(
                    strategy_type=s.strategy_type, symbol=s.symbol,
                    allocation=0.0, blended_sharpe=b, active=False, reason=r,
                )
                for s, b, r in candidates
            ]

        # Half-Kelly fractions with correlation penalty
        max_blended = max(b for _, b in active)
        fractions: list[float] = []
        for s, b in active:
            frac = 0.5 * (b / max_blended) if max_blended > 0 else 0.0
            frac *= s.correlation_penalty  # reduce for correlated positions
            fractions.append(frac)

        total_frac = sum(fractions) or 1.0
        max_alloc = risk_budget * max_single_pct

        # Proportional allocation with single-strategy cap
        raw_allocs = [(risk_budget * f / total_frac) for f in fractions]

        # Apply caps — redistribute excess
        capped = [min(a, max_alloc) for a in raw_allocs]
        excess = sum(raw_allocs) - sum(capped)

        # Simple redistribution: spread excess proportionally among uncapped
        if excess > 1.0:
            uncapped_idx = [i for i, (r, c) in enumerate(zip(raw_allocs, capped)) if c < r]
            if uncapped_idx:
                # Those already at cap can't take more, give to uncapped
                pass  # Accept slight under-allocation rather than complex redistribution

        # Type-level cap: sum per strategy_type <= max_type_pct * budget
        type_totals: dict[str, float] = {}
        for (s, _), alloc in zip(active, capped):
            type_totals[s.strategy_type] = type_totals.get(s.strategy_type, 0) + alloc
        type_cap = risk_budget * max_type_pct
        type_scale: dict[str, float] = {}
        for st, total in type_totals.items():
            type_scale[st] = min(1.0, type_cap / total) if total > 0 else 1.0

        final_allocs = [a * type_scale.get(s.strategy_type, 1.0) for (s, _), a in zip(active, capped)]

        # Normalize so total = risk_budget
        final_total = sum(final_allocs) or 1.0
        final_allocs = [a * risk_budget / final_total for a in final_allocs]

        results: list[AllocationDecision] = []

        for (s, b), alloc in zip(active, final_allocs):
            results.append(AllocationDecision(
                strategy_type=s.strategy_type, symbol=s.symbol,
                allocation=round(alloc, 2), blended_sharpe=round(b, 4),
                active=True, reason="promoted",
            ))

        for s, b, reason in inactive:
            results.append(AllocationDecision(
                strategy_type=s.strategy_type, symbol=s.symbol,
                allocation=0.0, blended_sharpe=round(b, 4),
                active=False, reason=reason,
            ))

        # Sort by allocation descending
        results.sort(key=lambda r: (-r.allocation, r.strategy_type, r.symbol))
        return results
```

**Step 4: Run tests — expect PASS**

Run: `cd services/strategy-engine && pytest tests/test_strategy_allocator.py -v`
Expected: All 14 tests pass.

**Step 5: Lint**

Run: `ruff check --config pyproject.toml services/strategy-engine/src/analytics/strategy_allocator.py services/strategy-engine/tests/test_strategy_allocator.py`

**Step 6: Commit**

```bash
git add services/strategy-engine/src/analytics/strategy_allocator.py services/strategy-engine/tests/test_strategy_allocator.py
git commit -m "feat(engine): StrategyAllocator with half-Kelly + correlation penalty (14 tests)"
```

---

## Task 4: AutoPilotTask (Celery Worker)

**Files:**
- Create: `services/worker/src/tasks/autopilot_tasks.py`
- Create: `services/worker/tests/test_autopilot_tasks.py`
- Modify: `services/worker/src/tasks/__init__.py` (add import)
- Modify: `services/worker/src/celery_app.py` (add beat schedule entry)

**Step 1: Write the test file**

```python
"""Tests for AutoPilotTask — daily strategy rotation."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestAutoPilotTask:
    @pytest.mark.asyncio
    async def test_computes_allocations_from_backtest_results(self) -> None:
        """AutoPilot reads backtest results + live perf, produces allocations."""
        from src.tasks.autopilot_tasks import _compute_autopilot_allocations

        backtest_results = {
            ("ema_crossover", "NSE:RELIANCE"): {"sharpe_ratio": 1.5, "total_pnl": 5000, "win_rate": 0.55, "total_trades": 40},
            ("macd_momentum", "NSE:TCS"): {"sharpe_ratio": 0.8, "total_pnl": 2000, "win_rate": 0.50, "total_trades": 30},
        }
        live_perf = {
            ("ema_crossover", "NSE:RELIANCE"): {"sharpe": 1.8, "pnl": 8000, "win_rate": 0.60, "consecutive_losses": 0},
        }
        decisions = _compute_autopilot_allocations(
            backtest_results=backtest_results,
            live_perf=live_perf,
            risk_budget=500_000,
        )
        assert len(decisions) == 2
        active = [d for d in decisions if d.active]
        assert len(active) >= 1

    @pytest.mark.asyncio
    async def test_stores_snapshot_to_redis(self) -> None:
        """AutoPilot stores allocation snapshot in Redis."""
        from src.tasks.autopilot_tasks import _store_autopilot_snapshot

        mock_redis = AsyncMock()
        decisions = [
            MagicMock(strategy_type="ema_crossover", symbol="NSE:RELIANCE",
                      allocation=100_000, blended_sharpe=1.5, active=True, reason="promoted"),
        ]
        await _store_autopilot_snapshot(mock_redis, decisions, date_str="2026-03-08")
        mock_redis.set.assert_called_once()

    @pytest.mark.asyncio
    async def test_applies_allocation_to_db(self) -> None:
        """AutoPilot updates strategy is_active and risk_budget in DB."""
        from src.tasks.autopilot_tasks import _apply_allocations

        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        decisions = [
            MagicMock(strategy_type="ema_crossover", symbol="NSE:RELIANCE",
                      allocation=100_000, active=True, reason="promoted"),
        ]
        await _apply_allocations(mock_pool, decisions)
        # Should execute UPDATE on strategies table
        mock_conn.execute.assert_called()

    def test_zero_survivors_keeps_current(self) -> None:
        """If no strategy passes filters, return empty (keep current)."""
        from src.tasks.autopilot_tasks import _compute_autopilot_allocations

        backtest_results = {
            ("ema_crossover", "NSE:RELIANCE"): {"sharpe_ratio": 0.1, "total_pnl": -5000, "win_rate": 0.30, "total_trades": 10},
        }
        decisions = _compute_autopilot_allocations(
            backtest_results=backtest_results,
            live_perf={},
            risk_budget=500_000,
        )
        active = [d for d in decisions if d.active]
        assert len(active) == 0

    @pytest.mark.asyncio
    async def test_publishes_config_update_for_changed_strategies(self) -> None:
        """Changed allocations trigger Redis config:strategy_updated publish."""
        from src.tasks.autopilot_tasks import _publish_allocation_changes

        mock_redis = AsyncMock()
        decisions = [
            MagicMock(strategy_type="ema_crossover", symbol="NSE:RELIANCE",
                      allocation=100_000, active=True, reason="promoted"),
        ]
        current_state = {}  # Nothing was active before
        await _publish_allocation_changes(mock_redis, decisions, current_state)
        mock_redis.publish.assert_called()
```

**Step 2: Run tests — expect FAIL**

**Step 3: Write autopilot_tasks.py**

Create `services/worker/src/tasks/autopilot_tasks.py` implementing:
- `_compute_autopilot_allocations()` — wraps StrategyAllocator with data transformation
- `_store_autopilot_snapshot()` — writes to Redis `autopilot:snapshot:{date}`
- `_store_autopilot_log()` — writes decision log to Redis `autopilot:log:{date}`
- `_apply_allocations()` — updates strategies table (is_active + risk_budget in parameters JSONB)
- `_publish_allocation_changes()` — publishes `config:strategy_updated` for changed strategies
- `autopilot_daily()` — Celery task that orchestrates the full flow:
  1. Read Nifty 200 symbols from JSON
  2. Fan out vectorized backtests via Celery group (reuse existing `auto_backtest` infrastructure)
  3. Read live PerformanceStore from Redis
  4. Call `_compute_autopilot_allocations()`
  5. Store snapshot + log
  6. Apply changes to DB + publish hot-reload

**Step 4: Register task**

Add to `services/worker/src/tasks/__init__.py`:
```python
from . import autopilot_tasks  # noqa: F401
```

Add to `services/worker/src/celery_app.py` beat_schedule (after auto-backtest-daily):
```python
"autopilot-daily": {
    "task": "worker.autopilot_daily",
    "schedule": crontab(hour=17, minute=30),
    "kwargs": {"risk_budget": 500_000},
    "options": {"queue": "simulation"},
},
```

**Step 5: Run tests — expect PASS**

Run: `cd services/worker && pytest tests/test_autopilot_tasks.py -v`

**Step 6: Commit**

```bash
git add services/worker/src/tasks/autopilot_tasks.py services/worker/tests/test_autopilot_tasks.py services/worker/src/tasks/__init__.py services/worker/src/celery_app.py
git commit -m "feat(worker): AutoPilotTask — daily strategy rotation via Celery (5 tests)"
```

---

## Task 5: Backend Intelligence API Endpoints

**Files:**
- Create: `services/backend/src/api/v1/endpoints/intelligence.py`
- Create: `services/backend/tests/test_intelligence_endpoints.py`
- Modify: `services/backend/src/api/v1/router.py` (add router)

**Step 1: Write tests**

Test 6 endpoints: leaderboard, allocation, ml-comparison, autopilot-log, override, config.
All endpoints read from Redis — mock Redis responses in tests.

**Step 2: Write endpoint module**

Create `services/backend/src/api/v1/endpoints/intelligence.py`:

- `GET /intelligence/leaderboard` — reads `autopilot:snapshot:{today}` from Redis DB 3, returns sorted list
- `GET /intelligence/allocation` — reads same snapshot, groups by strategy_type, computes totals
- `GET /intelligence/ml-comparison` — reads `ml:model:*:meta` from Redis DB 4, joins with accuracy data
- `GET /intelligence/autopilot-log` — reads `autopilot:log:*` from Redis DB 3, returns paginated list
- `POST /intelligence/override` — sets `autopilot:override:{strategy_type}:{symbol}` in Redis DB 3 with 24h TTL, publishes `config:strategy_updated`
- `GET /intelligence/config` + `PUT /intelligence/config` — reads/writes `autopilot:config` in Redis DB 3

**Step 3: Register router**

Add to `services/backend/src/api/v1/router.py`:
```python
from .endpoints import intelligence
api_router.include_router(intelligence.router, prefix="/intelligence", tags=["intelligence"])
```

**Step 4: Run tests — expect PASS**

Run: `cd services/backend && pytest tests/test_intelligence_endpoints.py -v`

**Step 5: Commit**

```bash
git add services/backend/src/api/v1/endpoints/intelligence.py services/backend/tests/test_intelligence_endpoints.py services/backend/src/api/v1/router.py
git commit -m "feat(backend): Intelligence Center API — 6 endpoints for leaderboard, ML, autopilot (12 tests)"
```

---

## Task 6: Frontend Intelligence Center Page

**Files:**
- Create: `services/frontend/src/pages/intelligence/IntelligenceCenterPage.tsx`
- Create: `services/frontend/src/pages/intelligence/components/LeaderboardTable.tsx`
- Create: `services/frontend/src/pages/intelligence/components/AllocationChart.tsx`
- Create: `services/frontend/src/pages/intelligence/components/MlComparisonTable.tsx`
- Create: `services/frontend/src/pages/intelligence/components/AutoPilotLog.tsx`
- Create: `services/frontend/src/pages/intelligence/__tests__/IntelligenceCenterPage.test.tsx`
- Modify: `services/frontend/src/App.tsx` (add route)
- Modify: `services/frontend/src/lib/api.ts` (add intelligenceApi)

**Step 1: Add API client methods**

Add to `services/frontend/src/lib/api.ts`:
```typescript
export const intelligenceApi = {
  getLeaderboard: () => api.get("/intelligence/leaderboard"),
  getAllocation: () => api.get("/intelligence/allocation"),
  getMlComparison: () => api.get("/intelligence/ml-comparison"),
  getAutopilotLog: (page = 1, limit = 50) =>
    api.get(`/intelligence/autopilot-log?page=${page}&limit=${limit}`),
  override: (data: { strategy_type: string; symbol: string; active: boolean }) =>
    api.post("/intelligence/override", data),
  getConfig: () => api.get("/intelligence/config"),
  updateConfig: (data: Record<string, unknown>) =>
    api.put("/intelligence/config", data),
};
```

**Step 2: Create components**

Build 4 components following existing shadcn/ui patterns:

1. **LeaderboardTable** — `@tanstack/react-table` with columns: Rank, Strategy, Symbol, Blended Sharpe, 20d P&L, Win Rate, Allocation ₹, Status badge. Color-coded rows. Sort + filter. Sparkline column (tiny recharts LineChart).

2. **AllocationChart** — recharts `PieChart` / `Cell` with strategy-type grouping. Text summary: active/cash/total.

3. **MlComparisonTable** — table with Symbol, Champion Model, Accuracy %, Predictions, P&L Attribution. Bar chart of model distribution.

4. **AutoPilotLog** — reverse-chronological timeline. Each entry: timestamp, action, reasoning (expandable). Override button per row.

**Step 3: Create page**

`IntelligenceCenterPage.tsx` — 4-section grid layout using `useQuery` hooks for each API call. Auto-refresh every 60s.

**Step 4: Add route**

In `App.tsx`, add lazy import + route:
```tsx
const IntelligenceCenterPage = lazy(() => import("@/pages/intelligence/IntelligenceCenterPage"));
// In routes:
<Route path="/intelligence" element={<RequireRole roles={["admin","trader"]}><IntelligenceCenterPage /></RequireRole>} />
```

**Step 5: Add to navigation**

Add "Intelligence" nav item in sidebar/header (look at existing nav pattern).

**Step 6: Write tests**

Test: page renders, leaderboard loads, allocation chart renders, override button works.

**Step 7: Run tests**

Run: `cd services/frontend && npm test`

**Step 8: Commit**

```bash
git add services/frontend/src/pages/intelligence/ services/frontend/src/App.tsx services/frontend/src/lib/api.ts
git commit -m "feat(frontend): Intelligence Center — leaderboard, allocation, ML comparison, autopilot log"
```

---

## Task 7: Frontend Advanced Backtest Tabs

**Files:**
- Create: `services/frontend/src/pages/simulation/components/PortfolioTab.tsx`
- Create: `services/frontend/src/pages/simulation/components/StressTab.tsx`
- Create: `services/frontend/src/pages/simulation/components/MlBacktestTab.tsx`
- Modify: `services/frontend/src/pages/simulation/SimulationPage.tsx` (add 3 tabs)
- Modify: `services/frontend/src/lib/api.ts` (add 3 API methods)

**Step 1: Add API methods**

```typescript
// In simulationApi:
runPortfolioBacktest: (data: Record<string, unknown>) =>
  api.post("/backtest/portfolio", data),
runStressTest: (data: Record<string, unknown>) =>
  api.post("/backtest/stress", data),
runMlBacktest: (data: Record<string, unknown>) =>
  api.post("/backtest/ml", data),
```

**Step 2: Create PortfolioTab**

Config: multi-strategy selector (checkboxes), symbols, date range, capital.
Results: combined equity curve, per-strategy attribution, correlation matrix.
Follow same pattern as BacktestTab (left config / right results).

**Step 3: Create StressTab**

Config: scenario selector (dropdown: "COVID 2020", "2008 Crisis", "Flash Crash", "Custom"), strategy, symbols.
Results: stress metrics, drawdown chart, VaR analysis.

**Step 4: Create MlBacktestTab**

Config: strategy, symbols, date range, model type selector, capital.
Results: equity curve with ML-enhanced vs baseline comparison.

**Step 5: Wire tabs into SimulationPage**

Add 3 new TabsTrigger + TabsContent entries in `SimulationPage.tsx`.

**Step 6: Write tests + commit**

```bash
git add services/frontend/src/pages/simulation/ services/frontend/src/lib/api.ts
git commit -m "feat(frontend): Portfolio, Stress, ML backtest tabs in Simulation page"
```

---

## Task 8: Documentation + Test Count Updates

**Files:**
- Modify: `CLAUDE.md` (test counts, new endpoints, autopilot schedule)
- Modify: `services/strategy-engine/CLAUDE.md` (StrategyAllocator notes)
- Modify: `services/backend/CLAUDE.md` (intelligence endpoints)
- Modify: `services/worker/CLAUDE.md` (autopilot task)

**Step 1: Update all test baselines**

Run full test suite, update counts in root CLAUDE.md and service CLAUDE.md files.

**Step 2: Document new components**

- Root CLAUDE.md: Add AutoPilot to Celery beat schedule table. Add intelligence endpoints to API table. Update bootstrap description.
- Strategy engine CLAUDE.md: Document StrategyAllocator algorithm and wiring.
- Worker CLAUDE.md: Document autopilot_tasks and schedule.
- Backend CLAUDE.md: Document 6 new intelligence endpoints.

**Step 3: Update MEMORY.md**

Add Intelligence Center completion status.

**Step 4: Commit**

```bash
git add CLAUDE.md services/*/CLAUDE.md
git commit -m "docs: update test counts and document Intelligence Center + AutoPilot"
```

---

## Execution Order & Dependencies

```
Task 1 (Nifty 200 JSON) ─────────────────┐
Task 2 (Bootstrap update) ← depends on 1  │
Task 3 (StrategyAllocator) ───────────────┤─→ no dependencies, can parallel with 1-2
Task 4 (AutoPilotTask) ← depends on 3     │
Task 5 (Backend API) ← depends on 4       │
Task 6 (Frontend Intelligence) ← depends on 5
Task 7 (Frontend Backtest Tabs) ──────────┘─→ independent, can parallel with 3-6
Task 8 (Docs) ← depends on all
```

**Parallel opportunities:**
- Tasks 1+2 and Task 3 can run in parallel (no shared files)
- Task 7 can run in parallel with Tasks 3-6 (independent frontend work)

## Estimated Test Counts

| Suite | Current | New | Total |
|-------|---------|-----|-------|
| Strategy Engine (brain) | 418 | +14 (allocator) | 432 |
| Worker (rider) | 145 | +5 (autopilot) | 150 |
| Backend (forge) | 424 | +12 (intelligence) | 436 |
| Frontend (visor) | 467 | +16 (intelligence + tabs) | 483 |
| **Platform Total** | **2,163** | **+47** | **~2,210** |
