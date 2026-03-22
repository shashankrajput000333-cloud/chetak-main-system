import { useQuery } from "@tanstack/react-query";
import { alphaPyramidApi } from "@/api/endpoints/alpha-pyramid";

// Shared retry config: 3 retries with exponential backoff capped at 30s
const retryConfig = {
  retry: 3 as const,
  retryDelay: (attempt: number) => Math.min(1000 * 2 ** attempt, 30_000),
};

export function useUniverse(limit = 200) {
  return useQuery({
    queryKey: ["alpha-pyramid", "universe", limit],
    queryFn: () => alphaPyramidApi.getUniverse(limit).then((r) => r.data),
    refetchInterval: 900_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useLayers() {
  return useQuery({
    queryKey: ["alpha-pyramid", "layers"],
    queryFn: () => alphaPyramidApi.getLayers().then((r) => r.data),
    refetchInterval: 900_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useFeatureStatus() {
  return useQuery({
    queryKey: ["alpha-pyramid", "features", "status"],
    queryFn: () => alphaPyramidApi.getFeatureStatus().then((r) => r.data),
    refetchInterval: 300_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useFeatureImportance(modelVersion = "latest") {
  return useQuery({
    queryKey: ["alpha-pyramid", "features", "importance", modelVersion],
    queryFn: () =>
      alphaPyramidApi.getFeatureImportance(modelVersion).then((r) => r.data),
    refetchInterval: 900_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useFeatureFreshness() {
  return useQuery({
    queryKey: ["alpha-pyramid", "features", "freshness"],
    queryFn: () => alphaPyramidApi.getFeatureFreshness().then((r) => r.data),
    refetchInterval: 60_000,
    staleTime: 10_000,
    ...retryConfig,
  });
}

export function useModels() {
  return useQuery({
    queryKey: ["alpha-pyramid", "models"],
    queryFn: () => alphaPyramidApi.getModels().then((r) => r.data),
    refetchInterval: 900_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useReconciliation(days = 30) {
  return useQuery({
    queryKey: ["alpha-pyramid", "reconciliation", days],
    queryFn: () => alphaPyramidApi.getReconciliation(days).then((r) => r.data),
    refetchInterval: 900_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useBacktestComparison() {
  return useQuery({
    queryKey: ["alpha-pyramid", "backtest-comparison"],
    queryFn: () => alphaPyramidApi.getBacktestComparison().then((r) => r.data),
    refetchInterval: 900_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useAlphaDecay(strategyId: string) {
  return useQuery({
    queryKey: ["alpha-pyramid", "alpha-decay", strategyId],
    queryFn: () =>
      alphaPyramidApi.getAlphaDecay(strategyId).then((r) => r.data),
    enabled: !!strategyId,
    refetchInterval: 300_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function useSectors() {
  return useQuery({
    queryKey: ["alpha-pyramid", "sectors"],
    queryFn: () => alphaPyramidApi.getSectors().then((r) => r.data),
    refetchInterval: 900_000,
    staleTime: 60_000,
    ...retryConfig,
  });
}

export function usePipeline() {
  return useQuery({
    queryKey: ["alpha-pyramid", "pipeline"],
    queryFn: () => alphaPyramidApi.getPipeline().then((r) => r.data),
    refetchInterval: 30_000,
    staleTime: 30_000,
    ...retryConfig,
  });
}

/**
 * Future: when backend adds `alpha_pipeline` WS channel,
 * this hook will consume real-time pipeline status updates.
 * Until then, falls back to REST polling via usePipeline().
 *
 * TODO(backend): Add WS channel "alpha_pipeline" to wsManager.
 * Then uncomment the zustand selector below and merge WS + REST.
 */
export function usePipelineLive() {
  // REST fallback — current behavior
  const rest = usePipeline();

  // TODO: When backend adds WS channel "alpha_pipeline":
  // import { useMarketStore } from "@/stores/market.store";
  // const ws = useMarketStore((s) => s.alphaPipelineStatus);
  // return ws ?? rest.data;

  return rest;
}
