/**
 * useTickBatch — batches WebSocket tick updates to max 4 renders/second.
 * Accumulates ticks in a ref, flushes to Zustand on requestAnimationFrame.
 * Prevents re-render storms during high-frequency tick data.
 */
import { useEffect, useRef, useCallback } from "react";
import { useMarketStore, type TickData } from "@/stores/marketStore";

const MIN_FLUSH_INTERVAL_MS = 250; // 4 fps max

export function useTickBatch(): (tick: TickData) => void {
  const updateTick = useMarketStore((s) => s.updateTick);
  const bufferRef = useRef<Map<string, TickData>>(new Map());
  const lastFlushRef = useRef(0);
  const rafRef = useRef(0);

  const flush = useCallback(() => {
    const buffer = bufferRef.current;
    if (buffer.size === 0) return;

    // Apply all buffered ticks in one batch
    for (const tick of buffer.values()) {
      updateTick(tick);
    }
    buffer.clear();
    lastFlushRef.current = performance.now();
  }, [updateTick]);

  const enqueueTick = useCallback(
    (tick: TickData) => {
      bufferRef.current.set(tick.symbol, tick);

      const now = performance.now();
      const elapsed = now - lastFlushRef.current;

      if (elapsed >= MIN_FLUSH_INTERVAL_MS) {
        // Enough time passed — flush immediately on next frame
        cancelAnimationFrame(rafRef.current);
        rafRef.current = requestAnimationFrame(flush);
      } else if (!rafRef.current) {
        // Schedule flush after remaining interval
        rafRef.current = requestAnimationFrame(flush);
      }
    },
    [flush],
  );

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      cancelAnimationFrame(rafRef.current);
    };
  }, []);

  return enqueueTick;
}
