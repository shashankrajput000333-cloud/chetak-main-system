# M3 Strategy Kill Switch Listener + Docker Verification

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Wire the brain-side `killswitch:strategy` listener so per-strategy halt/resume commands from forge reach the engine, then verify the full Docker stack after M3 merge.

**Architecture:** Forge publishes `{"action": "halt"|"resume", "strategy_id": ..., "reason": ...}` to `killswitch:strategy` Redis channel (DB 2) from `POST /risk/strategies/{id}/halt|resume`. Brain's `KillSwitchSync` subscribes and calls `KillSwitch.halt_strategy()` / `resume_strategy()`. The global kill switch (`killswitch:state` on DB 5) is already bidirectional — this adds the per-strategy channel.

**Tech Stack:** Python 3.12, asyncio, Redis pub/sub (DB 2), orjson, pytest

---

## Task 1: Wire `killswitch:strategy` Listener in Brain

**Files:**
- Modify: `services/strategy-engine/src/communication/kill_switch_sync.py`
- Modify: `services/strategy-engine/src/main.py:112-127` (start listener), `:257-258` (stop)
- Test: `services/strategy-engine/tests/test_strategy_kill_switch.py` (new)

**Context:** `KillSwitchSync` currently only listens to `killswitch:state` (global, DB 5). Forge's halt/resume API (`risk.py:377,405`) publishes to `killswitch:strategy` (DB 2). The `KillSwitch` class already has `halt_strategy(strategy_id, reason)` and `resume_strategy(strategy_id)` — we just need to receive the Redis messages and call them.

**Message format** (published by forge `services/backend/src/api/v1/endpoints/risk.py:377-410`):
```json
{"action": "halt", "strategy_id": "momentum_1", "reason": "testing", "triggered_by": "api:admin"}
{"action": "resume", "strategy_id": "momentum_1", "triggered_by": "api:admin"}
```

### Step 1: Write the failing tests

Create `services/strategy-engine/tests/test_strategy_kill_switch.py`:

```python
"""Tests for per-strategy kill switch listener (killswitch:strategy channel)."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest

from src.communication.kill_switch_sync import KillSwitchSync


def _make_kill_switch():
    ks = MagicMock()
    ks.halt_strategy = MagicMock()
    ks.resume_strategy = MagicMock()
    return ks


def _make_pubsub_message(action: str, strategy_id: str, **extra) -> dict:
    """Build a Redis pub/sub message dict."""
    payload = {"action": action, "strategy_id": strategy_id, **extra}
    return {"type": "message", "data": orjson.dumps(payload)}


class TestStrategyKillSwitchListener:
    """Tests for _listen_strategy_channel()."""

    @pytest.mark.asyncio
    async def test_halt_message_calls_halt_strategy(self) -> None:
        """Halt action calls kill_switch.halt_strategy(sid, reason)."""
        ks = _make_kill_switch()
        mock_redis = AsyncMock()
        mock_pubsub = AsyncMock()

        messages = [
            {"type": "subscribe", "data": None},
            _make_pubsub_message("halt", "momentum_1", reason="testing", triggered_by="api:admin"),
        ]
        msg_iter = iter(messages)

        async def _listen_gen():
            for m in msg_iter:
                yield m

        mock_pubsub.subscribe = AsyncMock()
        mock_pubsub.listen = _listen_gen
        mock_redis.pubsub = MagicMock(return_value=mock_pubsub)

        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(return_value=mock_redis)

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5)
        # _listen_strategy_channel uses session_redis_db (DB 2), not redis_db (DB 5)
        sync._session_redis_db = 2
        mock_mgr.get = AsyncMock(return_value=mock_redis)

        # Run listener — it will process the two messages then StopAsyncIteration exits
        await sync._listen_strategy_channel()

        ks.halt_strategy.assert_called_once_with("momentum_1", "testing")

    @pytest.mark.asyncio
    async def test_resume_message_calls_resume_strategy(self) -> None:
        """Resume action calls kill_switch.resume_strategy(sid)."""
        ks = _make_kill_switch()
        mock_redis = AsyncMock()
        mock_pubsub = AsyncMock()

        messages = [
            {"type": "subscribe", "data": None},
            _make_pubsub_message("resume", "momentum_1", triggered_by="api:admin"),
        ]

        async def _listen_gen():
            for m in iter(messages):
                yield m

        mock_pubsub.subscribe = AsyncMock()
        mock_pubsub.listen = _listen_gen
        mock_redis.pubsub = MagicMock(return_value=mock_pubsub)

        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(return_value=mock_redis)

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5)
        sync._session_redis_db = 2

        await sync._listen_strategy_channel()

        ks.resume_strategy.assert_called_once_with("momentum_1")

    @pytest.mark.asyncio
    async def test_unknown_action_ignored(self) -> None:
        """Unknown action does not call halt or resume."""
        ks = _make_kill_switch()
        mock_redis = AsyncMock()
        mock_pubsub = AsyncMock()

        messages = [
            {"type": "subscribe", "data": None},
            _make_pubsub_message("restart", "momentum_1"),
        ]

        async def _listen_gen():
            for m in iter(messages):
                yield m

        mock_pubsub.subscribe = AsyncMock()
        mock_pubsub.listen = _listen_gen
        mock_redis.pubsub = MagicMock(return_value=mock_pubsub)

        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(return_value=mock_redis)

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5)
        sync._session_redis_db = 2

        await sync._listen_strategy_channel()

        ks.halt_strategy.assert_not_called()
        ks.resume_strategy.assert_not_called()

    @pytest.mark.asyncio
    async def test_redis_error_swallowed(self) -> None:
        """Redis connection error does not crash — logged and exits."""
        ks = _make_kill_switch()
        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(side_effect=ConnectionError("Redis down"))

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5)
        sync._session_redis_db = 2

        # Should not raise
        await sync._listen_strategy_channel()

        ks.halt_strategy.assert_not_called()
```

### Step 2: Run tests to verify they fail

Run: `cd services/strategy-engine && python -m pytest tests/test_strategy_kill_switch.py -v`
Expected: FAIL — `AttributeError: 'KillSwitchSync' object has no attribute '_session_redis_db'` or `'_listen_strategy_channel'`

### Step 3: Write the implementation

Modify `services/strategy-engine/src/communication/kill_switch_sync.py`.

**3a. Update module docstring** (line 1-8) to mention strategy channel:

Replace:
```python
"""Kill switch synchronization for Strategy Engine (Pod 6).

Bidirectional sync via Redis pub/sub channel ``killswitch:state``:
- Broadcasts engine kill switch events to OMS
- Listens for OMS kill switch events and halts engine

Redis channel: ``killswitch:state``
"""
```

With:
```python
"""Kill switch synchronization for Strategy Engine (Pod 6).

Two Redis pub/sub channels:
- ``killswitch:state`` (DB 5): Bidirectional global kill switch (OMS ↔ Engine)
- ``killswitch:strategy`` (DB 2): Per-strategy halt/resume from forge API
"""
```

**3b. Add strategy channel constant** after line 24:

```python
_STRATEGY_CHANNEL = "killswitch:strategy"
```

**3c. Update `__init__`** to accept `session_redis_db` and add task field. Replace lines 30-39:

```python
    def __init__(
        self,
        kill_switch: KillSwitch,
        redis_manager: RedisManager,
        redis_db: int = 5,
        session_redis_db: int = 2,
    ) -> None:
        self._kill_switch = kill_switch
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._session_redis_db = session_redis_db
        self._listen_task: asyncio.Task | None = None
        self._strategy_listen_task: asyncio.Task | None = None
```

**3d. Add `start_strategy_listener` method** after `start_listener()` (after line 67):

```python
    async def start_strategy_listener(self) -> None:
        """Start listening for per-strategy halt/resume events."""
        self._strategy_listen_task = asyncio.create_task(
            self._listen_strategy_channel(), name="ks-strategy-listener",
        )
```

**3e. Update `stop()`** to cancel both tasks. Replace lines 69-75:

```python
    async def stop(self) -> None:
        for task in (self._listen_task, self._strategy_listen_task):
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
```

**3f. Add `_listen_strategy_channel` method** at the end of the class (after line 111):

```python
    async def _listen_strategy_channel(self) -> None:
        """Listen for per-strategy halt/resume on ``killswitch:strategy`` (DB 2)."""
        try:
            redis = await self._redis_manager.get(self._session_redis_db, decode_responses=True)
            pubsub = redis.pubsub()
            await pubsub.subscribe(_STRATEGY_CHANNEL)
            logger.info("Strategy kill switch listener started on channel: %s", _STRATEGY_CHANNEL)
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = orjson.loads(message["data"])
                    action = data.get("action")
                    strategy_id = data.get("strategy_id")
                    if not strategy_id:
                        continue
                    if action == "halt":
                        reason = data.get("reason", "api")
                        self._kill_switch.halt_strategy(strategy_id, reason)
                        logger.warning(
                            "Strategy %s HALTED via API: reason=%s triggered_by=%s",
                            strategy_id, reason, data.get("triggered_by"),
                        )
                    elif action == "resume":
                        self._kill_switch.resume_strategy(strategy_id)
                        logger.info(
                            "Strategy %s RESUMED via API: triggered_by=%s",
                            strategy_id, data.get("triggered_by"),
                        )
                    else:
                        logger.debug("Unknown strategy kill switch action: %s", action)
                except Exception:
                    logger.exception("Error processing strategy kill switch event")
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Strategy kill switch listener failed")
```

### Step 4: Run tests to verify they pass

Run: `cd services/strategy-engine && python -m pytest tests/test_strategy_kill_switch.py -v`
Expected: 4 passed

### Step 5: Wire in main.py

**5a.** In `services/strategy-engine/src/main.py`, after line 123 (`await kill_switch_sync.start_listener()`), add:

```python
            await kill_switch_sync.start_strategy_listener()
            logger.info("Strategy kill switch listener started (killswitch:strategy)")
```

**5b.** The `KillSwitchSync` constructor at line 119-122 needs the session DB. Update it from:

```python
            kill_switch_sync = KillSwitchSync(
                kill_switch=engine._kill_switch,
                redis_manager=engine._redis_manager,
            )
```

To:

```python
            kill_switch_sync = KillSwitchSync(
                kill_switch=engine._kill_switch,
                redis_manager=engine._redis_manager,
                session_redis_db=config.redis_session_db,
            )
```

No changes needed in `stop()` at line 257-258 — `kill_switch_sync.stop()` already cancels both tasks.

### Step 6: Run full engine tests

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: 318 passed (314 existing + 4 new)

### Step 7: Commit

```bash
git add services/strategy-engine/src/communication/kill_switch_sync.py \
       services/strategy-engine/src/main.py \
       services/strategy-engine/tests/test_strategy_kill_switch.py
git commit -m "feat(brain): wire killswitch:strategy listener for per-strategy halt/resume

KillSwitchSync now subscribes to killswitch:strategy (Redis DB 2) in
addition to killswitch:state (DB 5). Forge halt/resume API publishes
to this channel; brain calls KillSwitch.halt_strategy()/resume_strategy().

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 2: Update Documentation

**Files:**
- Modify: `services/strategy-engine/CLAUDE.md` (remove gotcha, update wiring table)
- Modify: `CLAUDE.md` (update Redis Pub/Sub table)
- Modify: `.specs/project/ROADMAP.md` (mark listener as done)

### Step 1: Update engine CLAUDE.md

**1a.** In the Cross-Service Wiring table, change `killswitch:strategy` row from:
```
| `killswitch:strategy` (Redis DB 2) | Forge → Brain (pending) | Per-strategy halt/resume — **listener not yet wired** |
```
To:
```
| `killswitch:strategy` (Redis DB 2) | Forge → Brain | Per-strategy halt/resume |
```

**1b.** In the Gotchas section, remove or update the `killswitch:strategy` gotcha. Change:
```
- **`killswitch:strategy` listener not wired**: Forge publishes halt/resume messages to `killswitch:strategy` channel, but brain has NO subscriber yet. `KillSwitch.halt_strategy()`/`resume_strategy()` exist internally. Needs a `_listen_strategy_channel()` method in `kill_switch_sync.py` (M3+ follow-up).
```
To:
```
- **`killswitch:strategy` listener wired**: Brain subscribes to `killswitch:strategy` (DB 2) via `KillSwitchSync.start_strategy_listener()`. Forge publishes halt/resume from API. Global kill switch remains on `killswitch:state` (DB 5).
```

**1c.** Update engine test count from `314` to `318`.

### Step 2: Update root CLAUDE.md

In the Redis Pub/Sub Channels table, update the `killswitch:strategy` row's "Used By" from `Backend API → Strategy Engine (pending)` to `Backend API → Strategy Engine`.

### Step 3: Update ROADMAP.md

In M3 Remaining > Risk Hardening, change:
```
- Wire `killswitch:strategy` listener in brain (forge publishes, nothing listens yet)
```
To:
```
- ~~Wire `killswitch:strategy` listener in brain~~ DONE (KillSwitchSync.start_strategy_listener())
```

### Step 4: No separate commit — batch with Task 3

---

## Task 3: Run CI + Docker Verification

### Step 1: Run CI

```bash
cd /c/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system
bash scripts/ci-local.sh --skip-frontend
```

Expected: ~948 tests pass (944 previous + 4 new strategy kill switch tests)

### Step 2: If CI fails, fix before proceeding

### Step 3: Check if Docker is available

```bash
docker ps --format "table {{.Names}}\t{{.Status}}" 2>/dev/null | head -20
```

### Step 4: If Docker is running, run verification

```bash
bash scripts/docker-verify.sh --skip-build
```

### Step 5: If Docker is not running, skip (note in commit message)

### Step 6: Commit docs + any fixes

```bash
git add services/strategy-engine/CLAUDE.md \
       CLAUDE.md \
       .specs/project/ROADMAP.md \
       docs/plans/2026-02-28-m3-strategy-listener-docker-verify.md
git commit -m "docs: mark killswitch:strategy listener as wired, update test counts

Brain now subscribes to killswitch:strategy (DB 2). Updated:
- Engine CLAUDE.md: wiring table, gotcha, test count 314→318
- Root CLAUDE.md: Redis pub/sub table
- ROADMAP: marked listener as DONE

CI: ~948 tests pass. Docker: [skipped|passed].

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Summary

| Task | What | Files | New Tests |
|------|------|-------|-----------|
| 1 | Wire killswitch:strategy listener | 3 | 4 |
| 2 | Update documentation | 3 | 0 |
| 3 | CI + Docker verification | 0 | 0 |
| **Total** | | **6** (+ plan file) | **4** |

**What's NOT in this plan** (deferred):
- GrpcOMSGateway stubs (dead code, OMS_MODE=remote not wired)
- Engine-side halt/resume broadcasting back to forge (one-way is sufficient for operator control)
- Automated Docker testing in CI (tracked in ROADMAP as a future item)
