/**
 * compileFlow — Converts React Flow nodes + edges into a strategy config.
 *
 * Validation rules:
 * - At least 1 condition node
 * - At least 1 action node (BUY or SELL)
 * - All action nodes must be reachable from at least 1 condition
 * - Disconnected nodes produce warnings
 */
import type { Node, Edge } from "@xyflow/react";
import type {
  BuilderNodeData,
  CompiledStrategy,
  CompiledCondition,
  CompiledAction,
  CompiledExit,
  ValidationResult,
} from "./types";
import { getBlockDefinition } from "./blockDefinitions";

/** Maps block types to strategy type identifiers */
const BLOCK_TO_STRATEGY_TYPE: Record<string, string> = {
  rsi_check: "mean_reversion",
  macd_cross: "ema_crossover",
  bb_breakout: "bollinger_squeeze",
  volume_spike: "volume_breakout",
  regime_filter: "regime_adaptive",
  price_vs_vwap: "vwap_mean_reversion",
  adx_trend: "adx_momentum",
};

/**
 * Validate the flow graph for completeness and correctness.
 */
export function validateFlow(
  nodes: Node<BuilderNodeData>[],
  edges: Edge[],
): ValidationResult {
  const errors: string[] = [];
  const warnings: string[] = [];

  const conditionNodes = nodes.filter((n) => n.data.category === "condition");
  const actionNodes = nodes.filter((n) => n.data.category === "action");
  const exitNodes = nodes.filter((n) => n.data.category === "exit");

  // Must have at least 1 condition
  if (conditionNodes.length === 0) {
    errors.push("At least one condition block is required.");
  }

  // Must have at least 1 action
  if (actionNodes.length === 0) {
    errors.push("At least one action block (BUY or SELL) is required.");
  }

  // Check for disconnected nodes
  const connectedNodeIds = new Set<string>();
  for (const edge of edges) {
    connectedNodeIds.add(edge.source);
    connectedNodeIds.add(edge.target);
  }

  for (const node of nodes) {
    if (!connectedNodeIds.has(node.id)) {
      warnings.push(`Block "${node.data.label}" is not connected to any other block.`);
    }
  }

  // Check that at least one action is reachable from a condition
  if (conditionNodes.length > 0 && actionNodes.length > 0) {
    const reachable = new Set<string>();
    const queue = conditionNodes.map((n) => n.id);

    while (queue.length > 0) {
      const current = queue.shift()!;
      if (reachable.has(current)) continue;
      reachable.add(current);

      for (const edge of edges) {
        if (edge.source === current && !reachable.has(edge.target)) {
          queue.push(edge.target);
        }
      }
    }

    const hasReachableAction = actionNodes.some((n) => reachable.has(n.id));
    if (!hasReachableAction) {
      errors.push("No action block is reachable from a condition. Connect conditions to actions.");
    }
  }

  // Warn if no exit rules
  if (exitNodes.length === 0) {
    warnings.push("No exit rules defined. Consider adding a stop loss or take profit.");
  }

  return {
    valid: errors.length === 0,
    errors,
    warnings,
  };
}

/**
 * Compile a React Flow graph into a strategy configuration object.
 *
 * Returns null if validation fails; callers should check `validateFlow` first.
 */
export function compileFlow(
  nodes: Node<BuilderNodeData>[],
  edges: Edge[],
): CompiledStrategy | null {
  const validation = validateFlow(nodes, edges);
  if (!validation.valid) {
    return null;
  }

  const conditionNodes = nodes.filter((n) => n.data.category === "condition");
  const actionNodes = nodes.filter((n) => n.data.category === "action");
  const exitNodes = nodes.filter((n) => n.data.category === "exit");

  // Build conditions
  const conditions: CompiledCondition[] = conditionNodes.map((n) => {
    const def = getBlockDefinition(n.data.blockType);
    const indicator = def?.label ?? n.data.blockType;
    const operator = String(n.data.params.operator ?? ">");
    const value = n.data.params.threshold ?? n.data.params.period ?? 0;
    return { indicator, operator, value };
  });

  // Build actions
  const actions: CompiledAction[] = actionNodes.map((n) => ({
    type: n.data.blockType === "buy" ? "BUY" as const : "SELL" as const,
  }));

  // Build exits
  const exits: CompiledExit[] = exitNodes.map((n) => ({
    type: n.data.blockType,
    value: Number(n.data.params.pct ?? n.data.params.trail_pct ?? n.data.params.minutes ?? 0),
  }));

  // Determine strategy type from dominant condition
  const primaryCondition = conditionNodes[0];
  const strategyType = BLOCK_TO_STRATEGY_TYPE[primaryCondition?.data.blockType ?? ""] ?? "custom";

  // Merge all params
  const params: Record<string, number | string | boolean> = {};
  for (const node of nodes) {
    for (const [key, value] of Object.entries(node.data.params)) {
      const prefixedKey = `${node.data.blockType}_${key}`;
      params[prefixedKey] = value;
    }
  }

  // Auto-generate name
  const conditionLabels = conditionNodes.map((n) => n.data.label).join(" + ");
  const actionLabel = actions.map((a) => a.type).join("/");
  const name = `${conditionLabels} -> ${actionLabel}`;

  return {
    type: strategyType,
    name,
    params,
    conditions,
    actions,
    exits,
  };
}
