import { useQuery, useMutation } from "@tanstack/react-query";
import api from "@/api/client";

interface BacktestConfig {
  strategy_type: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_capital?: number;
  [key: string]: unknown;
}

/** Run a standard backtest */
export function useRunBacktest() {
  return useMutation({
    mutationFn: (config: BacktestConfig) =>
      api.post("/backtest/run", config).then((r) => r.data),
  });
}

/** Get backtest results by ID */
export function useBacktestResults(backtestId: string) {
  return useQuery({
    queryKey: ["backtest", "results", backtestId],
    queryFn: () =>
      api.get(`/backtest/results/${backtestId}`).then((r) => r.data),
    enabled: !!backtestId,
  });
}

/** List all backtests */
export function useBacktestList() {
  return useQuery({
    queryKey: ["backtest", "list"],
    queryFn: () => api.get("/backtest/list").then((r) => r.data),
  });
}

/** Run vectorized backtest */
export function useRunVectorizedBacktest() {
  return useMutation({
    mutationFn: (config: BacktestConfig) =>
      api.post("/backtest/run-vectorized", config).then((r) => r.data),
  });
}

/** Run portfolio backtest */
export function useRunPortfolioBacktest() {
  return useMutation({
    mutationFn: (config: BacktestConfig) =>
      api.post("/backtest/portfolio", config).then((r) => r.data),
  });
}

/** Run stress test backtest */
export function useRunStressBacktest() {
  return useMutation({
    mutationFn: (config: BacktestConfig) =>
      api.post("/backtest/stress", config).then((r) => r.data),
  });
}

/** Run ML backtest */
export function useRunMLBacktest() {
  return useMutation({
    mutationFn: (config: BacktestConfig) =>
      api.post("/backtest/ml", config).then((r) => r.data),
  });
}

/** Run batch backtest (universe scan) — POST /backtest/batch */
export function useRunBatchBacktest() {
  return useMutation({
    mutationFn: (config: BacktestConfig & { timeframe?: string }) =>
      api.post("/backtest/batch", config).then((r) => r.data),
  });
}

/** Get walk-forward validation results */
export function useWalkForward(backtestId: string) {
  return useQuery({
    queryKey: ["backtest", "walk-forward", backtestId],
    queryFn: () =>
      api.get(`/backtest/walk-forward/${backtestId}`).then((r) => r.data),
    enabled: !!backtestId,
  });
}
