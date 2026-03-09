import api from "@/api/client";
import type { Order, Position } from "@/types/trading";

export const tradingApi = {
  getOrders: () => api.get<Order[]>("/trading/orders/"),
  getPositions: () => api.get<Position[]>("/trading/positions/"),
  closePosition: (symbol: string) => api.post(`/trading/positions/${encodeURIComponent(symbol)}/close`),
};
