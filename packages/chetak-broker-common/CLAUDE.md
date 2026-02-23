# chetak-broker-common — Claude Code Context

> Auto-loaded when working in `packages/chetak-broker-common/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
cd packages/chetak-broker-common && pytest tests/ -v   # 7 tests expected
ruff check src/ tests/
```

## Purpose

Unified broker abstraction layer. Pure Python (zero external dependencies). Provides credentials, health monitoring, and circuit breaker logic shared between feed processor (scout) and OMS (forge).

## Module Map

| Module | Key Exports | Purpose |
|--------|------------|---------|
| `enums.py` | `BrokerName`, `ConnectionState` | FYERS/ZERODHA/UPSTOX/SHOONYA, DISCONNECTED→CONNECTING→CONNECTED→RECONNECTING→ERROR |
| `credentials.py` | `BrokerCredentials` | Frozen slots dataclass — access_token, api_key, client_id, totp_secret, etc. |
| `health.py` | `BrokerHealth`, `BrokerHealthScorer` | Health snapshot + scoring (0.0-1.0) based on latency + error rate |
| `circuit_breaker.py` | `CircuitBreaker`, `CircuitBreakerConfig`, `CircuitState` | Fault tolerance: CLOSED→OPEN→HALF_OPEN→CLOSED |

## CircuitBreaker State Machine

```
CLOSED (normal) --[failures >= threshold]--> OPEN (reject all)
                                                ↓ (timeout elapsed)
CLOSED <--[successes >= half_open_requests]-- HALF_OPEN (probe)
                                                ↓ (any failure)
                                             OPEN
```

**Defaults**: `failure_threshold=5`, `recovery_timeout=30s`, `half_open_requests=3`, `error_rate_threshold=0.10`

## BrokerHealthScorer Logic

- DISCONNECTED → 0.0
- Stale (>30s no tick) → 0.1
- Connected → `latency_score (0-0.5) + error_score (0-0.5)`
  - Latency: `max(0, 1 - latency_ms / 500) * 0.5`
  - Error: `max(0, 1 - error_rate * 10) * 0.5`

## Gotchas

- **BrokerCredentials fields**: Only populate fields relevant to the broker. Adapter ignores unused fields.
- **ConnectionState transitions**: Not enforced — callers must manage valid transitions.
- **CircuitBreaker is per-broker**: Each broker instance has its own circuit breaker. Create separate instances.
- **No auth logic here**: Auto-login lives in service adapters (scout: `fyers_auth.py`, `upstox_auth.py`). This package only holds credential structures.
