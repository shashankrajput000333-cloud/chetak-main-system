import { describe, it, expect, beforeEach } from "vitest";
import { useBuilderStore } from "../useBuilderStore";

describe("useBuilderStore", () => {
  beforeEach(() => {
    useBuilderStore.getState().reset();
  });

  it("starts with NL mode by default", () => {
    expect(useBuilderStore.getState().mode).toBe("nl");
  });

  it("switches mode", () => {
    useBuilderStore.getState().setMode("visual");
    expect(useBuilderStore.getState().mode).toBe("visual");
  });

  it("sets parsed strategy and clears parse error", () => {
    const state = useBuilderStore.getState();
    state.setParseError("some error");
    expect(useBuilderStore.getState().parseError).toBe("some error");

    state.setParsedStrategy({
      type: "mean_reversion",
      name: "Test Strategy",
      params: { period: 14 },
      indicators: ["RSI"],
      regimeAffinity: { TRENDING_UP: 0.8 },
    });

    const updated = useBuilderStore.getState();
    expect(updated.parsedStrategy).not.toBeNull();
    expect(updated.parsedStrategy!.type).toBe("mean_reversion");
    expect(updated.parseError).toBeNull();
  });

  it("sets parsing state", () => {
    useBuilderStore.getState().setIsParsing(true);
    expect(useBuilderStore.getState().isParsing).toBe(true);
    useBuilderStore.getState().setIsParsing(false);
    expect(useBuilderStore.getState().isParsing).toBe(false);
  });

  it("sets backtest result and state", () => {
    useBuilderStore.getState().setIsBacktesting(true);
    expect(useBuilderStore.getState().isBacktesting).toBe(true);

    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_123",
      status: "running",
      progress: 50,
      totalSymbols: 100,
      completedSymbols: 50,
      results: [],
    });
    expect(useBuilderStore.getState().backtestResult?.taskId).toBe("bt_123");
  });

  it("sets validation result", () => {
    useBuilderStore.getState().setValidation({
      valid: false,
      errors: ["Missing condition"],
      warnings: [],
    });
    const val = useBuilderStore.getState().validation;
    expect(val?.valid).toBe(false);
    expect(val?.errors).toContain("Missing condition");
  });

  it("sets selected node ID", () => {
    useBuilderStore.getState().setSelectedNodeId("block_1");
    expect(useBuilderStore.getState().selectedNodeId).toBe("block_1");
    useBuilderStore.getState().setSelectedNodeId(null);
    expect(useBuilderStore.getState().selectedNodeId).toBeNull();
  });

  it("resets all state", () => {
    const state = useBuilderStore.getState();
    state.setMode("visual");
    state.setIsParsing(true);
    state.setIsBacktesting(true);
    state.setSelectedNodeId("block_1");

    state.reset();

    const reset = useBuilderStore.getState();
    expect(reset.mode).toBe("nl");
    expect(reset.isParsing).toBe(false);
    expect(reset.isBacktesting).toBe(false);
    expect(reset.selectedNodeId).toBeNull();
    expect(reset.parsedStrategy).toBeNull();
    expect(reset.backtestResult).toBeNull();
    expect(reset.validation).toBeNull();
  });
});
