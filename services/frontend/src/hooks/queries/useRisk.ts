import { useQuery, useMutation } from "@tanstack/react-query";
import api from "@/api/client";

/** Aggregate risk metrics */
export function useRiskMetrics() {
  return useQuery({
    queryKey: ["risk", "metrics"],
    queryFn: () => api.get("/risk/metrics").then((r) => r.data),
    refetchInterval: 5_000,
  });
}

/** Value-at-Risk */
export function useVaR() {
  return useQuery({
    queryKey: ["risk", "var"],
    queryFn: () => api.get("/risk/var").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Concentration risk */
export function useConcentration() {
  return useQuery({
    queryKey: ["risk", "concentration"],
    queryFn: () => api.get("/risk/concentration").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Correlation matrix */
export function useCorrelations() {
  return useQuery({
    queryKey: ["risk", "correlations"],
    queryFn: () => api.get("/risk/correlations").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Market regime */
export function useRegime() {
  return useQuery({
    queryKey: ["risk", "regime"],
    queryFn: () => api.get("/risk/regime").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Order-to-Trade Ratio */
export function useOTR() {
  return useQuery({
    queryKey: ["risk", "otr"],
    queryFn: () => api.get("/risk/otr").then((r) => r.data),
    refetchInterval: 10_000,
  });
}

/** Kill switch status */
export function useKillSwitchStatus() {
  return useQuery({
    queryKey: ["risk", "kill-switch"],
    queryFn: () => api.get("/risk/kill-switch/status").then((r) => r.data),
    refetchInterval: 5_000,
  });
}

/** Activate kill switch */
export function useActivateKillSwitch() {
  return useMutation({
    mutationFn: (reason: string) =>
      api.post("/risk/kill-switch/activate", { reason }).then((r) => r.data),
  });
}

/** Deactivate kill switch */
export function useDeactivateKillSwitch() {
  return useMutation({
    mutationFn: () =>
      api.post("/risk/kill-switch/deactivate").then((r) => r.data),
  });
}

/** Stress test */
export function useRunStressTest() {
  return useMutation({
    mutationFn: (config: { scenarios: string[] }) =>
      api.post("/risk/stress-test", config).then((r) => r.data),
  });
}
