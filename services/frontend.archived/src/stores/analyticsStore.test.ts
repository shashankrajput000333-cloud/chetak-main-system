/**
 * Tests for analyticsStore (Zustand).
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useAnalyticsStore } from "./analyticsStore";

describe("analyticsStore", () => {
  beforeEach(() => {
    useAnalyticsStore.setState({
      attribution: null,
      monthly: null,
      byStrategy: null,
    });
  });

  it("has correct initial state", () => {
    const state = useAnalyticsStore.getState();
    expect(state.attribution).toBeNull();
    expect(state.monthly).toBeNull();
    expect(state.byStrategy).toBeNull();
  });

  it("sets attribution data", () => {
    const attribution = {
      by_strategy: [{ name: "ema_crossover", pnl: 30000 }],
      by_symbol: [{ symbol: "NSE:RELIANCE-EQ", pnl: 20000 }],
    };
    useAnalyticsStore.getState().setAttribution(attribution);
    expect(useAnalyticsStore.getState().attribution).toEqual(attribution);
  });

  it("sets monthly data", () => {
    const monthly = {
      months: [
        { month: "2024-01", pnl: 15000, trades: 50 },
        { month: "2024-02", pnl: 20000, trades: 65 },
      ],
    };
    useAnalyticsStore.getState().setMonthly(monthly);
    expect(useAnalyticsStore.getState().monthly).toEqual(monthly);
  });

  it("sets by-strategy data", () => {
    const byStrategy = {
      strategies: [
        { name: "ema_crossover", pnl: 30000, win_rate: 58.5 },
        { name: "mean_reversion", pnl: 20000, win_rate: 62.0 },
      ],
    };
    useAnalyticsStore.getState().setByStrategy(byStrategy);
    expect(useAnalyticsStore.getState().byStrategy).toEqual(byStrategy);
  });

  it("resets all data", () => {
    const attribution = { by_strategy: [], by_symbol: [] };
    const monthly = { months: [] };
    const byStrategy = { strategies: [] };

    useAnalyticsStore.getState().setAttribution(attribution);
    useAnalyticsStore.getState().setMonthly(monthly);
    useAnalyticsStore.getState().setByStrategy(byStrategy);

    useAnalyticsStore.getState().reset();

    const state = useAnalyticsStore.getState();
    expect(state.attribution).toBeNull();
    expect(state.monthly).toBeNull();
    expect(state.byStrategy).toBeNull();
  });
});
