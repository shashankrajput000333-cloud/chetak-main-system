import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

/** ML pipeline status */
export function useMLStatus() {
  return useQuery({
    queryKey: ["ml", "status"],
    queryFn: () => api.get("/ml/status").then((r) => r.data),
    refetchInterval: 10_000,
  });
}

/** Drift status for a strategy */
export function useMLDrift(strategyId: string) {
  return useQuery({
    queryKey: ["ml", "drift", strategyId],
    queryFn: () =>
      api.get(`/ml/drift/${strategyId}`).then((r) => r.data),
    enabled: !!strategyId,
    refetchInterval: 30_000,
  });
}

/** Inference history for a strategy */
export function useMLInference(strategyId: string) {
  return useQuery({
    queryKey: ["ml", "inference", strategyId],
    queryFn: () =>
      api.get(`/ml/inference/${strategyId}`).then((r) => r.data),
    enabled: !!strategyId,
    refetchInterval: 30_000,
  });
}

/** Anomaly detector state */
export function useAnomalyState() {
  return useQuery({
    queryKey: ["ml", "anomaly-state"],
    queryFn: () => api.get("/ml/anomaly-state").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Model calibration metrics */
export function useMLCalibration() {
  return useQuery({
    queryKey: ["ml", "calibration"],
    queryFn: () => api.get("/ml/calibration").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** HMM regime state */
export function useRegimeState() {
  return useQuery({
    queryKey: ["ml", "regime-state"],
    queryFn: () => api.get("/ml/regime-state").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Model comparison — multi-model PnL / Sharpe data from intelligence endpoint */
export function useModelComparison() {
  return useQuery({
    queryKey: ["intelligence", "ml-comparison"],
    queryFn: () =>
      api.get("/intelligence/ml-comparison").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Feature importance / SHAP values from autonomous models endpoint */
export function useFeatureImportance() {
  return useQuery({
    queryKey: ["autonomous", "models"],
    queryFn: () => api.get("/autonomous/models").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Hyperparameter optimization results from training status */
export function useHyperoptResults() {
  return useQuery({
    queryKey: ["autonomous", "training-status"],
    queryFn: () =>
      api.get("/autonomous/training-status").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Training pipeline status for DAG visualization */
export function useTrainingPipeline() {
  return useQuery({
    queryKey: ["autonomous", "training-pipeline"],
    queryFn: () =>
      api.get("/autonomous/training-status").then((r) => r.data),
    refetchInterval: 30_000,
  });
}
