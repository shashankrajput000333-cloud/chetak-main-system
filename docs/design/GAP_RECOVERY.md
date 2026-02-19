# Design Document: Real-Time Gap Recovery Service

**Status:** Draft
**Author:** Chetak Architect Agent
**Date:** 2026-02-20

## 1. Problem Statement
The current `OptimizedFeedProcessor` detects sequence gaps (e.g., Tick 100 -> Tick 102) but handles them passively:
1.  Logs a warning (`GAP detected`).
2.  Records the gap for an EOD backfill worker.
3.  **Impact:** Strategies trade on incomplete data. A missing tick (101) could be the trigger for a Stop Loss or Entry.

## 2. Proposed Solution
Implement a **Reactive Gap Recovery** mechanism within the `feed-processor` using a "Pause & Fetch" strategy.

## 3. Architecture

### Components
1.  **`GapDetector` (Existing)**: logic in `processor.py` that tracks sequence numbers.
2.  **`GapFetcher` (New)**: A standalone async class that wraps broker HTTP History APIs.
3.  **`StashBuffer` (New)**: An in-memory `deque` to hold "future" ticks (102, 103) while waiting for the gap (101) to be filled.

### Workflow
1.  **Detection**: `GapDetector` sees Seq 100 -> 102.
2.  **Pause**:
    -   The processor enters `PAUSED` state.
    -   Tick 102 is pushed to `StashBuffer`.
3.  **Fetch**:
    -   `GapFetcher` calls `GET /history?from=t_100&to=t_102`.
    -   *Optimization:* Broker HTTP APIs often have 500ms+ latency. We can try querying **Redis Stream** (if multi-broker setup) or **Peer Backup** first.
    -   *Fallback:* If HTTP fails, proceed with "Gap" flag.
4.  **Replay & Resume**:
    -   If Tick 101 is found, emit logic: `emit(101) -> emit(102)`.
    -   If not found, emit `SyntheticTick(101)` (marked invalid) or just jump.
    -   Flush `StashBuffer`.
    -   Resume real-time processing.

## 4. Implementation Details

### Latency Budget
-   **Max Wait Time**: 2000ms. If gap not filled in 2s, give up and resume (HFT is time-sensitive; old data is worse than no data).

### Broker API Limits
-   **Rate Limiting**: Fyers/Zerodha have strict HTTP limits (e.g., 10 req/sec).
-   **Circuit Breaker**: `GapFetcher` must have a circuit breaker. If >5 gaps/min, disable auto-recovery to prevent API ban.

## 5. Interface Definition
```python
class GapRecoveryService:
    async def recover(self, symbol: str, start_seq: int, end_seq: int) -> list[Tick]:
        """
        Attempts to fetch missing ticks.
        Returns empty list if failed/timeout.
        """
        pass
```
