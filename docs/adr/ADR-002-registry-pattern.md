# ADR-002: Registry Pattern for Extensions

## Status

Accepted

## Date

2026-02-14

## Context

The Chetak platform needs to be extensible for:

- Adding new trading strategies
- Adding new technical indicators
- Supporting new brokers
- Adding new risk checks
- Supporting new order types
- Adding new notification channels

Traditional approaches require modifying core code (e.g., editing `__init__.py` to import new modules), which violates the Open/Closed Principle and creates merge conflicts when multiple developers add extensions.

## Decision

Use the **Registry Pattern with Decorators** for all extension points:

```python
# In chetak-strategies
@register_strategy("ema_crossover")
class EMACrossoverStrategy(StrategyBase):
    ...

# In backend
@register_execution_adapter("fyers")
class FyersExecutionAdapter(BrokerExecutionBase):
    ...
```

### Extension Points

| Extension | Decorator | Registry Location |
|-----------|-----------|-------------------|
| Strategy | `@register_strategy("name")` | `chetak-strategies` |
| Indicator | `@register_indicator("name")` | `chetak-strategies` |
| Broker | `@register_execution_adapter("name")` | `backend/oms/execution` |
| Risk Check | `@register_risk_check` | `backend/oms/risk` |
| Order Type | `@register_order_type("name")` | `backend/oms/order_types` |
| Notification | `@register_channel("name")` | `worker/notifications` |

### Auto-Discovery

Modules in designated directories are auto-imported on startup, triggering registration:

```python
# In __init__.py
from pathlib import Path
for file in Path(__file__).parent.glob("*.py"):
    if not file.name.startswith("_"):
        importlib.import_module(f".{file.stem}", __package__)
```

## Consequences

### Positive

- **Open/Closed Principle**: Add extensions without modifying core code
- **No merge conflicts**: Each extension is a separate file
- **Self-documenting**: Decorators clearly mark extension points
- **AI-friendly**: Clear pattern for agents to follow
- **Hot-reload potential**: Registries can be refreshed at runtime

### Negative

- **Hidden registration**: Code runs on import (side effects)
- **Debugging**: Must understand auto-discovery to trace issues
- **Circular imports**: Care needed with registry module imports

### Neutral

- Naming conventions become important (unique registry keys)
- Startup time slightly increased by auto-discovery

## Alternatives Considered

### Alternative 1: Configuration file listing extensions

```yaml
strategies:
  - chetak_strategies.builtin.ema_crossover
  - chetak_strategies.builtin.momentum
```

**Why rejected**: Requires maintaining two places (code + config). Easy to forget updating config.

### Alternative 2: Manual __init__.py imports

```python
from .ema_crossover import EMACrossoverStrategy
from .momentum import MomentumStrategy
```

**Why rejected**: Violates Open/Closed. Creates merge conflicts. Must edit core code for every extension.

### Alternative 3: Entry points (setuptools)

**Why rejected**: Heavier infrastructure. Requires package reinstall on changes. Overkill for internal extensions.

## Implementation Notes

- Each registry provides `get()`, `list()`, `register()` methods
- Registration happens at import time
- Duplicate keys raise `ValueError` immediately
- Missing keys raise `KeyError` with helpful message

## Related

- ADR-001: CLAW architecture (registries live in Logic layer)
- `CONTRIBUTING.md`: Extension guide with examples
- `.cursor/skills/strategy-scaffold/SKILL.md`: Generates registered strategies
