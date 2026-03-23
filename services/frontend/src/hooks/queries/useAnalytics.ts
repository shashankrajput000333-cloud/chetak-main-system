import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

/** Attribution analysis */
export function useAttribution() {
  return useQuery({
    queryKey: ["analytics", "attribution"],
    queryFn: () => api.get("/analytics/attribution").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Brinson-Fachler attribution */
export function useBrinsonAttribution() {
  return useQuery({
    queryKey: ["analytics", "attribution", "brinson"],
    queryFn: () =>
      api.get("/analytics/attribution/brinson").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Monthly returns heatmap */
export function useMonthlyReturns() {
  return useQuery({
    queryKey: ["analytics", "monthly"],
    queryFn: () => api.get("/analytics/monthly").then((r) => r.data),
    staleTime: 60_000,
  });
}

/** Performance by strategy */
export function useByStrategy() {
  return useQuery({
    queryKey: ["analytics", "by-strategy"],
    queryFn: () => api.get("/analytics/by-strategy").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Drawdown analysis */
export function useDrawdown() {
  return useQuery({
    queryKey: ["analytics", "drawdown"],
    queryFn: () => api.get("/analytics/drawdown").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Rolling metrics (Sharpe, Sortino, etc.) */
export function useRollingMetrics() {
  return useQuery({
    queryKey: ["analytics", "rolling-metrics"],
    queryFn: () => api.get("/analytics/rolling-metrics").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Returns histogram / distribution */
export function useReturnsHistogram() {
  return useQuery({
    queryKey: ["analytics", "returns-histogram"],
    queryFn: () =>
      api.get("/analytics/returns-histogram").then((r) => r.data),
    staleTime: 60_000,
  });
}

/** Sentiment analysis */
export function useSentiment() {
  return useQuery({
    queryKey: ["analytics", "sentiment"],
    queryFn: () => api.get("/analytics/sentiment").then((r) => r.data),
    refetchInterval: 300_000,
  });
}

/** Fill quality analysis */
export function useFillQuality() {
  return useQuery({
    queryKey: ["analytics", "fill-quality"],
    queryFn: () => api.get("/analytics/fill-quality").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Correlation risk */
export function useCorrelationRisk() {
  return useQuery({
    queryKey: ["analytics", "correlation-risk"],
    queryFn: () => api.get("/analytics/correlation-risk").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Time-of-day performance */
export function useTimeOfDay() {
  return useQuery({
    queryKey: ["analytics", "time-of-day"],
    queryFn: () => api.get("/analytics/time-of-day").then((r) => r.data),
    staleTime: 60_000,
  });
}

// ----------------------------------------------------------------
// WP-5 Analytics Tearsheet hooks
// ----------------------------------------------------------------

/** Full tearsheet data — cumulative returns, drawdown series, daily returns, summary stats */
export function useTearsheet(strategyId?: string) {
  return useQuery({
    queryKey: ["analytics", "tearsheet", strategyId ?? "all"],
    queryFn: () =>
      api
        .get("/analytics/tearsheet", {
          params: strategyId ? { strategy_id: strategyId } : undefined,
        })
        .then((r) => r.data),
    staleTime: 60_000,
  });
}

/** Q-Q plot data — observed vs theoretical quantiles */
export function useQQPlot(strategyId?: string) {
  return useQuery({
    queryKey: ["analytics", "qq-plot", strategyId ?? "all"],
    queryFn: () =>
      api
        .get("/analytics/qq-plot", {
          params: strategyId ? { strategy_id: strategyId } : undefined,
        })
        .then((r) => r.data),
    staleTime: 60_000,
  });
}

/** Yearly returns — one entry per year with total return percentage */
export function useYearlyReturns(strategyId?: string) {
  return useQuery({
    queryKey: ["analytics", "yearly-returns", strategyId ?? "all"],
    queryFn: () =>
      api
        .get("/analytics/yearly-returns", {
          params: strategyId ? { strategy_id: strategyId } : undefined,
        })
        .then((r) => r.data),
    staleTime: 60_000,
  });
}

/** Factor attribution — allocation, selection, interaction effects over time */
export function useFactorAttribution(strategyId?: string) {
  return useQuery({
    queryKey: ["analytics", "factor-attribution", strategyId ?? "all"],
    queryFn: () =>
      api
        .get("/analytics/attribution/brinson", {
          params: strategyId ? { strategy_id: strategyId } : undefined,
        })
        .then((r) => r.data),
    refetchInterval: 60_000,
  });
}
