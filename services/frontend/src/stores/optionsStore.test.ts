/**
 * Tests for optionsStore (Zustand).
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useOptionsStore } from "./optionsStore";

describe("optionsStore", () => {
  beforeEach(() => {
    // Reset store state between tests
    useOptionsStore.setState({
      greeksResult: null,
      payoffData: null,
      chainData: null,
      loading: false,
    });
  });

  it("has correct initial state", () => {
    const state = useOptionsStore.getState();
    expect(state.greeksResult).toBeNull();
    expect(state.payoffData).toBeNull();
    expect(state.chainData).toBeNull();
    expect(state.loading).toBe(false);
  });

  it("sets greeks result", () => {
    const greeks = {
      delta: 0.5,
      gamma: 0.02,
      theta: -15.0,
      vega: 25.0,
      rho: 5.0,
      price: 250.0,
    };
    useOptionsStore.getState().setGreeksResult(greeks);
    expect(useOptionsStore.getState().greeksResult).toEqual(greeks);
  });

  it("sets payoff data", () => {
    const payoff = { points: [{ spot: 20000, pnl: -250 }], breakeven: 20250 };
    useOptionsStore.getState().setPayoffData(payoff);
    expect(useOptionsStore.getState().payoffData).toEqual(payoff);
  });

  it("sets loading state", () => {
    useOptionsStore.getState().setLoading(true);
    expect(useOptionsStore.getState().loading).toBe(true);
    useOptionsStore.getState().setLoading(false);
    expect(useOptionsStore.getState().loading).toBe(false);
  });
});
