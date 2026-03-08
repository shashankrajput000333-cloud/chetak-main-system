# Hawkeye Monitor Bot — Design Document

> Approved 2026-03-09. Implementation prompt: `docs/plans/2026-03-06-hawkeye-monitor-bot-prompt.md`

## Purpose

Real-time trading decision monitor and dashboard service (`chetak-monitor`) that subscribes to all system decision channels, polls platform APIs, and reports every trading decision via structured stdout and Telegram.

## Key Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Scope | Full 27-event implementation | Complete dashboard from day one |
| Location | `services/monitor/` | Standalone service, no `chetak-*` packages |
| Telegram bot token | Shared with chetak-messenger | Same chat, messenger handles commands, hawkeye pushes alerts |
| Dependency versions | Match chetak-messenger pins | `python-telegram-bot==20.7`, `httpx>=0.25.0,<1.0` |
| Metrics parsing | Simple regex (no prometheus-client) | Only 3 counters needed, ~10 lines vs full dependency |
| State persistence | Redis hash `monitor:state` on DB 0 | Survives restarts, no false change-event storms |
| Redis Streams | Pub/sub only, log warning if stream transport detected | Stream transport not yet enabled by anyone |
| Architecture | Plugin-based Source/Sink protocols | Clean separation, testable, matches prompt doc file structure |
| Tests | Minimal (~20 tests) for formatting/routing logic | Pure functions easy to test, catches format bugs early |

## Architecture

```
                     chetak-monitor (hawkeye)
  ┌──────────────────────────────────────────────────────────┐
  │                                                          │
  │  ┌───────────────┐  ┌──────────────────────┐             │
  │  │ Redis Sub     │  │ API Reporter         │             │
  │  │ (10 channels) │  │ (15 endpoints / var) │             │
  │  └──────┬────────┘  └──────────┬───────────┘             │
  │         │                      │                         │
  │  ┌──────┴────────┐  ┌─────────┴──────────┐              │
  │  │ Redis Key     │  │ Metrics Scraper    │              │
  │  │ Watcher       │  │ (brain /metrics)   │              │
  │  └──────┬────────┘  └─────────┬──────────┘              │
  │         │                     │                         │
  │         ▼                     ▼                         │
  │  ┌──────────────────────────────────────┐               │
  │  │       Event Router                   │               │
  │  │  (tier classify + format + digest)   │               │
  │  └──────┬──────────────┬────────────────┘               │
  │         │              │                                │
  │         ▼              ▼                                │
  │  ┌──────────┐   ┌──────────────┐                        │
  │  │ CLI Sink │   │ Telegram     │                        │
  │  │ (stdout) │   │ Sink         │                        │
  │  └──────────┘   └──────────────┘                        │
  └──────────────────────────────────────────────────────────┘
```

### Four Input Subsystems

| Subsystem | File | Events | Method |
|-----------|------|--------|--------|
| Redis Subscriber | `redis_subscriber.py` | 1-9, 16 | pub/sub on 10 channels (DB 2 + DB 5) |
| Redis Key Watcher | `redis_watcher.py` | 6, 10-14, 24, 25 | Poll keys every 5s, detect changes |
| API Reporter | `api_reporter.py` | 15, 17-22 | httpx GET with JWT auth, 60s + 5min loops |
| Metrics Scraper | `metrics_scraper.py` | 23, 26 | Regex on brain `/metrics`, 5s poll |

### Two Output Sinks

| Sink | File | Format |
|------|------|--------|
| CLI | `cli_sink.py` | ANSI-colored timestamped stdout |
| Telegram | `telegram_sink.py` | Markdown + rate limiter + 15-min digest |

## Protocols & Core Types

### Source / Sink Protocols

```python
class Source(Protocol):
    async def start(self, queue: asyncio.Queue[Event]) -> None: ...
    async def stop(self) -> None: ...

class Sink(Protocol):
    async def emit(self, event: Event) -> None: ...
    async def close(self) -> None: ...
```

### Event TypedDict

```python
class Event(TypedDict):
    type: str          # "signal", "fill", "kill_switch", "portfolio", etc.
    tier: str          # "RICH" or "MINIMAL"
    timestamp: float   # epoch seconds
    data: dict         # event-specific payload
```

### StateStore

Wraps Redis hash `monitor:state` on DB 0. Persists last-seen values (regimes, champion model, inference timestamps, counter values) to avoid false change-events on restart.

```python
class StateStore:
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str) -> None: ...
    async def get_dict(self, key: str) -> dict | None: ...
    async def set_dict(self, key: str, value: dict) -> None: ...
```

## Source Details

### redis_subscriber.py (~120 lines)

- Two `redis.asyncio` connections:
  - **DB 5**: `orders:new`, `orders:fill`, `orders:ack`, `orders:cancel`, `orders:cancel_ack`, `killswitch:state`
  - **DB 2**: `killswitch:strategy`, `config:strategy_updated`, `identity:token_refreshed`, `instruments:updated`
- `orjson.loads()` → classify → wrap in `Event` → push to queue
- Startup warning if `ENGINE_ORDER_TRANSPORT=stream` detected
- Reconnect with exponential backoff (1s → 30s max)

### redis_watcher.py (~180 lines)

- Connections to DB 2 (regime, ML, sector, perf keys) + DB 5 (position snapshot)
- Poll loop every 5s:
  - `regime:state:*` — SCAN, compare via StateStore → Event 6
  - `ml:pipeline:status` — champion change → Event 13, penalty thresholds → Event 14
  - `ml:drift:__global__` — severity changes → Event 11, penalty crossings → Event 14
  - `ml:inferences:*` — LINDEX 0, compare timestamp → Event 12, regime_penalty < 0.75 → Event 24
  - `ml:sector_phase:*` — phase changes → Event 25
  - `engine:positions:snapshot` (DB 5) — cache for portfolio enrichment
  - `perf:*:YYYY-MM-DD` (DB 2) — cache for leaderboard enrichment
- All comparisons use StateStore for persistence

### api_reporter.py (~150 lines)

- `httpx.AsyncClient` with JWT auth (same pattern as chetak-messenger: login once, cache, retry on 401)
- Two poll loops as separate tasks:
  - **60s**: `GET /api/v1/trading/live-pnl` + `GET /api/v1/trading/positions` → Event 17
  - **5min**: Scout status + Brain status + Forge dashboard → Event 15; 6 more API calls → Events 18-22
- Stores latest data in `DigestAccumulator` for Event 27
- Graceful error handling (log warning, skip cycle)

### metrics_scraper.py (~80 lines)

- Polls `http://brain:8002/metrics` every 5s
- Regex: `re.findall(r'^(\w+)\s+([\d.]+)', text)` for 3 counters
- `SIGNALS_REJECTED` delta → Event 23
- Every 60s: pipeline summary from all 3 counters → Event 26
- Handles brain unavailability gracefully

## Sink Details

### cli_sink.py (~140 lines)

- IST timestamps (`Asia/Kolkata`)
- ANSI color mapping:
  - Green: fills, accepted, recovery, positive P&L
  - Red: kill switch, rejections, penalty < 0.5, negative P&L
  - Yellow: regime, drift, halts, sector phase
  - Cyan: signals
  - Magenta: ML pipeline, inference, model swap
  - White bold: portfolio, leaderboard
  - Gray/dim: minimal events
- Penalty bar: `def penalty_bar(value: float) -> str` → 10-char `█░` bar
- Event 12: full multi-line penalty bar visualization, color-coded by confidence

### telegram_sink.py (~150 lines)

- `python-telegram-bot` `Bot.send_message()` only (no command handlers)
- Token bucket rate limiter: deque of timestamps, max 20/min
- Buffer + merge when rate-limited
- Markdown formatting, 4000-char truncation
- Dispatch rules:
  - **Immediate**: kill switch, order rejected, signal rejected, model swap, penalty crossing, strategy halt
  - **In digest**: portfolio, leaderboard, risk, sim, broker, data, pipeline summary
  - **Batched**: config, token, instruments, sector phase
- Digest timer: compose Event 27 every 900s from DigestAccumulator + recent event ring buffer

## Event Router (~120 lines)

- Reads from `asyncio.Queue[Event]`
- Tier classification dict: `event.type` → `"RICH"` / `"MINIMAL"`
- `DigestAccumulator`: latest snapshot of portfolio/strategies/risk/ML/system + ring buffer of last 15 min events
- Dispatches to all registered sinks

## File Structure & Size Estimates

| File | Est. Lines | Purpose |
|------|-----------|---------|
| `src/protocols.py` | ~40 | Protocols, Event, StateStore |
| `src/config.py` | ~50 | Pydantic settings (17 env vars) |
| `src/main.py` | ~100 | Bootstrap, tasks, shutdown |
| `src/sources/redis_subscriber.py` | ~120 | 10 pub/sub channels |
| `src/sources/redis_watcher.py` | ~180 | 7 key families, StateStore |
| `src/sources/api_reporter.py` | ~150 | JWT auth, 2 poll loops |
| `src/sources/metrics_scraper.py` | ~80 | Prometheus regex, 3 counters |
| `src/event_router.py` | ~120 | Tier, dispatch, DigestAccumulator |
| `src/sinks/cli_sink.py` | ~140 | ANSI colors, penalty bars |
| `src/sinks/telegram_sink.py` | ~150 | Rate limiter, Markdown, digest |
| `tests/test_event_router.py` | ~60 | Tier, digest, buffer |
| `tests/test_cli_formatting.py` | ~80 | Penalty bars, colors |
| `tests/test_telegram_formatting.py` | ~60 | Markdown, truncation, digest |
| **Total** | **~1,330** | **10 src + 3 test files** |

## Docker Integration

- `Dockerfile`: `python:3.12-slim`, `CMD ["python", "-m", "src.main"]`
- Networks: `chetak-infra` (Redis) + `chetak-app` (forge/brain/scout HTTP)
- Profile: `monitor` (opt-in via `docker compose --profile monitor up -d monitor`)
- Depends on: `pulse`, `forge`, `brain` (healthy)
- Resources: 0.5 CPU, 256M memory

## Dependencies

```
python-telegram-bot==20.7
httpx>=0.25.0,<1.0
redis>=5.0,<6.0
orjson>=3.9,<4.0
pydantic>=2.0,<3.0
pydantic-settings>=2.0,<3.0
```

## Relationship with chetak-messenger

| Aspect | chetak-messenger | chetak-monitor (hawkeye) |
|--------|-----------------|--------------------------|
| Direction | Interactive (user → system) | Passive (system → user) |
| Commands | /pnl, /positions, /kill, /status, etc. | None |
| Alerts | None | All 27 event types |
| Dashboard | On-demand via commands | Automatic 15-min digest |
| Bot API usage | `Application` + command handlers | `Bot.send_message()` only |

Both share `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. No conflict — hawkeye never registers command handlers or calls `getUpdates`.
