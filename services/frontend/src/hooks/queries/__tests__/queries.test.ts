import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";

// Mock api client
const mockGet = vi.fn();
const mockPost = vi.fn();
const mockDelete = vi.fn();

vi.mock("@/api/client", () => ({
  default: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
    delete: (...args: unknown[]) => mockDelete(...args),
  },
}));

import { useDashboardSummary } from "../useDashboard";
import {
  useStrategies,
  useStrategy,
  useStrategyMetrics,
} from "../useStrategies";
import { useOrders, usePositions, useLivePnL } from "../useTrading";
import {
  useRiskMetrics,
  useVaR,
  useKillSwitchStatus,
} from "../useRisk";
import { useMonthlyReturns, useDrawdown } from "../useAnalytics";
import { useMLStatus, useAnomalyState } from "../useMLPipeline";
import { useSystemHealth, useReadinessStatus } from "../useSystem";
import { useBacktestList } from "../useBacktest";
import { useJournalEntries } from "../useJournal";
import { useBrokers } from "../useBrokers";
import { useLeaderboard } from "../useIntelligence";
import { useInstruments } from "../useInstruments";

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(
      QueryClientProvider,
      { client: queryClient },
      children,
    );
  };
}

describe("Query Hooks", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockGet.mockResolvedValue({ data: { ok: true } });
    mockPost.mockResolvedValue({ data: { ok: true } });
    mockDelete.mockResolvedValue({ data: { ok: true } });
  });

  describe("useDashboardSummary", () => {
    it("fetches dashboard summary from correct endpoint", async () => {
      const { result } = renderHook(() => useDashboardSummary(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/dashboard/summary");
    });
  });

  describe("useStrategies", () => {
    it("fetches strategies list", async () => {
      const { result } = renderHook(() => useStrategies(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/strategies/", {
        params: undefined,
      });
    });

    it("passes filter params", async () => {
      const params = { status: "active", type: "ema_crossover" };
      const { result } = renderHook(() => useStrategies(params), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/strategies/", { params });
    });
  });

  describe("useStrategy", () => {
    it("fetches single strategy by ID", async () => {
      const { result } = renderHook(() => useStrategy("strat-1"), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/strategies/strat-1");
    });

    it("does not fetch when ID is empty", () => {
      const { result } = renderHook(() => useStrategy(""), {
        wrapper: createWrapper(),
      });
      expect(result.current.fetchStatus).toBe("idle");
    });
  });

  describe("useStrategyMetrics", () => {
    it("fetches strategy metrics", async () => {
      const { result } = renderHook(() => useStrategyMetrics("s1"), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/strategies/s1/metrics");
    });
  });

  describe("useOrders", () => {
    it("fetches order list", async () => {
      const { result } = renderHook(() => useOrders(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/trading/orders/", {
        params: undefined,
      });
    });
  });

  describe("usePositions", () => {
    it("fetches positions", async () => {
      const { result } = renderHook(() => usePositions(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/trading/positions");
    });
  });

  describe("useLivePnL", () => {
    it("fetches live P&L", async () => {
      const { result } = renderHook(() => useLivePnL(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/trading/live-pnl");
    });
  });

  describe("useRiskMetrics", () => {
    it("fetches risk metrics", async () => {
      const { result } = renderHook(() => useRiskMetrics(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/risk/metrics");
    });
  });

  describe("useVaR", () => {
    it("fetches VaR", async () => {
      const { result } = renderHook(() => useVaR(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/risk/var");
    });
  });

  describe("useKillSwitchStatus", () => {
    it("fetches kill switch status", async () => {
      const { result } = renderHook(() => useKillSwitchStatus(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/risk/kill-switch/status");
    });
  });

  describe("useMonthlyReturns", () => {
    it("fetches monthly returns", async () => {
      const { result } = renderHook(() => useMonthlyReturns(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/analytics/monthly");
    });
  });

  describe("useDrawdown", () => {
    it("fetches drawdown data", async () => {
      const { result } = renderHook(() => useDrawdown(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/analytics/drawdown");
    });
  });

  describe("useMLStatus", () => {
    it("fetches ML pipeline status", async () => {
      const { result } = renderHook(() => useMLStatus(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/ml/status");
    });
  });

  describe("useAnomalyState", () => {
    it("fetches anomaly detector state", async () => {
      const { result } = renderHook(() => useAnomalyState(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/ml/anomaly-state");
    });
  });

  describe("useSystemHealth", () => {
    it("fetches system health", async () => {
      const { result } = renderHook(() => useSystemHealth(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/system/health");
    });
  });

  describe("useReadinessStatus", () => {
    it("fetches readiness status", async () => {
      const { result } = renderHook(() => useReadinessStatus(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/autonomous/readiness-status");
    });
  });

  describe("useBacktestList", () => {
    it("fetches backtest list", async () => {
      const { result } = renderHook(() => useBacktestList(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/backtest/list");
    });
  });

  describe("useJournalEntries", () => {
    it("fetches journal entries", async () => {
      const { result } = renderHook(() => useJournalEntries(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/journal");
    });
  });

  describe("useBrokers", () => {
    it("fetches broker list", async () => {
      const { result } = renderHook(() => useBrokers(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/brokers");
    });
  });

  describe("useLeaderboard", () => {
    it("fetches strategy leaderboard", async () => {
      const { result } = renderHook(() => useLeaderboard(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/intelligence/leaderboard");
    });
  });

  describe("useInstruments", () => {
    it("fetches instruments", async () => {
      const { result } = renderHook(() => useInstruments(), {
        wrapper: createWrapper(),
      });
      await waitFor(() => expect(result.current.isSuccess).toBe(true));
      expect(mockGet).toHaveBeenCalledWith("/instruments", {
        params: undefined,
      });
    });
  });
});
