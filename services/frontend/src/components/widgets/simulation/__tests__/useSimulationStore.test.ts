import { describe, it, expect, beforeEach } from "vitest";
import { useSimulationStore } from "../useSimulationStore";

beforeEach(() => {
  // Reset store to initial state
  useSimulationStore.setState({
    activeTab: "single",
    selectedStrategy: "ema_crossover",
    selectedSymbols: ["NSE:RELIANCE"],
    startDate: "2025-01-01",
    endDate: "2026-03-01",
    timeframe: "5m",
    initialCapital: 10000,
    backtestResult: null,
    batchResult: null,
    isRunning: false,
  });
});

describe("useSimulationStore", () => {
  it("starts with default values", () => {
    const state = useSimulationStore.getState();
    expect(state.activeTab).toBe("single");
    expect(state.selectedStrategy).toBe("ema_crossover");
    expect(state.selectedSymbols).toEqual(["NSE:RELIANCE"]);
    expect(state.timeframe).toBe("5m");
    expect(state.initialCapital).toBe(10000);
    expect(state.backtestResult).toBeNull();
    expect(state.isRunning).toBe(false);
  });

  it("sets active tab", () => {
    useSimulationStore.getState().setActiveTab("universe");
    expect(useSimulationStore.getState().activeTab).toBe("universe");
  });

  it("sets selected strategy", () => {
    useSimulationStore.getState().setSelectedStrategy("mean_reversion");
    expect(useSimulationStore.getState().selectedStrategy).toBe("mean_reversion");
  });

  it("sets selected symbols", () => {
    useSimulationStore.getState().setSelectedSymbols(["NSE:TCS", "NSE:INFY"]);
    expect(useSimulationStore.getState().selectedSymbols).toEqual(["NSE:TCS", "NSE:INFY"]);
  });

  it("sets date range", () => {
    useSimulationStore.getState().setStartDate("2024-06-01");
    useSimulationStore.getState().setEndDate("2025-06-01");
    expect(useSimulationStore.getState().startDate).toBe("2024-06-01");
    expect(useSimulationStore.getState().endDate).toBe("2025-06-01");
  });

  it("sets timeframe", () => {
    useSimulationStore.getState().setTimeframe("1h");
    expect(useSimulationStore.getState().timeframe).toBe("1h");
  });

  it("sets initial capital", () => {
    useSimulationStore.getState().setInitialCapital(50000);
    expect(useSimulationStore.getState().initialCapital).toBe(50000);
  });

  it("sets running state", () => {
    useSimulationStore.getState().setIsRunning(true);
    expect(useSimulationStore.getState().isRunning).toBe(true);
    useSimulationStore.getState().setIsRunning(false);
    expect(useSimulationStore.getState().isRunning).toBe(false);
  });

  it("sets backtest result", () => {
    const mockResult = { id: "test" } as never;
    useSimulationStore.getState().setBacktestResult(mockResult);
    expect(useSimulationStore.getState().backtestResult).toBe(mockResult);
  });

  it("clears backtest result", () => {
    useSimulationStore.getState().setBacktestResult(null);
    expect(useSimulationStore.getState().backtestResult).toBeNull();
  });
});
