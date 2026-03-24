import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

interface OrderListParams {
  status?: string;
  strategy_id?: string;
  limit?: number;
}

/** List orders with optional filtering */
export function useOrders(params?: OrderListParams) {
  return useQuery({
    queryKey: ["orders", params],
    queryFn: () =>
      api.get("/trading/orders/", { params }).then((r) => r.data),
    refetchInterval: 5_000,
  });
}

/** Get a single order by ID */
export function useOrder(orderId: string) {
  return useQuery({
    queryKey: ["orders", orderId],
    queryFn: () =>
      api.get(`/trading/orders/${orderId}`).then((r) => r.data),
    enabled: !!orderId,
  });
}

/** Get order decision context (why this order was placed) */
export function useOrderDecision(orderId: string) {
  return useQuery({
    queryKey: ["orders", orderId, "decision"],
    queryFn: () =>
      api.get(`/trading/orders/${orderId}/decision`).then((r) => r.data),
    enabled: !!orderId,
  });
}

/** Get order latency waterfall */
export function useOrderLatency(orderId: string) {
  return useQuery({
    queryKey: ["orders", orderId, "latency"],
    queryFn: () =>
      api.get(`/trading/orders/${orderId}/latency`).then((r) => r.data),
    enabled: !!orderId,
  });
}

/** List positions */
export function usePositions() {
  return useQuery({
    queryKey: ["positions"],
    queryFn: () => api.get("/trading/positions").then((r) => r.data),
    refetchInterval: 5_000,
  });
}

/** Live P&L */
export function useLivePnL() {
  return useQuery({
    queryKey: ["trading", "live-pnl"],
    queryFn: () => api.get("/trading/live-pnl").then((r) => r.data),
    refetchInterval: 3_000,
  });
}
