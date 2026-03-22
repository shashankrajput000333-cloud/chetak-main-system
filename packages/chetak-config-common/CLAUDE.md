# chetak-config-common — Claude Code Context

> Auto-loaded when working in `packages/chetak-config-common/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
cd packages/chetak-config-common && pytest tests/ -v   # 86 tests expected
ruff check src/ tests/
```

## Purpose

Shared configuration utilities. Q-Logic layer (zero infra imports). Provides the generic registry pattern, base settings, async retry, structured logging, health routing, tracing, and metrics bucket constants. Used by all 7 services + 11 packages.

## Module Map

| Module | Key Exports | Purpose |
|--------|------------|---------|
| `registry.py` | `Registry[T]` | Generic type registry — replaces 5+ hand-rolled dict registries |
| `retry.py` | `@async_retry()`, `retry_call()` | Exponential backoff + jitter for async ops |
| `base.py` | `ChetakBaseSettings` | Pydantic BaseSettings with pod networking defaults |
| `health.py` | `create_health_router()` | K8s liveness/readiness/metrics FastAPI app |
| `logging.py` | `configure_logging()`, `get_logger()` | Structlog with stdlib fallback |
| `tracing.py` | `configure_tracing()`, `trace_span()` | Optional OpenTelemetry with OTLP gRPC |
| `metrics.py` | `TICK_LATENCY_BUCKETS`, `ORDER_LATENCY_BUCKETS`, `API_LATENCY_BUCKETS` | Prometheus histogram bucket constants |
| `clock.py` | `now_ms()`, `IST`, `parse_iso_utc()`, `epoch_ms_to_utc()`, `floor_to_interval()` | Canonical timestamp utilities (zero deps, stdlib only) |
| `df_compat.py` | `ensure_tz_naive()` | DataFrame tz stripping for merge_asof (optional pandas dep) |

## Registry[T]

```python
from chetak_config_common.registry import Registry
strategy_registry: Registry[BaseStrategy] = Registry("strategy", base_class=BaseStrategy)

@strategy_registry.register("ema_crossover")
class EMACrossover(BaseStrategy): ...

cls = strategy_registry.get("ema_crossover")  # type[BaseStrategy]
```

- `.register()` sets `cls.name = name` as attribute — strategies/indicators use this
- `.get()` KeyError includes sorted list of available keys for debugging
- `.list_all()` returns a copy — mutations don't affect registry
- `base_class` is optional — without it, accepts anything

**Used by**: strategy registry, indicator registry, execution adapter registry, order type registry, notification channel registry.

## @async_retry

```python
@async_retry(max_retries=3, base_delay=0.1, max_delay=30.0, jitter=True)
async def fetch_data(): ...
```

- `max_retries=3` means **4 total attempts** (initial + 3 retries)
- Exponential backoff: `delay = min(base_delay * 2^attempt, max_delay)`
- Jitter: 0-25% multiplicative increase
- `DEFAULT_RETRYABLE = (ConnectionError, TimeoutError, OSError, asyncio.TimeoutError)`
- `on_retry` callback called BEFORE sleep, receives 1-indexed attempt number

## ChetakBaseSettings

Pydantic BaseSettings with `env_prefix = "CHETAK_"`. Services subclass with their own prefix:

```python
class BackendConfig(ChetakBaseSettings):
    oms_mode: str = "local"
    model_config = {"env_prefix": "OMS_"}
```

Pod name defaults (`pulse`, `herald`, `vault`) must match docker-compose service names.

## Gotchas

- **Registry overwrite warning**: Duplicate registration logs warning but proceeds — useful for test overrides, dangerous in production.
- **async_retry semantics**: `max_retries=0` means 1 attempt total (no retries). Last exception re-raised after exhaustion.
- **trace_span yields None**: If OTel not configured, `trace_span()` yields `None`. Guard with `if span:` before setting attributes.
- **Logging double-init**: Global `_configured` flag prevents duplicate setup. Safe to call `configure_logging()` from multiple entry points.
- **Health router returns FastAPI app**: `create_health_router()` returns a complete `FastAPI` app, not a `Router`. Mount accordingly.
- **Structlog optional**: Falls back to stdlib `logging` if structlog not installed. Output format changes.
- **Metrics bucket consistency**: Services must use the shared bucket constants for Grafana dashboard consistency.
