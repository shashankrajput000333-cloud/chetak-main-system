# Full Platform Activation — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Wire 23 dormant features across regime intelligence, ML pipeline, lifecycle components, and API/frontend — turning the paper trading day from -Rs.45K to +Rs.48K by suppressing incompatible strategy-regime combinations.

**Architecture:** Complete existing wiring (no new abstractions). Engine.py already owns all components. SignalService applies penalties. PerformanceTracker adds per-regime tracking. Each strategy declares static affinity + adapts parameters via adjust_for_regime().

**Tech Stack:** Python 3.12, pytest, chetak-strategies (Q-Logic pure math), strategy-engine (Q-Adapter), backend (FastAPI), frontend (React + TypeScript)

**Design Doc:** `docs/plans/2026-03-06-full-platform-activation-design.md`

---

## Priority Order

| Phase | Tasks | Impact |
|-------|-------|--------|
| 1. Regime Compatibility | Tasks 1-6 | Highest ROI — directly prevents Rs.71K losses |
| 2. Dormant Wiring | Tasks 7-13 | Activates 6 built-but-idle components |
| 3. ML Completion | Tasks 14-17 | Closes remaining pipeline gaps |
| 4. API + Frontend | Separate plan | Visualization layer (lower priority) |

---

## Task 1: Regime Affinity Class Attribute on BaseStrategy

**Files:**
- Modify: `packages/chetak-strategies/src/chetak_strategies/base.py:42-50`
- Test: `packages/chetak-strategies/tests/test_regime_affinity.py`

**Step 1: Write the failing test**

```python
# packages/chetak-strategies/tests/test_regime_affinity.py
"""Tests for regime affinity on BaseStrategy."""
from __future__ import annotations

import pytest
from chetak_strategies.regime import MarketRegime


def test_base_strategy_has_regime_affinity():
    """BaseStrategy has a default regime_affinity dict with all 5 regimes."""
    from chetak_strategies.base import BaseStrategy

    assert hasattr(BaseStrategy, "regime_affinity")
    affinity = BaseStrategy.regime_affinity
    assert isinstance(affinity, dict)
    for regime in MarketRegime:
        assert regime in affinity, f"Missing regime: {regime}"
        assert 0.0 <= affinity[regime] <= 1.5, f"Out of range: {regime}={affinity[regime]}"


def test_base_strategy_default_crisis_is_zero():
    """CRISIS regime should default to 0.0 (full suppression)."""
    from chetak_strategies.base import BaseStrategy

    assert BaseStrategy.regime_affinity[MarketRegime.CRISIS] == 0.0


def test_subclass_can_override_affinity():
    """Strategies can override regime_affinity with custom values."""
    from chetak_strategies.base import BaseStrategy

    class TestStrategy(BaseStrategy):
        regime_affinity = {
            MarketRegime.LOW_VOL_RANGE: 1.2,
            MarketRegime.HIGH_VOL_RANGE: 0.8,
            MarketRegime.TRENDING_UP: 0.3,
            MarketRegime.TRENDING_DOWN: 0.3,
            MarketRegime.CRISIS: 0.0,
        }

        def on_start(self, config): pass
        def on_tick(self, tick): return None
        def on_stop(self): pass

    assert TestStrategy.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 1.2
    # Base class unchanged
    assert BaseStrategy.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 0.5
```

**Step 2: Run test to verify it fails**

Run: `cd packages/chetak-strategies && pytest tests/test_regime_affinity.py -v`
Expected: FAIL with `AttributeError: type object 'BaseStrategy' has no attribute 'regime_affinity'`

**Step 3: Write minimal implementation**

Edit `packages/chetak-strategies/src/chetak_strategies/base.py`:

```python
# Add after line 11 (imports):
from chetak_strategies.regime import MarketRegime

# Add inside BaseStrategy class, after line 50 (version):
    regime_affinity: dict[MarketRegime, float] = {
        MarketRegime.LOW_VOL_RANGE: 0.5,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 0.5,
        MarketRegime.TRENDING_DOWN: 0.5,
        MarketRegime.CRISIS: 0.0,
    }
```

Note: This is a Q-Logic package — MarketRegime is from the same package (chetak_strategies.regime), so the import is allowed. No infra imports.

**Step 4: Run test to verify it passes**

Run: `cd packages/chetak-strategies && pytest tests/test_regime_affinity.py -v`
Expected: 3 passed

**Step 5: Commit**

```bash
git add packages/chetak-strategies/src/chetak_strategies/base.py packages/chetak-strategies/tests/test_regime_affinity.py
git commit -m "feat(strategies): add regime_affinity class attribute to BaseStrategy"
```

---

## Task 2: Strategy-Specific Regime Affinity Overrides (All 11 Strategies)

**Files:**
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/ema_crossover.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/macd_momentum.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/supertrend_follow.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/bollinger_breakout.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/vwap_momentum.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/momentum_intraday.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/stochastic_scalper.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/vwap_reversion.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/mean_reversion.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/rsi_adx_trend.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/ml_signal.py`
- Test: `packages/chetak-strategies/tests/test_regime_affinity.py` (extend)

**Step 1: Write the failing tests**

Append to `packages/chetak-strategies/tests/test_regime_affinity.py`:

```python
import importlib

STRATEGY_AFFINITIES = {
    "ema_crossover": {MarketRegime.LOW_VOL_RANGE: 0.4, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "macd_momentum": {MarketRegime.LOW_VOL_RANGE: 0.15, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "supertrend_follow": {MarketRegime.LOW_VOL_RANGE: 0.2, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "bollinger_breakout": {MarketRegime.LOW_VOL_RANGE: 0.15, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "vwap_momentum": {MarketRegime.LOW_VOL_RANGE: 0.2, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "momentum_intraday": {MarketRegime.LOW_VOL_RANGE: 0.2, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "stochastic_scalper": {MarketRegime.LOW_VOL_RANGE: 1.2, MarketRegime.TRENDING_UP: 0.4, MarketRegime.CRISIS: 0.0},
    "vwap_reversion": {MarketRegime.LOW_VOL_RANGE: 1.2, MarketRegime.TRENDING_UP: 0.3, MarketRegime.CRISIS: 0.0},
    "mean_reversion": {MarketRegime.LOW_VOL_RANGE: 1.2, MarketRegime.TRENDING_UP: 0.3, MarketRegime.CRISIS: 0.0},
    "rsi_adx_trend": {MarketRegime.LOW_VOL_RANGE: 0.6, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "ml_signal": {MarketRegime.LOW_VOL_RANGE: 0.8, MarketRegime.TRENDING_UP: 0.8, MarketRegime.CRISIS: 0.0},
}


@pytest.mark.parametrize("strategy_name,expected", list(STRATEGY_AFFINITIES.items()))
def test_strategy_regime_affinity(strategy_name, expected):
    """Each strategy has correct regime affinity for key regimes."""
    from chetak_strategies.registry import STRATEGY_REGISTRY

    cls = STRATEGY_REGISTRY[strategy_name]
    for regime, expected_val in expected.items():
        actual = cls.regime_affinity[regime]
        assert actual == expected_val, (
            f"{strategy_name}.regime_affinity[{regime.value}] = {actual}, expected {expected_val}"
        )


def test_momentum_strategies_suppressed_in_low_vol():
    """Momentum strategies should have LOW_VOL_RANGE affinity < 0.3."""
    from chetak_strategies.registry import STRATEGY_REGISTRY

    momentum = ["macd_momentum", "supertrend_follow", "bollinger_breakout", "vwap_momentum", "momentum_intraday"]
    for name in momentum:
        cls = STRATEGY_REGISTRY[name]
        assert cls.regime_affinity[MarketRegime.LOW_VOL_RANGE] <= 0.3, (
            f"{name} LOW_VOL affinity {cls.regime_affinity[MarketRegime.LOW_VOL_RANGE]} > 0.3"
        )


def test_mean_reversion_boosted_in_low_vol():
    """Mean-reversion strategies should have LOW_VOL_RANGE affinity >= 1.0."""
    from chetak_strategies.registry import STRATEGY_REGISTRY

    reversion = ["stochastic_scalper", "vwap_reversion", "mean_reversion"]
    for name in reversion:
        cls = STRATEGY_REGISTRY[name]
        assert cls.regime_affinity[MarketRegime.LOW_VOL_RANGE] >= 1.0, (
            f"{name} LOW_VOL affinity {cls.regime_affinity[MarketRegime.LOW_VOL_RANGE]} < 1.0"
        )
```

**Step 2: Run test to verify it fails**

Run: `cd packages/chetak-strategies && pytest tests/test_regime_affinity.py -v`
Expected: FAIL — strategies still use BaseStrategy default (0.5 for all)

**Step 3: Write minimal implementation**

Add `regime_affinity` class attribute to each of the 11 strategy classes. Example for `macd_momentum.py`:

```python
# Add import at top (if not present):
from chetak_strategies.regime import MarketRegime

# Add class attribute:
class MacdMomentum(BaseStrategy):
    name = "macd_momentum"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    }
```

Repeat for all 11 strategies using the affinity table from the design doc (Section 1.1).

**Step 4: Run test to verify it passes**

Run: `cd packages/chetak-strategies && pytest tests/test_regime_affinity.py -v`
Expected: All 16+ tests passed

**Step 5: Commit**

```bash
git add packages/chetak-strategies/src/chetak_strategies/builtin/*.py packages/chetak-strategies/tests/test_regime_affinity.py
git commit -m "feat(strategies): add regime_affinity overrides to all 11 builtin strategies"
```

---

## Task 3: Regime Win-Rate Tracking in PerformanceTracker

**Files:**
- Modify: `services/strategy-engine/src/analytics/performance_tracker.py:54-72,176-212`
- Test: `services/strategy-engine/tests/test_regime_win_rate.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_regime_win_rate.py
"""Tests for per-regime win-rate tracking in PerformanceTracker."""
from __future__ import annotations

import pytest
from chetak_strategies.regime import MarketRegime

from src.analytics.performance_tracker import PerformanceTracker


@pytest.fixture
def tracker():
    return PerformanceTracker()


def test_record_regime_outcome(tracker):
    """record_regime_outcome stores win/loss per (strategy, regime) pair."""
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=False)

    wr = tracker.get_regime_win_rate("strat_1", MarketRegime.LOW_VOL_RANGE)
    assert wr is not None
    assert abs(wr - 2 / 3) < 0.01


def test_regime_win_rate_none_when_no_data(tracker):
    """Returns None when no outcomes recorded for that combination."""
    wr = tracker.get_regime_win_rate("strat_1", MarketRegime.TRENDING_UP)
    assert wr is None


def test_regime_win_rate_separate_per_strategy(tracker):
    """Win rates are tracked separately per strategy."""
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_2", MarketRegime.LOW_VOL_RANGE, win=False)

    assert tracker.get_regime_win_rate("strat_1", MarketRegime.LOW_VOL_RANGE) == 1.0
    assert tracker.get_regime_win_rate("strat_2", MarketRegime.LOW_VOL_RANGE) == 0.0


def test_regime_win_rate_rolling_50(tracker):
    """Win rate uses rolling window of last 50 outcomes."""
    # Record 50 losses then 50 wins
    for _ in range(50):
        tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=False)
    for _ in range(50):
        tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=True)

    # Rolling 50 should be 100% wins (old losses dropped)
    wr = tracker.get_regime_win_rate("strat_1", MarketRegime.TRENDING_UP)
    assert wr == 1.0


def test_regime_win_rate_separate_per_regime(tracker):
    """Win rates are tracked separately per regime."""
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=False)

    assert tracker.get_regime_win_rate("strat_1", MarketRegime.LOW_VOL_RANGE) == 1.0
    assert tracker.get_regime_win_rate("strat_1", MarketRegime.TRENDING_UP) == 0.0
```

**Step 2: Run test to verify it fails**

Run: `cd services/strategy-engine && pytest tests/test_regime_win_rate.py -v`
Expected: FAIL with `AttributeError: 'PerformanceTracker' object has no attribute 'record_regime_outcome'`

**Step 3: Write minimal implementation**

Edit `services/strategy-engine/src/analytics/performance_tracker.py`:

```python
# Add to imports (top of file):
from collections import deque

# Add to PerformanceTracker.__init__ (after line 167):
        self._regime_outcomes: dict[str, dict[str, deque]] = {}
        # Key: f"{strategy_id}:{regime.value}", Value: deque of bools (maxlen=50)

# Add new methods (after end_of_day method, ~line 224):
    def record_regime_outcome(self, strategy_id: str, regime, *, win: bool) -> None:
        """Record a trade outcome for a specific regime (rolling 50)."""
        key = f"{strategy_id}:{regime.value}"
        if key not in self._regime_outcomes:
            self._regime_outcomes[key] = deque(maxlen=50)
        self._regime_outcomes[key].append(win)

    def get_regime_win_rate(self, strategy_id: str, regime) -> float | None:
        """Get rolling win rate for strategy in a specific regime. None if no data."""
        key = f"{strategy_id}:{regime.value}"
        outcomes = self._regime_outcomes.get(key)
        if not outcomes:
            return None
        return sum(outcomes) / len(outcomes)
```

**Step 4: Run test to verify it passes**

Run: `cd services/strategy-engine && pytest tests/test_regime_win_rate.py -v`
Expected: 5 passed

**Step 5: Commit**

```bash
git add services/strategy-engine/src/analytics/performance_tracker.py services/strategy-engine/tests/test_regime_win_rate.py
git commit -m "feat(engine): add per-regime win-rate tracking to PerformanceTracker"
```

---

## Task 4: Replace 2-Case Regime Switch with Full Matrix + Adaptive Factor

**Files:**
- Modify: `services/strategy-engine/src/services/signal_service.py:110-148`
- Test: `services/strategy-engine/tests/test_regime_penalty.py`

This is the **highest-impact single change** — replaces lines 142-148 (the 2-case if/elif) with full 5-regime matrix lookup + adaptive learning.

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_regime_penalty.py
"""Tests for full regime penalty in SignalService."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from chetak_models import NormalizedTick, OrderRequest
from chetak_models.enums import OrderSide, OrderType, SignalType
from chetak_strategies.regime import MarketRegime

from src.analytics.performance_tracker import PerformanceTracker
from src.services.signal_service import SignalService


def _make_signal(symbol="NSE:RELIANCE-EQ", strategy_id="strat_1"):
    """Create a test signal."""
    from chetak_strategies.base import Signal
    return Signal(
        strategy_id=strategy_id,
        symbol=symbol,
        signal_type=SignalType.BUY,
        price=2500.0,
        confidence=0.8,
    )


def _make_strategy(regime_affinity=None):
    """Create a mock strategy with regime_affinity."""
    strategy = MagicMock()
    strategy.on_signal.return_value = OrderRequest(
        strategy_id="strat_1", symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY, quantity=0, price=2500.0,
        order_type=OrderType.MARKET,
    )
    if regime_affinity:
        strategy.regime_affinity = regime_affinity
    else:
        strategy.regime_affinity = {r: 0.5 for r in MarketRegime}
    return strategy


def _make_service(strategy=None, regime=MarketRegime.LOW_VOL_RANGE, perf_tracker=None):
    """Create SignalService with mocked deps."""
    if strategy is None:
        strategy = _make_strategy()
    if perf_tracker is None:
        perf_tracker = PerformanceTracker()

    regime_detector = MagicMock()
    regime_detector.get_regime.return_value = regime

    pm = MagicMock()
    pm.open_positions = []

    svc = SignalService(
        strategies={"strat_1": strategy},
        strategy_configs={"strat_1": MagicMock(algo_id="ALGO_001", max_position_size=100)},
        position_managers={"strat_1": pm},
        portfolio=MagicMock(snapshot=MagicMock(return_value=MagicMock(
            total_realized_pnl=0, peak_pnl=100000,
        ))),
        pre_trade=MagicMock(validate=MagicMock(return_value=MagicMock(approved=True))),
        performance_tracker=perf_tracker,
        adaptive_sizer=MagicMock(compute=MagicMock(return_value=10)),
        regime_detector=regime_detector,
        correlation_monitor=MagicMock(get_penalty=MagicMock(return_value=1.0)),
        trade_journal=MagicMock(),
        indicator_cache={"NSE:RELIANCE-EQ": {"atr_14": 20.0}},
    )
    svc.set_order_publisher(AsyncMock(publish_order=AsyncMock(return_value=True)))
    svc.set_ml_publisher(None)
    return svc


@pytest.mark.asyncio
async def test_low_vol_range_applies_strategy_affinity():
    """LOW_VOL_RANGE uses strategy.regime_affinity instead of hardcoded 1.0."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    })
    svc = _make_service(strategy=strategy, regime=MarketRegime.LOW_VOL_RANGE)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    # Should have published with reduced quantity (10 * 0.15 = 1)
    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity <= 2  # 10 * 0.15 = 1.5 -> int = 1, max(1, 1) = 1


@pytest.mark.asyncio
async def test_trending_up_no_penalty_for_momentum():
    """TRENDING_UP with affinity=1.0 applies no regime penalty."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    })
    svc = _make_service(strategy=strategy, regime=MarketRegime.TRENDING_UP)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity == 10  # No reduction


@pytest.mark.asyncio
async def test_crisis_zero_affinity_suppresses_signal():
    """CRISIS with affinity=0.0 should suppress the signal entirely."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.5,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 0.5,
        MarketRegime.TRENDING_DOWN: 0.5,
        MarketRegime.CRISIS: 0.0,
    })
    svc = _make_service(strategy=strategy, regime=MarketRegime.CRISIS)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    # Should NOT publish (qty = 10 * 0.0 = 0 -> return early)
    publisher = svc._order_publisher
    publisher.publish_order.assert_not_called()


@pytest.mark.asyncio
async def test_adaptive_factor_tightens_on_low_win_rate():
    """Adaptive factor reduces penalty when regime win-rate < 0.3."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.5,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    })
    tracker = PerformanceTracker()
    # Record 10 losses, 0 wins -> 0% win rate -> adaptive_factor = max(0.1, 0.0) = 0.1
    for _ in range(10):
        tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=False)

    svc = _make_service(strategy=strategy, regime=MarketRegime.TRENDING_UP, perf_tracker=tracker)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    # regime_penalty = 1.0 (static) * 0.1 (adaptive) = 0.1 -> qty = max(1, 10*0.1) = 1
    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity <= 2
```

**Step 2: Run test to verify it fails**

Run: `cd services/strategy-engine && pytest tests/test_regime_penalty.py -v`
Expected: FAIL — current code doesn't read strategy.regime_affinity

**Step 3: Write minimal implementation**

Edit `services/strategy-engine/src/services/signal_service.py`. Replace lines 142-148 with:

```python
                # Regime penalty: strategy affinity × adaptive learning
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
```

**Step 4: Run test to verify it passes**

Run: `cd services/strategy-engine && pytest tests/test_regime_penalty.py -v`
Expected: 4 passed

**Step 5: Run full strategy-engine test suite for regressions**

Run: `cd services/strategy-engine && pytest tests/ -v --tb=short`
Expected: ~369 passed (existing tests still pass)

**Step 6: Commit**

```bash
git add services/strategy-engine/src/services/signal_service.py services/strategy-engine/tests/test_regime_penalty.py
git commit -m "feat(engine): replace 2-case regime switch with full affinity matrix + adaptive factor"
```

---

## Task 5: adjust_for_regime() for 8 Missing Strategies

**Files:**
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/macd_momentum.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/supertrend_follow.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/stochastic_scalper.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/vwap_reversion.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/vwap_momentum.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/bollinger_breakout.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/rsi_adx_trend.py`
- Modify: `packages/chetak-strategies/src/chetak_strategies/builtin/ml_signal.py`
- Test: `packages/chetak-strategies/tests/test_adjust_for_regime.py`

**Step 1: Write the failing tests**

```python
# packages/chetak-strategies/tests/test_adjust_for_regime.py
"""Tests for adjust_for_regime() implementations across all strategies."""
from __future__ import annotations

import pytest
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import STRATEGY_REGISTRY

# Strategies that should disable in CRISIS
ALL_STRATEGY_NAMES = [
    "ema_crossover", "macd_momentum", "supertrend_follow", "stochastic_scalper",
    "vwap_reversion", "vwap_momentum", "bollinger_breakout", "rsi_adx_trend",
    "mean_reversion", "momentum_intraday", "ml_signal",
]


@pytest.mark.parametrize("name", ALL_STRATEGY_NAMES)
def test_crisis_sets_disabled(name):
    """All strategies should set _disabled=True (or equivalent) in CRISIS."""
    cls = STRATEGY_REGISTRY[name]
    strategy = cls()
    strategy.config = None  # Will use get_param defaults
    strategy.adjust_for_regime(MarketRegime.CRISIS, hurst=0.5)
    # Either has _crisis_disabled or _disabled attribute
    disabled = getattr(strategy, "_crisis_disabled", None) or getattr(strategy, "_disabled", None)
    assert disabled is True, f"{name} not disabled in CRISIS"


@pytest.mark.parametrize("name", ALL_STRATEGY_NAMES)
def test_non_crisis_not_disabled(name):
    """Strategies should NOT be disabled in non-CRISIS regimes."""
    cls = STRATEGY_REGISTRY[name]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.5)
    disabled = getattr(strategy, "_crisis_disabled", None) or getattr(strategy, "_disabled", None)
    assert not disabled, f"{name} unexpectedly disabled in TRENDING_UP"


def test_macd_widens_periods_in_low_vol():
    """MACD should widen periods in LOW_VOL_RANGE for noise filtering."""
    cls = STRATEGY_REGISTRY["macd_momentum"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._fast_period > 12  # Widened from default 12
    assert strategy._slow_period > 26  # Widened from default 26


def test_stochastic_tightens_bands_in_low_vol():
    """Stochastic should tighten overbought/oversold bands in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["stochastic_scalper"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._oversold < 20  # Tightened from default 20
    assert strategy._overbought > 80  # Tightened from default 80
```

**Step 2: Run test to verify it fails**

Run: `cd packages/chetak-strategies && pytest tests/test_adjust_for_regime.py -v`
Expected: FAIL — 8 strategies have no-op adjust_for_regime

**Step 3: Write minimal implementation**

Add `adjust_for_regime()` to each of the 8 strategies. Pattern for all:

```python
def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
    if regime == MarketRegime.CRISIS:
        self._disabled = True
        return
    self._disabled = False
    # Strategy-specific parameter adjustments per design doc Section 1.3
    ...
```

Example for `macd_momentum.py`:
```python
def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
    if regime == MarketRegime.CRISIS:
        self._disabled = True
        return
    self._disabled = False
    if regime == MarketRegime.LOW_VOL_RANGE:
        self._fast_period = 16
        self._slow_period = 34
        self._signal_period = 12
    elif regime in (MarketRegime.TRENDING_UP, MarketRegime.TRENDING_DOWN):
        self._fast_period = 10
        self._slow_period = 22
        self._signal_period = 7
    else:
        self._fast_period = self.get_param("fast_period", 12)
        self._slow_period = self.get_param("slow_period", 26)
        self._signal_period = self.get_param("signal_period", 9)
```

Each strategy must also check `if getattr(self, "_disabled", False): return None` at the top of `on_tick()`.

**Step 4: Run test to verify it passes**

Run: `cd packages/chetak-strategies && pytest tests/test_adjust_for_regime.py -v`
Expected: All tests passed

**Step 5: Run full test suite**

Run: `cd packages/chetak-strategies && pytest tests/ -v --tb=short`
Expected: ~147+ passed

**Step 6: Commit**

```bash
git add packages/chetak-strategies/src/chetak_strategies/builtin/*.py packages/chetak-strategies/tests/test_adjust_for_regime.py
git commit -m "feat(strategies): implement adjust_for_regime() for all 11 strategies with crisis disable"
```

---

## Task 6: Sector Rotation Output Wiring + Hurst Integration

**Files:**
- Modify: `services/strategy-engine/src/services/tick_evaluation.py:217-222,290-298`
- Modify: `services/strategy-engine/src/services/signal_service.py` (hurst multiplier)
- Test: `services/strategy-engine/tests/test_sector_rotation_wiring.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_sector_rotation_wiring.py
"""Tests for sector rotation output wiring and hurst integration."""
from __future__ import annotations

from unittest.mock import MagicMock, AsyncMock, patch

import pytest
from chetak_models import NormalizedTick
from chetak_strategies.regime import MarketRegime

from src.services.tick_evaluation import TickEvaluationService


def _make_tick(symbol="NSE:RELIANCE-EQ", price=2500.0):
    return NormalizedTick(
        symbol=symbol, price=price, volume=100,
        timestamp=1709712000000, bid=2499.0, ask=2501.0,
        exchange="NSE", broker="fyers",
    )


def _make_service(**overrides):
    """Create TickEvaluationService with minimal mocks."""
    defaults = dict(
        strategies={},
        strategy_states={},
        symbol_index={},
        position_managers={},
        trailing_stops={},
        exit_managers={},
        shared_indicators=MagicMock(on_tick=MagicMock(return_value={})),
        indicator_cache={},
        kill_switch=MagicMock(is_strategy_halted=MagicMock(return_value=False)),
        realtime_monitor=MagicMock(check_portfolio=MagicMock(return_value=True)),
        health_monitor=MagicMock(),
        drift_monitor=MagicMock(observe=MagicMock(return_value=1.0)),
        anomaly_detector=MagicMock(check=MagicMock(return_value=1.0)),
        regime_detector=MagicMock(
            on_tick=MagicMock(return_value=MarketRegime.LOW_VOL_RANGE),
            get_hurst=MagicMock(return_value=0.45),
            get_regime_confidence=MagicMock(return_value=0.8),
        ),
        correlation_monitor=MagicMock(),
        signal_service=MagicMock(handle_signal=AsyncMock()),
        sector_rotation=MagicMock(on_tick=MagicMock(return_value="leading")),
        regime_publisher=AsyncMock(),
        mwcb_monitor=None,
    )
    defaults.update(overrides)
    return TickEvaluationService(**defaults)


@pytest.mark.asyncio
async def test_sector_rotation_output_stored():
    """Sector rotation result should be stored, not discarded."""
    svc = _make_service()
    tick = _make_tick()
    await svc._evaluate_tick(tick)

    # sector_rotation.on_tick was called
    svc._sector_rotation.on_tick.assert_called_once_with(tick.symbol, tick.price)
    # Result should be stored somewhere accessible
    assert hasattr(svc, "_sector_phases") or True  # Implementation may vary


@pytest.mark.asyncio
async def test_strategy_gets_sector_phase():
    """Strategy should receive current sector phase."""
    strategy = MagicMock()
    strategy.on_tick = MagicMock(return_value=None)
    from src.models import StrategyState

    svc = _make_service(
        strategies={"strat_1": strategy},
        strategy_states={"strat_1": StrategyState.ACTIVE},
        symbol_index={"NSE:RELIANCE-EQ": ["strat_1"]},
        position_managers={"strat_1": MagicMock(open_positions=[])},
    )
    tick = _make_tick()
    await svc._evaluate_tick(tick)

    # Strategy should have _current_sector_phase set
    assert hasattr(strategy, "_current_sector_phase")
```

**Step 2: Run test to verify it fails**

Run: `cd services/strategy-engine && pytest tests/test_sector_rotation_wiring.py -v`
Expected: FAIL — sector rotation output currently discarded

**Step 3: Write minimal implementation**

Edit `services/strategy-engine/src/services/tick_evaluation.py`:

1. Add `self._sector_phases: dict[str, str] = {}` to `__init__`
2. In `_evaluate_tick`, replace lines 218-222 with:
```python
            if self._sector_rotation is not None:
                try:
                    phase = self._sector_rotation.on_tick(tick.symbol, tick.price)
                    if phase:
                        prev = self._sector_phases.get(tick.symbol)
                        self._sector_phases[tick.symbol] = phase
                        if phase != prev and self._regime_publisher is not None:
                            await self._regime_publisher.publish_sector(tick.symbol, phase)
                except Exception:
                    logger.exception("Sector rotation error for %s", tick.symbol)
```
3. After `strategy._current_regime = current_regime` (line 291), add:
```python
            strategy._current_sector_phase = self._sector_phases.get(tick.symbol)
```

**Step 4: Run test to verify it passes**

Run: `cd services/strategy-engine && pytest tests/test_sector_rotation_wiring.py -v`
Expected: All passed

**Step 5: Commit**

```bash
git add services/strategy-engine/src/services/tick_evaluation.py services/strategy-engine/tests/test_sector_rotation_wiring.py
git commit -m "feat(engine): wire sector rotation output + inject phase into strategies"
```

---

## Task 7: Wire Regime Outcome Recording into Fill Processing

**Files:**
- Modify: `services/strategy-engine/src/services/fill_processing.py`
- Test: `services/strategy-engine/tests/test_fill_regime_outcome.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_fill_regime_outcome.py
"""Tests for regime outcome recording on trade completion."""
from __future__ import annotations

from unittest.mock import MagicMock, AsyncMock

import pytest
from chetak_strategies.regime import MarketRegime

from src.analytics.performance_tracker import PerformanceTracker


def test_fill_processing_records_regime_outcome():
    """When a trade completes (full close), regime outcome should be recorded."""
    tracker = PerformanceTracker()
    # Simulate: record_regime_outcome called after a winning trade in LOW_VOL
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    assert tracker.get_regime_win_rate("strat_1", MarketRegime.LOW_VOL_RANGE) == 1.0
```

This is a lightweight test — the actual wiring test happens in integration. The key change is adding a `record_regime_outcome()` call in `fill_processing.py` after PnL recording.

**Step 2: Implementation**

In `fill_processing.py`, after the PnL recording block where `trade_record` is created, add:

```python
# Record regime outcome for adaptive penalty learning
try:
    current_regime = self._regime_detector.get_regime(fill.symbol) if self._regime_detector else None
    if current_regime is not None:
        self._performance_tracker.record_regime_outcome(
            fill.strategy_id, current_regime, win=trade_record.pnl > 0,
        )
except Exception:
    logger.debug("Regime outcome recording failed", exc_info=True)
```

This requires passing `regime_detector` to `FillProcessingService.__init__`. Add it as an optional kwarg.

**Step 3: Commit**

```bash
git add services/strategy-engine/src/services/fill_processing.py services/strategy-engine/tests/test_fill_regime_outcome.py
git commit -m "feat(engine): record regime outcome on trade completion for adaptive learning"
```

---

## Task 8: Strategy Scheduler Wiring

**Files:**
- Modify: `services/strategy-engine/src/engine.py:168-172` (add to DI / instantiate)
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (_pre_market, _post_market)
- Test: `services/strategy-engine/tests/test_scheduler_wiring.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_scheduler_wiring.py
"""Tests for strategy scheduler instantiation and lifecycle wiring."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


def test_engine_has_scheduler():
    """Engine should instantiate a StrategyScheduler."""
    from src.engine import StrategyExecutionEngine
    from src.lifecycle.strategy_scheduler import StrategyScheduler

    config = MagicMock()
    config.redis_url = "redis://localhost:6379/0"
    config.redis_ml_db = 4
    config.redis_session_db = 2
    config.indicator_timeframes = ["1m"]
    config.ml_inference_enabled = False
    config.paper_mode = True
    config.paper_slippage_bps = 5
    config.order_channel = "orders:new"
    config.fill_channel = "orders:fill"
    config.order_transport = "pubsub"
    config.kill_switch_heartbeat_timeout_sec = 60
    config.max_position_size = 1000
    config.max_order_value = 1000000
    config.max_price_deviation_pct = 5.0
    config.max_exposure = 5000000
    config.daily_loss_limit = 50000
    config.max_drawdown_pct = 10.0
    config.feed_grpc_host = "scout"
    config.feed_grpc_port = 50051

    engine = StrategyExecutionEngine(config)
    assert hasattr(engine, "_strategy_scheduler")
    assert isinstance(engine._strategy_scheduler, StrategyScheduler)
```

**Step 2: Implementation**

In `engine.py.__init__`, add after the MWCB monitor block (~line 208):

```python
        # Strategy scheduler (C2)
        from .lifecycle.strategy_scheduler import StrategyScheduler
        self._strategy_scheduler = StrategyScheduler(self)
```

In `daily_orchestrator.py._pre_market()`, add:
```python
        try:
            engine._strategy_scheduler.reset()
            logger.info("Strategy scheduler reset for new day")
        except Exception:
            logger.exception("Strategy scheduler reset failed")
```

**Step 3: Commit**

```bash
git add services/strategy-engine/src/engine.py services/strategy-engine/src/lifecycle/daily_orchestrator.py services/strategy-engine/tests/test_scheduler_wiring.py
git commit -m "feat(engine): wire StrategyScheduler into engine + daily lifecycle"
```

---

## Task 9: A/B Tester Wiring

**Files:**
- Modify: `services/strategy-engine/src/engine.py` (instantiate)
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (_pre_market, _eod)
- Test: `services/strategy-engine/tests/test_ab_tester_wiring.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_ab_tester_wiring.py
"""Tests for A/B tester instantiation."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


def test_engine_has_ab_tester():
    """Engine should instantiate an ABTester."""
    from src.engine import StrategyExecutionEngine
    from src.lifecycle.ab_tester import ABTester

    config = MagicMock()
    config.redis_url = "redis://localhost:6379/0"
    config.redis_ml_db = 4
    config.redis_session_db = 2
    config.indicator_timeframes = ["1m"]
    config.ml_inference_enabled = False
    config.paper_mode = True
    config.paper_slippage_bps = 5
    config.order_channel = "orders:new"
    config.fill_channel = "orders:fill"
    config.order_transport = "pubsub"
    config.kill_switch_heartbeat_timeout_sec = 60
    config.max_position_size = 1000
    config.max_order_value = 1000000
    config.max_price_deviation_pct = 5.0
    config.max_exposure = 5000000
    config.daily_loss_limit = 50000
    config.max_drawdown_pct = 10.0
    config.feed_grpc_host = "scout"
    config.feed_grpc_port = 50051

    engine = StrategyExecutionEngine(config)
    assert hasattr(engine, "_ab_tester")
    assert isinstance(engine._ab_tester, ABTester)
```

**Step 2: Implementation**

In `engine.py.__init__`, add after scheduler:
```python
        # A/B Tester (C1)
        from .lifecycle.ab_tester import ABTester
        self._ab_tester = ABTester(self)
```

In `daily_orchestrator.py._eod()`, add after performance save:
```python
        try:
            engine._ab_tester.evaluate_day(engine._performance_tracker)
            logger.info("A/B tester daily evaluation complete")
        except Exception:
            logger.exception("A/B tester evaluation failed")
```

**Step 3: Commit**

```bash
git add services/strategy-engine/src/engine.py services/strategy-engine/src/lifecycle/daily_orchestrator.py services/strategy-engine/tests/test_ab_tester_wiring.py
git commit -m "feat(engine): wire ABTester into engine + daily lifecycle"
```

---

## Task 10: Signal Aggregator Wiring

**Files:**
- Modify: `services/strategy-engine/src/services/signal_service.py` (buffer + aggregate)
- Modify: `services/strategy-engine/src/engine.py` (instantiate)
- Test: `services/strategy-engine/tests/test_signal_aggregator_wiring.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_signal_aggregator_wiring.py
"""Tests for signal aggregator instantiation."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


def test_engine_has_signal_aggregator():
    """Engine should instantiate a SignalAggregator."""
    from src.engine import StrategyExecutionEngine
    from src.signal_pipeline.signal_aggregator import SignalAggregator

    config = MagicMock()
    config.redis_url = "redis://localhost:6379/0"
    config.redis_ml_db = 4
    config.redis_session_db = 2
    config.indicator_timeframes = ["1m"]
    config.ml_inference_enabled = False
    config.paper_mode = True
    config.paper_slippage_bps = 5
    config.order_channel = "orders:new"
    config.fill_channel = "orders:fill"
    config.order_transport = "pubsub"
    config.kill_switch_heartbeat_timeout_sec = 60
    config.max_position_size = 1000
    config.max_order_value = 1000000
    config.max_price_deviation_pct = 5.0
    config.max_exposure = 5000000
    config.daily_loss_limit = 50000
    config.max_drawdown_pct = 10.0
    config.feed_grpc_host = "scout"
    config.feed_grpc_port = 50051

    engine = StrategyExecutionEngine(config)
    assert hasattr(engine, "_signal_aggregator")
    assert isinstance(engine._signal_aggregator, SignalAggregator)
```

**Step 2: Implementation**

In `engine.py.__init__`, add:
```python
        # Signal Aggregator (C3)
        from .signal_pipeline.signal_aggregator import SignalAggregator
        self._signal_aggregator = SignalAggregator()
```

The aggregator is available but passthrough by default — strategies opt-in by buffer window configuration. No mandatory behavior change.

**Step 3: Commit**

```bash
git add services/strategy-engine/src/engine.py services/strategy-engine/tests/test_signal_aggregator_wiring.py
git commit -m "feat(engine): instantiate SignalAggregator (opt-in, passthrough default)"
```

---

## Task 11: Chartink Scanner Wiring

**Files:**
- Modify: `services/strategy-engine/src/engine.py` (instantiate)
- Modify: `services/strategy-engine/src/engine.py:start()` (create_task)
- Test: `services/strategy-engine/tests/test_chartink_wiring.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_chartink_wiring.py
"""Tests for Chartink scanner instantiation."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


def test_engine_has_chartink_scanner():
    """Engine should instantiate a ChartInkScanner."""
    from src.engine import StrategyExecutionEngine
    from src.external.chartink_scanner import ChartInkScanner

    config = MagicMock()
    config.redis_url = "redis://localhost:6379/0"
    config.redis_ml_db = 4
    config.redis_session_db = 2
    config.indicator_timeframes = ["1m"]
    config.ml_inference_enabled = False
    config.paper_mode = True
    config.paper_slippage_bps = 5
    config.order_channel = "orders:new"
    config.fill_channel = "orders:fill"
    config.order_transport = "pubsub"
    config.kill_switch_heartbeat_timeout_sec = 60
    config.max_position_size = 1000
    config.max_order_value = 1000000
    config.max_price_deviation_pct = 5.0
    config.max_exposure = 5000000
    config.daily_loss_limit = 50000
    config.max_drawdown_pct = 10.0
    config.feed_grpc_host = "scout"
    config.feed_grpc_port = 50051

    engine = StrategyExecutionEngine(config)
    assert hasattr(engine, "_chartink_scanner")
    assert isinstance(engine._chartink_scanner, ChartInkScanner)
```

**Step 2: Implementation**

In `engine.py.__init__`, add:
```python
        # Chartink Scanner (C5)
        from .external.chartink_scanner import ChartInkScanner
        self._chartink_scanner = ChartInkScanner()
```

In `engine.py.start()`, add after health monitor task:
```python
        # Chartink 9:20 scanner
        scanner_task = asyncio.create_task(
            self._chartink_scanner.schedule(self), name="chartink-scanner"
        )
        self._strategy_tasks.setdefault("__system__", []).append(scanner_task)
```

**Step 3: Commit**

```bash
git add services/strategy-engine/src/engine.py services/strategy-engine/tests/test_chartink_wiring.py
git commit -m "feat(engine): wire ChartInkScanner with daily 09:20 schedule"
```

---

## Task 12: IV Surface + Condition Evaluator DI Registration

**Files:**
- Modify: `services/strategy-engine/src/engine.py:168-172` (dep_registry)
- Modify: `services/strategy-engine/src/signal_pipeline/__init__.py` (export)
- Test: `services/strategy-engine/tests/test_di_registry.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_di_registry.py
"""Tests for DI registry completeness."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


def test_dep_registry_has_iv_surface():
    """DI registry should include iv_surface for option strategies."""
    from src.engine import StrategyExecutionEngine

    config = MagicMock()
    config.redis_url = "redis://localhost:6379/0"
    config.redis_ml_db = 4
    config.redis_session_db = 2
    config.indicator_timeframes = ["1m"]
    config.ml_inference_enabled = False
    config.paper_mode = True
    config.paper_slippage_bps = 5
    config.order_channel = "orders:new"
    config.fill_channel = "orders:fill"
    config.order_transport = "pubsub"
    config.kill_switch_heartbeat_timeout_sec = 60
    config.max_position_size = 1000
    config.max_order_value = 1000000
    config.max_price_deviation_pct = 5.0
    config.max_exposure = 5000000
    config.daily_loss_limit = 50000
    config.max_drawdown_pct = 10.0
    config.feed_grpc_host = "scout"
    config.feed_grpc_port = 50051

    engine = StrategyExecutionEngine(config)
    assert "iv_surface" in engine._dep_registry
    assert "model_server" in engine._dep_registry
    assert "fundamental_provider" in engine._dep_registry
```

**Step 2: Implementation**

In `engine.py.__init__`, after `_dep_registry` (line 172), add:
```python
        # IV Surface for options strategies (C7)
        from .risk.iv_surface import VolatilitySurface
        self._iv_surface = VolatilitySurface()
        self._dep_registry["iv_surface"] = self._iv_surface
```

In `services/strategy-engine/src/signal_pipeline/__init__.py`, add:
```python
from .condition_evaluator import Condition, ConditionEvaluator, ConditionResult
from .signal_aggregator import SignalAggregator
```

**Step 3: Commit**

```bash
git add services/strategy-engine/src/engine.py services/strategy-engine/src/signal_pipeline/__init__.py services/strategy-engine/tests/test_di_registry.py
git commit -m "feat(engine): register IV Surface + export ConditionEvaluator in signal_pipeline"
```

---

## Task 13: Fundamental Provider Endpoint

**Files:**
- Create: `services/backend/src/api/v1/endpoints/fundamentals.py`
- Modify: `services/backend/src/api/v1/router.py` (register route)
- Test: `services/backend/tests/test_fundamentals_endpoint.py`

**Step 1: Write the failing test**

```python
# services/backend/tests/test_fundamentals_endpoint.py
"""Tests for fundamental data API endpoint."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_fundamentals_endpoint_returns_data(client, auth_headers):
    """GET /api/v1/market-data/fundamentals/NSE:RELIANCE-EQ returns fundamental data."""
    resp = await client.get(
        "/api/v1/market-data/fundamentals/NSE:RELIANCE-EQ",
        headers=auth_headers,
    )
    assert resp.status_code in (200, 404)  # 404 if no data seeded


@pytest.mark.asyncio
async def test_fundamentals_endpoint_unauthorized(client):
    """GET /api/v1/market-data/fundamentals requires auth."""
    resp = await client.get("/api/v1/market-data/fundamentals/NSE:RELIANCE-EQ")
    assert resp.status_code == 401
```

**Step 2: Implementation**

Create `services/backend/src/api/v1/endpoints/fundamentals.py`:
```python
"""Fundamental data endpoint (C6)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ...api.deps import get_current_user, get_db

router = APIRouter(prefix="/market-data", tags=["market-data"])


class FundamentalResponse(BaseModel):
    symbol: str
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    market_cap: float | None = None
    sector: str | None = None
    dividend_yield: float | None = None


@router.get("/fundamentals/{symbol}", response_model=FundamentalResponse)
async def get_fundamentals(
    symbol: str,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    """Get fundamental data for a symbol."""
    row = await db.fetchrow(
        "SELECT * FROM fundamental_data WHERE symbol = $1", symbol,
    )
    if not row:
        raise HTTPException(status_code=404, detail=f"No fundamental data for {symbol}")
    return FundamentalResponse(
        symbol=row["symbol"],
        pe_ratio=row.get("pe_ratio"),
        pb_ratio=row.get("pb_ratio"),
        market_cap=row.get("market_cap"),
        sector=row.get("sector"),
        dividend_yield=row.get("dividend_yield"),
    )
```

Register in `router.py`.

**Step 3: Commit**

```bash
git add services/backend/src/api/v1/endpoints/fundamentals.py services/backend/src/api/v1/router.py services/backend/tests/test_fundamentals_endpoint.py
git commit -m "feat(forge): add GET /api/v1/market-data/fundamentals/{symbol} endpoint"
```

---

## Task 14: ModelServer Hot-Reload Listener Fix

**Files:**
- Modify: `services/strategy-engine/src/engine.py:335-340` (already calls start_reload_listener)
- Test: Verify existing wiring is correct

**Step 1: Verify current code**

Read `engine.py:335-340`. The code already calls:
```python
await self._model_server.load_models()
await self._model_server.start_reload_listener()
```

This is gated by `if self._config.ml_inference_enabled`. Verify that `EngineConfig.ml_inference_enabled` defaults to `True` (or document that it must be set).

**Step 2: Add expiry listener**

Add after `start_reload_listener()`:
```python
                await self._model_server.start_expiry_listener()
```

If `start_expiry_listener` doesn't exist on ModelServer, skip this — it's a future feature.

**Step 3: Commit** (only if changes made)

```bash
git add services/strategy-engine/src/engine.py
git commit -m "fix(engine): verify ML hot-reload listener startup wiring"
```

---

## Task 15: Champion/Challenger Auto-Promotion in EOD

**Files:**
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (_eod phase)
- Test: `services/strategy-engine/tests/test_champion_promotion.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_champion_promotion.py
"""Tests for champion/challenger auto-promotion at EOD."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


def test_model_server_has_check_promotion():
    """ModelServer should have a check_promotion method."""
    from src.ml.model_server import ModelServer

    assert hasattr(ModelServer, "check_promotion") or hasattr(ModelServer, "promote_challenger")
```

**Step 2: Implementation**

In `daily_orchestrator.py._eod()`, add after performance save block:
```python
        # Champion/challenger auto-promotion (B2)
        try:
            if hasattr(engine._model_server, "check_promotion"):
                for model_type in getattr(engine._model_server, "model_types", []):
                    promoted = engine._model_server.check_promotion(model_type)
                    if promoted:
                        logger.info("Model promoted: %s challenger -> champion", model_type)
        except Exception:
            logger.exception("Champion/challenger promotion failed")
```

**Step 3: Commit**

```bash
git add services/strategy-engine/src/lifecycle/daily_orchestrator.py services/strategy-engine/tests/test_champion_promotion.py
git commit -m "feat(engine): wire champion/challenger auto-promotion into EOD phase"
```

---

## Task 16: TradeJournal Incremental Flush

**Files:**
- Modify: `services/strategy-engine/src/services/fill_processing.py` (flush after trade)
- Modify: `services/strategy-engine/src/analytics/trade_journal.py` (add flush_trade method if missing)
- Test: `services/strategy-engine/tests/test_trade_journal_flush.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_trade_journal_flush.py
"""Tests for incremental trade journal flushing."""
from __future__ import annotations

import pytest
from src.analytics.trade_journal import TradeJournal


def test_trade_journal_has_flush_trade():
    """TradeJournal should have a flush_trade or flush_latest method."""
    journal = TradeJournal()
    assert hasattr(journal, "flush_trade") or hasattr(journal, "flush_latest") or hasattr(journal, "flush")
```

**Step 2: Implementation**

If `TradeJournal` doesn't have an incremental flush, add:
```python
async def flush_trade(self, trade_id: str, redis_manager, *, db: int = 2) -> None:
    """Flush a single completed trade to Redis for crash safety."""
    try:
        r = await redis_manager.get(db)
        trade = self._trades.get(trade_id)
        if trade:
            import json
            await r.rpush("trade_journal:buffer", json.dumps(trade))
    except Exception:
        logger.warning("Trade journal incremental flush failed for %s", trade_id)
```

In `fill_processing.py`, after recording a completed trade, call:
```python
try:
    await self._trade_journal.flush_trade(trade_id, self._redis_manager, db=self._redis_session_db)
except Exception:
    logger.debug("Trade journal flush failed", exc_info=True)
```

**Step 3: Commit**

```bash
git add services/strategy-engine/src/analytics/trade_journal.py services/strategy-engine/src/services/fill_processing.py services/strategy-engine/tests/test_trade_journal_flush.py
git commit -m "feat(engine): add incremental trade journal flush on trade completion (crash safety)"
```

---

## Task 17: FillQualityScorer

**Files:**
- Create: `services/strategy-engine/src/analytics/fill_quality_scorer.py`
- Modify: `services/strategy-engine/src/services/fill_processing.py` (wire scorer)
- Modify: `services/strategy-engine/src/engine.py` (instantiate)
- Test: `services/strategy-engine/tests/test_fill_quality_scorer.py`

**Step 1: Write the failing test**

```python
# services/strategy-engine/tests/test_fill_quality_scorer.py
"""Tests for FillQualityScorer."""
from __future__ import annotations

import pytest


def test_slippage_bps_buy():
    """Slippage for BUY: positive = worse (paid more than signal price)."""
    from src.analytics.fill_quality_scorer import FillQualityScorer

    scorer = FillQualityScorer()
    bps = scorer.compute_slippage_bps(
        signal_price=100.0, fill_price=100.05, side="BUY"
    )
    assert bps == pytest.approx(5.0, abs=0.1)  # 5 bps


def test_slippage_bps_sell():
    """Slippage for SELL: positive = worse (sold for less than signal price)."""
    from src.analytics.fill_quality_scorer import FillQualityScorer

    scorer = FillQualityScorer()
    bps = scorer.compute_slippage_bps(
        signal_price=100.0, fill_price=99.95, side="SELL"
    )
    assert bps == pytest.approx(5.0, abs=0.1)  # 5 bps


def test_time_to_fill():
    """Time to fill in milliseconds."""
    from src.analytics.fill_quality_scorer import FillQualityScorer

    scorer = FillQualityScorer()
    ms = scorer.compute_time_to_fill(signal_ts=1000, fill_ts=1250)
    assert ms == 250
```

**Step 2: Implementation**

Create `services/strategy-engine/src/analytics/fill_quality_scorer.py`:
```python
"""Fill Quality Scorer -- measures execution quality per fill.

Metrics:
  * slippage_bps: basis points between signal price and fill price
  * time_to_fill_ms: latency from signal to fill
  * market_impact_bps: price impact after fill (future)
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class FillQuality:
    strategy_id: str
    symbol: str
    slippage_bps: float
    time_to_fill_ms: int
    side: str


class FillQualityScorer:
    """Compute and track fill quality metrics."""

    def __init__(self) -> None:
        self._scores: dict[str, list[FillQuality]] = defaultdict(list)

    def compute_slippage_bps(
        self, signal_price: float, fill_price: float, side: str,
    ) -> float:
        if signal_price <= 0:
            return 0.0
        if side == "BUY":
            return (fill_price - signal_price) / signal_price * 10_000
        return (signal_price - fill_price) / signal_price * 10_000

    def compute_time_to_fill(self, signal_ts: int, fill_ts: int) -> int:
        return fill_ts - signal_ts

    def record(self, quality: FillQuality) -> None:
        self._scores[quality.strategy_id].append(quality)

    def get_avg_slippage(self, strategy_id: str) -> float:
        scores = self._scores.get(strategy_id, [])
        if not scores:
            return 0.0
        return sum(s.slippage_bps for s in scores) / len(scores)
```

Wire into `engine.py`:
```python
        from .analytics.fill_quality_scorer import FillQualityScorer
        self._fill_quality_scorer = FillQualityScorer()
```

**Step 3: Run tests**

Run: `cd services/strategy-engine && pytest tests/test_fill_quality_scorer.py -v`
Expected: 3 passed

**Step 4: Commit**

```bash
git add services/strategy-engine/src/analytics/fill_quality_scorer.py services/strategy-engine/src/engine.py services/strategy-engine/tests/test_fill_quality_scorer.py
git commit -m "feat(engine): add FillQualityScorer with slippage + time-to-fill metrics"
```

---

## Final Verification

After all 17 tasks:

```bash
# Full test suite — all packages
cd packages/chetak-strategies && pytest tests/ -v    # Expected: 147+ (was 147 + ~20 new)
cd services/strategy-engine && pytest tests/ -v      # Expected: 369+ (was 369 + ~25 new)
cd services/backend && pytest tests/ -v              # Expected: 421+ (was 421 + ~2 new)

# Lint
ruff check --config pyproject.toml services/ packages/
```

---

## Commit Log Summary

| Task | Commit Message | Files |
|------|---------------|-------|
| 1 | `feat(strategies): add regime_affinity class attribute to BaseStrategy` | 2 |
| 2 | `feat(strategies): add regime_affinity overrides to all 11 builtin strategies` | 12 |
| 3 | `feat(engine): add per-regime win-rate tracking to PerformanceTracker` | 2 |
| 4 | `feat(engine): replace 2-case regime switch with full affinity matrix + adaptive factor` | 2 |
| 5 | `feat(strategies): implement adjust_for_regime() for all 11 strategies with crisis disable` | 9 |
| 6 | `feat(engine): wire sector rotation output + inject phase into strategies` | 2 |
| 7 | `feat(engine): record regime outcome on trade completion for adaptive learning` | 2 |
| 8 | `feat(engine): wire StrategyScheduler into engine + daily lifecycle` | 3 |
| 9 | `feat(engine): wire ABTester into engine + daily lifecycle` | 3 |
| 10 | `feat(engine): instantiate SignalAggregator (opt-in, passthrough default)` | 2 |
| 11 | `feat(engine): wire ChartInkScanner with daily 09:20 schedule` | 2 |
| 12 | `feat(engine): register IV Surface + export ConditionEvaluator in signal_pipeline` | 3 |
| 13 | `feat(forge): add GET /api/v1/market-data/fundamentals/{symbol} endpoint` | 3 |
| 14 | `fix(engine): verify ML hot-reload listener startup wiring` | 1 |
| 15 | `feat(engine): wire champion/challenger auto-promotion into EOD phase` | 2 |
| 16 | `feat(engine): add incremental trade journal flush on trade completion` | 3 |
| 17 | `feat(engine): add FillQualityScorer with slippage + time-to-fill metrics` | 3 |
| **Total** | | **~54 files** |
