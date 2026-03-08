# P0 Full Sweep — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix all 5 P0 items from `docs/GAP_AUDIT_2026-03-01.md` before first real-money trade — fees in PnL, ML accuracy persistence, fill event atomicity, Redis Streams order transport, and active daily loss guard.

**Architecture:** Five independent fixes across 3 services (forge, brain) and 1 shared package. Each fix is backward-compatible (default params, feature flags). Deployment order: safest first (additive parameter) → riskiest last (transport + kill switch).

**Tech Stack:** Python 3.12, asyncpg (transactions), redis-py (Streams API), FastAPI, chetak-analytics-common (fill_math), chetak-infra-common (RedisManager)

**Design doc:** `docs/plans/2026-03-01-p0-full-sweep-design.md` (approved, Context7-verified, SOLID-audited)

---

## Task 1: P0-3 — Transaction Costs in Live PnL

**Files:**
- Modify: `packages/chetak-analytics-common/src/chetak_analytics_common/fill_math.py:90-110`
- Modify: `services/strategy-engine/src/positions/position_manager.py:116-119`
- Test: `packages/chetak-analytics-common/tests/test_fill_math.py` (extend)
- Test: `services/strategy-engine/tests/test_position_pnl_fees.py` (new)

**Context:** `realized_pnl()` computes pure `(close - entry) × qty` — fees never subtracted. Live PnL is overstated by ~0.05-0.15% per trade. Indian market has 6 fee components (STT, brokerage, exchange, GST, SEBI, stamp duty). The `fill.fees` field already exists on `OrderFill` as `Decimal`.

### Step 1: Write failing tests for fill_math

Add to `packages/chetak-analytics-common/tests/test_fill_math.py`:

```python
# Add to class TestRealizedPnl:

    def test_long_profit_with_fees(self) -> None:
        """Fees reduce realized PnL."""
        result = realized_pnl(
            Decimal("100"), Decimal("110"), 10, is_long=True,
            fees=Decimal("15"),
        )
        assert result == Decimal("85")  # (110-100)*10 - 15

    def test_short_profit_with_fees(self) -> None:
        result = realized_pnl(
            Decimal("100"), Decimal("90"), 10, is_long=False,
            fees=Decimal("10"),
        )
        assert result == Decimal("90")  # (100-90)*10 - 10

    def test_fees_default_zero_backward_compat(self) -> None:
        """Existing callers without fees arg still work."""
        result = realized_pnl(Decimal("100"), Decimal("110"), 10, is_long=True)
        assert result == Decimal("100")  # no change

    def test_fees_can_exceed_gross_pnl(self) -> None:
        """Fees can turn a gross profit into a net loss."""
        result = realized_pnl(
            Decimal("100"), Decimal("101"), 10, is_long=True,
            fees=Decimal("20"),
        )
        assert result == Decimal("-10")  # (101-100)*10 - 20
```

### Step 2: Run test to verify it fails

Run: `cd packages/chetak-analytics-common && python -m pytest tests/test_fill_math.py::TestRealizedPnl -v`
Expected: FAIL — `TypeError: realized_pnl() got an unexpected keyword argument 'fees'`

### Step 3: Write minimal implementation in fill_math.py

In `packages/chetak-analytics-common/src/chetak_analytics_common/fill_math.py`, modify `realized_pnl` (lines 90-110):

```python
def realized_pnl(
    avg_entry_price: Decimal,
    close_price: Decimal,
    qty: int,
    is_long: bool,
    fees: Decimal = _ZERO,
) -> Decimal:
    """Realized P&L when closing *qty* units of a position.

    Args:
        avg_entry_price: Weighted average entry price.
        close_price: Fill price of the closing trade.
        qty: Number of units being closed (positive).
        is_long: ``True`` for long positions, ``False`` for short.
        fees: Total transaction costs (STT, brokerage, etc.). Default zero
              for backward compatibility.

    Returns:
        Realized profit (positive) or loss (negative), net of fees.
    """
    qty_d = Decimal(qty)
    if is_long:
        return (close_price - avg_entry_price) * qty_d - fees
    return (avg_entry_price - close_price) * qty_d - fees
```

### Step 4: Run test to verify it passes

Run: `cd packages/chetak-analytics-common && python -m pytest tests/test_fill_math.py -v`
Expected: All tests pass (existing + 4 new)

### Step 5: Write failing test for position_manager fees wiring

Create `services/strategy-engine/tests/test_position_pnl_fees.py`:

```python
"""Tests that PositionManager passes fill.fees to realized_pnl."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from chetak_models.enums import OrderSide


def _make_fill(symbol, side, qty, price, fees=Decimal("0")):
    fill = MagicMock()
    fill.symbol = symbol
    fill.side = side
    fill.quantity = qty
    fill.fill_price = price
    fill.timestamp = 1000
    fill.order_id = "test-order-1"
    fill.fees = fees
    return fill


class TestPositionManagerFees:
    def test_fees_subtracted_from_realized_pnl(self) -> None:
        from src.positions.position_manager import PositionManager

        pm = PositionManager(strategy_id="test")

        # Open long position
        buy_fill = _make_fill("NSE:RELIANCE", OrderSide.BUY, 10, Decimal("2500"))
        pm.on_fill(buy_fill)
        assert pm.daily_realized_pnl == Decimal("0")

        # Close with profit but fees
        sell_fill = _make_fill(
            "NSE:RELIANCE", OrderSide.SELL, 10, Decimal("2550"),
            fees=Decimal("75"),
        )
        pm.on_fill(sell_fill)

        # Gross PnL: (2550-2500)*10 = 500. Net: 500 - 75 = 425
        assert pm.daily_realized_pnl == Decimal("425")

    def test_zero_fees_backward_compat(self) -> None:
        from src.positions.position_manager import PositionManager

        pm = PositionManager(strategy_id="test")

        buy_fill = _make_fill("NSE:RELIANCE", OrderSide.BUY, 10, Decimal("2500"))
        pm.on_fill(buy_fill)

        sell_fill = _make_fill("NSE:RELIANCE", OrderSide.SELL, 10, Decimal("2550"))
        pm.on_fill(sell_fill)

        # No fees -> pure gross PnL
        assert pm.daily_realized_pnl == Decimal("500")
```

### Step 6: Run test to verify it fails

Run: `cd services/strategy-engine && python -m pytest tests/test_position_pnl_fees.py -v`
Expected: FAIL — fees not being passed, PnL still 500 instead of 425

### Step 7: Wire fees in position_manager.py

In `services/strategy-engine/src/positions/position_manager.py`, modify line 116-119:

```python
            realized = _realized_pnl(
                pos.avg_entry_price, fill_price, close_qty,
                is_long=(pos.side == OrderSide.BUY),
                fees=getattr(fill, 'fees', _ZERO),
            )
```

Use `getattr` with default to handle any fill objects that might not have a `fees` attribute.

### Step 8: Run test to verify it passes

Run: `cd services/strategy-engine && python -m pytest tests/test_position_pnl_fees.py -v`
Expected: 2 passed

### Step 9: Run full test suites

Run: `cd packages/chetak-analytics-common && python -m pytest tests/ -v`
Expected: ~57 passed

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: ~320 passed

### Step 10: Commit

```bash
git add packages/chetak-analytics-common/src/chetak_analytics_common/fill_math.py \
       packages/chetak-analytics-common/tests/test_fill_math.py \
       services/strategy-engine/src/positions/position_manager.py \
       services/strategy-engine/tests/test_position_pnl_fees.py
git commit -m "feat(analytics): subtract transaction fees from realized PnL

realized_pnl() now accepts optional fees parameter (default zero for
backward compat). PositionManager.on_fill() passes fill.fees through.
Live PnL was overstated by ~0.05-0.15% per trade without this.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 2: P0-5 — ML Accuracy Persistence (AccuracyTracker)

**Files:**
- Create: `services/strategy-engine/src/ml/accuracy_tracker.py`
- Modify: `services/strategy-engine/src/ml/model_server.py:73-82` (delegate to AccuracyTracker)
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py:507-511` (save in post_market)
- Test: `services/strategy-engine/tests/test_accuracy_tracker.py` (new)

**Context:** `ModelServer` stores 8 accuracy dicts in-memory (lines 73-82). All reset on restart — days of accuracy data lost. SRP violation: ModelServer handles inference + accuracy tracking. Extract `AccuracyTracker` class with `save(redis)`/`restore(redis)` methods. Store in Redis DB 4 with 30-day TTL.

### Step 1: Write failing test for AccuracyTracker

Create `services/strategy-engine/tests/test_accuracy_tracker.py`:

```python
"""Tests for ML AccuracyTracker — extracted from ModelServer (SRP)."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


class TestAccuracyTracker:
    def test_record_correct_prediction(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("xgboost_signal_nifty",))
        tracker.record_outcome("xgboost_signal_nifty", predicted=0.8, actual=0.5)

        assert tracker.champion_predictions["xgboost_signal_nifty"] == 1
        assert tracker.champion_correct["xgboost_signal_nifty"] == 1
        assert tracker.champion_accuracy["xgboost_signal_nifty"] == 1.0

    def test_record_incorrect_prediction(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("xgboost_signal_nifty",))
        tracker.record_outcome("xgboost_signal_nifty", predicted=0.8, actual=-0.5)

        assert tracker.champion_predictions["xgboost_signal_nifty"] == 1
        assert tracker.champion_correct["xgboost_signal_nifty"] == 0
        assert tracker.champion_accuracy["xgboost_signal_nifty"] == 0.0

    def test_accuracy_cumulative(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("m1",))
        tracker.record_outcome("m1", predicted=0.8, actual=0.5)   # correct
        tracker.record_outcome("m1", predicted=-0.3, actual=-0.2) # correct
        tracker.record_outcome("m1", predicted=0.5, actual=-0.1)  # wrong

        assert tracker.champion_predictions["m1"] == 3
        assert tracker.champion_correct["m1"] == 2
        assert tracker.champion_accuracy["m1"] == pytest.approx(2 / 3)

    @pytest.mark.asyncio
    async def test_save_and_restore(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("m1",))
        tracker.record_outcome("m1", predicted=0.8, actual=0.5)
        tracker.record_outcome("m1", predicted=-0.3, actual=-0.2)

        # Save to mock Redis
        mock_redis = AsyncMock()
        await tracker.save(mock_redis)

        # Verify set was called with correct key pattern
        assert mock_redis.set.await_count >= 1
        call_args = mock_redis.set.call_args_list[0]
        key = call_args[0][0]
        assert key.startswith("ml:accuracy:")

        # Restore to a new tracker
        stored = {}
        async def mock_set(key, value, ex=None):
            stored[key] = value
        async def mock_get(key):
            return stored.get(key)

        mock_redis2 = AsyncMock()
        mock_redis2.set = mock_set
        mock_redis2.get = mock_get

        # Save with working mock
        await tracker.save(mock_redis2)

        tracker2 = AccuracyTracker(("m1",))
        await tracker2.restore(mock_redis2)

        assert tracker2.champion_predictions["m1"] == 2
        assert tracker2.champion_correct["m1"] == 2
        assert tracker2.champion_accuracy["m1"] == 1.0

    def test_get_status(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("m1",))
        tracker.record_outcome("m1", predicted=0.8, actual=0.5)

        status = tracker.get_status()
        assert "m1" in status
        assert status["m1"]["champion_predictions"] == 1
        assert status["m1"]["champion_accuracy"] == 1.0
```

### Step 2: Run test to verify it fails

Run: `cd services/strategy-engine && python -m pytest tests/test_accuracy_tracker.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.ml.accuracy_tracker'`

### Step 3: Write AccuracyTracker class

Create `services/strategy-engine/src/ml/accuracy_tracker.py`:

```python
"""AccuracyTracker — extracted from ModelServer for SRP.

Tracks champion/challenger prediction accuracy with Redis persistence.
Redis DB 4, keys: ``ml:accuracy:{role}:{model_type}``, 30-day TTL.
"""
from __future__ import annotations

import logging

import orjson

logger = logging.getLogger(__name__)

_TTL_SECONDS = 30 * 86400  # 30 days


class AccuracyTracker:
    """Track prediction accuracy for champion and challenger models.

    Extracted from ModelServer to satisfy SRP — ModelServer handles
    inference and model loading; this class handles accuracy tracking
    and persistence.
    """

    def __init__(self, model_types: tuple[str, ...] = ()) -> None:
        self._model_types = model_types
        self.champion_predictions: dict[str, int] = {}
        self.champion_correct: dict[str, int] = {}
        self.champion_accuracy: dict[str, float] = {}
        self.challenger_predictions: dict[str, int] = {}
        self.challenger_correct: dict[str, int] = {}
        self.challenger_accuracy: dict[str, float] = {}

    def record_outcome(
        self,
        model_type: str,
        predicted: float,
        actual: float,
        *,
        role: str = "champion",
    ) -> None:
        """Record a prediction outcome for accuracy tracking.

        A prediction is correct if predicted and actual have the same sign
        (both positive = buy, both negative = sell).
        """
        if role == "champion":
            preds, correct, acc = (
                self.champion_predictions,
                self.champion_correct,
                self.champion_accuracy,
            )
        else:
            preds, correct, acc = (
                self.challenger_predictions,
                self.challenger_correct,
                self.challenger_accuracy,
            )

        preds[model_type] = preds.get(model_type, 0) + 1
        if (predicted > 0 and actual > 0) or (predicted < 0 and actual < 0):
            correct[model_type] = correct.get(model_type, 0) + 1

        total = preds[model_type]
        n_correct = correct.get(model_type, 0)
        acc[model_type] = n_correct / total if total > 0 else 0.0

    async def save(self, redis) -> None:
        """Persist accuracy counters to Redis DB 4 (30-day TTL)."""
        for model_type in set(
            list(self.champion_predictions.keys())
            + list(self.challenger_predictions.keys())
        ):
            for role, preds, correct, acc in [
                ("champion", self.champion_predictions, self.champion_correct, self.champion_accuracy),
                ("challenger", self.challenger_predictions, self.challenger_correct, self.challenger_accuracy),
            ]:
                if model_type not in preds:
                    continue
                key = f"ml:accuracy:{role}:{model_type}"
                data = {
                    "predictions": preds.get(model_type, 0),
                    "correct": correct.get(model_type, 0),
                    "accuracy": acc.get(model_type, 0.0),
                }
                try:
                    await redis.set(key, orjson.dumps(data), ex=_TTL_SECONDS)
                except Exception:
                    logger.warning("Failed to save accuracy for %s:%s", role, model_type)

    async def restore(self, redis) -> None:
        """Restore accuracy counters from Redis DB 4."""
        for model_type in self._model_types:
            for role in ("champion", "challenger"):
                key = f"ml:accuracy:{role}:{model_type}"
                try:
                    raw = await redis.get(key)
                    if raw is None:
                        continue
                    data = orjson.loads(raw)
                    if role == "champion":
                        self.champion_predictions[model_type] = data["predictions"]
                        self.champion_correct[model_type] = data["correct"]
                        self.champion_accuracy[model_type] = data["accuracy"]
                    else:
                        self.challenger_predictions[model_type] = data["predictions"]
                        self.challenger_correct[model_type] = data["correct"]
                        self.challenger_accuracy[model_type] = data["accuracy"]
                    logger.info(
                        "Restored %s accuracy for %s: %d/%d (%.1f%%)",
                        role, model_type,
                        data["correct"], data["predictions"],
                        data["accuracy"] * 100,
                    )
                except Exception:
                    logger.warning("Failed to restore accuracy for %s:%s", role, model_type)

    def get_status(self) -> dict[str, dict]:
        """Return accuracy status for all tracked models."""
        status: dict[str, dict] = {}
        all_types = set(
            list(self.champion_predictions.keys())
            + list(self.challenger_predictions.keys())
        )
        for mt in all_types:
            status[mt] = {
                "champion_predictions": self.champion_predictions.get(mt, 0),
                "champion_correct": self.champion_correct.get(mt, 0),
                "champion_accuracy": round(self.champion_accuracy.get(mt, 0.0), 4),
                "challenger_predictions": self.challenger_predictions.get(mt, 0),
                "challenger_correct": self.challenger_correct.get(mt, 0),
                "challenger_accuracy": round(self.challenger_accuracy.get(mt, 0.0), 4),
            }
        return status
```

### Step 4: Run test to verify it passes

Run: `cd services/strategy-engine && python -m pytest tests/test_accuracy_tracker.py -v`
Expected: 5 passed

### Step 5: Wire AccuracyTracker into ModelServer

In `services/strategy-engine/src/ml/model_server.py`:

**5a.** Add import at top:
```python
from .accuracy_tracker import AccuracyTracker
```

**5b.** Replace lines 73-81 (the 8 accuracy dicts) with:
```python
        # Accuracy tracking (delegated to AccuracyTracker per SRP)
        self._accuracy = AccuracyTracker(model_types)
```

**5c.** In `record_outcome()` (line 431-470), replace body with delegation:
```python
    def record_outcome(
        self,
        model_type: str,
        predicted_direction: float,
        actual_direction: float,
    ) -> None:
        """Record prediction outcome for accuracy tracking."""
        if model_type in self._models:
            self._accuracy.record_outcome(model_type, predicted_direction, actual_direction, role="champion")
        if model_type in self._challengers:
            self._accuracy.record_outcome(model_type, predicted_direction, actual_direction, role="challenger")
```

**5d.** In `check_promotion()` (line 472-517), update to use `self._accuracy.*`:
```python
    def check_promotion(self, model_type: str) -> bool:
        challenger_total = self._accuracy.challenger_predictions.get(model_type, 0)
        if challenger_total < self._auto_promote_threshold:
            return False

        challenger_acc = self._accuracy.challenger_accuracy.get(model_type, 0.0)
        champion_acc = self._accuracy.champion_accuracy.get(model_type, 0.0)

        if challenger_acc > champion_acc:
            challenger_model = self._challengers.pop(model_type, None)
            if challenger_model is None:
                return False

            old_version = self._model_versions.get(model_type, "unknown")
            new_version = self._challenger_versions.get(model_type, "unknown")

            self._models[model_type] = challenger_model
            self._model_versions[model_type] = new_version

            # Reset counters
            self._accuracy.champion_predictions[model_type] = 0
            self._accuracy.champion_correct[model_type] = 0
            self._accuracy.challenger_predictions.pop(model_type, None)
            self._accuracy.challenger_correct.pop(model_type, None)
            self._accuracy.challenger_accuracy.pop(model_type, None)

            logger.info(
                "MODEL PROMOTED: %s challenger (v%s, acc=%.1f%%) -> champion "
                "(was v%s, acc=%.1f%%)",
                model_type, new_version, challenger_acc * 100,
                old_version, champion_acc * 100,
            )
            return True
        return False
```

**5e.** In `get_model_status()` (line 519-533), update:
```python
    def get_model_status(self) -> dict:
        status: dict[str, dict] = {}
        for mt in set(list(self._models.keys()) + list(self._challengers.keys())):
            acc_status = self._accuracy.get_status().get(mt, {})
            status[mt] = {
                "has_champion": mt in self._models,
                "champion_version": self._model_versions.get(mt, "none"),
                "champion_accuracy": acc_status.get("champion_accuracy", 0.0),
                "champion_predictions": acc_status.get("champion_predictions", 0),
                "has_challenger": mt in self._challengers,
                "challenger_version": self._challenger_versions.get(mt, "none"),
                "challenger_accuracy": acc_status.get("challenger_accuracy", 0.0),
                "challenger_predictions": acc_status.get("challenger_predictions", 0),
            }
        return status
```

**5f.** Add save/restore convenience methods to ModelServer:
```python
    async def save_accuracy(self, redis) -> None:
        """Save accuracy counters to Redis (called at post-market)."""
        await self._accuracy.save(redis)

    async def restore_accuracy(self, redis) -> None:
        """Restore accuracy counters from Redis (called at startup/pre-market)."""
        await self._accuracy.restore(redis)
```

### Step 6: Wire into daily orchestrator post_market

In `services/strategy-engine/src/lifecycle/daily_orchestrator.py`, after line 511 (after `save_all` performance data block), add:

```python
        # 5c. Save ML accuracy counters to Redis (P0-5: persistence)
        try:
            r = await engine._redis_manager.get(4)  # ML Redis DB
            await engine._model_server.save_accuracy(r)
            logger.info("POST-MARKET: Saved ML accuracy counters")
        except Exception:
            logger.exception("POST-MARKET: ML accuracy save failed")
```

Also wire restore in `connect()` or `_pre_market()`. In the pre_market method, after model loading, add accuracy restore. Find a suitable location (after the model_server is already connected) — around line 260-270 area. Add after existing model setup:

```python
        # 8b. Restore ML accuracy from Redis (P0-5: persistence across restarts)
        try:
            r = await engine._redis_manager.get(4)  # ML Redis DB
            await engine._model_server.restore_accuracy(r)
        except Exception:
            logger.warning("PRE-MARKET: ML accuracy restore failed — starting fresh")
```

### Step 7: Run full engine tests

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: ~325 passed

### Step 8: Commit

```bash
git add services/strategy-engine/src/ml/accuracy_tracker.py \
       services/strategy-engine/src/ml/model_server.py \
       services/strategy-engine/src/lifecycle/daily_orchestrator.py \
       services/strategy-engine/tests/test_accuracy_tracker.py
git commit -m "feat(brain): extract AccuracyTracker from ModelServer, persist to Redis

AccuracyTracker (SRP extraction) handles champion/challenger accuracy
tracking. Saved to Redis DB 4 at post-market, restored at pre-market.
Previously, days of accuracy data were lost on every engine restart.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 3: P0-2 — Fill Event Outbox Pattern

**Files:**
- Create: `services/backend/src/oms/lifecycle/outbox_publisher.py`
- Modify: `services/backend/src/oms/lifecycle/fill_tracker.py:198-229` (wrap in transaction)
- Modify: `infrastructure/timescaledb/init.sql` (add fills_outbox table)
- Test: `services/backend/tests/test_outbox_publisher.py` (new)

**Context:** `fill_tracker.record_fill()` has 4 independent writes (DB → Redis → Kafka → EventPublisher) at lines 198-229. If DB succeeds but Kafka fails, fill is recorded but event is lost. SEBI audit trail requires every fill to be published. Outbox pattern: write outbox rows in same DB transaction as fill, then sweep asynchronously.

### Step 1: Add fills_outbox table to init.sql

In `infrastructure/timescaledb/init.sql`, after the `order_fills` table definition (or at end of public schema section), add:

```sql
-- Outbox for fill events — ensures at-least-once delivery to Redis/Kafka
CREATE TABLE IF NOT EXISTS fills_outbox (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    channel VARCHAR(50) NOT NULL,        -- 'redis', 'kafka', 'event_publisher'
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    published_at TIMESTAMPTZ            -- NULL = pending, set on successful publish
);

CREATE INDEX IF NOT EXISTS idx_outbox_pending
    ON fills_outbox (created_at) WHERE published_at IS NULL;
```

### Step 2: Write failing test for OutboxPublisher

Create `services/backend/tests/test_outbox_publisher.py`:

```python
"""Tests for OutboxPublisher — at-least-once fill event delivery."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


class TestOutboxPublisher:
    @pytest.mark.asyncio
    async def test_sweep_publishes_pending_rows(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        # Mock Redis channel
        mock_redis = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)
        publisher.register_channel("redis", mock_redis.publish)

        # Mock DB pool returning pending outbox rows
        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"id": 1, "channel": "redis", "payload": '{"event": "fill", "order_id": "o1"}'},
            {"id": 2, "channel": "redis", "payload": '{"event": "fill", "order_id": "o2"}'},
        ])
        mock_conn.execute = AsyncMock()

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 2
        assert mock_redis.publish.await_count == 2

    @pytest.mark.asyncio
    async def test_sweep_skips_unknown_channels(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"id": 1, "channel": "unknown_channel", "payload": '{}'},
        ])
        mock_conn.execute = AsyncMock()

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 0

    @pytest.mark.asyncio
    async def test_sweep_no_pending_rows(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[])

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 0

    @pytest.mark.asyncio
    async def test_channel_error_does_not_mark_published(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        failing_handler = AsyncMock(side_effect=ConnectionError("Redis down"))
        publisher.register_channel("redis", failing_handler)

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"id": 1, "channel": "redis", "payload": '{"event": "fill"}'},
        ])
        mock_conn.execute = AsyncMock()

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 0
        # execute (UPDATE published_at) should NOT have been called
        mock_conn.execute.assert_not_awaited()
```

### Step 3: Run test to verify it fails

Run: `cd services/backend && python -m pytest tests/test_outbox_publisher.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.oms.lifecycle.outbox_publisher'`

### Step 4: Write OutboxPublisher

Create `services/backend/src/oms/lifecycle/outbox_publisher.py`:

```python
"""OutboxPublisher — at-least-once delivery for fill events.

QCLAW: Q-Adapter layer. Reads pending outbox rows from DB, dispatches
to registered channel handlers (Redis, Kafka, EventPublisher), marks
published on success. OCP: new channels via register_channel().
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

import orjson

logger = logging.getLogger(__name__)

# Type for channel publish handlers
ChannelHandler = Callable[[str], Awaitable[None]]


class OutboxPublisher:
    """Sweep pending outbox rows and publish to registered channels.

    Channel handlers are registered via ``register_channel(name, handler)``.
    Unknown channels are skipped (logged). Failed publishes leave the row
    unpublished for retry on next sweep.
    """

    def __init__(self) -> None:
        self._channels: dict[str, ChannelHandler] = {}
        self._db_pool = None

    def register_channel(self, name: str, handler: ChannelHandler) -> None:
        """Register a publish handler for a channel name."""
        self._channels[name] = handler

    def set_db_pool(self, pool) -> None:
        """Inject database pool."""
        self._db_pool = pool

    async def sweep(self, batch_size: int = 100) -> int:
        """Process pending outbox rows. Returns count of successfully published."""
        if self._db_pool is None:
            return 0

        published = 0
        async with self._db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, channel, payload
                FROM fills_outbox
                WHERE published_at IS NULL
                ORDER BY created_at
                LIMIT $1
                """,
                batch_size,
            )

            for row in rows:
                channel = row["channel"]
                handler = self._channels.get(channel)
                if handler is None:
                    logger.warning("Outbox: unknown channel %r, skipping row %d", channel, row["id"])
                    continue

                try:
                    await handler(row["payload"])
                    await conn.execute(
                        "UPDATE fills_outbox SET published_at = NOW() WHERE id = $1",
                        row["id"],
                    )
                    published += 1
                except Exception:
                    logger.warning(
                        "Outbox publish failed for channel=%s row=%d — will retry",
                        channel, row["id"], exc_info=True,
                    )

        return published
```

### Step 5: Run test to verify it passes

Run: `cd services/backend && python -m pytest tests/test_outbox_publisher.py -v`
Expected: 4 passed

### Step 6: Wire outbox writes into fill_tracker transaction

In `services/backend/src/oms/lifecycle/fill_tracker.py`, modify `_persist_fill()` (lines 235-289) to also insert outbox rows inside the same transaction. After the `UPDATE orders` statement (line 287), add within the `async with conn.transaction():` block:

```python
                    # Insert outbox rows for at-least-once delivery
                    for channel in ("redis", "kafka", "event_publisher"):
                        await conn.execute(
                            """
                            INSERT INTO fills_outbox (channel, payload)
                            VALUES ($1, $2)
                            """,
                            channel,
                            orjson.dumps({
                                "event": "order_fill",
                                "order_id": record.order_id,
                                "fill_qty": record.fill_qty,
                                "fill_price": str(record.fill_price),
                                "fees": str(record.fees),
                                "broker_fill_id": record.broker_fill_id,
                                "timestamp": record.timestamp,
                            }).decode(),
                        )
```

**Note:** The existing direct Redis/Kafka/Event publishes (lines 222-229) remain as optimistic first-try. The outbox is the safety net — `OutboxPublisher.sweep()` picks up any that failed. The sweep should run on a periodic background task (every 5s).

### Step 7: Run full backend tests

Run: `cd services/backend && python -m pytest tests/ -v`
Expected: ~250 passed

### Step 8: Commit

```bash
git add services/backend/src/oms/lifecycle/outbox_publisher.py \
       services/backend/src/oms/lifecycle/fill_tracker.py \
       services/backend/tests/test_outbox_publisher.py \
       infrastructure/timescaledb/init.sql
git commit -m "feat(forge): outbox pattern for at-least-once fill event delivery

Fill events (Redis, Kafka, EventPublisher) are now written to
fills_outbox table in the same DB transaction as the fill record.
OutboxPublisher sweeps pending rows and publishes with per-channel
error isolation. Guarantees SEBI audit trail even on broker failures.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 4: P0-1 — Redis Streams Order Transport

**Files:**
- Create: `services/backend/src/oms/adapters/stream_order_subscriber.py`
- Create: `services/strategy-engine/src/communication/order_transport.py`
- Modify: `services/strategy-engine/src/communication/order_publisher.py:224-225` (use transport)
- Modify: `services/backend/src/main.py` (feature flag + subscriber selection)
- Test: `services/backend/tests/test_stream_order_subscriber.py` (new)
- Test: `services/strategy-engine/tests/test_order_transport.py` (new)

**Context:** Orders use Redis pub/sub (`orders:new` channel) — zero delivery guarantees. If OMS is down when engine publishes, order is silently lost. Redis Streams provide consumer groups with acknowledgment. Feature-flagged via `ORDER_STREAM_MODE=stream|pubsub` env var (default: `pubsub` for backward compat). SOLID: `OrderTransport` protocol (DIP), `StreamOrderSubscriber` as separate class (LSP).

### Step 1: Write failing test for OrderTransport

Create `services/strategy-engine/tests/test_order_transport.py`:

```python
"""Tests for OrderTransport protocol implementations."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


@pytest.mark.asyncio
async def test_stream_transport_xadd() -> None:
    """StreamTransport uses XADD with maxlen."""
    from src.communication.order_transport import StreamTransport

    mock_redis = AsyncMock()
    mock_redis.xadd = AsyncMock(return_value=b"1234-0")

    transport = StreamTransport(mock_redis, stream_key="orders:stream")
    result = await transport.send(b'{"test": true}')

    assert result is True
    mock_redis.xadd.assert_awaited_once()
    call_args = mock_redis.xadd.call_args
    assert call_args[0][0] == "orders:stream"
    assert "payload" in call_args[0][1]


@pytest.mark.asyncio
async def test_pubsub_transport_publish() -> None:
    """PubSubTransport uses PUBLISH (existing behavior)."""
    from src.communication.order_transport import PubSubTransport

    mock_redis = AsyncMock()
    mock_redis.publish = AsyncMock(return_value=1)

    transport = PubSubTransport(mock_redis, channel="orders:new")
    result = await transport.send(b'{"test": true}')

    assert result is True
    mock_redis.publish.assert_awaited_once_with("orders:new", b'{"test": true}')


@pytest.mark.asyncio
async def test_stream_transport_returns_false_on_error() -> None:
    from src.communication.order_transport import StreamTransport

    mock_redis = AsyncMock()
    mock_redis.xadd = AsyncMock(side_effect=ConnectionError("Redis down"))

    transport = StreamTransport(mock_redis)
    result = await transport.send(b'{"test": true}')
    assert result is False
```

### Step 2: Run test to verify it fails

Run: `cd services/strategy-engine && python -m pytest tests/test_order_transport.py -v`
Expected: FAIL — `ModuleNotFoundError`

### Step 3: Write OrderTransport implementations

Create `services/strategy-engine/src/communication/order_transport.py`:

```python
"""OrderTransport — pluggable transport for order publishing (DIP).

Protocol with two implementations:
  - PubSubTransport: existing Redis pub/sub (default, backward compat)
  - StreamTransport: Redis Streams with consumer groups (at-least-once)

Selected via ORDER_STREAM_MODE env var (default: pubsub).
"""
from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@runtime_checkable
class OrderTransport(Protocol):
    """Abstract transport for order delivery."""

    async def send(self, payload: bytes) -> bool:
        """Send order payload. Returns True on success."""
        ...


class PubSubTransport:
    """Redis pub/sub transport (existing behavior)."""

    def __init__(self, redis, channel: str = "orders:new") -> None:
        self._redis = redis
        self._channel = channel

    async def send(self, payload: bytes) -> bool:
        try:
            await self._redis.publish(self._channel, payload)
            return True
        except Exception:
            logger.error("PubSub transport send failed", exc_info=True)
            return False


class StreamTransport:
    """Redis Streams transport (at-least-once delivery)."""

    def __init__(
        self,
        redis,
        stream_key: str = "orders:stream",
        maxlen: int = 10_000,
    ) -> None:
        self._redis = redis
        self._stream_key = stream_key
        self._maxlen = maxlen

    async def send(self, payload: bytes) -> bool:
        try:
            await self._redis.xadd(
                self._stream_key,
                {"payload": payload},
                maxlen=self._maxlen,
                approximate=True,
            )
            return True
        except Exception:
            logger.error("Stream transport send failed", exc_info=True)
            return False
```

### Step 4: Run test to verify it passes

Run: `cd services/strategy-engine && python -m pytest tests/test_order_transport.py -v`
Expected: 3 passed

### Step 5: Write failing test for StreamOrderSubscriber

Create `services/backend/tests/test_stream_order_subscriber.py`:

```python
"""Tests for StreamOrderSubscriber — Redis Streams consumer."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_stream_subscriber_creates_group() -> None:
    """Subscriber creates consumer group on start."""
    from src.oms.adapters.stream_order_subscriber import StreamOrderSubscriber

    mock_redis = AsyncMock()
    mock_redis.xgroup_create = AsyncMock()
    # Return empty on first call (pending recovery), then block indefinitely
    mock_redis.xreadgroup = AsyncMock(side_effect=[[], asyncio.CancelledError()])

    sub = StreamOrderSubscriber(mock_redis, stream_key="orders:stream", group="oms")

    callback = AsyncMock()
    with pytest.raises(asyncio.CancelledError):
        await sub.start(callback)

    mock_redis.xgroup_create.assert_awaited_once()


@pytest.mark.asyncio
async def test_stream_subscriber_processes_and_acks() -> None:
    """Messages are processed then acknowledged."""
    from src.oms.adapters.stream_order_subscriber import StreamOrderSubscriber

    mock_redis = AsyncMock()
    mock_redis.xgroup_create = AsyncMock()
    mock_redis.xack = AsyncMock()

    # Simulate one message then cancel
    import orjson
    msg_data = orjson.dumps({
        "strategy_id": "test",
        "symbol": "NSE:RELIANCE",
        "side": "buy",
        "quantity": 10,
        "price": "2500.00",
    })

    mock_redis.xreadgroup = AsyncMock(side_effect=[
        [],  # pending recovery (empty)
        [["orders:stream", [("1-0", {"payload": msg_data})]]],  # new message
        asyncio.CancelledError(),
    ])

    sub = StreamOrderSubscriber(mock_redis, stream_key="orders:stream", group="oms")
    callback = AsyncMock()

    with pytest.raises(asyncio.CancelledError):
        await sub.start(callback)

    callback.assert_awaited_once()
    mock_redis.xack.assert_awaited_once()


@pytest.mark.asyncio
async def test_stream_subscriber_group_already_exists() -> None:
    """If group exists, creation is silently skipped."""
    from src.oms.adapters.stream_order_subscriber import StreamOrderSubscriber

    mock_redis = AsyncMock()
    mock_redis.xgroup_create = AsyncMock(
        side_effect=Exception("BUSYGROUP Consumer Group name already exists"),
    )
    mock_redis.xreadgroup = AsyncMock(side_effect=[[], asyncio.CancelledError()])

    sub = StreamOrderSubscriber(mock_redis, stream_key="orders:stream", group="oms")

    with pytest.raises(asyncio.CancelledError):
        await sub.start(AsyncMock())

    # Should not raise — BUSYGROUP is expected
```

### Step 6: Run test to verify it fails

Run: `cd services/backend && python -m pytest tests/test_stream_order_subscriber.py -v`
Expected: FAIL — `ModuleNotFoundError`

### Step 7: Write StreamOrderSubscriber

Create `services/backend/src/oms/adapters/stream_order_subscriber.py`:

```python
"""StreamOrderSubscriber — Redis Streams consumer for order requests.

Implements OrderSubscriber ABC (LSP). Reads from ``orders:stream``
using consumer groups with XREADGROUP + XACK for at-least-once delivery.

On startup:
  1. XGROUP CREATE (idempotent, mkstream=True)
  2. XREADGROUP with ID=0 (recover pending/unacked messages)
  3. XREADGROUP with ID=>(new messages, blocking)
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal

import orjson

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from ..redis_subscriber import OrderSubscriber

logger = logging.getLogger(__name__)

__all__ = ["StreamOrderSubscriber"]


class StreamOrderSubscriber(OrderSubscriber):
    """Redis Streams implementation of OrderSubscriber."""

    def __init__(
        self,
        redis,
        stream_key: str = "orders:stream",
        group: str = "oms",
        consumer: str = "oms-1",
    ) -> None:
        self._redis = redis
        self._stream_key = stream_key
        self._group = group
        self._consumer = consumer
        self._running = False

    async def start(self, callback: Callable[[OrderRequest], Awaitable[None]]) -> None:
        self._running = True

        # 1. Create consumer group (idempotent)
        try:
            await self._redis.xgroup_create(
                self._stream_key, self._group, id="0", mkstream=True,
            )
            logger.info("Created consumer group %s on %s", self._group, self._stream_key)
        except Exception as e:
            if "BUSYGROUP" in str(e):
                logger.debug("Consumer group %s already exists", self._group)
            else:
                raise

        # 2. Recover pending (unacked) messages from previous crash
        pending = await self._redis.xreadgroup(
            self._group, self._consumer,
            streams={self._stream_key: "0"},
            count=100,
        )
        for _stream, messages in (pending or []):
            for msg_id, data in messages:
                await self._process_and_ack(msg_id, data, callback)

        # 3. Read new messages (blocking)
        while self._running:
            results = await self._redis.xreadgroup(
                self._group, self._consumer,
                streams={self._stream_key: ">"},
                count=10,
                block=1000,
            )
            for _stream, messages in (results or []):
                for msg_id, data in messages:
                    await self._process_and_ack(msg_id, data, callback)

    async def _process_and_ack(self, msg_id, data: dict, callback) -> None:
        """Parse order, invoke callback, then ACK on success."""
        try:
            raw = data.get(b"payload") or data.get("payload")
            if raw is None:
                logger.error("Stream message %s missing payload field", msg_id)
                return

            if isinstance(raw, bytes):
                parsed = orjson.loads(raw)
            else:
                parsed = orjson.loads(raw.encode())

            missing = [f for f in ("strategy_id", "symbol", "side", "quantity", "price") if f not in parsed]
            if missing:
                logger.error("Order dropped — missing fields %s: %s", missing, parsed)
                # Still ACK to prevent infinite retry of malformed messages
                await self._redis.xack(self._stream_key, self._group, msg_id)
                return

            _raw_sl = parsed.get("stop_loss")
            _raw_tgt = parsed.get("target")
            order = OrderRequest(
                strategy_id=parsed["strategy_id"],
                symbol=parsed["symbol"],
                side=OrderSide(parsed["side"]),
                quantity=parsed["quantity"],
                price=Decimal(str(parsed["price"])),
                order_type=OrderType(parsed.get("order_type", "MARKET")),
                tag=parsed.get("tag", ""),
                algo_id=parsed.get("algo_id", "LEGACY_MANUAL"),
                idempotency_key=parsed.get("idempotency_key", ""),
                broker_id=parsed.get("broker_id", ""),
                stop_loss=Decimal(str(_raw_sl)) if _raw_sl is not None else None,
                target=Decimal(str(_raw_tgt)) if _raw_tgt is not None else None,
                trailing_stop_pct=parsed.get("trailing_stop_pct"),
            )

            await callback(order)
            await self._redis.xack(self._stream_key, self._group, msg_id)
        except Exception:
            logger.exception("Failed to process stream message %s — will retry on next read", msg_id)

    async def stop(self) -> None:
        self._running = False
```

### Step 8: Run test to verify it passes

Run: `cd services/backend && python -m pytest tests/test_stream_order_subscriber.py -v`
Expected: 3 passed

### Step 9: Wire transport into OrderPublisher

In `services/strategy-engine/src/communication/order_publisher.py`, modify `publish_order()` method (lines 164-247). The key change is at line 224-225 where it does `await self._redis.publish(...)`. Add transport support:

**9a.** Add to `__init__` (line 107):
```python
        self._transport: OrderTransport | None = None
```

**9b.** Add import and factory method:
```python
    def set_transport(self, transport) -> None:
        """Inject OrderTransport for pluggable delivery."""
        self._transport = transport
```

**9c.** In `publish_order()`, replace lines 224-234 with:
```python
        try:
            if self._transport is not None:
                success = await self._transport.send(payload)
                if not success:
                    raise RuntimeError("Transport send returned False")
            else:
                await self._redis.publish(self._order_channel, payload)
        except Exception:
            logger.critical(
                "ORDER LOST: publish failed. strategy=%s symbol=%s side=%s qty=%d",
                order.strategy_id, order.symbol, order.side.value, order.quantity,
            )
            ORDER_PUBLISH_FAILURES.labels(
                strategy_id=order.strategy_id, reason="redis_error",
            ).inc()
            return False
```

### Step 10: Run full tests

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: ~328 passed

Run: `cd services/backend && python -m pytest tests/ -v`
Expected: ~253 passed

### Step 11: Commit

```bash
git add services/strategy-engine/src/communication/order_transport.py \
       services/strategy-engine/src/communication/order_publisher.py \
       services/strategy-engine/tests/test_order_transport.py \
       services/backend/src/oms/adapters/stream_order_subscriber.py \
       services/backend/tests/test_stream_order_subscriber.py
git commit -m "feat: Redis Streams order transport with consumer groups

OrderTransport protocol (DIP) with PubSubTransport (backward compat)
and StreamTransport (XADD + consumer groups) implementations.
StreamOrderSubscriber reads with XREADGROUP, recovers pending on
startup, ACKs after successful processing. Feature-flagged via
ORDER_STREAM_MODE env var. Zero delivery guarantee → at-least-once.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 5: P0-4 — Active Daily Loss Guard

**Files:**
- Modify: `services/backend/src/oms/guards/daily_loss_guard.py` (add callback + breach tracking)
- Modify: `services/backend/src/oms/gateway.py:84` (wire breach handler)
- Test: `services/backend/tests/test_daily_loss_guard.py` (extend)

**Context:** Current `DailyLossGuard` passively rejects individual orders but doesn't activate kill switch or cancel existing orders. If daily loss hits -₹50K, new orders are rejected but existing positions keep bleeding. Active guard: fires `on_breach` callback (once per breach) that triggers kill switch + cancel-all. SRP: guard detects breach, gateway decides response.

### Step 1: Write failing tests

Extend `services/backend/tests/test_daily_loss_guard.py` (or create new test file):

```python
# Add these tests to the existing test file or create
# services/backend/tests/test_daily_loss_guard_active.py

"""Tests for active DailyLossGuard with breach callback."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.oms.guards.daily_loss_guard import DailyLossGuard


def _make_request():
    req = MagicMock()
    req.strategy_id = "test_strat"
    req.symbol = "NSE:RELIANCE"
    req.idempotency_key = ""
    return req


def _make_redis_manager(pnl_value):
    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=str(pnl_value))
    mock_mgr = AsyncMock()
    mock_mgr.get = AsyncMock(return_value=mock_redis)
    return mock_mgr


class TestDailyLossGuardActive:
    @pytest.mark.asyncio
    async def test_breach_fires_callback(self) -> None:
        """On breach, on_breach callback is invoked with pnl and limit."""
        callback = AsyncMock()
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        await guard.check(request, mgr)

        callback.assert_awaited_once_with(-60_000.0, 50_000.0)

    @pytest.mark.asyncio
    async def test_breach_fires_only_once(self) -> None:
        """Callback fires once per breach, not on every rejected order."""
        callback = AsyncMock()
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        await guard.check(request, mgr)
        await guard.check(request, mgr)
        await guard.check(request, mgr)

        assert callback.await_count == 1

    @pytest.mark.asyncio
    async def test_no_callback_still_rejects(self) -> None:
        """Without callback, guard still rejects orders (backward compat)."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        ack = await guard.check(request, mgr)
        assert ack is not None

    @pytest.mark.asyncio
    async def test_breach_callback_error_still_rejects(self) -> None:
        """If callback throws, order is still rejected."""
        callback = AsyncMock(side_effect=RuntimeError("kill switch broken"))
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        ack = await guard.check(request, mgr)
        assert ack is not None  # still rejected

    @pytest.mark.asyncio
    async def test_reset_daily_clears_breach(self) -> None:
        """reset_daily() clears breach flag so callback can fire again next day."""
        callback = AsyncMock()
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        await guard.check(request, mgr)
        assert callback.await_count == 1

        guard.reset_daily()

        await guard.check(request, mgr)
        assert callback.await_count == 2
```

### Step 2: Run test to verify it fails

Run: `cd services/backend && python -m pytest tests/test_daily_loss_guard_active.py -v`
Expected: FAIL — `TypeError: __init__() got unexpected keyword argument 'on_breach'`

### Step 3: Modify DailyLossGuard

Rewrite `services/backend/src/oms/guards/daily_loss_guard.py`:

```python
"""OMS Daily Loss Guard -- defense-in-depth P&L limit with active enforcement.

QCLAW: Q-Logic layer (receives redis_manager as parameter, no direct infra imports).

Reads ``engine:daily_pnl`` key from Redis DB 2 (written by brain every 5s).
Fail-open on missing data or Redis errors. Fail-closed on confirmed breach.

Active mode: fires ``on_breach`` callback once per breach event. Gateway wires
this to activate kill switch + cancel all orders (SRP: guard detects, gateway acts).
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from ..models import OrderAckFactory

logger = logging.getLogger(__name__)

# Callback type: (current_pnl, limit) -> None
OnBreachCallback = Callable[[float, float], Awaitable[None]]


class DailyLossGuard:
    """Blocks new orders when engine-reported daily loss exceeds limit.

    Design:
      - Fail-open: missing key or Redis error -> allow (engine may be starting)
      - Fail-closed: confirmed loss > limit -> reject
      - Active: fires on_breach callback once per breach (SRP: guard reports, caller acts)
    """

    def __init__(
        self,
        daily_loss_limit: float = 50_000.0,
        on_breach: OnBreachCallback | None = None,
    ) -> None:
        self._limit = daily_loss_limit
        self._on_breach = on_breach
        self._breach_fired = False

    def reset_daily(self) -> None:
        """Reset breach flag for new trading day."""
        self._breach_fired = False

    async def check(self, request, redis_manager) -> object | None:
        """Return rejection OrderAck if daily loss exceeded, else None."""
        try:
            engine_redis = await redis_manager.get(2)
            raw = await engine_redis.get("engine:daily_pnl")
            if raw is None:
                return None  # No data -- fail-open
            daily_pnl = float(raw)
            if daily_pnl < -self._limit:
                # Fire breach callback once
                if not self._breach_fired and self._on_breach is not None:
                    self._breach_fired = True
                    try:
                        await self._on_breach(daily_pnl, self._limit)
                    except Exception:
                        logger.exception("Daily loss breach callback failed")

                return OrderAckFactory.rejected(
                    request,
                    f"Daily loss {daily_pnl:.0f} exceeds OMS limit {-self._limit:.0f}",
                )
        except Exception:
            logger.warning("Daily loss guard check failed", exc_info=True)
            return None  # Fail-open on error
        return None
```

### Step 4: Run test to verify it passes

Run: `cd services/backend && python -m pytest tests/test_daily_loss_guard_active.py -v`
Expected: 5 passed

### Step 5: Wire breach handler in gateway

In `services/backend/src/oms/gateway.py`:

**5a.** Add breach handler method to `LocalOMSGateway` (after `set_redis_manager`):
```python
    async def _handle_daily_loss_breach(self, pnl: float, limit: float) -> None:
        """Activate kill switch and cancel all orders on daily loss breach."""
        logger.critical(
            "DAILY LOSS BREACH: pnl=%.0f limit=%.0f — activating kill switch",
            pnl, limit,
        )
        self._kill_switch.activate_kill_switch(
            source="oms:daily_loss_guard",
            reason=f"Daily loss {pnl:.0f} exceeds limit {-limit:.0f}",
        )
        asyncio.create_task(self.cancel_all_orders())
```

**5b.** Modify `__init__` line 84 to wire the callback:
```python
        self._daily_loss_guard: DailyLossGuard = DailyLossGuard(
            on_breach=self._handle_daily_loss_breach,
        )
```

**5c.** Add `import asyncio` at top if not already present.

### Step 6: Run existing daily_loss_guard tests too

Run: `cd services/backend && python -m pytest tests/test_daily_loss_guard.py tests/test_daily_loss_guard_active.py -v`
Expected: All pass (existing 6 + new 5 = 11)

### Step 7: Run full backend tests

Run: `cd services/backend && python -m pytest tests/ -v`
Expected: ~258 passed

### Step 8: Commit

```bash
git add services/backend/src/oms/guards/daily_loss_guard.py \
       services/backend/src/oms/gateway.py \
       services/backend/tests/test_daily_loss_guard_active.py
git commit -m "feat(forge): active daily loss guard — kill switch on breach

DailyLossGuard now fires on_breach callback (once per breach) when
confirmed loss exceeds limit. Gateway wires this to activate kill
switch + cancel all orders. SRP: guard detects breach, gateway
decides response. Previously orders were rejected but existing
positions kept bleeding.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Final Verification

### Step 1: Lint all modified services

Run:
```bash
ruff check packages/chetak-analytics-common/src packages/chetak-analytics-common/tests \
           services/strategy-engine/src services/strategy-engine/tests \
           services/backend/src services/backend/tests
```
Expected: 0 errors

### Step 2: Run all test suites

```bash
cd packages/chetak-analytics-common && python -m pytest tests/ -v
# Expected: ~57 passed

cd services/strategy-engine && python -m pytest tests/ -v
# Expected: ~328 passed

cd services/backend && python -m pytest tests/ -v
# Expected: ~258 passed
```

### Step 3: Full CI

Run: `bash scripts/ci-local.sh`
Expected: All green

### Summary

| Task | What | Files | New Tests |
|------|------|-------|-----------|
| 1 | Fees in PnL | 4 | 6 |
| 2 | ML AccuracyTracker | 4 | 5 |
| 3 | Fill event outbox | 4 | 4 |
| 4 | Redis Streams transport | 5 | 6 |
| 5 | Active daily loss guard | 3 | 5 |
| **Total** | | **20** | **26** |
