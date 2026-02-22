# Contributing to Chetak Trading Platform

![CI](https://github.com/shashankrajput000333-cloud/chetak-main-system/actions/workflows/ci.yml/badge.svg)

Thank you for your interest in contributing to Chetak. This guide covers
everything you need to add strategies, brokers, indicators, order types, and
other extensions without modifying core code.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [CLAW Layer Rules](#claw-layer-rules)
3. [Adding a New Strategy](#adding-a-new-strategy)
4. [Adding a New Broker Adapter (Feed)](#adding-a-new-broker-adapter-feed)
5. [Adding a New Broker Execution Adapter](#adding-a-new-broker-execution-adapter)
6. [Adding a New Indicator](#adding-a-new-indicator)
7. [Adding a New Risk Check](#adding-a-new-risk-check)
8. [Adding a New Order Type](#adding-a-new-order-type)
9. [Adding a New Notification Channel](#adding-a-new-notification-channel)
10. [Code Style](#code-style)
11. [Testing Requirements](#testing-requirements)
12. [Pull Request Process](#pull-request-process)

---

## Architecture Overview

Chetak follows a **10-pod microservice architecture** with shared packages.
As of **QCLAW v2.2 "Cavalry Edition"**, all order/position state changes flow through
Event Sourcing (Kafka) and CQRS projections (Redis DB 5). Docker services use
cavalry-themed codenames (see [`docs/README.md`](docs/README.md) for the full mapping).

### First-Time Setup

```bash
# Clone
git clone https://github.com/shashankrajput000333-cloud/chetak-main-system.git
cd chetak-main-system

# Backend (any service)
cd services/backend
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements/base.txt
pip install -r requirements-dev.txt
pytest tests/ -v

# Frontend
cd services/frontend
npm install && npm run dev

# Full Docker stack
./scripts/build.sh
docker compose -f infrastructure/docker/docker-compose.yml up -d
```

### Key Documentation

| Doc | Purpose |
|-----|---------|
| [`CLAUDE.md`](CLAUDE.md) | Master context -- architecture, patterns, gotchas |
| [`docs/TECHNICAL_SPEC.md`](docs/TECHNICAL_SPEC.md) | Module-by-module reference |
| [`docs/DATA_FLOWS.md`](docs/DATA_FLOWS.md) | Inter-service communication |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | What's planned next |
| [`docs/adr/`](docs/adr/) | 8 Architecture Decision Records |
| `services/*/README.md` | Per-service agent landing pages |

```
packages/              Shared libraries (pre-installed in chetak/deps-base:dev)
  chetak-models/       Domain models, DTOs
  chetak-strategies/   Strategy base classes + indicators
  chetak-events/       Event Sourcing (EventPublisher, Protobuf schemas)
  chetak-projections/  CQRS read-model projections
services/
  backend/             Pod 5  "forge"    -- REST API, OMS, EventPublisher
  strategy-engine/     Pod 6  "brain"    -- Tick evaluation, signal generation
  feed-processor/      Pod 4  "scout"    -- Broker WebSocket, tick normalization
  worker/              Pod 7  "rider"    -- Celery async tasks (EOD, ML)
  simulation/          Pod 8  "arena"    -- Backtesting, paper trading, scanner
  frontend/            Pod 9  "visor"    -- React + TypeScript SPA
  telegram-bot/              "messenger" -- Telegram notifications
```

Every pod follows the **CLAW layering pattern** (see below).

---

## CLAW Layer Rules

Each pod separates code into four layers. **No layer may import from a
non-adjacent layer's internals.**

| Layer       | Responsibility                             | May Import From        |
| ----------- | ------------------------------------------ | ---------------------- |
| **Command** | Parse input, validate schema, delegate     | Logic                  |
| **Logic**   | Pure business rules, zero I/O              | Adapter (via interface)|
| **Adapter** | External system integration                | (external libs only)   |
| **Worker**  | Background/async orchestration             | Logic, Adapter         |

**Rules:**
- Command handlers must be < 15 lines of business logic (parse + delegate + format).
- Logic layer must have **zero** imports from `asyncpg`, `redis`, `kafka`, `grpc`,
  `requests`, or any SDK.
- **Event Sourcing Mandate**: Logic layer MUST NOT write to `orders` table directly.
  Use `EventPublisher` via injected dependency.
- **Compliance Mandate**: All `OrderRequest` objects MUST have a valid `algo_id`.
- Adapter layer implements **interfaces defined by Logic** (dependency inversion).
- Logic layer is testable with plain `pytest` assertions (no infrastructure mocks).

---

## Adding a New Strategy

Strategies extend `BaseStrategy` from `chetak-strategies` and register themselves.

### Step 1: Create a file

```
packages/chetak-strategies/src/chetak_strategies/builtin/my_strategy.py
```

### Step 2: Implement the ABC

```python
from __future__ import annotations

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.registry import register_strategy
from chetak_models import NormalizedTick, StrategyConfig

@register_strategy("my_strategy")
class MyStrategy(BaseStrategy):
    name = "my_strategy"
    version = "1.0.0"

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        # Initialize state

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        # Return Signal to generate an order, or None
        return None

    def on_stop(self) -> None:
        pass
```

### Step 3: Test

```bash
cd packages/chetak-strategies
pytest tests/ -k "my_strategy"
```

### Requirements
- Must have `name` and `version` class attributes.
- `on_tick` must return within 1ms on average (no blocking I/O).
- Must include at least one unit test in `tests/`.
- Must not import from any service -- only from `chetak-models` and `chetak-strategies`.

---

## Adding a New Broker Adapter (Feed)

Feed adapters normalize raw broker WebSocket data into `NormalizedTick`.

### Step 1: Create the adapter

```
services/feed-processor/src/broker_adapters/my_broker_adapter.py
```

### Step 2: Extend BrokerAdapterBase

```python
from ..broker_adapters.base import BrokerAdapterBase

class MyBrokerAdapter(BrokerAdapterBase):
    async def connect(self, credentials: dict) -> None:
        ...

    async def subscribe(self, symbols: list[str]) -> None:
        ...

    async def disconnect(self) -> None:
        ...

    def normalize(self, raw: dict) -> NormalizedTick:
        ...
```

### Step 3: Register in `__init__.py`

Add the adapter to the feed processor's broker adapter registry.

---

## Adding a New Broker Execution Adapter

Execution adapters route orders to broker APIs.

### Step 1: Create the adapter

```
services/backend/src/oms/execution/my_broker.py
```

### Step 2: Extend BrokerExecutionBase

```python
from .base import BrokerExecutionBase, register_execution_adapter
from ..models import ManagedOrder, FillRecord

@register_execution_adapter("my_broker")
class MyBrokerExecution(BrokerExecutionBase):
    async def place_order(self, order: ManagedOrder) -> str:
        # Call broker API, return broker_order_id
        ...

    async def cancel_order(self, broker_order_id: str) -> bool:
        ...

    async def get_order_status(self, broker_order_id: str) -> str:
        ...

    async def get_positions(self) -> list[dict]:
        ...
```

---

## Adding a New Indicator

Indicators compute derived values from candle data.

### Step 1: Create the indicator

```
packages/chetak-strategies/src/chetak_strategies/indicators/my_indicator.py
```

### Step 2: Extend BaseIndicator

```python
from .registry import BaseIndicator, register_indicator

@register_indicator("vwap")
class VWAPIndicator(BaseIndicator):
    def compute(self, candles: list, **kwargs) -> dict[str, float]:
        # Return {"vwap": value}
        ...
```

---

## Adding a New Risk Check

Risk checks run in a composable pipeline before order submission.

### Step 1: Create the check

```
services/backend/src/oms/risk/checks/my_check.py
```

### Step 2: Extend RiskCheck

```python
from ..registry import RiskCheck, register_risk_check

@register_risk_check
class MyRiskCheck(RiskCheck):
    name = "my_check"
    cost = 10  # lower = runs first

    def check(self, order, context) -> "RiskCheckResult":
        # Return RiskCheckResult(passed=True/False, reason="...")
        ...
```

---

## Adding a New Order Type

Order types handle complex multi-leg orders.

### Step 1: Create the handler

```
services/backend/src/oms/order_types/my_order_type.py
```

### Step 2: Extend OrderTypeHandler

```python
from .registry import OrderTypeHandler, register_order_type

@register_order_type("iceberg")
class IcebergHandler(OrderTypeHandler):
    async def place(self, params: dict) -> list:
        ...

    async def on_fill(self, fill, legs: list) -> None:
        ...
```

---

## Adding a New Notification Channel

Notification channels deliver alerts and messages.

### Step 1: Create the channel

```
services/worker/src/notifications/channels/my_channel.py
```

### Step 2: Extend NotificationChannel

```python
from ..registry import NotificationChannel, register_channel

@register_channel("telegram")
class TelegramChannel(NotificationChannel):
    async def send(self, message: str, severity: str) -> bool:
        ...
```

---

## Code Style

### Python (Backend / Services)

- **Formatter/Linter:** `ruff` (format + check, default rules)
- **Type hints:** Required on all function signatures
- **Docstrings:** Google style, required on all public classes and functions
- **Imports:** Sorted by `ruff` (isort-compatible)

### TypeScript (Frontend)

- **Formatter:** Prettier (default config)
- **Linter:** ESLint with TypeScript plugin
- **Types:** No `any` unless explicitly justified with a comment
- **Components:** Functional components with hooks; no class components

### General

- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`
- All files end with a newline
- No trailing whitespace
- UTF-8 encoding everywhere

---

## Testing Requirements

| Scope          | Minimum Coverage | Runner           |
| -------------- | ---------------- | ---------------- |
| New strategy   | 80%              | `pytest`         |
| New indicator  | 90%              | `pytest`         |
| New adapter    | 70%              | `pytest`         |
| New risk check | 95%              | `pytest`         |
| Frontend page  | Smoke test       | `vitest`         |
| Integration    | Key paths        | `docker compose` |

Run all tests before submitting:

```bash
# Python
cd services/<pod>
pytest tests/ -v

# Frontend
cd services/frontend
npm run test
npm run build  # must pass with zero errors
```

---

## Pull Request Process

1. **Branch** from `master`: `feat/<short-description>` or `fix/<short-description>`
2. **Write code** following CLAW layering and Open/Closed principles
3. **Add tests** meeting the coverage thresholds above
4. **Run linters:** `ruff check services/ packages/`, `npm run lint`
5. **Write a clear PR description** referencing any related issues
6. **Self-review** the diff before requesting review
7. **Respond to feedback** promptly

---

## Questions?

Open a GitHub issue with the `question` label.
