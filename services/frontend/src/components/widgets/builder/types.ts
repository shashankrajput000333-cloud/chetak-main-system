/**
 * Strategy Builder types — shared across NL input, visual builder, preview, and backtest.
 */

// ── Block types for visual builder ────────────────────────

export type BlockCategory = "condition" | "action" | "exit";

export interface BlockDefinition {
  /** Unique block type key (e.g., "rsi_check") */
  type: string;
  /** Display label */
  label: string;
  /** Block category */
  category: BlockCategory;
  /** Parameters with defaults */
  params: BlockParam[];
  /** Description shown on hover */
  description: string;
}

export interface BlockParam {
  key: string;
  label: string;
  type: "number" | "string" | "select";
  defaultValue: number | string;
  /** Options for select type */
  options?: string[];
  /** Min value for number type */
  min?: number;
  /** Max value for number type */
  max?: number;
  /** Step for number input */
  step?: number;
}

// ── Node data for React Flow ──────────────────────────────

export interface BuilderNodeData extends Record<string, unknown> {
  blockType: string;
  category: BlockCategory;
  label: string;
  params: Record<string, number | string>;
}

// ── Compiled strategy output ──────────────────────────────

export interface CompiledCondition {
  indicator: string;
  operator: string;
  value: number | string;
}

export interface CompiledAction {
  type: "BUY" | "SELL";
}

export interface CompiledExit {
  type: string;
  value: number;
}

export interface CompiledStrategy {
  /** Matched to registered strategy type */
  type: string;
  /** Auto-generated or user-editable name */
  name: string;
  /** Strategy parameters */
  params: Record<string, number | string | boolean>;
  /** Entry conditions */
  conditions: CompiledCondition[];
  /** Trade actions */
  actions: CompiledAction[];
  /** Exit rules */
  exits: CompiledExit[];
}

// ── Parsed strategy from NL input ─────────────────────────

export interface ParsedStrategy {
  type: string;
  name: string;
  params: Record<string, number | string | boolean>;
  indicators: string[];
  regimeAffinity: Record<string, number>;
}

// ── Backtest batch result ─────────────────────────────────

export interface BacktestSymbolResult {
  symbol: string;
  sharpe: number;
  dsr: number;
  winRate: number;
  totalTrades: number;
  pnl: number;
  maxDrawdown: number;
}

export interface BacktestBatchResult {
  taskId: string;
  status: "pending" | "running" | "complete" | "error";
  progress: number;
  totalSymbols: number;
  completedSymbols: number;
  results: BacktestSymbolResult[];
  error?: string;
}

// ── Validation result ─────────────────────────────────────

export interface ValidationResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
}
