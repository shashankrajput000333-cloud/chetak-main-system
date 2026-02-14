import { useEffect, useMemo } from "react";
import { useMarketStore, type TickData } from "@/stores/marketStore";
import { useWebSocket } from "./useWebSocket";

interface UseMarketDataReturn {
  ticks: Record<string, TickData>;
  isStale: boolean;
}

const MARKET_START_HOUR = 9;
const MARKET_START_MINUTE = 15;
const MARKET_END_HOUR = 15;
const MARKET_END_MINUTE = 30;
const STALE_THRESHOLD_MS = 60000; // 60 seconds

function isMarketHours(): boolean {
  const now = new Date();
  const istOffset = 5.5 * 60 * 60 * 1000; // IST is UTC+5:30
  const istTime = new Date(now.getTime() + istOffset);
  
  const hour = istTime.getUTCHours();
  const minute = istTime.getUTCMinutes();
  
  const currentMinutes = hour * 60 + minute;
  const startMinutes = MARKET_START_HOUR * 60 + MARKET_START_MINUTE;
  const endMinutes = MARKET_END_HOUR * 60 + MARKET_END_MINUTE;
  
  return currentMinutes >= startMinutes && currentMinutes <= endMinutes;
}

export function useMarketData(symbols: string[]): UseMarketDataReturn {
  const { subscribe, unsubscribe, isConnected } = useWebSocket();
  const ticks = useMarketStore((state) => state.ticks);
  const addToWatchlist = useMarketStore((state) => state.addToWatchlist);
  const removeFromWatchlist = useMarketStore((state) => state.removeFromWatchlist);

  // Subscribe/unsubscribe on symbol changes
  useEffect(() => {
    if (!isConnected || symbols.length === 0) {
      return;
    }

    // Add symbols to watchlist
    symbols.forEach((symbol) => addToWatchlist(symbol));

    // Subscribe to ticks
    subscribe("ticks", symbols);

    return () => {
      // Unsubscribe from ticks
      unsubscribe("ticks", symbols);

      // Remove symbols from watchlist
      symbols.forEach((symbol) => removeFromWatchlist(symbol));
    };
  }, [symbols, isConnected, subscribe, unsubscribe, addToWatchlist, removeFromWatchlist]);

  // Filter ticks to only include requested symbols
  const filteredTicks = useMemo(() => {
    const result: Record<string, TickData> = {};
    symbols.forEach((symbol) => {
      const tick = ticks.get(symbol);
      if (tick) {
        result[symbol] = tick;
      }
    });
    return result;
  }, [ticks, symbols]);

  // Check if data is stale (no tick for 60s during market hours)
  const isStale = useMemo(() => {
    if (!isMarketHours() || symbols.length === 0) {
      return false;
    }

    const now = Date.now();

    // Check if any subscribed symbol has a stale tick
    return symbols.some((symbol) => {
      const tick = ticks.get(symbol);
      if (!tick) {
        return true; // No data yet
      }

      const tickTime = tick.timestamp;
      return now - tickTime > STALE_THRESHOLD_MS;
    });
  }, [ticks, symbols]);

  return {
    ticks: filteredTicks,
    isStale,
  };
}
