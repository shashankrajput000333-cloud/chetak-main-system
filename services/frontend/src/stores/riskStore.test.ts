/**
 * Tests for riskStore (Zustand).
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useRiskStore } from "./riskStore";

describe("riskStore", () => {
  beforeEach(() => {
    useRiskStore.setState({
      varData: null,
      stressResults: null,
      concentration: null,
      correlations: null,
    });
  });

  it("has correct initial state", () => {
    const state = useRiskStore.getState();
    expect(state.varData).toBeNull();
    expect(state.stressResults).toBeNull();
    expect(state.concentration).toBeNull();
    expect(state.correlations).toBeNull();
  });

  it("sets VaR data", () => {
    const varData = {
      var_95: 125000,
      var_99: 180000,
      cvar_95: 140000,
      cvar_99: 200000,
      portfolio_value: 5000000,
      method: "historical",
    };
    useRiskStore.getState().setVarData(varData);
    expect(useRiskStore.getState().varData).toEqual(varData);
  });

  it("sets stress test results", () => {
    const results = {
      results: [
        { scenario_name: "Market crash", impact: -200000, impact_pct: -4.0, stressed_value: 4800000 },
        { scenario_name: "Bull rally", impact: 150000, impact_pct: 3.0, stressed_value: 5150000 },
      ],
      portfolio_value: 5000000,
    };
    useRiskStore.getState().setStressResults(results);
    expect(useRiskStore.getState().stressResults).toEqual(results);
  });

  it("sets concentration data", () => {
    const data = {
      hhi: 0.35,
      is_concentrated: true,
      entries: [{ symbol: "NSE:RELIANCE-EQ", sector: "Energy", weight_pct: 35, value: 1750000 }],
    };
    useRiskStore.getState().setConcentration(data);
    expect(useRiskStore.getState().concentration).toEqual(data);
  });
});
