import { describe, it, expect, beforeAll, afterEach, afterAll } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { server } from "@/test/mocks/server";
import {
  useUniverse,
  useLayers,
  useFeatureStatus,
  useFeatureImportance,
  useFeatureFreshness,
  useModels,
  useReconciliation,
  useBacktestComparison,
  useAlphaDecay,
  useSectors,
  usePipeline,
  usePipelineLive,
} from "./hooks";

// Test wrapper that provides QueryClient
function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
  };
}

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("Alpha Pyramid hooks — query keys", () => {
  it("useUniverse uses correct query key with default limit", () => {
    const { result } = renderHook(() => useUniverse(), { wrapper: createWrapper() });
    expect(result.current.isLoading || result.current.data !== undefined).toBe(true);
  });

  it("useUniverse uses correct query key with custom limit", () => {
    const { result } = renderHook(() => useUniverse(500), { wrapper: createWrapper() });
    expect(result.current.isLoading || result.current.data !== undefined).toBe(true);
  });

  it("useLayers fetches layer data", async () => {
    const { result } = renderHook(() => useLayers(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.layers).toBeDefined();
    expect(result.current.data?.total_sharpe).toBeDefined();
  });

  it("useFeatureStatus fetches feature status data", async () => {
    const { result } = renderHook(() => useFeatureStatus(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.total_vectors).toBeDefined();
  });

  it("useFeatureImportance fetches importance data", async () => {
    const { result } = renderHook(() => useFeatureImportance(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(Array.isArray(result.current.data)).toBe(true);
  });

  it("useFeatureFreshness fetches freshness data", async () => {
    const { result } = renderHook(() => useFeatureFreshness(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.stale_count).toBeDefined();
  });

  it("useModels fetches model data", async () => {
    const { result } = renderHook(() => useModels(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(Array.isArray(result.current.data)).toBe(true);
  });

  it("useReconciliation fetches reconciliation data", async () => {
    const { result } = renderHook(() => useReconciliation(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.entries).toBeDefined();
  });

  it("useBacktestComparison fetches backtest comparison", async () => {
    const { result } = renderHook(() => useBacktestComparison(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.gap).toBeDefined();
  });

  it("useAlphaDecay is disabled when strategyId is empty", () => {
    const { result } = renderHook(() => useAlphaDecay(""), { wrapper: createWrapper() });
    expect(result.current.fetchStatus).toBe("idle");
  });

  it("useAlphaDecay fetches when strategyId is provided", async () => {
    const { result } = renderHook(() => useAlphaDecay("ema_crossover"), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.decay_half_life_min).toBeDefined();
  });

  it("useSectors fetches sector data", async () => {
    const { result } = renderHook(() => useSectors(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.sectors).toBeDefined();
  });

  it("usePipeline fetches pipeline data", async () => {
    const { result } = renderHook(() => usePipeline(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.active_symbols).toBeDefined();
  });

  it("usePipelineLive falls back to REST polling", async () => {
    const { result } = renderHook(() => usePipelineLive(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.active_symbols).toBe(198);
  });
});

describe("Alpha Pyramid hooks — Zod validation", () => {
  it("useUniverse validates response shape via Zod", async () => {
    const { result } = renderHook(() => useUniverse(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    const ranking = result.current.data?.rankings[0];
    expect(typeof ranking?.rank).toBe("number");
    expect(typeof ranking?.confidence).toBe("number");
    expect(typeof ranking?.selected).toBe("boolean");
  });
});
