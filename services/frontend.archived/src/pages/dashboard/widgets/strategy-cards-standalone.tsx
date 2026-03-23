/**
 * Standalone Strategy Cards widget — fetches its own data for lazy-loading.
 */
import { useQuery } from "@tanstack/react-query";
import { strategiesApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";
import { StrategyCards } from "./strategy-cards";

export function StrategyCardsStandalone() {
  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });
  const strategies: Strategy[] = strategiesRes?.data ?? [];

  return <StrategyCards strategies={strategies} />;
}
