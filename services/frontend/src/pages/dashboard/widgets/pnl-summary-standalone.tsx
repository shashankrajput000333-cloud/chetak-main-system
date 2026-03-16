/**
 * Standalone P&L widget — fetches its own data for lazy-loading from widget registry.
 * Uses dashboardApi.getLivePnl() for accurate realized/unrealized split.
 */
import { useQuery } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import { dashboardApi, type LivePnl } from "@/api/endpoints/dashboard";
import type { Position } from "@/lib/types";
import { PnlSummary } from "./pnl-summary";

export function PnlSummaryStandalone() {
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });

  const { data: livePnl } = useQuery<LivePnl>({
    queryKey: ["live-pnl"],
    queryFn: () => dashboardApi.getLivePnl(),
    refetchInterval: 3000,
    staleTime: 2000,
  });

  const positions: Position[] = positionsRes?.data ?? [];
  const totalPnl = livePnl?.total_pnl ?? positions.reduce((s, p) => s + (p.pnl ?? 0), 0);
  const realizedPnl = livePnl?.realized_pnl ?? 0;
  const unrealizedPnl = livePnl?.unrealized_pnl ?? (totalPnl - realizedPnl);

  return (
    <PnlSummary
      totalPnl={totalPnl}
      realizedPnl={realizedPnl}
      unrealizedPnl={unrealizedPnl}
      openPositions={positions.length}
    />
  );
}
