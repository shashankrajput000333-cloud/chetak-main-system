/**
 * Tests for analyticsStore (Zustand).
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useAnalyticsStore } from "./analyticsStore";

describe("analyticsStore", () => {
  beforeEach(() => {
    useAnalyticsStore.setState({
      pnlData: null,
      attributionData: null,
      drawdownData: null,
      equityCurve: null,
      loading: false,
    });
  });

  it("has correct initial state", () => {
    const state = useAnalyticsStore.getState();
    expect(state.pnlData).toBeNull();
    expect(state.attributionData).toBeNull();
    expect(state.drawdownData).toBeNull();
    expect(state.equityCurve).toBeNull();
    expect(state.loading).toBe(false);
  });

  it("sets PnL data", () => {
    const pnl = { total_pnl: 50000, trades_count: 120, win_rate: 58.5 };
    useAnalyticsStore.getState().setPnlData(pnl);
    expect(useAnalyticsStore.getState().pnlData).toEqual(pnl);
  });

  it("sets attribution data", () => {
    const attribution = {
      by_strategy: [{ name: "ema_crossover", pnl: 30000 }],
      by_symbol: [{ symbol: "NSE:RELIANCE-EQ", pnl: 20000 }],
    };
    useAnalyticsStore.getState().setAttributionData(attribution);
    expect(useAnalyticsStore.getState().attributionData).toEqual(attribution);
  });

  it("sets drawdown data", () => {
    const dd = { max_drawdown_pct: 12.5, current_drawdown_pct: 3.2 };
    useAnalyticsStore.getState().setDrawdownData(dd);
    expect(useAnalyticsStore.getState().drawdownData).toEqual(dd);
  });

  it("sets equity curve", () => {
    const curve = { points: [{ timestamp: 1000, value: 100000 }] };
    useAnalyticsStore.getState().setEquityCurve(curve);
    expect(useAnalyticsStore.getState().equityCurve).toEqual(curve);
  });
});
