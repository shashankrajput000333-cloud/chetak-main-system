---
name: strategy-scaffold
description: Generate a new trading strategy with tests following the registry pattern
user-invocable: true
---

# Strategy Scaffold

Generate a new strategy registered via `@register_strategy("name")`.

## Arguments

- `name` (required): Strategy name in snake_case (e.g., `rsi_mean_reversion`)

## Generated Files

1. **Strategy**: `packages/chetak-strategies/src/chetak_strategies/builtin/{name}.py`
2. **Test**: `packages/chetak-strategies/tests/test_{name}.py`

## Strategy Template

```python
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.registry import register_strategy


@register_strategy("{name}")
class {ClassName}(BaseStrategy):
    """Brief description of the strategy."""

    # Declare DI dependencies (optional):
    # required_deps = ("model_server", "fundamental_provider")

    def on_start(self, config) -> None:
        self._params = config.params
        # Initialize strategy state

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or {}
        # Strategy logic here — MUST be pure (no infra imports)
        return None

    def on_fill(self, fill) -> None:
        pass

    def on_stop(self) -> None:
        pass
```

## Conventions

- Strategy file: QCLAW Q-Logic layer — ZERO infrastructure imports
- Use `self._indicator_state` for shared indicators (injected by engine)
- Use `self._params` from `StrategyConfig.params` for configuration
- If ML/fundamentals needed, declare in `required_deps`
- Register via decorator, never edit `__init__.py` manually
