import { useEffect, useRef, useState, useCallback } from "react";
import { wsManager } from "@/api/ws";
import { useConnectionStore } from "@/stores/connection.store";

/**
 * useWebSocket — Subscribe to a WebSocket channel with auto-cleanup.
 *
 * @param channel - Channel name (e.g. "orders", "positions", "ticks:NSE:RELIANCE", "decisions")
 * @returns { data, isConnected, subscribe, unsubscribe }
 */
export function useWebSocket<T = unknown>(channel: string | null) {
  const [data, setData] = useState<T | null>(null);
  const status = useConnectionStore((s) => s.status);
  const isConnected = status === "connected";
  const channelRef = useRef(channel);

  useEffect(() => {
    channelRef.current = channel;
  }, [channel]);

  useEffect(() => {
    if (!channel) return;

    wsManager.subscribe(channel);
    const unsub = wsManager.on(channel, (incoming: unknown) => {
      setData(incoming as T);
    });

    return () => {
      unsub();
      wsManager.unsubscribe(channel);
    };
  }, [channel]);

  const subscribe = useCallback(
    (ch: string) => wsManager.subscribe(ch),
    [],
  );

  const unsubscribe = useCallback(
    (ch: string) => wsManager.unsubscribe(ch),
    [],
  );

  return { data, isConnected, subscribe, unsubscribe };
}
