import { describe, it, expect, beforeEach } from "vitest";
import { useAnalyticsStore } from "../useAnalyticsStore";

describe("useAnalyticsStore", () => {
  beforeEach(() => {
    // Reset store to initial state
    useAnalyticsStore.setState({ selectedStrategyId: undefined });
  });

  it("starts with no selected strategy", () => {
    const state = useAnalyticsStore.getState();
    expect(state.selectedStrategyId).toBeUndefined();
  });

  it("sets selected strategy ID", () => {
    useAnalyticsStore.getState().setSelectedStrategyId("ema_crossover");
    expect(useAnalyticsStore.getState().selectedStrategyId).toBe("ema_crossover");
  });

  it("clears selected strategy when set to undefined", () => {
    useAnalyticsStore.getState().setSelectedStrategyId("mean_reversion");
    expect(useAnalyticsStore.getState().selectedStrategyId).toBe("mean_reversion");
    useAnalyticsStore.getState().setSelectedStrategyId(undefined);
    expect(useAnalyticsStore.getState().selectedStrategyId).toBeUndefined();
  });
});
