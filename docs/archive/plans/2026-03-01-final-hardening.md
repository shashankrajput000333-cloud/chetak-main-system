# Final Hardening — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Close 4 remaining code gaps before first real Fyers order: PnL fee accuracy, ML outcome tracking, worker observability, Kafka startup reliability.

**Architecture:** Minimal, targeted changes across 3 services. Each task is independent — no cross-task dependencies.

**Tech Stack:** Python 3.12, asyncio, Redis DB 4 (ML), Docker Compose healthchecks

---

## Task 1: Fix PnL Fee Passthrough

**Files:**
- Modify: `services/strategy-engine/src/services/fill_processing.py:153-156`
- Test: `services/strategy-engine/tests/test_fill_processing_fees.py` (new)

**Context:** `fill_processing.py:153` calls `_realized_pnl()` WITHOUT passing `fill.fees`. The function signature accepts it (default `Decimal("0")`), and `position_manager.py:116` already passes fees correctly. This means PnL recorded by PerformanceTracker is gross, not net.

### Step 1: Write the failing test

```python
# services/strategy-engine/tests/test_fill_processing_fees.py
"""Test that fill processing passes fees to realized_pnl calculation."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from chetak_models.enums import OrderSide
from chetak_models.order import OrderFill


def _make_fill(
    strategy_id: str = "test_strat",
    symbol: str = "NSE:RELIANCE",
    side: OrderSide = OrderSide.SELL,
    quantity: int = 10,
    fill_price: Decimal = Decimal("110.00"),
    fees: Decimal = Decimal("15.00"),
) -> OrderFill:
    return OrderFill(
        order_id="ORD-001",
        strategy_id=strategy_id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        fill_price=fill_price,
        timestamp=1000,
        fees=fees,
    )


class TestFillProcessingFees:
    """Verify fill_processing passes fees to realized_pnl."""

    @pytest.mark.asyncio
    async def test_fees_subtracted_from_pnl(self) -> None:
        """Closing fill should include fees in PnL calculation."""
        from src.services.fill_processing import FillProcessingService

        mock_publisher = MagicMock()
        mock_publisher.fill_queue = AsyncMock()

        mock_pm = MagicMock()
        # Before fill: long 10 shares at 100
        pos_before = MagicMock()
        pos_before.quantity = 10
        pos_before.side = OrderSide.BUY
        pos_before.avg_entry_price = Decimal("100.00")
        mock_pm.get_position_before_fill = MagicMock(return_value=pos_before)

        # After fill: position closed (qty=0)
        pos_after = MagicMock()
        pos_after.quantity = 0
        pos_after.side = OrderSide.BUY
        mock_pm.get_position = MagicMock(return_value=pos_after)
        mock_pm.on_fill = MagicMock()

        mock_tracker = MagicMock()
        mock_journal = MagicMock()

        svc = FillProcessingService(
            order_publisher=mock_publisher,
            position_managers={"test_strat": mock_pm},
            performance_tracker=mock_tracker,
            trade_journal=mock_journal,
        )

        fill = _make_fill(fees=Decimal("15.00"))

        # Call _process_single_fill directly
        await svc._process_single_fill(fill)

        # Check that PnL recorded includes fees
        # Gross PnL: (110-100)*10 = 100. Net: 100-15 = 85
        mock_tracker.record_trade.assert_called_once()
        trade_record = mock_tracker.record_trade.call_args[0][0]
        assert trade_record.pnl == pytest.approx(85.0)
        assert trade_record.fees == pytest.approx(15.0)

    @pytest.mark.asyncio
    async def test_zero_fees_backward_compat(self) -> None:
        """Fill with fees=0 should produce gross PnL (backward compatible)."""
        from src.services.fill_processing import FillProcessingService

        mock_publisher = MagicMock()
        mock_publisher.fill_queue = AsyncMock()

        mock_pm = MagicMock()
        pos_before = MagicMock()
        pos_before.quantity = 10
        pos_before.side = OrderSide.BUY
        pos_before.avg_entry_price = Decimal("100.00")
        mock_pm.get_position_before_fill = MagicMock(return_value=pos_before)

        pos_after = MagicMock()
        pos_after.quantity = 0
        pos_after.side = OrderSide.BUY
        mock_pm.get_position = MagicMock(return_value=pos_after)
        mock_pm.on_fill = MagicMock()

        mock_tracker = MagicMock()
        mock_journal = MagicMock()

        svc = FillProcessingService(
            order_publisher=mock_publisher,
            position_managers={"test_strat": mock_pm},
            performance_tracker=mock_tracker,
            trade_journal=mock_journal,
        )

        fill = _make_fill(fees=Decimal("0"))
        await svc._process_single_fill(fill)

        trade_record = mock_tracker.record_trade.call_args[0][0]
        # Gross PnL: (110-100)*10 = 100, no fees
        assert trade_record.pnl == pytest.approx(100.0)
```

### Step 2: Run test to verify it fails

Run: `cd services/strategy-engine && python -m pytest tests/test_fill_processing_fees.py -v`
Expected: FAIL — `assert trade_record.pnl == pytest.approx(85.0)` (got 100.0 because fees not passed)

**Note:** The test may need adjustment depending on exact `FillProcessingService` constructor and `_process_single_fill` method signature. Check the actual code and adapt. The key assertion is that PnL should be 85, not 100.

### Step 3: Write the fix

In `services/strategy-engine/src/services/fill_processing.py`, change line 153-156 from:

```python
pnl = float(_realized_pnl(
    pos_before.avg_entry_price, fill.fill_price,
    close_qty, is_long,
))
```

to:

```python
pnl = float(_realized_pnl(
    pos_before.avg_entry_price, fill.fill_price,
    close_qty, is_long,
    fees=fill.fees,
))
```

### Step 4: Run test to verify it passes

Run: `cd services/strategy-engine && python -m pytest tests/test_fill_processing_fees.py -v`
Expected: 2 passed

### Step 5: Run full engine tests

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: All pass (existing + 2 new)

### Step 6: Commit

```bash
git add services/strategy-engine/src/services/fill_processing.py \
       services/strategy-engine/tests/test_fill_processing_fees.py
git commit -m "fix(brain): pass fill.fees to realized_pnl in fill processing

FillProcessingService._process_single_fill() was calling _realized_pnl()
without the fees parameter, so PerformanceTracker received gross PnL
instead of net PnL. position_manager.py already did this correctly.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 2: Wire ML record_outcome() for Prediction Tracking

**Files:**
- Modify: `services/strategy-engine/src/strategies/ml_signal.py:45-77` (add outcome eval)
- Test: `services/strategy-engine/tests/test_ml_outcome_tracking.py` (new)

**Context:** `ModelServer.record_outcome()` and `AccuracyTracker` are fully implemented with Redis DB 4 persistence (30-day TTL). DailyOrchestrator wires pre-market restore + post-market save. But `record_outcome()` is never called — no code evaluates prediction correctness. We wire it in `MLSignalStrategy.on_tick()` using tick-level deferred evaluation: compare current tick price with the prediction-time price to determine actual direction.

### Step 1: Write the failing test

```python
# services/strategy-engine/tests/test_ml_outcome_tracking.py
"""Test that ML predictions are evaluated for accuracy on subsequent ticks."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import numpy as np

from src.strategies.ml_signal import MLSignalStrategy
from src.models import NormalizedTick


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 100.0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        price=price,
        volume=1000,
        timestamp=1000,
        bid=price - 0.05,
        ask=price + 0.05,
        exchange="NSE",
    )


class TestMLOutcomeTracking:
    def setup_method(self):
        self.mock_ms = MagicMock()
        self.mock_ms.has_models = True
        self.mock_ms.predict = MagicMock(return_value={"xgboost": 0.7})
        self.mock_ms.record_outcome = MagicMock()

        self.strategy = MLSignalStrategy(model_server=self.mock_ms)
        self.strategy._indicator_state = {"rsi_14": 55.0, "atr_14": 2.0}
        self.strategy._feature_computer = MagicMock()
        self.strategy._feature_computer.compute = MagicMock(
            return_value=np.array([1.0, 2.0, 3.0]),
        )

    def test_no_outcome_on_first_tick(self) -> None:
        """First tick for a symbol should NOT call record_outcome (no prior prediction)."""
        self.strategy.on_tick(_make_tick(price=100.0))
        self.mock_ms.record_outcome.assert_not_called()

    def test_outcome_recorded_on_second_tick(self) -> None:
        """Second tick should evaluate the first prediction."""
        self.strategy.on_tick(_make_tick(price=100.0))
        self.strategy.on_tick(_make_tick(price=105.0))

        self.mock_ms.record_outcome.assert_called_once()
        call_args = self.mock_ms.record_outcome.call_args
        assert call_args[0][0] == "xgboost"          # model_type
        assert call_args[0][1] == pytest.approx(0.7)  # predicted (positive = buy)
        assert call_args[0][2] > 0                     # actual (price went UP)

    def test_correct_negative_prediction(self) -> None:
        """Negative prediction + price drop = correct."""
        self.mock_ms.predict = MagicMock(return_value={"xgboost": -0.6})
        self.strategy.on_tick(_make_tick(price=100.0))
        self.strategy.on_tick(_make_tick(price=95.0))

        call_args = self.mock_ms.record_outcome.call_args
        assert call_args[0][1] == pytest.approx(-0.6)  # predicted (sell)
        assert call_args[0][2] < 0                       # actual (price went DOWN)

    def test_different_symbols_independent(self) -> None:
        """Predictions for different symbols tracked independently."""
        self.strategy.on_tick(_make_tick(symbol="NSE:RELIANCE", price=100.0))
        self.strategy.on_tick(_make_tick(symbol="NSE:TCS", price=200.0))

        # Neither should trigger record_outcome (first tick for each symbol)
        self.mock_ms.record_outcome.assert_not_called()

        # Second tick for RELIANCE should trigger for RELIANCE only
        self.strategy.on_tick(_make_tick(symbol="NSE:RELIANCE", price=110.0))
        self.mock_ms.record_outcome.assert_called_once()

    def test_no_models_skips_tracking(self) -> None:
        """When no models are loaded, no tracking should happen."""
        self.mock_ms.has_models = False
        self.strategy.on_tick(_make_tick(price=100.0))
        self.strategy.on_tick(_make_tick(price=110.0))
        self.mock_ms.record_outcome.assert_not_called()
```

### Step 2: Run test to verify it fails

Run: `cd services/strategy-engine && python -m pytest tests/test_ml_outcome_tracking.py -v`
Expected: FAIL — `record_outcome` never called (no wiring exists)

### Step 3: Write the implementation

In `services/strategy-engine/src/strategies/ml_signal.py`, modify `MLSignalStrategy`:

Add a prediction buffer dict in `__init__`:

```python
    def __init__(self, model_server: ModelServer | None = None) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._feature_computer = FeatureComputer()
        self._model_server = model_server or ModelServer()
        self._signal_scorer = SignalScorer()
        self._confidence_threshold: float = 0.6
        self._last_predictions: dict[str, tuple[str, float, float]] = {}  # {symbol: (model_type, score, price)}
```

In `on_tick()`, add outcome evaluation after the model prediction (after line 60):

```python
    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if not self._model_server.has_models:
            return None

        # Use shared indicators from engine, else compute locally
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        # Compute feature vector
        features = self._feature_computer.compute(indicators, tick.price)
        if features is None:
            return None

        # Run ML inference
        model_scores = self._model_server.predict(features)
        if not model_scores:
            return None

        # Evaluate previous prediction for this symbol (deferred outcome)
        prev = self._last_predictions.get(tick.symbol)
        if prev is not None:
            model_type, predicted_score, prev_price = prev
            actual_direction = tick.price - prev_price
            self._model_server.record_outcome(model_type, predicted_score, actual_direction)

        # Store current prediction for next-tick evaluation
        for model_type, score in model_scores.items():
            self._last_predictions[tick.symbol] = (model_type, score, tick.price)

        # Score to signal
        signal_type, confidence = self._signal_scorer.score(model_scores)
        if signal_type == SignalType.HOLD:
            return None

        sid = self.config.strategy_id if self.config else ""
        return Signal(
            strategy_id=sid,
            symbol=tick.symbol,
            signal_type=signal_type,
            price=tick.price,
            confidence=confidence,
            metadata={"model_scores": model_scores},
        )
```

### Step 4: Run test to verify it passes

Run: `cd services/strategy-engine && python -m pytest tests/test_ml_outcome_tracking.py -v`
Expected: 5 passed

### Step 5: Run full engine tests

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: All pass (existing + 5 new)

### Step 6: Commit

```bash
git add services/strategy-engine/src/strategies/ml_signal.py \
       services/strategy-engine/tests/test_ml_outcome_tracking.py
git commit -m "feat(brain): wire ML prediction outcome tracking in MLSignalStrategy

record_outcome() was implemented but never called. Now MLSignalStrategy
evaluates predictions on the next tick: compares predicted direction
(model score sign) with actual price change. AccuracyTracker persists
to Redis DB 4 at post-market via DailyOrchestrator.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 3: Worker Docker Healthchecks

**Files:**
- Modify: `infrastructure/docker/docker-compose.yml:362-437` (add healthcheck blocks)

**Context:** `rider` and `guru` rely on Dockerfile `HEALTHCHECK` (`celery inspect ping`) but docker-compose command override can break inheritance. `scribe` and `sentinel` already have explicit healthchecks in docker-compose.yml. All 4 workers expose `/health` on their metrics port (9100 for rider/guru, 9101/9102 for scribe/sentinel). Use HTTP healthcheck for consistency across all workers.

### Step 1: Add healthcheck for rider

In `infrastructure/docker/docker-compose.yml`, after line 400 (`memory: 2G`), before the guru section, add:

```yaml
    healthcheck:
      test: ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:9100/health')\""]
      interval: 30s
      timeout: 10s
      retries: 3
```

### Step 2: Add healthcheck for guru

After line 437 (`memory: 4G`), before the scribe section, add:

```yaml
    healthcheck:
      test: ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:9100/health')\""]
      interval: 30s
      timeout: 10s
      retries: 3
```

### Step 3: Verify syntax

Run: `cd infrastructure/docker && docker compose config --quiet`
Expected: No errors

### Step 4: Rebuild and verify

Run: `docker compose -f infrastructure/docker/docker-compose.yml up -d rider guru`
Wait 60s for healthcheck to run.
Run: `docker inspect --format='{{.State.Health.Status}}' chetak-rider chetak-guru`
Expected: Both `healthy`

### Step 5: Commit

```bash
git add infrastructure/docker/docker-compose.yml
git commit -m "fix(docker): add explicit healthchecks for rider and guru workers

Both containers relied on Dockerfile HEALTHCHECK inheritance, which
can break when docker-compose overrides CMD. Now uses HTTP /health
on port 9100 (already exposed by metrics_server.py), matching the
pattern used by scribe/sentinel.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 4: Forge Kafka Startup Timing

**Files:**
- Modify: `services/backend/src/main.py:335-354` (increase retries + initial delay)
- Test: `services/backend/tests/test_kafka_startup.py` (new)

**Context:** Forge retries Kafka connection 3 times with 2s+4s backoff (6s total). On `docker restart`, herald needs more time — the 3-attempt window consistently fails. Once failed, event sourcing stays disabled until the next full container restart. Fix: increase retries to 5 and add a 3s initial delay.

### Step 1: Write the failing test

```python
# services/backend/tests/test_kafka_startup.py
"""Test Kafka startup retry configuration."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_kafka_retries_five_times() -> None:
    """Kafka connection should retry 5 times before giving up."""
    attempts = []

    class FailingKafkaManager:
        def __init__(self, **kwargs):
            pass
        async def start(self):
            attempts.append(1)
            raise ConnectionError("Kafka not ready")

    with patch("src.main.KafkaProducerManager", FailingKafkaManager):
        # Import the constant / read the retry config from main
        # We test the retry count indirectly via the loop
        from src.main import _kafka_connect

        result = await _kafka_connect("herald:9092")
        assert result is None  # Failed to connect
        assert len(attempts) == 5  # Retried 5 times


@pytest.mark.asyncio
async def test_kafka_succeeds_on_third_attempt() -> None:
    """Kafka should succeed if available after a few failures."""
    attempts = []

    class EventuallyWorksKafkaManager:
        def __init__(self, **kwargs):
            pass
        async def start(self):
            attempts.append(1)
            if len(attempts) < 3:
                raise ConnectionError("Not yet")
        async def stop(self):
            pass

    mock_ep = AsyncMock()
    mock_ep.start = AsyncMock()

    with patch("src.main.KafkaProducerManager", EventuallyWorksKafkaManager), \
         patch("src.main.EventPublisher", return_value=mock_ep):
        from src.main import _kafka_connect

        kafka_mgr, event_pub = await _kafka_connect("herald:9092")
        assert kafka_mgr is not None
        assert len(attempts) == 3  # Failed twice, succeeded third
```

### Step 2: Run test to verify it fails

Run: `cd services/backend && python -m pytest tests/test_kafka_startup.py -v`
Expected: FAIL — `ImportError: cannot import name '_kafka_connect' from 'src.main'`

### Step 3: Write the implementation

**3a. Extract Kafka connect to a testable function** in `services/backend/src/main.py`, add before the `lifespan` function:

```python
async def _kafka_connect(
    bootstrap_servers: str,
    max_retries: int = 5,
    initial_delay: float = 3.0,
) -> tuple | None:
    """Connect to Kafka with retries. Returns (manager, publisher) or None.

    Waits ``initial_delay`` seconds before first attempt (gives herald
    time to stabilize after docker restart). Retries with exponential
    backoff: 2s, 4s, 6s, 8s.
    """
    await asyncio.sleep(initial_delay)
    for attempt in range(1, max_retries + 1):
        try:
            manager = KafkaProducerManager(bootstrap_servers=bootstrap_servers)
            await manager.start()
            publisher = EventPublisher(kafka_manager=manager)
            await publisher.start()
            return manager, publisher
        except Exception:
            if attempt < max_retries:
                delay = attempt * 2
                logger.warning(
                    "Kafka connect attempt %d/%d failed, retrying in %ds...",
                    attempt, max_retries, delay,
                )
                await asyncio.sleep(delay)
            else:
                logger.error(
                    "Kafka unavailable after %d attempts -- event sourcing DISABLED",
                    max_retries,
                )
    return None
```

**3b. Replace the inline loop** in the `lifespan` function (lines 334-361). Replace the entire `if config.event_publishing_enabled:` block with:

```python
    if config.event_publishing_enabled:
        result = await _kafka_connect(config.kafka_bootstrap_servers)
        if result is not None:
            kafka_manager, event_publisher = result
            fill_tracker.configure(event_publisher=event_publisher, redis_client=oms_redis)
            order_lifecycle.configure(event_publisher=event_publisher, redis_client=oms_redis)
            logger.info("Event sourcing enabled (Kafka: %s)", config.kafka_bootstrap_servers)
        else:
            kafka_manager = None
            event_publisher = None
```

### Step 4: Run test to verify it passes

Run: `cd services/backend && python -m pytest tests/test_kafka_startup.py -v`
Expected: 2 passed

### Step 5: Run full backend tests

Run: `cd services/backend && python -m pytest tests/ -v`
Expected: All pass (existing + 2 new)

### Step 6: Commit

```bash
git add services/backend/src/main.py \
       services/backend/tests/test_kafka_startup.py
git commit -m "fix(forge): increase Kafka startup retries and add initial delay

Kafka connection now retries 5 times (up from 3) with a 3-second
initial delay, giving herald time to stabilize after docker restart.
Extracted _kafka_connect() for testability.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Final Verification

### Step 1: Lint all modified services

Run: `ruff check --config pyproject.toml services/backend/src services/strategy-engine/src`
Expected: 0 errors

### Step 2: Run all tests

```bash
cd services/backend && python -m pytest tests/ -v
# Expected: existing + 4 new

cd services/strategy-engine && python -m pytest tests/ -v
# Expected: existing + 7 new
```

### Step 3: Full CI

Run: `bash scripts/ci-local.sh`
Expected: All green

### Step 4: Docker verification

Run: `bash scripts/docker-verify.sh --skip-build`
Expected: All 7 stages pass, no "no healthcheck" warnings for rider/guru

---

## Summary

| Task | What | Files | New Tests |
|------|------|-------|-----------|
| 1 | Fix PnL fee passthrough | 1 | 2 |
| 2 | Wire ML record_outcome() | 1 | 5 |
| 3 | Worker Docker healthchecks | 1 | 0 |
| 4 | Forge Kafka startup timing | 1 | 2 |
| **Total** | | **4** | **9** |
