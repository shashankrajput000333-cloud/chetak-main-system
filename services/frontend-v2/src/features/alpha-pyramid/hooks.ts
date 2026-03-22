import { useQuery } from "@tanstack/react-query";
import { alphaPyramidApi } from "@/api/endpoints/alpha-pyramid";

export function useUniverse(limit = 200) {
  return useQuery({
    queryKey: ["alpha-pyramid", "universe", limit],
    queryFn: () => alphaPyramidApi.getUniverse(limit).then((r) => r.data),
    refetchInterval: 900_000,
  });
}

export function useLayers() {
  return useQuery({
    queryKey: ["alpha-pyramid", "layers"],
    queryFn: () => alphaPyramidApi.getLayers().then((r) => r.data),
    refetchInterval: 900_000,
  });
}

export function useFeatureStatus() {
  return useQuery({
    queryKey: ["alpha-pyramid", "features", "status"],
    queryFn: () => alphaPyramidApi.getFeatureStatus().then((r) => r.data),
    refetchInterval: 300_000,
  });
}

export function useFeatureImportance(modelVersion = "latest") {
  return useQuery({
    queryKey: ["alpha-pyramid", "features", "importance", modelVersion],
    queryFn: () =>
      alphaPyramidApi.getFeatureImportance(modelVersion).then((r) => r.data),
    refetchInterval: 900_000,
  });
}

export function useFeatureFreshness() {
  return useQuery({
    queryKey: ["alpha-pyramid", "features", "freshness"],
    queryFn: () => alphaPyramidApi.getFeatureFreshness().then((r) => r.data),
    refetchInterval: 60_000,
  });
}

export function useModels() {
  return useQuery({
    queryKey: ["alpha-pyramid", "models"],
    queryFn: () => alphaPyramidApi.getModels().then((r) => r.data),
    refetchInterval: 900_000,
  });
}

export function useReconciliation(days = 30) {
  return useQuery({
    queryKey: ["alpha-pyramid", "reconciliation", days],
    queryFn: () => alphaPyramidApi.getReconciliation(days).then((r) => r.data),
    refetchInterval: 900_000,
  });
}

export function useBacktestComparison() {
  return useQuery({
    queryKey: ["alpha-pyramid", "backtest-comparison"],
    queryFn: () => alphaPyramidApi.getBacktestComparison().then((r) => r.data),
    refetchInterval: 900_000,
  });
}

export function useAlphaDecay(strategyId: string) {
  return useQuery({
    queryKey: ["alpha-pyramid", "alpha-decay", strategyId],
    queryFn: () =>
      alphaPyramidApi.getAlphaDecay(strategyId).then((r) => r.data),
    enabled: !!strategyId,
    refetchInterval: 300_000,
  });
}

export function useSectors() {
  return useQuery({
    queryKey: ["alpha-pyramid", "sectors"],
    queryFn: () => alphaPyramidApi.getSectors().then((r) => r.data),
    refetchInterval: 900_000,
  });
}

export function usePipeline() {
  return useQuery({
    queryKey: ["alpha-pyramid", "pipeline"],
    queryFn: () => alphaPyramidApi.getPipeline().then((r) => r.data),
    refetchInterval: 30_000,
  });
}
