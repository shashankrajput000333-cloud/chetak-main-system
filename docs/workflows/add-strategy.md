# Workflow: Add a New Trading Strategy

## Overview
Step-by-step guide to add a new trading strategy to Chetak, from code to live deployment.

## Prerequisites
- Python 3.12+ environment
- Understanding of the strategy's entry/exit logic
- Access to historical data for backtesting

---

## Step 1: Decide Placement

| Condition | Location |
|-----------|----------|
| Strategy uses only shared packages (indicators, base classes) | `packages/chetak-strategies/src/chetak_strategies/builtin/` |
| Strategy depends on engine-specific imports (gRPC, Redis client) | `services/strategy-engine/src/strategies/` |

## Step 2: Create the Strategy File

```bash
# Shared strategy
touch packages/chetak-strategies/src/chetak_strategies/builtin/my_strategy.py

# Engine-specific strategy
touch services/strategy-engine/src/strategies/my_strategy.py
```

## Step 3: Implement the Strategy Class

```python
"""My Strategy -- brief description of what it does."""
from __future__ import annotations

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.registry import register_strategy
from chetak_strategies.indicators import get_indicator
from chetak_models import NormalizedTick


@register_strategy("my_strategy")
class MyStrategy(BaseStrategy):
    """One-line description."""

    name = "my_strategy"
    version = "1.0.0"

    def __init__(self, config: dict):
        super().__init__(config)
        self.lookback = config.get("lookback", 20)
        self.threshold = config.get("threshold", 0.5)
        # Pre-instantiate indicators
        rsi_cls = get_indicator("rsi")
        self.rsi = rsi_cls(period=14) if rsi_cls else None

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        # Use tick.price (not tick.ltp -- field was renamed)
        # 1. Update internal state
        # 2. Evaluate conditions
        # 3. Return Signal(strategy_id=self.name, ...) or None
        return None

    def on_stop(self) -> None:
        pass
```

## Step 4: Register the Strategy

### For shared strategies (auto-registration via decorator):
Edit `packages/chetak-strategies/src/chetak_strategies/builtin/__init__.py`:
```python
from chetak_strategies.builtin import my_strategy  # noqa: F401 -- triggers @register_strategy
```

### For engine-specific strategies:
Edit `services/strategy-engine/src/strategies/__init__.py`:
```python
from strategies import my_strategy  # noqa: F401
```

## Step 5: Add Configuration to Database

```sql
INSERT INTO strategies (name, display_name, description, default_params, is_active)
VALUES (
    'my_strategy',
    'My Strategy',
    'Brief description of entry/exit logic',
    '{"lookback": 20, "threshold": 0.5}'::jsonb,
    false  -- start inactive
);
```

## Step 6: Write Unit Tests

```bash
touch tests/unit/strategies/test_my_strategy.py
```

```python
import pytest
from chetak_strategies import get_strategy

class TestMyStrategy:
    def setup_method(self):
        self.strategy = get_strategy("my_strategy")({"lookback": 20})

    def test_no_signal_on_neutral(self):
        signal = self.strategy.on_tick(make_tick(price=100.0))
        assert signal is None

    def test_buy_signal_on_condition(self):
        # Feed sequence of ticks that trigger the buy condition
        for price in [98, 99, 100, 101, 102]:
            signal = self.strategy.on_tick(make_tick(price=price))
        assert signal is not None
        assert signal.side == "BUY"
```

## Step 7: Backtest

```bash
# Via API
curl -X POST http://localhost:8003/api/v1/backtests \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "strategy_name": "my_strategy",
    "symbol": "RELIANCE",
    "start_date": "2024-01-01",
    "end_date": "2024-12-31",
    "params": {"lookback": 20, "threshold": 0.5},
    "initial_capital": 1000000
  }'
```

Review: Sharpe ratio > 1.5, max drawdown < 15%, profit factor > 1.5.

## Step 8: Paper Trade

1. Activate strategy in paper mode via frontend Strategy Management page.
2. Monitor for 5-10 trading sessions.
3. Compare paper P&L with backtest expectations.
4. Check for slippage, latency, and execution quality.

## Step 9: Go Live

1. Set `is_active: true` in strategies table.
2. Configure position sizing and risk parameters.
3. Assign to a broker account.
4. Monitor the first live session with kill switch ready.

## Rollback

```sql
UPDATE strategies SET is_active = false WHERE name = 'my_strategy';
```

Or activate kill switch from the dashboard.

---

## Checklist
- [ ] Strategy class created with `@register_strategy`
- [ ] Auto-registration import added to `__init__.py`
- [ ] DB entry created with default parameters
- [ ] Unit tests passing
- [ ] Backtest shows acceptable metrics
- [ ] Paper traded for 5+ sessions
- [ ] Risk parameters configured
- [ ] Kill switch tested
