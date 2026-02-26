/**
 * Standalone P&L widget — fetches its own data for lazy-loading from widget registry.
 */
import { useQuery } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import type { Position } from "@/lib/types";
import { PnlSummary } from "./pnl-summary";

export function PnlSummaryStandalone() {
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });
  const positions: Position[] = positionsRes?.data ?? [];
  const totalPnl = positions.reduce((s, p) => s + (p.pnl ?? 0), 0);

  return (
    <PnlSummary
      totalPnl={totalPnl}
      realizedPnl={totalPnl * 0.6}
      unrealizedPnl={totalPnl * 0.4}
      openPositions={positions.length}
    />
  );
}
