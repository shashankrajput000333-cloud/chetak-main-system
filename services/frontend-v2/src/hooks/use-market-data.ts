import { useEffect } from "react";
import { wsManager } from "@/api/websocket";
import { useMarketStore } from "@/stores/market.store";

export function useMarketData(symbols: string[]) {
  const ticks = useMarketStore((s) => s.ticks);

  useEffect(() => {
    if (symbols.length === 0) return;
    wsManager.subscribe("ticks", symbols);
    return () => { wsManager.unsubscribe("ticks", symbols); };
  }, [symbols.join(",")]);

  return { ticks };
}
