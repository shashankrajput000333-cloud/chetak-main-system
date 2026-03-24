import { useEffect, useRef } from "react";
import { useAuthStore } from "@/stores/auth.store";
import { wsManager } from "@/api/websocket";

export function useWebSocket() {
  const token = useAuthStore((s) => s.token);
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const connectedRef = useRef(false);

  useEffect(() => {
    if (isAuthenticated && token && !connectedRef.current) {
      connectedRef.current = true;
      wsManager.connect(token);
      wsManager.subscribe("orders");
      wsManager.subscribe("positions");
      wsManager.subscribe("strategy_status");
    }
    return () => {
      if (connectedRef.current) {
        connectedRef.current = false;
        wsManager.disconnect();
      }
    };
  }, [isAuthenticated, token]);
}
