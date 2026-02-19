# Design Document: Kill Switch V2 (Runtime Hardening)

**Status:** Draft
**Author:** Chetak Architect Agent
**Date:** 2026-02-20

## 1. Problem Statement
The current kill switch in `engine.py` relies on the main `asyncio` event loop:
```python
try:
    await asyncio.wait_for(self.heartbeat(), timeout=5.0)
except asyncio.TimeoutError:
    self.trigger_kill_switch()
```
**Risk:** If the event loop is blocked (CPU starvation, massive GC pause, infinite loop in a strategy), `wait_for` will **NOT** raise `TimeoutError` in time. The detailed check happens *after* the loop unblocks, potentially seconds too late.

## 2. Proposed Solution
Decouple the "Liveness Check" from the "Main Work Loop".

### Option A: Threaded Watchdog (Python)
Use a separate `threading.Thread` that monitors a `last_heartbeat` timestamp updated by the main loop.
-   **Pros:** Simple, shares memory.
-   **Cons:** Python threads are still subject to GIL. If main thread holds GIL (e.g., heavy math), watchdog thread won't run.

### Option B: Sidecar Watchdog (Recommended) ✅
A completely separate process (Python or simple Shell script) that monitors a file or Redis key.

## 3. Architecture (Sidecar Approach)

### Logic
1.  **Main Engine**:
    -   Every successful `_evaluate_tick` cycle, write current timestamp to `/dev/shm/chetak_heartbeat`.
    -   This is a memory-mapped file (instantly visible, no I/O latency).
2.  **Watchdog Process**:
    -   Runs in a separate container or parallel process.
    -   Loop every 1s:
        -   Read `/dev/shm/chetak_heartbeat`.
        -   `delta = now - read_timestamp`.
        -   If `delta > 5.0s`:
            -   **Hard Kill**: Send `SIGTERM` to Engine PID.
            -   **Safe Mode**: Publish `killswitch:active` to Redis (so OMS stops accepting orders).
            -   **Alert**: Send Telegram "Hard Kill triggered due to Engine Freeze".

### 4. Implementation Details

#### Heartbeat Writer (Engine)
```python
class LivenessBeacon:
    def __init__(self, path="/dev/shm/chetak_heartbeat"):
        self.mmap = ... # setup mmap
    def beat(self):
        self.mmap.write(time.time_ns())
```

#### Watchdog Script (`scripts/watchdog.py`)
```python
while True:
    last_beat = read_mmap()
    if time.time() - last_beat > 5.0:
        os.kill(engine_pid, signal.SIGTERM)
        redis.publish("killswitch", "active")
    sleep(1)
```

## 5. Integration
-   Add `watchdog` service to `docker-compose.yml` (depends_on `brain`).
-   Mount shared volume `/dev/shm` (Linux) or a tmp volume.

## 6. Recovery
-   Docker `restart_policy: on-failure`.
-   When Engine restarts, it checks `killswitch:active` status in Redis. If active, it stays in `SAFE_MODE` until manual intervention.
