/**
 * Standalone Risk Summary widget — fetches its own data for lazy-loading.
 */
import { useQuery } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import api from "@/api/client";
import type { Order, Position } from "@/lib/types";
import { RiskSummary } from "./risk-summary";

export function RiskSummaryStandalone() {
  const { data: ordersRes } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.listOrders(),
  });
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });
  const { data: killSwitch } = useQuery<{ active: boolean }>({
    queryKey: ["kill-switch"],
    queryFn: async () => (await api.get("/risk/kill-switch")).data,
    refetchInterval: 3000,
    staleTime: 2000,
  });

  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];
  const totalPnl = positions.reduce((s, p) => s + (p.pnl ?? 0), 0);
  const maxDrawdownPct =
    positions.length > 0
      ? Math.abs(
          Math.min(0, ...positions.map((p) => p.pnl ?? 0)) /
            Math.max(1, totalPnl + 100000),
        ) * 100
      : 0;

  return (
    <RiskSummary
      killSwitchActive={killSwitch?.active ?? false}
      maxDrawdownPct={maxDrawdownPct}
      dailyOrderCount={orders.length}
    />
  );
}
