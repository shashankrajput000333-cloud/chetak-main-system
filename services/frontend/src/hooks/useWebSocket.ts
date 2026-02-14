import { useEffect } from "react";
import { wsClient } from "@/api/websocket";
import { useAuthStore } from "@/stores/authStore";
import { useConnectionStore } from "@/stores/connectionStore";

interface UseWebSocketReturn {
  isConnected: boolean;
  subscribe: (channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]) => void;
  unsubscribe: (channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]) => void;
}

export function useWebSocket(): UseWebSocketReturn {
  const token = useAuthStore((state) => state.token);
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const status = useConnectionStore((state) => state.status);

  useEffect(() => {
    if (isAuthenticated && token) {
      wsClient.connect(token);
    }

    return () => {
      wsClient.disconnect();
    };
  }, [isAuthenticated, token]);

  const subscribe = (channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]) => {
    wsClient.subscribe(channel, symbols);
  };

  const unsubscribe = (channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]) => {
    wsClient.unsubscribe(channel, symbols);
  };

  return {
    isConnected: status === "connected",
    subscribe,
    unsubscribe,
  };
}
