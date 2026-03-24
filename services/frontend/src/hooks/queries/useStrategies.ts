import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api from "@/api/client";

interface StrategyListParams {
  status?: string;
  type?: string;
}

/** List all strategies with optional filtering */
export function useStrategies(params?: StrategyListParams) {
  return useQuery({
    queryKey: ["strategies", params],
    queryFn: () => api.get("/strategies/", { params }).then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Get a single strategy by ID */
export function useStrategy(id: string) {
  return useQuery({
    queryKey: ["strategies", id],
    queryFn: () => api.get(`/strategies/${id}`).then((r) => r.data),
    enabled: !!id,
  });
}

/** Get strategy metrics */
export function useStrategyMetrics(id: string) {
  return useQuery({
    queryKey: ["strategies", id, "metrics"],
    queryFn: () => api.get(`/strategies/${id}/metrics`).then((r) => r.data),
    enabled: !!id,
    refetchInterval: 10_000,
  });
}

/** Get strategy version history */
export function useStrategyVersions(id: string) {
  return useQuery({
    queryKey: ["strategies", id, "versions"],
    queryFn: () => api.get(`/strategies/${id}/versions`).then((r) => r.data),
    enabled: !!id,
  });
}

/** Get strategy regime performance */
export function useStrategyRegimePerformance(id: string) {
  return useQuery({
    queryKey: ["strategies", id, "regime-performance"],
    queryFn: () =>
      api.get(`/strategies/${id}/regime-performance`).then((r) => r.data),
    enabled: !!id,
  });
}

/** Enable a strategy */
export function useEnableStrategy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      api.post(`/strategies/${id}/enable`).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });
}

/** Disable a strategy */
export function useDisableStrategy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      api.post(`/strategies/${id}/disable`).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });
}
