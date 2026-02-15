---
name: strategy-scaffold
description: Scaffolds a new trading strategy for the Chetak platform. Generates the strategy class, unit tests, DB migration, and frontend config in one shot. Use when the user wants to create, add, or build a new trading strategy, or asks about strategy development.
---

# Strategy Scaffold Skill

Generate all required files for a new Chetak trading strategy in one pass.

## When to Use

- User asks to "create a new strategy", "add a strategy", "scaffold a strategy"
- User describes trading logic and wants it implemented as a Chetak strategy

## Required Inputs

Gather from user (ask if not provided):

1. **Strategy name** (snake_case, e.g., `rsi_mean_reversion`)
2. **Display name** (human-readable, e.g., "RSI Mean Reversion")
3. **Brief description** of entry/exit logic
4. **Entry condition** (when to BUY/SELL)
5. **Exit condition** (target, stop-loss, time, trailing)
6. **Parameters** with defaults (e.g., `rsi_period=14, oversold=30, overbought=70`)
7. **Placement**: shared (`chetak-strategies`) or engine-specific

## Generated Files

For a strategy named `{name}`:

### 1. Strategy Class

Path (shared): `packages/chetak-strategies/src/chetak_strategies/builtin/{name}.py`
Path (engine): `services/strategy-engine/src/strategies/{name}.py`

```python
"""
{Display Name} Strategy

{Description}

Entry: {entry_condition}
Exit: {exit_condition}

Parameters:
  - param1: description (default: value)
  - param2: description (default: value)
"""
from __future__ import annotations

from chetak_strategies import StrategyBase, register_strategy


@register_strategy("{name}")
class {ClassName}Strategy(StrategyBase):
    """{One-line description}."""

    def __init__(self, config: dict):
        super().__init__(config)
        # Extract parameters with defaults
        self.param1 = config.get("param1", default_value)

    async def on_tick(self, tick) -> "Signal | None":
        # Implement entry/exit logic
        return None

    async def on_fill(self, fill) -> None:
        pass

    async def on_eod(self) -> list:
        return []
```

### 2. Registration Import

Add to the appropriate `__init__.py`:

For shared:
```python
# In packages/chetak-strategies/src/chetak_strategies/builtin/__init__.py
from chetak_strategies.builtin import {name}  # noqa: F401
```

For engine:
```python
# In services/strategy-engine/src/strategies/__init__.py
from strategies import {name}  # noqa: F401
```

### 3. Unit Tests

Path: `tests/unit/strategies/test_{name}.py`

```python
import pytest
from chetak_strategies import get_strategy


class Test{ClassName}Strategy:
    def setup_method(self):
        self.strategy = get_strategy("{name}")({
            "param1": default_value,
        })

    @pytest.mark.asyncio
    async def test_no_signal_neutral_market(self):
        # Neutral tick -- should return None
        signal = await self.strategy.on_tick(make_tick(ltp=100.0))
        assert signal is None

    @pytest.mark.asyncio
    async def test_entry_signal(self):
        # Ticks that should trigger entry
        ...
        assert signal is not None
        assert signal.side in ("BUY", "SELL")

    @pytest.mark.asyncio
    async def test_exit_on_eod(self):
        # Verify EOD square-off
        signals = await self.strategy.on_eod()
        assert isinstance(signals, list)
```

### 4. SQL Insert (for DB)

```sql
INSERT INTO strategies (name, display_name, description, default_params, is_active)
VALUES (
    '{name}',
    '{Display Name}',
    '{Description}',
    '{{"param1": default_value, "param2": default_value}}'::jsonb,
    false
);
```

## Post-Scaffold Checklist

After generating files, remind user:

- [ ] Review and implement `on_tick()` logic
- [ ] Implement `on_fill()` for position tracking
- [ ] Implement `on_eod()` for square-off
- [ ] Run tests: `pytest tests/unit/strategies/test_{name}.py -v`
- [ ] Backtest: follow `docs/workflows/run-backtest.md`
- [ ] Paper trade for 5+ sessions before live

## Naming Convention

- Class: `{PascalCase}Strategy` (e.g., `RSIMeanReversionStrategy`)
- Registry: `{snake_case}` (e.g., `rsi_mean_reversion`)
- File: `{snake_case}.py` (e.g., `rsi_mean_reversion.py`)
- Test: `test_{snake_case}.py`

## CLAW Compliance

- Strategy class = **Logic layer** -- no infrastructure imports
- No `asyncpg`, `redis`, `httpx`, or broker SDK imports in strategy files
- Use indicators from `chetak_strategies.indicators` registry
- All I/O (broker calls, DB reads) happens in Adapter layer via engine
