/**
 * Standalone Positions widget — fetches its own data for lazy-loading.
 */
import { useQuery } from "@tanstack/react-query";
import { tradingApi } from "@/lib/api";
import type { Position } from "@/lib/types";
import { PositionsWidget } from "./positions-widget";

export function PositionsWidgetStandalone() {
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });
  const positions: Position[] = positionsRes?.data ?? [];

  return <PositionsWidget positions={positions} />;
}
