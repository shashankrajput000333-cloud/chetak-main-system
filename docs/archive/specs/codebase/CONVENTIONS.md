# Code Conventions

## Naming Conventions

**Files:** snake_case (`gateway.py`, `fill_tracker.py`, `daily_orchestrator.py`)

**Classes:** PascalCase (`LocalOMSGateway`, `StrategyExecutionEngine`, `BrokerConnectionManager`)

**Functions/Methods:** snake_case (`submit_order`, `_check_risk_layer3`, `on_fill`)
- Private: leading underscore (`_check_kill_switch`, `_route_with_retry`)

**Constants:** UPPER_SNAKE_CASE public, _UPPER_SNAKE_CASE private
```python
MAX_CACHED_ORDERS = 10_000
_BROKER_MAX_RETRIES = 3
_TERMINAL_STATES = frozenset({OrderStatus.FILLED, OrderStatus.CANCELLED})
```

**Enum values:** lowercase (`OrderStatus.FILLED` → `"filled"`, NOT `"FILLED"`)

**Variables:** snake_case, always private (`self._orders`, `self._router`)

## Import Organization

Strict 4-group ordering with blank lines:
```python
"""Module docstring."""
from __future__ import annotations          # ALWAYS first

import asyncio                              # 1. stdlib
import logging

from fastapi import Depends                 # 2. third-party

from chetak_models.order import OrderAck    # 3. chetak-* packages

from .guards.kill_switch import KillSwitch  # 4. relative local
```

- `from __future__ import annotations` in EVERY file
- `logger = logging.getLogger(__name__)` immediately after imports

## Type Safety

**ALL function signatures typed.** Python 3.10+ syntax:
```python
def submit(self, request: OrderRequest) -> OrderAck: ...
def check(self, req: OrderRequest) -> OrderAck | None: ...   # NOT Optional[]
async def fetch(self, ids: list[str]) -> dict[str, int]: ... # NOT List/Dict
```

**Decimal for ALL money math:**
```python
d_price = Decimal(str(float_value))  # boundary conversion
# Internal: OrderFill.fill_price, OrderRequest.price, Position.avg_entry_price
# DTO exception: PositionSnapshot fields remain float (serialization only)
```

**Protocols for DI:** `DBPool`, `EventBus`, `PubSubChannel` — never `Any` for infra deps.

## Docstrings

**Functions:** 1-2 lines, no Args/Raises unless complex:
```python
def _check_kill_switch(self, request: OrderRequest) -> OrderAck | None:
    """Return rejection OrderAck if kill switch is active, else None."""
```

**Classes:** 3+ lines with purpose and usage:
```python
class LocalOMSGateway(OMSGateway):
    """In-process OMS gateway (default, OMS_MODE=local).

    Dependencies injected via ``configure()`` -- keeps __init__ lightweight.
    """
```

## Error Handling

**Specific exceptions, never bare `except`:**
```python
except (ConnectionError, OSError, asyncio.TimeoutError):
    # retry with backoff
except ImportError:
    logger.warning("Optional dep missing — feature disabled")
```

**Graceful degradation:** Optional deps wrapped in try/except with fallback to None.

**Exception logging:** `logger.exception()` for tracebacks, `logger.error()` for messages.

## Code Organization Within Files

**Max ~300 lines** (gateway.py ~778 is documented exception).

**Section separators:**
```python
# ── Guard methods ─────────────────────────────────────────────
# ── Order submission ──────────────────────────────────────────
# ── Internal ──────────────────────────────────────────────────
```

## Key Patterns

**Guard chain:** Private methods return `OrderAck | None`, chained with walrus operator:
```python
if ack := self._check_kill_switch(request):
    return ack
```

**Factory methods:** `OrderAckFactory.accepted()`, `.rejected()` — never inline `OrderAck(...)`.

**DTOs:** `@dataclass(frozen=True, slots=True)` for shared models.

**DI factories:** Return ABC types, lazy-import concrete `Pg*` inside function body.

**Fire-and-forget events:** `asyncio.create_task()` — never block the order path.

**Lazy imports:** `scipy`, `py_vollib_vectorized` use `__getattr__` pattern in `__init__.py`.

## Async

- ALL I/O is `async def`
- Max 15 lines business logic per API handler
- Timeouts via `asyncio.timeout()` or `asyncio.wait_for()`
- Locks via `async with self._lock:`
