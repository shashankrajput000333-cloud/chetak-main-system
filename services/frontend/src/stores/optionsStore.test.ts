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
      payoffResult: null,
      strategyResult: null,
    });
  });

  it("has correct initial state", () => {
    const state = useOptionsStore.getState();
    expect(state.greeksResult).toBeNull();
    expect(state.payoffResult).toBeNull();
    expect(state.strategyResult).toBeNull();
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

  it("sets payoff result", () => {
    const payoff = { points: [{ spot: 20000, pnl: -250 }], breakeven: 20250 };
    useOptionsStore.getState().setPayoffResult(payoff);
    expect(useOptionsStore.getState().payoffResult).toEqual(payoff);
  });

  it("sets strategy result", () => {
    const strategy = {
      legs: [{ type: "call", strike: 20000, premium: 250 }],
      max_profit: 1000,
      max_loss: 250,
    };
    useOptionsStore.getState().setStrategyResult(strategy);
    expect(useOptionsStore.getState().strategyResult).toEqual(strategy);
  });

  it("resets all data", () => {
    const greeks = { delta: 0.5, gamma: 0.02, theta: -15.0, vega: 25.0, rho: 5.0, price: 250.0 };
    const payoff = { points: [], breakeven: 0 };
    const strategy = { legs: [], max_profit: 0, max_loss: 0 };

    useOptionsStore.getState().setGreeksResult(greeks);
    useOptionsStore.getState().setPayoffResult(payoff);
    useOptionsStore.getState().setStrategyResult(strategy);

    useOptionsStore.getState().reset();

    const state = useOptionsStore.getState();
    expect(state.greeksResult).toBeNull();
    expect(state.payoffResult).toBeNull();
    expect(state.strategyResult).toBeNull();
  });
});
