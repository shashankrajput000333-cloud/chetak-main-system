import { describe, it, expect } from "vitest";
import { validateFlow, compileFlow } from "../compileFlow";
import type { Node, Edge } from "@xyflow/react";
import type { BuilderNodeData } from "../types";

// ── Helpers ─────────────────────────────────────────────

function makeConditionNode(
  id: string,
  blockType: string,
  label: string,
  params: Record<string, number | string> = {},
): Node<BuilderNodeData> {
  return {
    id,
    type: "condition",
    position: { x: 0, y: 0 },
    data: { blockType, category: "condition", label, params },
  };
}

function makeActionNode(
  id: string,
  blockType: "buy" | "sell",
  label: string,
  params: Record<string, number | string> = {},
): Node<BuilderNodeData> {
  return {
    id,
    type: "action",
    position: { x: 200, y: 0 },
    data: { blockType, category: "action", label, params },
  };
}

function makeExitNode(
  id: string,
  blockType: string,
  label: string,
  params: Record<string, number | string> = {},
): Node<BuilderNodeData> {
  return {
    id,
    type: "exit",
    position: { x: 400, y: 0 },
    data: { blockType, category: "exit", label, params },
  };
}

function makeEdge(source: string, target: string): Edge {
  return { id: `e-${source}-${target}`, source, target };
}

// ── validateFlow ────────────────────────────────────────

describe("validateFlow", () => {
  it("returns error when no conditions exist", () => {
    const nodes = [makeActionNode("a1", "buy", "BUY")];
    const result = validateFlow(nodes, []);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain("At least one condition block is required.");
  });

  it("returns error when no actions exist", () => {
    const nodes = [makeConditionNode("c1", "rsi_check", "RSI Check")];
    const result = validateFlow(nodes, []);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain("At least one action block (BUY or SELL) is required.");
  });

  it("returns error when no nodes exist", () => {
    const result = validateFlow([], []);
    expect(result.valid).toBe(false);
    expect(result.errors.length).toBeGreaterThanOrEqual(2);
  });

  it("warns about disconnected nodes", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check"),
      makeActionNode("a1", "buy", "BUY"),
    ];
    // No edges — both disconnected
    const result = validateFlow(nodes, []);
    expect(result.warnings.length).toBeGreaterThanOrEqual(2);
    expect(result.warnings.some((w) => w.includes("not connected"))).toBe(true);
  });

  it("returns error when action is not reachable from condition", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check"),
      makeActionNode("a1", "buy", "BUY"),
    ];
    // Edge goes from action to condition (wrong direction)
    const edges = [makeEdge("a1", "c1")];
    const result = validateFlow(nodes, edges);
    expect(result.valid).toBe(false);
    expect(result.errors.some((e) => e.includes("No action block is reachable"))).toBe(true);
  });

  it("warns when no exit rules defined", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check"),
      makeActionNode("a1", "buy", "BUY"),
    ];
    const edges = [makeEdge("c1", "a1")];
    const result = validateFlow(nodes, edges);
    expect(result.warnings.some((w) => w.includes("No exit rules"))).toBe(true);
  });

  it("validates a complete valid flow", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check", { period: 14, operator: "<", threshold: 30 }),
      makeActionNode("a1", "buy", "BUY", { quantity_pct: 100 }),
      makeExitNode("e1", "stop_loss", "Stop Loss", { pct: 2 }),
    ];
    const edges = [
      makeEdge("c1", "a1"),
      makeEdge("a1", "e1"),
    ];
    const result = validateFlow(nodes, edges);
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
  });

  it("validates flow with multiple conditions (AND logic)", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check"),
      makeConditionNode("c2", "macd_cross", "MACD Cross"),
      makeActionNode("a1", "buy", "BUY"),
    ];
    const edges = [
      makeEdge("c1", "c2"),
      makeEdge("c2", "a1"),
    ];
    const result = validateFlow(nodes, edges);
    expect(result.valid).toBe(true);
  });
});

// ── compileFlow ─────────────────────────────────────────

describe("compileFlow", () => {
  it("returns null for invalid flow", () => {
    const nodes = [makeActionNode("a1", "buy", "BUY")];
    const result = compileFlow(nodes, []);
    expect(result).toBeNull();
  });

  it("compiles a valid RSI + BUY + stop loss flow", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check", { period: 14, operator: "<", threshold: 30 }),
      makeActionNode("a1", "buy", "BUY", { quantity_pct: 100 }),
      makeExitNode("e1", "stop_loss", "Stop Loss", { pct: 2 }),
    ];
    const edges = [
      makeEdge("c1", "a1"),
      makeEdge("a1", "e1"),
    ];
    const result = compileFlow(nodes, edges);
    expect(result).not.toBeNull();
    expect(result!.type).toBe("mean_reversion");
    expect(result!.conditions).toHaveLength(1);
    expect(result!.conditions[0].indicator).toBe("RSI Check");
    expect(result!.actions).toHaveLength(1);
    expect(result!.actions[0].type).toBe("BUY");
    expect(result!.exits).toHaveLength(1);
    expect(result!.exits[0].type).toBe("stop_loss");
    expect(result!.exits[0].value).toBe(2);
  });

  it("compiles a MACD cross + SELL flow", () => {
    const nodes = [
      makeConditionNode("c1", "macd_cross", "MACD Cross", { fast: 12, slow: 26, signal: 9, direction: "bearish" }),
      makeActionNode("a1", "sell", "SELL"),
      makeExitNode("e1", "take_profit", "Take Profit", { pct: 3 }),
    ];
    const edges = [
      makeEdge("c1", "a1"),
      makeEdge("a1", "e1"),
    ];
    const result = compileFlow(nodes, edges);
    expect(result).not.toBeNull();
    expect(result!.type).toBe("ema_crossover");
    expect(result!.actions[0].type).toBe("SELL");
    expect(result!.exits[0].value).toBe(3);
  });

  it("generates auto-name from condition + action labels", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check"),
      makeActionNode("a1", "buy", "BUY"),
    ];
    const edges = [makeEdge("c1", "a1")];
    const result = compileFlow(nodes, edges);
    expect(result!.name).toBe("RSI Check -> BUY");
  });

  it("merges params from all nodes with prefixed keys", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check", { period: 14, threshold: 30 }),
      makeActionNode("a1", "buy", "BUY", { quantity_pct: 50 }),
    ];
    const edges = [makeEdge("c1", "a1")];
    const result = compileFlow(nodes, edges);
    expect(result!.params).toHaveProperty("rsi_check_period", 14);
    expect(result!.params).toHaveProperty("rsi_check_threshold", 30);
    expect(result!.params).toHaveProperty("buy_quantity_pct", 50);
  });

  it("handles multiple conditions in name", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check"),
      makeConditionNode("c2", "volume_spike", "Volume Spike"),
      makeActionNode("a1", "buy", "BUY"),
    ];
    const edges = [
      makeEdge("c1", "c2"),
      makeEdge("c2", "a1"),
    ];
    const result = compileFlow(nodes, edges);
    expect(result!.name).toBe("RSI Check + Volume Spike -> BUY");
  });

  it("handles trailing stop exit value", () => {
    const nodes = [
      makeConditionNode("c1", "adx_trend", "ADX Trend"),
      makeActionNode("a1", "buy", "BUY"),
      makeExitNode("e1", "trailing_stop", "Trailing Stop", { trail_pct: 1.5 }),
    ];
    const edges = [
      makeEdge("c1", "a1"),
      makeEdge("a1", "e1"),
    ];
    const result = compileFlow(nodes, edges);
    expect(result!.exits[0].type).toBe("trailing_stop");
    expect(result!.exits[0].value).toBe(1.5);
  });

  it("handles time exit value", () => {
    const nodes = [
      makeConditionNode("c1", "rsi_check", "RSI Check"),
      makeActionNode("a1", "buy", "BUY"),
      makeExitNode("e1", "time_exit", "Time Exit", { minutes: 120 }),
    ];
    const edges = [
      makeEdge("c1", "a1"),
      makeEdge("a1", "e1"),
    ];
    const result = compileFlow(nodes, edges);
    expect(result!.exits[0].type).toBe("time_exit");
    expect(result!.exits[0].value).toBe(120);
  });
});
