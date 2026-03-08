# Hawkeye Monitor Bot Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build `chetak-monitor` (hawkeye) — a 27-event real-time trading monitor with CLI + Telegram output.

**Architecture:** Plugin-based Source/Sink protocols. 4 sources (Redis sub, Redis watcher, API reporter, Metrics scraper) push `Event` dicts to an `asyncio.Queue`. Event router reads, classifies, formats, and dispatches to 2 sinks (CLI stdout, Telegram). State persisted to Redis hash for restart resilience.

**Tech Stack:** Python 3.12, redis.asyncio, httpx, orjson, python-telegram-bot 20.7, pydantic-settings

**Design doc:** `docs/plans/2026-03-09-hawkeye-monitor-design.md`
**Prompt spec:** `docs/plans/2026-03-06-hawkeye-monitor-bot-prompt.md`

---

## Task 1: Scaffold Service Directory + Config

**Files:**
- Create: `services/monitor/src/__init__.py`
- Create: `services/monitor/src/sources/__init__.py`
- Create: `services/monitor/src/sinks/__init__.py`
- Create: `services/monitor/tests/__init__.py`
- Create: `services/monitor/requirements.txt`
- Create: `services/monitor/src/config.py`

**Step 1: Create directory structure**

```bash
mkdir -p services/monitor/src/sources services/monitor/src/sinks services/monitor/tests
```

**Step 2: Create __init__.py files**

`services/monitor/src/__init__.py`:
```python
"""Chetak Monitor (Hawkeye) — real-time trading decision monitor."""
```

`services/monitor/src/sources/__init__.py`:
```python
"""Monitor input sources."""
```

`services/monitor/src/sinks/__init__.py`:
```python
"""Monitor output sinks."""
```

`services/monitor/tests/__init__.py`:
```python
"""Monitor tests."""
```

**Step 3: Create requirements.txt**

`services/monitor/requirements.txt`:
```
python-telegram-bot==20.7
httpx>=0.25.0,<1.0
redis>=5.0,<6.0
orjson>=3.9,<4.0
pydantic>=2.0,<3.0
pydantic-settings>=2.0,<3.0
```

**Step 4: Create config.py**

`services/monitor/src/config.py`:
```python
from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Hawkeye monitor configuration — all from environment variables."""

    # Required
    redis_url: str = "redis://pulse:6379"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Auth for forge API
    monitor_api_user: str = "admin"
    monitor_api_password: str = "admin123"

    # Poll intervals (seconds)
    monitor_poll_interval: int = 300
    monitor_regime_poll_interval: int = 5
    monitor_portfolio_interval: int = 60
    monitor_dashboard_interval: int = 300
    monitor_telegram_digest_interval: int = 900
    monitor_metrics_poll_interval: int = 5

    # Display
    monitor_top_strategies: int = 5
    monitor_show_positions: bool = True

    # Rate limiting
    monitor_telegram_rate_limit: int = 20
    monitor_telegram_enabled: bool = True

    # Service URLs
    scout_url: str = "http://scout:8001"
    brain_url: str = "http://brain:8002"
    forge_url: str = "http://forge:8000"

    # Transport awareness
    engine_order_transport: str = ""
```

**Step 5: Commit**

```bash
git add services/monitor/
git commit -m "feat(monitor): scaffold hawkeye service directory and config"
```

---

## Task 2: Protocols + Event Types + StateStore

**Files:**
- Create: `services/monitor/src/protocols.py`
- Test: `services/monitor/tests/test_protocols.py`

**Step 1: Write the failing test**

`services/monitor/tests/test_protocols.py`:
```python
from __future__ import annotations

import pytest

from src.protocols import Event, StateStore, Tier


def test_event_creation() -> None:
    event: Event = {
        "type": "signal",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {"symbol": "NSE:RELIANCE", "side": "BUY"},
    }
    assert event["type"] == "signal"
    assert event["tier"] == "RICH"


def test_tier_values() -> None:
    assert Tier.RICH == "RICH"
    assert Tier.MINIMAL == "MINIMAL"


@pytest.mark.asyncio
async def test_state_store_get_set() -> None:
    """StateStore round-trips values via in-memory fallback."""
    store = StateStore.in_memory()
    await store.set("key1", "value1")
    assert await store.get("key1") == "value1"
    assert await store.get("missing") is None


@pytest.mark.asyncio
async def test_state_store_dict_round_trip() -> None:
    store = StateStore.in_memory()
    await store.set_dict("regime", {"regime": "trending_up", "hurst": 0.62})
    result = await store.get_dict("regime")
    assert result == {"regime": "trending_up", "hurst": 0.62}
```

**Step 2: Run test to verify it fails**

Run: `cd services/monitor && python -m pytest tests/test_protocols.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.protocols'`

**Step 3: Write protocols.py**

`services/monitor/src/protocols.py`:
```python
from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import Any, Protocol, TypedDict

import orjson


class Tier(StrEnum):
    RICH = "RICH"
    MINIMAL = "MINIMAL"


class Event(TypedDict):
    type: str
    tier: str
    timestamp: float
    data: dict[str, Any]


class Source(Protocol):
    async def start(self, queue: asyncio.Queue[Event]) -> None: ...
    async def stop(self) -> None: ...


class Sink(Protocol):
    async def emit(self, event: Event) -> None: ...
    async def close(self) -> None: ...


class StateStore:
    """Persists last-seen values for change detection.

    Redis-backed in production, in-memory for tests.
    """

    def __init__(self, *, redis_client: Any | None = None) -> None:
        self._redis = redis_client
        self._memory: dict[str, str] = {}

    @classmethod
    def in_memory(cls) -> StateStore:
        return cls(redis_client=None)

    @classmethod
    async def from_redis(cls, redis_url: str, db: int = 0) -> StateStore:
        import redis.asyncio as aioredis

        client = aioredis.from_url(redis_url, db=db, decode_responses=True)
        await client.ping()
        return cls(redis_client=client)

    async def get(self, key: str) -> str | None:
        if self._redis:
            return await self._redis.hget("monitor:state", key)
        return self._memory.get(key)

    async def set(self, key: str, value: str) -> None:
        if self._redis:
            await self._redis.hset("monitor:state", key, value)
        else:
            self._memory[key] = value

    async def get_dict(self, key: str) -> dict | None:
        raw = await self.get(key)
        if raw is None:
            return None
        return orjson.loads(raw)

    async def set_dict(self, key: str, value: dict) -> None:
        await self.set(key, orjson.dumps(value).decode())

    async def close(self) -> None:
        if self._redis:
            await self._redis.aclose()
```

**Step 4: Run test to verify it passes**

Run: `cd services/monitor && python -m pytest tests/test_protocols.py -v`
Expected: 4 PASS

**Step 5: Commit**

```bash
git add services/monitor/src/protocols.py services/monitor/tests/test_protocols.py
git commit -m "feat(monitor): protocols, Event TypedDict, StateStore"
```

---

## Task 3: CLI Sink — Formatting + Colors

**Files:**
- Create: `services/monitor/src/sinks/cli_sink.py`
- Test: `services/monitor/tests/test_cli_formatting.py`

**Step 1: Write the failing tests**

`services/monitor/tests/test_cli_formatting.py`:
```python
from __future__ import annotations

import pytest

from src.sinks.cli_sink import (
    CliSink,
    format_event,
    hurst_label,
    penalty_bar,
)
from src.protocols import Event, Tier


def test_penalty_bar_full() -> None:
    assert penalty_bar(1.0) == "██████████"


def test_penalty_bar_empty() -> None:
    assert penalty_bar(0.0) == "░░░░░░░░░░"


def test_penalty_bar_partial() -> None:
    result = penalty_bar(0.72)
    assert result == "███████░░░"


def test_penalty_bar_clamps_above_1() -> None:
    assert penalty_bar(1.5) == "██████████"


def test_penalty_bar_clamps_below_0() -> None:
    assert penalty_bar(-0.1) == "░░░░░░░░░░"


def test_hurst_label_mean_reverting() -> None:
    assert hurst_label(0.40) == "mean-reverting"


def test_hurst_label_random_walk() -> None:
    assert hurst_label(0.50) == "random walk"


def test_hurst_label_trending() -> None:
    assert hurst_label(0.62) == "trending"


def test_format_signal_event() -> None:
    event: Event = {
        "type": "signal",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {
            "strategy_id": "ema-crossover-1",
            "symbol": "NSE:RELIANCE",
            "side": "BUY",
            "quantity": 10,
            "price": "2847.50",
            "stop_loss": "2830.00",
            "target": "2880.00",
        },
    }
    line = format_event(event)
    assert "SIGNAL" in line
    assert "BUY" in line
    assert "NSE:RELIANCE" in line
    assert "2847.50" in line


def test_format_fill_event() -> None:
    event: Event = {
        "type": "fill",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {
            "order_id": "ORD-12345",
            "strategy_id": "ema-crossover-1",
            "symbol": "NSE:RELIANCE",
            "side": "BUY",
            "fill_qty": 10,
            "fill_price": "2848.00",
            "broker_fill_id": "FY-123",
        },
    }
    line = format_event(event)
    assert "FILL" in line
    assert "ORD-12345" in line


def test_format_kill_switch_event() -> None:
    event: Event = {
        "type": "kill_switch",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {"triggered": True, "source": "oms", "reason": "daily_loss_exceeded"},
    }
    line = format_event(event)
    assert "KILL SWITCH" in line
    assert "TRIGGERED" in line


def test_format_ml_decision_has_penalty_bars() -> None:
    event: Event = {
        "type": "ml_decision",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {
            "symbol": "NSE:RELIANCE",
            "signal": "BUY",
            "model_score": 0.72,
            "anomaly_penalty": 0.95,
            "drift_penalty": 0.85,
            "regime_penalty": 0.75,
            "correlation_penalty": 0.90,
            "final_confidence": 0.65,
            "quantity": 10,
        },
    }
    line = format_event(event)
    assert "█" in line
    assert "░" in line
    assert "ML DECISION" in line


def test_format_regime_change_has_hurst() -> None:
    event: Event = {
        "type": "regime_change",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {
            "symbol": "NSE:RELIANCE",
            "old_regime": "trending_up",
            "new_regime": "crisis",
            "confidence": 0.85,
            "hurst": 0.62,
        },
    }
    line = format_event(event)
    assert "REGIME CHANGE" in line
    assert "trending" in line  # hurst label


def test_format_portfolio_event() -> None:
    event: Event = {
        "type": "portfolio",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {
            "net_pnl": 1250.0,
            "realized": 800.0,
            "unrealized": 450.0,
            "positions": [
                {"symbol": "NSE:RELIANCE", "side": "BUY", "qty": 10,
                 "avg_price": 2848.0, "ltp": 2855.0, "pnl": 70.0},
            ],
        },
    }
    line = format_event(event)
    assert "PORTFOLIO" in line
    assert "1,250" in line or "1250" in line


def test_format_minimal_event_is_short() -> None:
    event: Event = {
        "type": "config_update",
        "tier": Tier.MINIMAL,
        "timestamp": 1709712135.0,
        "data": {},
    }
    line = format_event(event)
    assert "CONFIG UPDATED" in line
    assert line.count("\n") <= 1  # one-liner


@pytest.mark.asyncio
async def test_cli_sink_emit_writes_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    sink = CliSink()
    event: Event = {
        "type": "config_update",
        "tier": Tier.MINIMAL,
        "timestamp": 1709712135.0,
        "data": {},
    }
    await sink.emit(event)
    captured = capsys.readouterr()
    assert "CONFIG UPDATED" in captured.out
```

**Step 2: Run tests to verify they fail**

Run: `cd services/monitor && python -m pytest tests/test_cli_formatting.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Write cli_sink.py**

`services/monitor/src/sinks/cli_sink.py`:
```python
from __future__ import annotations

import sys
from datetime import datetime, timezone, timedelta
from typing import Any

from src.protocols import Event, Tier

_IST = timezone(timedelta(hours=5, minutes=30))

# ANSI color codes
_GREEN = "\033[32m"
_RED = "\033[31m"
_YELLOW = "\033[33m"
_CYAN = "\033[36m"
_MAGENTA = "\033[35m"
_WHITE_BOLD = "\033[1;37m"
_DIM = "\033[2m"
_RESET = "\033[0m"

_COLOR_MAP: dict[str, str] = {
    "signal": _CYAN,
    "ack_accepted": _GREEN,
    "ack_rejected": _RED,
    "fill": _GREEN,
    "kill_switch": _RED,
    "strategy_halt": _YELLOW,
    "strategy_resume": _YELLOW,
    "regime_change": _YELLOW,
    "config_update": _DIM,
    "token_refresh": _DIM,
    "eod_cancel": _WHITE_BOLD,
    "eod_cancel_ack": _WHITE_BOLD,
    "ml_pipeline": _MAGENTA,
    "ml_drift": _YELLOW,
    "ml_decision": _MAGENTA,
    "ml_model_swap": _MAGENTA,
    "ml_penalty_crossing": _RED,
    "ml_penalty_recovery": _GREEN,
    "health": _DIM,
    "instruments_updated": _DIM,
    "portfolio": _WHITE_BOLD,
    "strategy_board": _WHITE_BOLD,
    "risk_summary": _WHITE_BOLD,
    "sim_status": _DIM,
    "broker_health": _WHITE_BOLD,
    "data_pipeline": _DIM,
    "signal_rejected": _RED,
    "regime_affinity": _YELLOW,
    "sector_phase": _YELLOW,
    "signal_pipeline": _DIM,
}


def penalty_bar(value: float) -> str:
    """Render a 10-char penalty bar: █ for filled, ░ for empty."""
    clamped = max(0.0, min(1.0, value))
    filled = round(clamped * 10)
    return "█" * filled + "░" * (10 - filled)


def hurst_label(hurst: float) -> str:
    """Human-readable Hurst exponent interpretation."""
    if hurst < 0.45:
        return "mean-reverting"
    if hurst <= 0.55:
        return "random walk"
    return "trending"


def _ts(epoch: float) -> str:
    """Format epoch seconds as IST HH:MM:SS."""
    dt = datetime.fromtimestamp(epoch, tz=_IST)
    return dt.strftime("%H:%M:%S")


def _fmt_number(n: float) -> str:
    """Format number with commas and sign."""
    sign = "+" if n >= 0 else ""
    return f"{sign}Rs.{n:,.0f}"


def format_event(event: Event) -> str:
    """Format an event for CLI display (without ANSI colors)."""
    ts = _ts(event["timestamp"])
    d = event["data"]
    t = event["type"]

    match t:
        case "signal":
            sl = d.get("stop_loss", "—")
            tgt = d.get("target", "—")
            return (
                f"[{ts}] SIGNAL {d.get('side')} {d.get('symbol')} "
                f"qty={d.get('quantity')} @ {d.get('price')} | "
                f"strategy={d.get('strategy_id')} | SL={sl} TGT={tgt}"
            )
        case "ack_accepted":
            return (
                f"[{ts}] ACK ACCEPTED {d.get('order_id')} | "
                f"strategy={d.get('strategy_id')}"
            )
        case "ack_rejected":
            return (
                f"[{ts}] ACK REJECTED {d.get('order_id')} | "
                f"strategy={d.get('strategy_id')} | reason={d.get('reason')}"
            )
        case "fill":
            return (
                f"[{ts}] FILL {d.get('side')} {d.get('symbol')} "
                f"qty={d.get('fill_qty')} @ {d.get('fill_price')} | "
                f"order={d.get('order_id')} | strategy={d.get('strategy_id')} | "
                f"broker_fill={d.get('broker_fill_id', '—')}"
            )
        case "kill_switch":
            action = "TRIGGERED" if d.get("triggered") else "RESET"
            reason = f" | reason={d['reason']}" if d.get("reason") else ""
            return (
                f"[{ts}] KILL SWITCH {action} | source={d.get('source')}{reason}"
            )
        case "strategy_halt":
            return (
                f"[{ts}] STRATEGY HALTED {d.get('strategy_id')} | "
                f"source={d.get('source')} | reason={d.get('reason')}"
            )
        case "strategy_resume":
            return (
                f"[{ts}] STRATEGY RESUMED {d.get('strategy_id')} | "
                f"source={d.get('source')}"
            )
        case "regime_change":
            h = d.get("hurst", 0)
            return (
                f"[{ts}] REGIME CHANGE {d.get('symbol')} "
                f"{d.get('old_regime')} \u2192 {d.get('new_regime')} | "
                f"confidence={d.get('confidence')} hurst={h:.2f} ({hurst_label(h)})"
            )
        case "config_update":
            return f"[{ts}] CONFIG UPDATED strategy params changed"
        case "token_refresh":
            return f"[{ts}] TOKEN REFRESHED broker token updated"
        case "instruments_updated":
            return f"[{ts}] INSTRUMENTS UPDATED instrument cache refreshed"
        case "eod_cancel":
            return f"[{ts}] EOD CANCEL ALL sent"
        case "eod_cancel_ack":
            return (
                f"[{ts}] EOD CANCEL RESULT "
                f"cancelled={d.get('cancelled')} failed={d.get('failed')}"
            )
        case "ml_pipeline":
            ch = d.get("champion", {})
            cl = d.get("challenger", {})
            pen = d.get("penalty", 0)
            return (
                f"[{ts}] ML PIPELINE champion={ch.get('name')}({ch.get('version')}) "
                f"acc={ch.get('accuracy', 0):.0%} | "
                f"challenger={cl.get('name')}({cl.get('version')}) "
                f"acc={cl.get('accuracy', 0):.0%} | penalty={pen:.2f}"
            )
        case "ml_drift":
            high = [f for f in d.get("features", []) if f["severity"] == "high"]
            warn = [f for f in d.get("features", []) if f["severity"] == "warn"]
            parts = [f"[{ts}] ML DRIFT penalty={d.get('overall_penalty', 0):.2f}"]
            if high:
                parts.append("high: " + ", ".join(
                    f"{f['feature']}(PSI={f['psi']:.2f})" for f in high
                ))
            if warn:
                parts.append("warn: " + ", ".join(
                    f"{f['feature']}(PSI={f['psi']:.2f})" for f in warn
                ))
            return " | ".join(parts)
        case "ml_decision":
            ms = d.get("model_score", 0)
            ap = d.get("anomaly_penalty", 0)
            dp = d.get("drift_penalty", 0)
            rp = d.get("regime_penalty", 0)
            cp = d.get("correlation_penalty", 0)
            fc = d.get("final_confidence", 0)
            q = d.get("quantity", 0)
            return (
                f"[{ts}] ML DECISION {d.get('signal')} {d.get('symbol')}\n"
                f"  model={ms:.2f} {penalty_bar(ms)} | "
                f"anomaly={ap:.2f} {penalty_bar(ap)} | "
                f"drift={dp:.2f} {penalty_bar(dp)}\n"
                f"  regime={rp:.2f} {penalty_bar(rp)} | "
                f"corr={cp:.2f} {penalty_bar(cp)} "
                f"\u2192 confidence={fc:.2f} {penalty_bar(fc)} qty={q}"
            )
        case "ml_model_swap":
            prev = d.get("previous", {})
            new = d.get("new", {})
            return (
                f"[{ts}] MODEL SWAP champion changed: "
                f"{prev.get('name')}({prev.get('version')}) \u2192 "
                f"{new.get('name')}({new.get('version')}) | "
                f"acc {prev.get('accuracy', 0):.0%} \u2192 {new.get('accuracy', 0):.0%}"
            )
        case "ml_penalty_crossing":
            return (
                f"[{ts}] ML PENALTY CROSSED {d.get('new_value', 0):.2f} "
                f"(was {d.get('old_value', 0):.2f}) \u2192 "
                f"signals may be REJECTED"
            )
        case "ml_penalty_recovery":
            return (
                f"[{ts}] ML PENALTY RECOVERED {d.get('new_value', 0):.2f} "
                f"(was {d.get('old_value', 0):.2f}) \u2192 "
                f"signal sizing restored"
            )
        case "health":
            return (
                f"[{ts}] HEALTH scout: {d.get('scout', '?')} | "
                f"brain: {d.get('brain', '?')} | forge: {d.get('forge', '?')}"
            )
        case "portfolio":
            lines = [
                f"[{ts}] PORTFOLIO net={_fmt_number(d.get('net_pnl', 0))} "
                f"realized={_fmt_number(d.get('realized', 0))} "
                f"unrealized={_fmt_number(d.get('unrealized', 0))} | "
                f"{len(d.get('positions', []))} positions"
            ]
            for p in d.get("positions", []):
                pnl = p.get("pnl", 0)
                pct = (pnl / (p["avg_price"] * p["qty"]) * 100) if p.get("avg_price") and p.get("qty") else 0
                lines.append(
                    f"  {p['symbol']:16s} {p['side']:4s} {p['qty']:>3d} "
                    f"@ {p['avg_price']:>8.0f}  ltp={p.get('ltp', 0):>8.0f}  "
                    f"pnl={_fmt_number(pnl)} ({pct:+.2f}%)"
                )
            return "\n".join(lines)
        case "strategy_board":
            lines = [f"[{ts}] STRATEGY BOARD (top {len(d.get('strategies', []))} by PnL)"]
            for i, s in enumerate(d.get("strategies", []), 1):
                lines.append(
                    f"  {i}. {s['id']:25s} {_fmt_number(s.get('pnl', 0))}  "
                    f"win={s.get('win_rate', 0):.0%}  "
                    f"sharpe={s.get('sharpe', 0):.1f}  "
                    f"trades={s.get('trades', 0)}"
                )
            return "\n".join(lines)
        case "risk_summary":
            return (
                f"[{ts}] RISK VaR95={_fmt_number(d.get('var95', 0))} "
                f"VaR99={_fmt_number(d.get('var99', 0))} | "
                f"HHI={d.get('hhi', 0):.2f} ({d.get('hhi_label', '?')}) | "
                f"margin={d.get('margin_pct', 0):.0f}%"
            )
        case "sim_status":
            return (
                f"[{ts}] SIM {d.get('paper_sessions', 0)} paper sessions active | "
                f"{d.get('backtests_done', 0)} backtest done"
            )
        case "broker_health":
            parts = [f"[{ts}] BROKERS"]
            for b in d.get("brokers", []):
                parts.append(
                    f"{b['name']}: {b.get('status', '?')} "
                    f"score={b.get('score', '?')} lat={b.get('latency_ms', '?')}ms"
                )
            return " | ".join(parts)
        case "data_pipeline":
            return (
                f"[{ts}] DATA ticks={d.get('tick_count', '?')} | "
                f"ohlcv_1m: {d.get('gaps', 0)} gaps | "
                f"last_candle={d.get('last_candle', '?')}"
            )
        case "signal_rejected":
            reason = d.get("reason", "unknown")
            pen = d.get("penalty")
            pen_str = f" | penalty={pen:.2f}" if pen is not None else ""
            return (
                f"[{ts}] SIGNAL REJECTED {d.get('strategy_id')} "
                f"{d.get('symbol', '')} | reason={reason}{pen_str}"
            )
        case "regime_affinity":
            return (
                f"[{ts}] REGIME PENALTY {d.get('strategy_id')} {d.get('symbol')}\n"
                f"  regime={d.get('regime')} | static_affinity={d.get('static_affinity', 0):.2f} "
                f"\u00d7 adaptive_factor={d.get('adaptive_factor', 0):.2f} "
                f"= {d.get('regime_penalty', 0):.2f}"
            )
        case "sector_phase":
            return (
                f"[{ts}] SECTOR PHASE {d.get('sector')} "
                f"{d.get('old_phase')} \u2192 {d.get('new_phase')}"
            )
        case "signal_pipeline":
            gen = d.get("generated", 0)
            rej = d.get("rejected", 0)
            accepted = gen - rej
            rate = (accepted / gen * 100) if gen > 0 else 0
            return (
                f"[{ts}] SIGNAL PIPELINE generated={gen} accepted={accepted} "
                f"rejected={rej} | accept_rate={rate:.0f}%"
            )
        case _:
            return f"[{ts}] {t.upper()} {d}"


def colorize(event: Event, text: str) -> str:
    """Wrap text in ANSI color based on event type."""
    color = _COLOR_MAP.get(event["type"], _DIM)
    return f"{color}{text}{_RESET}"


class CliSink:
    """Writes formatted events to stdout."""

    async def emit(self, event: Event) -> None:
        text = format_event(event)
        colored = colorize(event, text)
        sys.stdout.write(colored + "\n")
        sys.stdout.flush()

    async def close(self) -> None:
        pass
```

**Step 4: Run tests to verify they pass**

Run: `cd services/monitor && python -m pytest tests/test_cli_formatting.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add services/monitor/src/sinks/cli_sink.py services/monitor/tests/test_cli_formatting.py
git commit -m "feat(monitor): CLI sink with ANSI colors and penalty bars"
```

---

## Task 4: Telegram Sink — Rate Limiter + Markdown + Digest

**Files:**
- Create: `services/monitor/src/sinks/telegram_sink.py`
- Test: `services/monitor/tests/test_telegram_formatting.py`

**Step 1: Write the failing tests**

`services/monitor/tests/test_telegram_formatting.py`:
```python
from __future__ import annotations

import pytest
import time

from src.sinks.telegram_sink import (
    DigestAccumulator,
    RateLimiter,
    format_telegram,
    compose_digest,
)
from src.protocols import Event, Tier


def test_rate_limiter_allows_within_limit() -> None:
    limiter = RateLimiter(max_per_minute=20)
    assert limiter.can_send() is True


def test_rate_limiter_blocks_over_limit() -> None:
    limiter = RateLimiter(max_per_minute=2)
    assert limiter.can_send() is True
    limiter.record_send()
    assert limiter.can_send() is True
    limiter.record_send()
    assert limiter.can_send() is False


def test_format_telegram_signal() -> None:
    event: Event = {
        "type": "signal",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {
            "strategy_id": "ema-crossover-1",
            "symbol": "NSE:RELIANCE",
            "side": "BUY",
            "quantity": 10,
            "price": "2847.50",
            "stop_loss": "2830.00",
            "target": "2880.00",
            "product_type": "MIS",
        },
    }
    text = format_telegram(event)
    assert "NEW SIGNAL" in text
    assert "ema-crossover-1" in text
    assert "BUY" in text


def test_format_telegram_kill_switch() -> None:
    event: Event = {
        "type": "kill_switch",
        "tier": Tier.RICH,
        "timestamp": 1709712135.0,
        "data": {"triggered": True, "source": "oms", "reason": "daily_loss_exceeded"},
    }
    text = format_telegram(event)
    assert "KILL SWITCH" in text


def test_format_telegram_truncates_long_messages() -> None:
    event: Event = {
        "type": "health",
        "tier": Tier.MINIMAL,
        "timestamp": 1709712135.0,
        "data": {"scout": "x" * 5000},
    }
    text = format_telegram(event)
    assert len(text) <= 4000


def test_digest_accumulator_stores_latest() -> None:
    acc = DigestAccumulator()
    acc.update_portfolio({"net_pnl": 1250, "positions": []})
    assert acc.portfolio["net_pnl"] == 1250


def test_digest_accumulator_recent_events() -> None:
    acc = DigestAccumulator(max_recent=3)
    for i in range(5):
        acc.add_recent_event({"type": f"event_{i}", "tier": "RICH",
                             "timestamp": time.time(), "data": {}})
    assert len(acc.recent_events) == 3


def test_compose_digest_includes_sections() -> None:
    acc = DigestAccumulator()
    acc.update_portfolio({"net_pnl": 1250, "realized": 800, "unrealized": 450, "positions": []})
    acc.update_strategies([{"id": "ema-1", "pnl": 850, "win_rate": 0.67, "sharpe": 1.8}])
    acc.update_risk({"var95": -12500})
    acc.update_system({"scout": "103K ticks", "brain": "11 strategies"})
    text = compose_digest(acc)
    assert "CHETAK DASHBOARD" in text
    assert "PORTFOLIO" in text
    assert "STRATEGIES" in text
    assert "RISK" in text
    assert "SYSTEM" in text
```

**Step 2: Run tests to verify they fail**

Run: `cd services/monitor && python -m pytest tests/test_telegram_formatting.py -v`
Expected: FAIL

**Step 3: Write telegram_sink.py**

`services/monitor/src/sinks/telegram_sink.py`:
```python
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from datetime import datetime, timezone, timedelta
from typing import Any

from src.protocols import Event, Tier

logger = logging.getLogger(__name__)

_IST = timezone(timedelta(hours=5, minutes=30))
_MAX_MSG_LEN = 4000


class RateLimiter:
    """Token bucket rate limiter for Telegram API."""

    def __init__(self, max_per_minute: int = 20) -> None:
        self._max = max_per_minute
        self._timestamps: deque[float] = deque()

    def can_send(self) -> bool:
        now = time.monotonic()
        while self._timestamps and now - self._timestamps[0] > 60:
            self._timestamps.popleft()
        return len(self._timestamps) < self._max

    def record_send(self) -> None:
        self._timestamps.append(time.monotonic())


class DigestAccumulator:
    """Stores latest snapshot data for composing the 15-min digest."""

    def __init__(self, max_recent: int = 20) -> None:
        self.portfolio: dict[str, Any] = {}
        self.strategies: list[dict[str, Any]] = []
        self.risk: dict[str, Any] = {}
        self.ml_status: dict[str, Any] = {}
        self.system: dict[str, Any] = {}
        self.recent_events: deque[Event] = deque(maxlen=max_recent)

    def update_portfolio(self, data: dict[str, Any]) -> None:
        self.portfolio = data

    def update_strategies(self, data: list[dict[str, Any]]) -> None:
        self.strategies = data

    def update_risk(self, data: dict[str, Any]) -> None:
        self.risk = data

    def update_ml(self, data: dict[str, Any]) -> None:
        self.ml_status = data

    def update_system(self, data: dict[str, Any]) -> None:
        self.system = data

    def add_recent_event(self, event: Event) -> None:
        self.recent_events.append(event)


def _truncate(text: str) -> str:
    if len(text) <= _MAX_MSG_LEN:
        return text
    return text[: _MAX_MSG_LEN - 3] + "..."


def _fmt_number(n: float) -> str:
    sign = "+" if n >= 0 else ""
    return f"{sign}Rs.{n:,.0f}"


def format_telegram(event: Event) -> str:
    """Format an event as Telegram Markdown text."""
    d = event["data"]
    t = event["type"]

    match t:
        case "signal":
            text = (
                f"*NEW SIGNAL*\n\n"
                f"Strategy: {d.get('strategy_id')}\n"
                f"Action: {d.get('side')} {d.get('symbol')}\n"
                f"Qty: {d.get('quantity')} @ Rs.{d.get('price')}\n"
                f"Stop Loss: Rs.{d.get('stop_loss', '—')}\n"
                f"Target: Rs.{d.get('target', '—')}\n"
                f"Type: {d.get('order_type', 'LIMIT')} / {d.get('product_type', 'MIS')}"
            )
        case "fill":
            text = (
                f"*ORDER FILLED*\n\n"
                f"Order: {d.get('order_id')}\n"
                f"Strategy: {d.get('strategy_id')}\n"
                f"Filled: {d.get('side')} {d.get('fill_qty')} x "
                f"{d.get('symbol')} @ Rs.{d.get('fill_price')}\n"
                f"Broker Fill: {d.get('broker_fill_id', '—')}\n"
                f"Fees: Rs.{d.get('fees', '0')}"
            )
        case "kill_switch":
            action = "TRIGGERED" if d.get("triggered") else "RESET"
            text = (
                f"*KILL SWITCH {action}*\n\n"
                f"Source: {d.get('source')}\n"
                f"Reason: {d.get('reason', '—')}"
            )
        case "ml_decision":
            text = (
                f"*ML DECISION BREAKDOWN*\n\n"
                f"Signal: {d.get('signal')} {d.get('symbol')}\n"
                f"Model Score: {d.get('model_score', 0):.2f}\n"
                f"Anomaly Penalty: {d.get('anomaly_penalty', 0):.2f}\n"
                f"Drift Penalty: {d.get('drift_penalty', 0):.2f}\n"
                f"Regime Penalty: {d.get('regime_penalty', 0):.2f}\n"
                f"Correlation Penalty: {d.get('correlation_penalty', 0):.2f}\n"
                f"Final Confidence: {d.get('final_confidence', 0):.2f}\n"
                f"Quantity: {d.get('quantity', 0)}"
            )
        case "ml_pipeline":
            ch = d.get("champion", {})
            cl = d.get("challenger", {})
            text = (
                f"*ML PIPELINE STATUS*\n\n"
                f"Champion: {ch.get('name')} {ch.get('version')} "
                f"({ch.get('accuracy', 0):.0%} accuracy)\n"
                f"Challenger: {cl.get('name')} {cl.get('version')} "
                f"({cl.get('accuracy', 0):.0%} accuracy)\n"
                f"Penalty: {d.get('penalty', 0):.2f}"
            )
        case "ml_drift":
            lines = [f"*ML DRIFT ALERT*\n\nOverall Penalty: {d.get('overall_penalty', 0):.2f}"]
            for f in d.get("features", []):
                lines.append(f"{f['severity'].upper()}: {f['feature']} (PSI={f['psi']:.2f})")
            text = "\n".join(lines)
        case "ml_model_swap":
            prev = d.get("previous", {})
            new = d.get("new", {})
            text = (
                f"*MODEL SWAP*\n\n"
                f"Previous: {prev.get('name')} {prev.get('version')} "
                f"({prev.get('accuracy', 0):.0%})\n"
                f"New Champion: {new.get('name')} {new.get('version')} "
                f"({new.get('accuracy', 0):.0%})"
            )
        case "signal_rejected":
            text = (
                f"*SIGNAL REJECTED*\n\n"
                f"Strategy: {d.get('strategy_id')}\n"
                f"Symbol: {d.get('symbol', '—')}\n"
                f"Reason: {d.get('reason', 'unknown')}"
            )
        case "health":
            text = (
                f"*HEALTH CHECK*\n\n"
                f"Scout: {d.get('scout', '?')}\n"
                f"Brain: {d.get('brain', '?')}\n"
                f"Forge: {d.get('forge', '?')}"
            )
        case "regime_change":
            text = (
                f"*REGIME CHANGE*\n\n"
                f"Symbol: {d.get('symbol')}\n"
                f"Previous: {d.get('old_regime')}\n"
                f"Current: {d.get('new_regime')} "
                f"(confidence: {d.get('confidence')})\n"
                f"Hurst: {d.get('hurst', 0):.2f}"
            )
        case _:
            text = f"*{t.upper()}*\n\n{d}"

    return _truncate(text)


def compose_digest(acc: DigestAccumulator) -> str:
    """Compose Event 27 Telegram dashboard digest from accumulated data."""
    now = datetime.now(tz=_IST).strftime("%H:%M")
    sections: list[str] = [f"*CHETAK DASHBOARD ({now} IST)*"]

    # Portfolio
    p = acc.portfolio
    if p:
        lines = [
            "\n*PORTFOLIO*",
            f"Net P&L: {_fmt_number(p.get('net_pnl', 0))} "
            f"(Realized: {_fmt_number(p.get('realized', 0))}, "
            f"Unrealized: {_fmt_number(p.get('unrealized', 0))})",
            f"Positions: {len(p.get('positions', []))} open",
        ]
        for pos in p.get("positions", [])[:5]:
            lines.append(
                f"- {pos.get('symbol')} {pos.get('side')} "
                f"{pos.get('qty')} @ {pos.get('avg_price', 0):.0f} "
                f"\u2192 {pos.get('ltp', 0):.0f} "
                f"({_fmt_number(pos.get('pnl', 0))})"
            )
        sections.append("\n".join(lines))

    # Strategies
    if acc.strategies:
        lines = ["\n*STRATEGIES (Top 3)*"]
        for i, s in enumerate(acc.strategies[:3], 1):
            lines.append(
                f"{i}. {s.get('id')}: {_fmt_number(s.get('pnl', 0))} "
                f"({s.get('win_rate', 0):.0%} win"
                f"{f', {s[\"sharpe\"]:.1f} Sharpe' if s.get('sharpe') else ''})"
            )
        sections.append("\n".join(lines))

    # Risk
    if acc.risk:
        r = acc.risk
        sections.append(
            f"\n*RISK*\n"
            f"VaR 95%: {_fmt_number(r.get('var95', 0))} | "
            f"Margin: {r.get('margin_pct', 0):.0f}% used"
        )

    # System
    if acc.system:
        s = acc.system
        sections.append(
            f"\n*SYSTEM*\n"
            + "\n".join(f"{k}: {v}" for k, v in s.items())
        )

    # Recent events
    if acc.recent_events:
        lines = [f"\n*RECENT (last 15 min)*"]
        for ev in list(acc.recent_events)[-5:]:
            ts = datetime.fromtimestamp(
                ev["timestamp"], tz=_IST
            ).strftime("%H:%M")
            lines.append(f"- {ts} {ev['type'].upper()}")
        sections.append("\n".join(lines))

    return _truncate("\n".join(sections))


# Telegram dispatch rules
_IMMEDIATE_TYPES = frozenset({
    "kill_switch", "ack_rejected", "signal_rejected",
    "ml_model_swap", "ml_penalty_crossing", "strategy_halt",
})
_DIGEST_TYPES = frozenset({
    "portfolio", "strategy_board", "risk_summary", "sim_status",
    "broker_health", "data_pipeline", "signal_pipeline",
})
_BATCHED_TYPES = frozenset({
    "config_update", "token_refresh", "instruments_updated", "sector_phase",
})


class TelegramSink:
    """Sends events to Telegram with rate limiting and periodic digests."""

    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        rate_limit: int = 20,
        digest_interval: int = 900,
    ) -> None:
        self._bot_token = bot_token
        self._chat_id = chat_id
        self._limiter = RateLimiter(rate_limit)
        self._digest_interval = digest_interval
        self._accumulator = DigestAccumulator()
        self._batch_buffer: list[str] = []
        self._bot: Any = None
        self._digest_task: asyncio.Task[None] | None = None

    @property
    def accumulator(self) -> DigestAccumulator:
        return self._accumulator

    async def _send(self, text: str) -> None:
        if not self._bot:
            return
        try:
            if self._limiter.can_send():
                await self._bot.send_message(
                    chat_id=self._chat_id,
                    text=text,
                    parse_mode="Markdown",
                )
                self._limiter.record_send()
            else:
                self._batch_buffer.append(text)
                logger.debug("Rate limited, buffered message")
        except Exception:
            logger.warning("Failed to send Telegram message", exc_info=True)

    async def _flush_buffer(self) -> None:
        if not self._batch_buffer:
            return
        merged = "\n---\n".join(self._batch_buffer[:5])
        self._batch_buffer.clear()
        await self._send(_truncate(merged))

    async def _digest_loop(self) -> None:
        while True:
            await asyncio.sleep(self._digest_interval)
            try:
                text = compose_digest(self._accumulator)
                await self._send(text)
            except Exception:
                logger.warning("Digest composition failed", exc_info=True)

    async def start(self) -> None:
        """Initialize bot and start digest timer."""
        if not self._bot_token:
            logger.info("Telegram disabled (no bot token)")
            return
        try:
            from telegram import Bot

            self._bot = Bot(token=self._bot_token)
            self._digest_task = asyncio.create_task(self._digest_loop())
            logger.info("Telegram sink started")
        except Exception:
            logger.warning("Failed to initialize Telegram bot", exc_info=True)

    async def emit(self, event: Event) -> None:
        t = event["type"]
        self._accumulator.add_recent_event(event)

        if t in _IMMEDIATE_TYPES:
            text = format_telegram(event)
            await self._send(text)
        elif t in _DIGEST_TYPES:
            pass  # data already in accumulator via event_router
        elif t in _BATCHED_TYPES:
            text = format_telegram(event)
            self._batch_buffer.append(text)
            if len(self._batch_buffer) >= 5:
                await self._flush_buffer()
        else:
            # RICH events not in immediate/digest/batched: send if rate allows
            text = format_telegram(event)
            await self._send(text)

    async def close(self) -> None:
        if self._digest_task:
            self._digest_task.cancel()
        await self._flush_buffer()
        if self._bot:
            await self._send("Hawkeye monitor offline")
```

**Step 4: Run tests to verify they pass**

Run: `cd services/monitor && python -m pytest tests/test_telegram_formatting.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add services/monitor/src/sinks/telegram_sink.py services/monitor/tests/test_telegram_formatting.py
git commit -m "feat(monitor): Telegram sink with rate limiter, digest, markdown"
```

---

## Task 5: Event Router

**Files:**
- Create: `services/monitor/src/event_router.py`
- Test: `services/monitor/tests/test_event_router.py`

**Step 1: Write the failing tests**

`services/monitor/tests/test_event_router.py`:
```python
from __future__ import annotations

import asyncio
import time

import pytest

from src.event_router import EventRouter, classify_tier, TELEGRAM_DISPATCH
from src.protocols import Event, Tier


def test_classify_tier_signal_is_rich() -> None:
    assert classify_tier("signal") == Tier.RICH


def test_classify_tier_config_is_minimal() -> None:
    assert classify_tier("config_update") == Tier.MINIMAL


def test_classify_tier_portfolio_is_rich() -> None:
    assert classify_tier("portfolio") == Tier.RICH


def test_classify_tier_unknown_defaults_minimal() -> None:
    assert classify_tier("unknown_event_xyz") == Tier.MINIMAL


def test_telegram_dispatch_kill_switch_is_immediate() -> None:
    assert TELEGRAM_DISPATCH["kill_switch"] == "immediate"


def test_telegram_dispatch_portfolio_is_digest() -> None:
    assert TELEGRAM_DISPATCH["portfolio"] == "digest"


def test_telegram_dispatch_config_is_batched() -> None:
    assert TELEGRAM_DISPATCH["config_update"] == "batched"


@pytest.mark.asyncio
async def test_router_dispatches_to_sink() -> None:
    received: list[Event] = []

    class FakeSink:
        async def emit(self, event: Event) -> None:
            received.append(event)
        async def close(self) -> None:
            pass

    queue: asyncio.Queue[Event] = asyncio.Queue()
    router = EventRouter(sinks=[FakeSink()])

    event: Event = {
        "type": "signal",
        "tier": Tier.RICH,
        "timestamp": time.time(),
        "data": {"side": "BUY"},
    }
    await queue.put(event)

    task = asyncio.create_task(router.run(queue))
    await asyncio.sleep(0.1)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    assert len(received) == 1
    assert received[0]["type"] == "signal"
```

**Step 2: Run tests to verify they fail**

Run: `cd services/monitor && python -m pytest tests/test_event_router.py -v`
Expected: FAIL

**Step 3: Write event_router.py**

`services/monitor/src/event_router.py`:
```python
from __future__ import annotations

import asyncio
import logging
from typing import Any

from src.protocols import Event, Sink, Tier

logger = logging.getLogger(__name__)

_TIER_MAP: dict[str, str] = {
    "signal": Tier.RICH,
    "ack_accepted": Tier.RICH,
    "ack_rejected": Tier.RICH,
    "fill": Tier.RICH,
    "kill_switch": Tier.RICH,
    "strategy_halt": Tier.RICH,
    "strategy_resume": Tier.RICH,
    "regime_change": Tier.RICH,
    "config_update": Tier.MINIMAL,
    "token_refresh": Tier.MINIMAL,
    "eod_cancel": Tier.RICH,
    "eod_cancel_ack": Tier.RICH,
    "ml_pipeline": Tier.RICH,
    "ml_drift": Tier.RICH,
    "ml_decision": Tier.RICH,
    "ml_model_swap": Tier.RICH,
    "ml_penalty_crossing": Tier.RICH,
    "ml_penalty_recovery": Tier.RICH,
    "health": Tier.MINIMAL,
    "instruments_updated": Tier.MINIMAL,
    "portfolio": Tier.RICH,
    "strategy_board": Tier.RICH,
    "risk_summary": Tier.RICH,
    "sim_status": Tier.MINIMAL,
    "broker_health": Tier.RICH,
    "data_pipeline": Tier.MINIMAL,
    "signal_rejected": Tier.RICH,
    "regime_affinity": Tier.RICH,
    "sector_phase": Tier.MINIMAL,
    "signal_pipeline": Tier.MINIMAL,
}

TELEGRAM_DISPATCH: dict[str, str] = {
    # immediate — send right away
    "kill_switch": "immediate",
    "ack_rejected": "immediate",
    "signal_rejected": "immediate",
    "ml_model_swap": "immediate",
    "ml_penalty_crossing": "immediate",
    "strategy_halt": "immediate",
    # digest — included in 15-min composite
    "portfolio": "digest",
    "strategy_board": "digest",
    "risk_summary": "digest",
    "sim_status": "digest",
    "broker_health": "digest",
    "data_pipeline": "digest",
    "signal_pipeline": "digest",
    # batched — merged into single message when buffer fills
    "config_update": "batched",
    "token_refresh": "batched",
    "instruments_updated": "batched",
    "sector_phase": "batched",
}


def classify_tier(event_type: str) -> str:
    """Return RICH or MINIMAL tier for an event type."""
    return _TIER_MAP.get(event_type, Tier.MINIMAL)


class EventRouter:
    """Reads events from queue and dispatches to all registered sinks."""

    def __init__(self, sinks: list[Any]) -> None:
        self._sinks: list[Sink] = sinks

    async def run(self, queue: asyncio.Queue[Event]) -> None:
        """Main loop: read events and dispatch."""
        while True:
            event = await queue.get()
            event["tier"] = classify_tier(event["type"])
            for sink in self._sinks:
                try:
                    await sink.emit(event)
                except Exception:
                    logger.warning(
                        "Sink %s failed on event %s",
                        type(sink).__name__,
                        event["type"],
                        exc_info=True,
                    )
            queue.task_done()
```

**Step 4: Run tests to verify they pass**

Run: `cd services/monitor && python -m pytest tests/test_event_router.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add services/monitor/src/event_router.py services/monitor/tests/test_event_router.py
git commit -m "feat(monitor): event router with tier classification and dispatch"
```

---

## Task 6: Redis Subscriber (10 channels)

**Files:**
- Create: `services/monitor/src/sources/redis_subscriber.py`

**Step 1: Write redis_subscriber.py**

`services/monitor/src/sources/redis_subscriber.py`:
```python
from __future__ import annotations

import asyncio
import logging
import time

import orjson
import redis.asyncio as aioredis

from src.protocols import Event

logger = logging.getLogger(__name__)

# Channel → event type mapping
_DB5_CHANNELS: dict[str, str] = {
    "orders:new": "signal",
    "orders:fill": "fill",
    "orders:ack": "_ack",  # split into accepted/rejected
    "orders:cancel": "eod_cancel",
    "orders:cancel_ack": "eod_cancel_ack",
    "killswitch:state": "kill_switch",
}

_DB2_CHANNELS: dict[str, str] = {
    "killswitch:strategy": "_strategy_action",  # split into halt/resume
    "config:strategy_updated": "config_update",
    "identity:token_refreshed": "token_refresh",
    "instruments:updated": "instruments_updated",
}


def _classify_ack(data: dict) -> str:
    if data.get("status") == "rejected":
        return "ack_rejected"
    return "ack_accepted"


def _classify_strategy(data: dict) -> str:
    if data.get("action") == "halt":
        return "strategy_halt"
    return "strategy_resume"


class RedisSubscriber:
    """Subscribes to Redis pub/sub channels and pushes events to queue."""

    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._running = False
        self._tasks: list[asyncio.Task[None]] = []

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        self._running = True
        self._tasks = [
            asyncio.create_task(
                self._subscribe(queue, db=5, channels=_DB5_CHANNELS)
            ),
            asyncio.create_task(
                self._subscribe(queue, db=2, channels=_DB2_CHANNELS)
            ),
        ]

    async def stop(self) -> None:
        self._running = False
        for task in self._tasks:
            task.cancel()

    async def _subscribe(
        self,
        queue: asyncio.Queue[Event],
        *,
        db: int,
        channels: dict[str, str],
    ) -> None:
        backoff = 1
        while self._running:
            try:
                client = aioredis.from_url(
                    self._redis_url, db=db, decode_responses=False,
                )
                pubsub = client.pubsub()
                await pubsub.subscribe(*channels.keys())
                logger.info("Subscribed to DB %d channels: %s", db, list(channels))
                backoff = 1  # reset on success

                async for message in pubsub.listen():
                    if not self._running:
                        break
                    if message["type"] != "message":
                        continue
                    try:
                        channel = message["channel"]
                        if isinstance(channel, bytes):
                            channel = channel.decode()
                        raw_data = message["data"]
                        if isinstance(raw_data, bytes):
                            data = orjson.loads(raw_data)
                        else:
                            data = {}

                        event_type = channels.get(channel, channel)

                        # Split compound events
                        if event_type == "_ack":
                            event_type = _classify_ack(data)
                        elif event_type == "_strategy_action":
                            event_type = _classify_strategy(data)

                        event: Event = {
                            "type": event_type,
                            "tier": "",  # filled by router
                            "timestamp": data.get("timestamp", time.time()),
                            "data": data,
                        }
                        await queue.put(event)
                    except Exception:
                        logger.warning(
                            "Failed to parse message on %s",
                            message.get("channel"),
                            exc_info=True,
                        )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning(
                    "Redis DB %d connection lost, retrying in %ds",
                    db, backoff, exc_info=True,
                )
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
```

**Step 2: Verify import works**

Run: `cd services/monitor && python -c "from src.sources.redis_subscriber import RedisSubscriber; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add services/monitor/src/sources/redis_subscriber.py
git commit -m "feat(monitor): Redis subscriber for 10 pub/sub channels"
```

---

## Task 7: Redis Key Watcher

**Files:**
- Create: `services/monitor/src/sources/redis_watcher.py`

**Step 1: Write redis_watcher.py**

`services/monitor/src/sources/redis_watcher.py`:
```python
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone, timedelta

import orjson
import redis.asyncio as aioredis

from src.protocols import Event, StateStore

logger = logging.getLogger(__name__)

_IST = timezone(timedelta(hours=5, minutes=30))


class RedisWatcher:
    """Polls Redis keys for changes and emits events."""

    def __init__(
        self,
        redis_url: str,
        state: StateStore,
        poll_interval: int = 5,
    ) -> None:
        self._redis_url = redis_url
        self._state = state
        self._poll_interval = poll_interval
        self._running = False
        self._task: asyncio.Task[None] | None = None

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        self._running = True
        self._task = asyncio.create_task(self._poll_loop(queue))

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()

    async def _poll_loop(self, queue: asyncio.Queue[Event]) -> None:
        r2 = aioredis.from_url(self._redis_url, db=2, decode_responses=False)
        r5 = aioredis.from_url(self._redis_url, db=5, decode_responses=False)

        while self._running:
            try:
                await self._check_regimes(r2, queue)
                await self._check_ml_pipeline(r2, queue)
                await self._check_ml_drift(r2, queue)
                await self._check_inferences(r2, queue)
                await self._check_sectors(r2, queue)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Watcher poll cycle failed", exc_info=True)

            await asyncio.sleep(self._poll_interval)

    async def _check_regimes(
        self, r: aioredis.Redis, queue: asyncio.Queue[Event],
    ) -> None:
        cursor = b"0"
        while True:
            cursor, keys = await r.scan(cursor, match=b"regime:state:*", count=100)
            for key in keys:
                raw = await r.get(key)
                if not raw:
                    continue
                data = orjson.loads(raw)
                symbol = key.decode().removeprefix("regime:state:")
                state_key = f"regime:{symbol}"
                prev = await self._state.get(state_key)
                current = data.get("regime", "")
                if prev != current:
                    old_regime = prev or "unknown"
                    await self._state.set(state_key, current)
                    event: Event = {
                        "type": "regime_change",
                        "tier": "",
                        "timestamp": data.get("timestamp", time.time()),
                        "data": {
                            "symbol": symbol,
                            "old_regime": old_regime,
                            "new_regime": current,
                            "confidence": data.get("confidence", 0),
                            "hurst": data.get("hurst", 0),
                        },
                    }
                    await queue.put(event)
            if cursor == b"0":
                break

    async def _check_ml_pipeline(
        self, r: aioredis.Redis, queue: asyncio.Queue[Event],
    ) -> None:
        raw = await r.get(b"ml:pipeline:status")
        if not raw:
            return
        data = orjson.loads(raw)

        # Check champion model swap
        champ = data.get("model_server", {}).get("champion", {})
        champ_key = f"{champ.get('name', '')}:{champ.get('version', '')}"
        prev_champ = await self._state.get("ml:champion")
        if prev_champ and prev_champ != champ_key:
            prev_parts = prev_champ.split(":")
            prev_data = await self._state.get_dict("ml:champion_data") or {}
            event: Event = {
                "type": "ml_model_swap",
                "tier": "",
                "timestamp": time.time(),
                "data": {
                    "previous": {
                        "name": prev_parts[0] if prev_parts else "",
                        "version": prev_parts[1] if len(prev_parts) > 1 else "",
                        "accuracy": prev_data.get("accuracy", 0),
                    },
                    "new": champ,
                },
            }
            await queue.put(event)
        await self._state.set("ml:champion", champ_key)
        await self._state.set_dict("ml:champion_data", champ)

        # Check penalty threshold crossings
        penalty = data.get("adaptive_sizer", {}).get("current_penalty", 1.0)
        prev_penalty_str = await self._state.get("ml:penalty")
        prev_penalty = float(prev_penalty_str) if prev_penalty_str else 1.0

        crossed_down = prev_penalty >= 0.5 and penalty < 0.5
        crossed_up = prev_penalty < 0.5 and penalty >= 0.5

        if crossed_down:
            event = {
                "type": "ml_penalty_crossing",
                "tier": "",
                "timestamp": time.time(),
                "data": {"old_value": prev_penalty, "new_value": penalty},
            }
            await queue.put(event)
        elif crossed_up:
            event = {
                "type": "ml_penalty_recovery",
                "tier": "",
                "timestamp": time.time(),
                "data": {"old_value": prev_penalty, "new_value": penalty},
            }
            await queue.put(event)

        await self._state.set("ml:penalty", str(penalty))

        # Emit pipeline status on any change
        event = {
            "type": "ml_pipeline",
            "tier": "",
            "timestamp": data.get("timestamp_ms", time.time() * 1000) / 1000,
            "data": {
                "champion": champ,
                "challenger": data.get("model_server", {}).get("challenger", {}),
                "penalty": penalty,
            },
        }
        # Only emit if changed (use hash of key fields)
        pipeline_hash = f"{champ_key}:{penalty:.4f}"
        if await self._state.get("ml:pipeline_hash") != pipeline_hash:
            await self._state.set("ml:pipeline_hash", pipeline_hash)
            await queue.put(event)

    async def _check_ml_drift(
        self, r: aioredis.Redis, queue: asyncio.Queue[Event],
    ) -> None:
        raw = await r.get(b"ml:drift:__global__")
        if not raw:
            return
        data = orjson.loads(raw)

        # Build severity summary
        severities = {
            f["feature"]: f["severity"]
            for f in data.get("features", [])
        }
        sev_str = orjson.dumps(severities).decode()
        prev_sev = await self._state.get("ml:drift_severities")
        if prev_sev != sev_str:
            await self._state.set("ml:drift_severities", sev_str)
            event: Event = {
                "type": "ml_drift",
                "tier": "",
                "timestamp": time.time(),
                "data": data,
            }
            await queue.put(event)

    async def _check_inferences(
        self, r: aioredis.Redis, queue: asyncio.Queue[Event],
    ) -> None:
        cursor = b"0"
        while True:
            cursor, keys = await r.scan(cursor, match=b"ml:inferences:*", count=100)
            for key in keys:
                latest = await r.lindex(key, 0)
                if not latest:
                    continue
                data = orjson.loads(latest)
                strategy_id = key.decode().removeprefix("ml:inferences:")
                ts_str = data.get("timestamp", "")
                state_key = f"inference_ts:{strategy_id}"
                prev_ts = await self._state.get(state_key)
                if prev_ts == ts_str:
                    continue
                await self._state.set(state_key, ts_str)

                event: Event = {
                    "type": "ml_decision",
                    "tier": "",
                    "timestamp": time.time(),
                    "data": data,
                }
                await queue.put(event)

                # Regime affinity event if penalty < 0.75
                rp = data.get("regime_penalty", 1.0)
                if rp < 0.75:
                    event = {
                        "type": "regime_affinity",
                        "tier": "",
                        "timestamp": time.time(),
                        "data": {
                            "strategy_id": strategy_id,
                            "symbol": data.get("symbol"),
                            "regime_penalty": rp,
                            "regime": "—",  # not in inference record
                            "static_affinity": rp,  # approximation
                            "adaptive_factor": 1.0,
                        },
                    }
                    await queue.put(event)
            if cursor == b"0":
                break

    async def _check_sectors(
        self, r: aioredis.Redis, queue: asyncio.Queue[Event],
    ) -> None:
        cursor = b"0"
        while True:
            cursor, keys = await r.scan(cursor, match=b"regime:sector:*", count=100)
            for key in keys:
                raw = await r.get(key)
                if not raw:
                    continue
                data = orjson.loads(raw)
                sector = key.decode().removeprefix("regime:sector:")
                phase = data.get("phase", "")
                state_key = f"sector:{sector}"
                prev = await self._state.get(state_key)
                if prev != phase:
                    old_phase = prev or "unknown"
                    await self._state.set(state_key, phase)
                    event: Event = {
                        "type": "sector_phase",
                        "tier": "",
                        "timestamp": data.get("timestamp", time.time()),
                        "data": {
                            "sector": sector,
                            "old_phase": old_phase,
                            "new_phase": phase,
                        },
                    }
                    await queue.put(event)
            if cursor == b"0":
                break
```

**Step 2: Verify import works**

Run: `cd services/monitor && python -c "from src.sources.redis_watcher import RedisWatcher; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add services/monitor/src/sources/redis_watcher.py
git commit -m "feat(monitor): Redis key watcher for regime, ML, sector polling"
```

---

## Task 8: API Reporter

**Files:**
- Create: `services/monitor/src/sources/api_reporter.py`

**Step 1: Write api_reporter.py**

`services/monitor/src/sources/api_reporter.py`:
```python
from __future__ import annotations

import asyncio
import logging
import time

import httpx

from src.protocols import Event

logger = logging.getLogger(__name__)


class ApiReporter:
    """Polls forge/scout/brain HTTP APIs and emits dashboard events."""

    def __init__(
        self,
        forge_url: str,
        scout_url: str,
        brain_url: str,
        api_user: str = "admin",
        api_password: str = "admin123",
        portfolio_interval: int = 60,
        dashboard_interval: int = 300,
        top_strategies: int = 5,
        show_positions: bool = True,
    ) -> None:
        self._forge_url = forge_url
        self._scout_url = scout_url
        self._brain_url = brain_url
        self._api_user = api_user
        self._api_password = api_password
        self._portfolio_interval = portfolio_interval
        self._dashboard_interval = dashboard_interval
        self._top_strategies = top_strategies
        self._show_positions = show_positions
        self._jwt_token: str | None = None
        self._running = False
        self._tasks: list[asyncio.Task[None]] = []
        # Shared accumulator reference — set by main.py
        self._accumulator = None

    def set_accumulator(self, acc: object) -> None:
        self._accumulator = acc

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        self._running = True
        self._tasks = [
            asyncio.create_task(self._portfolio_loop(queue)),
            asyncio.create_task(self._dashboard_loop(queue)),
        ]

    async def stop(self) -> None:
        self._running = False
        for t in self._tasks:
            t.cancel()

    async def _ensure_auth(self) -> str | None:
        if self._jwt_token:
            return self._jwt_token
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{self._forge_url}/api/v1/auth/login",
                    json={
                        "username": self._api_user,
                        "password": self._api_password,
                    },
                )
                if resp.status_code == 200:
                    self._jwt_token = resp.json().get("access_token")
                    return self._jwt_token
        except Exception:
            logger.warning("Forge auth failed", exc_info=True)
        return None

    def _auth_headers(self) -> dict[str, str]:
        if self._jwt_token:
            return {"Authorization": f"Bearer {self._jwt_token}"}
        return {}

    async def _api_get(self, path: str) -> dict | list | None:
        await self._ensure_auth()
        url = f"{self._forge_url}/api/v1{path}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=self._auth_headers())
                if resp.status_code == 401:
                    self._jwt_token = None
                    await self._ensure_auth()
                    resp = await client.get(url, headers=self._auth_headers())
                resp.raise_for_status()
                return resp.json()
        except Exception:
            logger.warning("API GET %s failed", path, exc_info=True)
            return None

    async def _service_get(self, base_url: str, path: str) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{base_url}{path}")
                resp.raise_for_status()
                return resp.json()
        except Exception:
            logger.warning("GET %s%s failed", base_url, path, exc_info=True)
            return None

    # ── Portfolio (every 60s) ───────────────────────────────────

    async def _portfolio_loop(self, queue: asyncio.Queue[Event]) -> None:
        while self._running:
            await asyncio.sleep(self._portfolio_interval)
            try:
                await self._poll_portfolio(queue)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Portfolio poll failed", exc_info=True)

    async def _poll_portfolio(self, queue: asyncio.Queue[Event]) -> None:
        pnl = await self._api_get("/trading/live-pnl")
        positions = await self._api_get("/trading/positions")
        if pnl is None and positions is None:
            return

        pos_list = []
        if isinstance(positions, list) and self._show_positions:
            for p in positions:
                pos_list.append({
                    "symbol": p.get("symbol", "?"),
                    "side": p.get("side", "?"),
                    "qty": p.get("quantity", 0),
                    "avg_price": p.get("avg_price", 0),
                    "ltp": p.get("ltp", 0),
                    "pnl": p.get("unrealized_pnl", 0),
                })

        data = {
            "net_pnl": pnl.get("net_pnl", 0) if isinstance(pnl, dict) else 0,
            "realized": pnl.get("realized_pnl", 0) if isinstance(pnl, dict) else 0,
            "unrealized": pnl.get("unrealized_pnl", 0) if isinstance(pnl, dict) else 0,
            "positions": pos_list,
        }

        if self._accumulator:
            self._accumulator.update_portfolio(data)

        event: Event = {
            "type": "portfolio",
            "tier": "",
            "timestamp": time.time(),
            "data": data,
        }
        await queue.put(event)

    # ── Dashboard (every 5 min) ─────────────────────────────────

    async def _dashboard_loop(self, queue: asyncio.Queue[Event]) -> None:
        while self._running:
            await asyncio.sleep(self._dashboard_interval)
            try:
                await self._poll_health(queue)
                await self._poll_strategies(queue)
                await self._poll_risk(queue)
                await self._poll_simulation(queue)
                await self._poll_brokers(queue)
                await self._poll_data(queue)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Dashboard poll failed", exc_info=True)

    async def _poll_health(self, queue: asyncio.Queue[Event]) -> None:
        scout = await self._service_get(self._scout_url, "/status")
        brain = await self._service_get(self._brain_url, "/status")
        forge = await self._api_get("/dashboard/summary")

        scout_str = f"{scout.get('ticks_received', '?')} ticks" if scout else "offline"
        brain_str = (
            f"{brain.get('active_strategies', '?')} strategies active, "
            f"kill_switch={brain.get('kill_switch', {}).get('triggered', '?')}"
        ) if brain else "offline"
        forge_str = f"{forge.get('orders_today', '?')} orders today" if isinstance(forge, dict) else "offline"

        system_data = {
            "Scout": scout_str,
            "Brain": brain_str,
            "Forge": forge_str,
        }
        if self._accumulator:
            self._accumulator.update_system(system_data)

        event: Event = {
            "type": "health",
            "tier": "",
            "timestamp": time.time(),
            "data": {"scout": scout_str, "brain": brain_str, "forge": forge_str},
        }
        await queue.put(event)

    async def _poll_strategies(self, queue: asyncio.Queue[Event]) -> None:
        data = await self._api_get("/analytics/by-strategy")
        if not isinstance(data, list):
            return
        strategies = sorted(data, key=lambda s: s.get("pnl", 0), reverse=True)
        top = strategies[: self._top_strategies]

        if self._accumulator:
            self._accumulator.update_strategies(top)

        event: Event = {
            "type": "strategy_board",
            "tier": "",
            "timestamp": time.time(),
            "data": {"strategies": top},
        }
        await queue.put(event)

    async def _poll_risk(self, queue: asyncio.Queue[Event]) -> None:
        var_data = await self._api_get("/risk/var")
        conc = await self._api_get("/risk/concentration")
        margin = await self._api_get("/reporting/margin")

        risk = {
            "var95": var_data.get("var_95", 0) if isinstance(var_data, dict) else 0,
            "var99": var_data.get("var_99", 0) if isinstance(var_data, dict) else 0,
            "hhi": conc.get("hhi", 0) if isinstance(conc, dict) else 0,
            "hhi_label": "diversified" if isinstance(conc, dict) and conc.get("hhi", 1) < 0.25 else "concentrated",
            "margin_pct": margin.get("margin_used_pct", 0) if isinstance(margin, dict) else 0,
        }

        if self._accumulator:
            self._accumulator.update_risk(risk)

        event: Event = {
            "type": "risk_summary",
            "tier": "",
            "timestamp": time.time(),
            "data": risk,
        }
        await queue.put(event)

    async def _poll_simulation(self, queue: asyncio.Queue[Event]) -> None:
        sessions = await self._api_get("/paper-trading/sessions")
        backtests = await self._api_get("/backtest/list")

        event: Event = {
            "type": "sim_status",
            "tier": "",
            "timestamp": time.time(),
            "data": {
                "paper_sessions": len(sessions) if isinstance(sessions, list) else 0,
                "backtests_done": len(backtests) if isinstance(backtests, list) else 0,
            },
        }
        await queue.put(event)

    async def _poll_brokers(self, queue: asyncio.Queue[Event]) -> None:
        data = await self._api_get("/brokers/")
        brokers = []
        if isinstance(data, list):
            for b in data:
                brokers.append({
                    "name": b.get("name", "?"),
                    "status": b.get("status", "?"),
                    "score": b.get("health_score", "?"),
                    "latency_ms": b.get("latency_ms", "?"),
                })
        event: Event = {
            "type": "broker_health",
            "tier": "",
            "timestamp": time.time(),
            "data": {"brokers": brokers},
        }
        await queue.put(event)

    async def _poll_data(self, queue: asyncio.Queue[Event]) -> None:
        data = await self._api_get("/market-data/status")
        if not isinstance(data, dict):
            data = {}
        event: Event = {
            "type": "data_pipeline",
            "tier": "",
            "timestamp": time.time(),
            "data": {
                "tick_count": data.get("tick_count", "?"),
                "gaps": data.get("gaps", 0),
                "last_candle": data.get("last_candle", "?"),
            },
        }
        await queue.put(event)
```

**Step 2: Verify import works**

Run: `cd services/monitor && python -c "from src.sources.api_reporter import ApiReporter; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add services/monitor/src/sources/api_reporter.py
git commit -m "feat(monitor): API reporter with JWT auth, portfolio + dashboard polling"
```

---

## Task 9: Metrics Scraper

**Files:**
- Create: `services/monitor/src/sources/metrics_scraper.py`

**Step 1: Write metrics_scraper.py**

`services/monitor/src/sources/metrics_scraper.py`:
```python
from __future__ import annotations

import asyncio
import logging
import re
import time

import httpx

from src.protocols import Event, StateStore

logger = logging.getLogger(__name__)

_COUNTER_RE = re.compile(r'^(\w+)\s+([\d.eE+\-]+)', re.MULTILINE)

# Prometheus metric names (from strategy-engine/src/metrics.py)
_GENERATED = "engine_signals_generated_total"
_REJECTED = "engine_signals_rejected_total"


def _parse_counters(text: str) -> dict[str, float]:
    """Extract counter values from Prometheus text format."""
    counters: dict[str, float] = {}
    for match in _COUNTER_RE.finditer(text):
        name, value = match.group(1), match.group(2)
        if name in (_GENERATED, _REJECTED):
            counters[name] = counters.get(name, 0) + float(value)
    return counters


class MetricsScraper:
    """Polls brain /metrics for Prometheus counters."""

    def __init__(
        self,
        brain_url: str,
        state: StateStore,
        poll_interval: int = 5,
        pipeline_interval: int = 60,
    ) -> None:
        self._brain_url = brain_url
        self._state = state
        self._poll_interval = poll_interval
        self._pipeline_interval = pipeline_interval
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self._last_pipeline_emit = 0.0

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        self._running = True
        self._task = asyncio.create_task(self._poll_loop(queue))

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()

    async def _poll_loop(self, queue: asyncio.Queue[Event]) -> None:
        while self._running:
            try:
                await self._scrape(queue)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Metrics scrape failed", exc_info=True)
            await asyncio.sleep(self._poll_interval)

    async def _scrape(self, queue: asyncio.Queue[Event]) -> None:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self._brain_url}/metrics")
                resp.raise_for_status()
                text = resp.text
        except Exception:
            logger.debug("Brain /metrics unavailable")
            return

        counters = _parse_counters(text)
        generated = counters.get(_GENERATED, 0)
        rejected = counters.get(_REJECTED, 0)

        # Check for new rejections
        prev_rejected_str = await self._state.get("metrics:rejected")
        prev_rejected = float(prev_rejected_str) if prev_rejected_str else 0
        if rejected > prev_rejected:
            delta = int(rejected - prev_rejected)
            for _ in range(min(delta, 5)):  # cap at 5 events per cycle
                event: Event = {
                    "type": "signal_rejected",
                    "tier": "",
                    "timestamp": time.time(),
                    "data": {
                        "strategy_id": "—",
                        "symbol": "—",
                        "reason": "ml_safety",
                    },
                }
                await queue.put(event)
        await self._state.set("metrics:rejected", str(rejected))
        await self._state.set("metrics:generated", str(generated))

        # Pipeline summary every 60s
        now = time.time()
        if now - self._last_pipeline_emit >= self._pipeline_interval:
            self._last_pipeline_emit = now
            event = {
                "type": "signal_pipeline",
                "tier": "",
                "timestamp": now,
                "data": {
                    "generated": int(generated),
                    "rejected": int(rejected),
                },
            }
            await queue.put(event)
```

**Step 2: Verify import works**

Run: `cd services/monitor && python -c "from src.sources.metrics_scraper import MetricsScraper; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add services/monitor/src/sources/metrics_scraper.py
git commit -m "feat(monitor): metrics scraper for Prometheus signal counters"
```

---

## Task 10: Main Entry Point

**Files:**
- Create: `services/monitor/src/main.py`

**Step 1: Write main.py**

`services/monitor/src/main.py`:
```python
from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys

from src.config import Settings
from src.event_router import EventRouter
from src.protocols import Event, StateStore
from src.sinks.cli_sink import CliSink
from src.sinks.telegram_sink import TelegramSink
from src.sources.api_reporter import ApiReporter
from src.sources.metrics_scraper import MetricsScraper
from src.sources.redis_subscriber import RedisSubscriber
from src.sources.redis_watcher import RedisWatcher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("hawkeye")


async def main() -> None:
    cfg = Settings()

    # Transport awareness warning
    if cfg.engine_order_transport == "stream":
        logger.warning(
            "ENGINE_ORDER_TRANSPORT=stream detected — orders flow via Redis Streams, "
            "not pub/sub. Order events (signal, ack) will NOT be visible to hawkeye."
        )

    # State store
    try:
        state = await StateStore.from_redis(cfg.redis_url, db=0)
        logger.info("StateStore connected to Redis DB 0")
    except Exception:
        logger.warning("Redis unavailable for state, using in-memory fallback")
        state = StateStore.in_memory()

    # Event queue
    queue: asyncio.Queue[Event] = asyncio.Queue()

    # Sinks
    cli = CliSink()
    sinks = [cli]

    telegram: TelegramSink | None = None
    if cfg.monitor_telegram_enabled and cfg.telegram_bot_token:
        telegram = TelegramSink(
            bot_token=cfg.telegram_bot_token,
            chat_id=cfg.telegram_chat_id,
            rate_limit=cfg.monitor_telegram_rate_limit,
            digest_interval=cfg.monitor_telegram_digest_interval,
        )
        await telegram.start()
        sinks.append(telegram)

    # Router
    router = EventRouter(sinks=sinks)

    # Sources
    redis_sub = RedisSubscriber(cfg.redis_url)
    redis_watcher = RedisWatcher(
        cfg.redis_url, state, cfg.monitor_regime_poll_interval,
    )
    api_reporter = ApiReporter(
        forge_url=cfg.forge_url,
        scout_url=cfg.scout_url,
        brain_url=cfg.brain_url,
        api_user=cfg.monitor_api_user,
        api_password=cfg.monitor_api_password,
        portfolio_interval=cfg.monitor_portfolio_interval,
        dashboard_interval=cfg.monitor_dashboard_interval,
        top_strategies=cfg.monitor_top_strategies,
        show_positions=cfg.monitor_show_positions,
    )
    if telegram:
        api_reporter.set_accumulator(telegram.accumulator)

    metrics = MetricsScraper(
        brain_url=cfg.brain_url,
        state=state,
        poll_interval=cfg.monitor_metrics_poll_interval,
    )

    # Start sources
    await redis_sub.start(queue)
    await redis_watcher.start(queue)
    await api_reporter.start(queue)
    await metrics.start(queue)

    logger.info(
        "Hawkeye monitor started \u2014 watching 10 channels, "
        "12 Redis keys, polling 15 APIs (27 event types)"
    )

    if telegram:
        try:
            await telegram._send("Hawkeye monitor online")
        except Exception:
            pass

    # Shutdown handler
    stop_event = asyncio.Event()

    def _shutdown(sig: int, frame: object) -> None:
        logger.info("Received signal %s, shutting down...", sig)
        stop_event.set()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    # Run router until shutdown
    router_task = asyncio.create_task(router.run(queue))
    await stop_event.wait()

    # Graceful shutdown
    logger.info("Shutting down hawkeye...")
    await redis_sub.stop()
    await redis_watcher.stop()
    await api_reporter.stop()
    await metrics.stop()
    router_task.cancel()

    # Drain remaining events
    while not queue.empty():
        event = queue.get_nowait()
        for sink in sinks:
            try:
                await sink.emit(event)
            except Exception:
                pass

    for sink in sinks:
        await sink.close()

    await state.close()
    logger.info("Hawkeye monitor stopped")


if __name__ == "__main__":
    asyncio.run(main())
```

**Step 2: Verify syntax**

Run: `cd services/monitor && python -c "import ast; ast.parse(open('src/main.py').read()); print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add services/monitor/src/main.py
git commit -m "feat(monitor): main entry point with graceful shutdown"
```

---

## Task 11: Dockerfile + Docker Compose

**Files:**
- Create: `services/monitor/Dockerfile`
- Modify: `infrastructure/docker/docker-compose.yml` (append monitor service)

**Step 1: Create Dockerfile**

`services/monitor/Dockerfile`:
```dockerfile
# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
ARG DEPS_BASE=chetak/deps-base:dev
FROM ${DEPS_BASE} AS builder
WORKDIR /build

# Install service dependencies (BuildKit cache mount)
COPY services/monitor/requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/monitor/src/ ./src/

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import redis; r=redis.from_url('${REDIS_URL:-redis://pulse:6379}/0'); r.ping()" || exit 1

RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser

CMD ["python", "-m", "src.main"]
```

**Step 2: Add monitor service to docker-compose.yml**

Append after the `messenger` service block (around line 783). Find the last service before `networks:` and add before it:

```yaml
  # Hawkeye Monitor (real-time trading decision dashboard) -- "monitor"
  # Only starts with: docker compose --profile monitor up -d
  monitor:
    profiles: [ "monitor" ]
    build:
      context: ../..
      dockerfile: services/monitor/Dockerfile
    image: chetak/monitor:dev
    container_name: chetak-monitor
    environment:
      REDIS_URL: redis://pulse:6379
      TELEGRAM_BOT_TOKEN: ${TELEGRAM_BOT_TOKEN:-}
      TELEGRAM_CHAT_ID: ${TELEGRAM_CHAT_ID:-}
      MONITOR_API_USER: ${ADMIN_USER:-admin}
      MONITOR_API_PASSWORD: ${ADMIN_PASSWORD:-admin123}
      SCOUT_URL: http://scout:8001
      BRAIN_URL: http://brain:8002
      FORGE_URL: http://forge:8000
      MONITOR_PORTFOLIO_INTERVAL: ${MONITOR_PORTFOLIO_INTERVAL:-60}
      MONITOR_DASHBOARD_INTERVAL: ${MONITOR_DASHBOARD_INTERVAL:-300}
      MONITOR_TELEGRAM_DIGEST_INTERVAL: ${MONITOR_TELEGRAM_DIGEST_INTERVAL:-900}
      MONITOR_TOP_STRATEGIES: ${MONITOR_TOP_STRATEGIES:-5}
      MONITOR_SHOW_POSITIONS: ${MONITOR_SHOW_POSITIONS:-true}
      MONITOR_METRICS_POLL_INTERVAL: ${MONITOR_METRICS_POLL_INTERVAL:-5}
      ENGINE_ORDER_TRANSPORT: ${ENGINE_ORDER_TRANSPORT:-}
      TZ: Asia/Kolkata
    depends_on:
      pulse:
        condition: service_healthy
      forge:
        condition: service_healthy
      brain:
        condition: service_healthy
    networks:
      - chetak-infra
      - chetak-app
    restart: unless-stopped
    deploy:
      resources:
        limits:
          cpus: "0.5"
          memory: 256M
```

**Step 3: Commit**

```bash
git add services/monitor/Dockerfile
git add infrastructure/docker/docker-compose.yml
git commit -m "feat(monitor): Dockerfile and docker-compose service definition"
```

---

## Task 12: Verify All Tests Pass

**Step 1: Install dev dependencies locally**

```bash
cd services/monitor && pip install -r requirements.txt pytest pytest-asyncio
```

**Step 2: Run all monitor tests**

```bash
cd services/monitor && python -m pytest tests/ -v
```

Expected: All tests pass (~20 tests across 3 files)

**Step 3: Verify no regressions in other services**

```bash
cd ../.. && bash scripts/ci-local.sh --skip-frontend
```

Expected: All existing tests still pass

**Step 4: Commit any fixes if needed**

---

## Task 13: Update CLAUDE.md + CHANGELOG

**Files:**
- Modify: `CLAUDE.md` (add monitor to Quick Reference table + test baseline)
- Modify: `CHANGELOG.md`
- Modify: `docs/design/IMPLEMENTATION_STATUS.md`

**Step 1: Add monitor to Quick Reference table in root CLAUDE.md**

Add row after Telegram Bot:
```
| 12 | Monitor | **hawkeye** | — | `services/monitor/src/` |
```

**Step 2: Add to Test Count Baseline**

Add row:
```
| Monitor (hawkeye) | ~20 | `cd services/monitor && pytest tests/ -v` |
```

Update total accordingly.

**Step 3: Update CHANGELOG.md**

```markdown
## [Unreleased]

### Added
- **Hawkeye Monitor Bot** (`services/monitor/`): 27-event real-time trading decision monitor
  - 4 input subsystems: Redis subscriber (10 channels), Redis key watcher, API reporter (15 endpoints), Metrics scraper
  - 2 output sinks: CLI (colored stdout with penalty bars) + Telegram (rate-limited alerts + 15-min dashboard digest)
  - Plugin-based Source/Sink protocol architecture
  - StateStore with Redis persistence (DB 0) for restart resilience
  - Docker profile: `docker compose --profile monitor up -d`
```

**Step 4: Commit**

```bash
git add CLAUDE.md CHANGELOG.md docs/design/IMPLEMENTATION_STATUS.md
git commit -m "docs: add hawkeye monitor to platform docs and changelog"
```

---

## Summary

| Task | Files | Tests | Description |
|------|-------|-------|-------------|
| 1 | 5 created | 0 | Scaffold + config |
| 2 | 2 created | 4 | Protocols, Event, StateStore |
| 3 | 2 created | 14 | CLI sink with colors + penalty bars |
| 4 | 2 created | 8 | Telegram sink with rate limiter + digest |
| 5 | 2 created | 7 | Event router with tier classification |
| 6 | 1 created | 0 | Redis subscriber (10 channels) |
| 7 | 1 created | 0 | Redis key watcher (regime, ML, sector) |
| 8 | 1 created | 0 | API reporter (JWT auth, 15 endpoints) |
| 9 | 1 created | 0 | Metrics scraper (Prometheus regex) |
| 10 | 1 created | 0 | Main entry point |
| 11 | 2 created/modified | 0 | Dockerfile + docker-compose |
| 12 | 0 | verify all | Integration verification |
| 13 | 3 modified | 0 | CLAUDE.md + CHANGELOG |
| **Total** | **~18 files** | **~33 tests** | **13 tasks, ~13 commits** |
