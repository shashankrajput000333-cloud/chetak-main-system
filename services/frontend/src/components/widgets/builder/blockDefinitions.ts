/**
 * Block definitions for the visual strategy builder.
 *
 * Each block represents a node the user can drag onto the React Flow canvas.
 * Blocks are categorized as conditions (entry logic), actions (BUY/SELL),
 * or exits (stop loss, take profit, etc.).
 */
import type { BlockDefinition } from "./types";

// ── Condition blocks (blue) ───────────────────────────────

export const CONDITION_BLOCKS: BlockDefinition[] = [
  {
    type: "rsi_check",
    label: "RSI Check",
    category: "condition",
    description: "Relative Strength Index threshold check",
    params: [
      { key: "period", label: "Period", type: "number", defaultValue: 14, min: 2, max: 50, step: 1 },
      { key: "operator", label: "Operator", type: "select", defaultValue: "<", options: ["<", ">", "<=", ">="] },
      { key: "threshold", label: "Threshold", type: "number", defaultValue: 30, min: 0, max: 100, step: 1 },
    ],
  },
  {
    type: "macd_cross",
    label: "MACD Cross",
    category: "condition",
    description: "MACD line crosses signal line",
    params: [
      { key: "fast", label: "Fast Period", type: "number", defaultValue: 12, min: 2, max: 50, step: 1 },
      { key: "slow", label: "Slow Period", type: "number", defaultValue: 26, min: 5, max: 100, step: 1 },
      { key: "signal", label: "Signal Period", type: "number", defaultValue: 9, min: 2, max: 50, step: 1 },
      { key: "direction", label: "Direction", type: "select", defaultValue: "bullish", options: ["bullish", "bearish"] },
    ],
  },
  {
    type: "bb_breakout",
    label: "BB Breakout",
    category: "condition",
    description: "Price breaks Bollinger Band",
    params: [
      { key: "period", label: "Period", type: "number", defaultValue: 20, min: 5, max: 100, step: 1 },
      { key: "std_dev", label: "Std Dev", type: "number", defaultValue: 2, min: 0.5, max: 4, step: 0.5 },
      { key: "band", label: "Band", type: "select", defaultValue: "lower", options: ["upper", "lower"] },
    ],
  },
  {
    type: "volume_spike",
    label: "Volume Spike",
    category: "condition",
    description: "Volume exceeds moving average multiple",
    params: [
      { key: "period", label: "MA Period", type: "number", defaultValue: 20, min: 5, max: 100, step: 1 },
      { key: "multiplier", label: "Multiplier", type: "number", defaultValue: 2, min: 1, max: 10, step: 0.5 },
    ],
  },
  {
    type: "regime_filter",
    label: "Regime Filter",
    category: "condition",
    description: "Filter by market regime state",
    params: [
      { key: "regime", label: "Regime", type: "select", defaultValue: "TRENDING_UP", options: ["TRENDING_UP", "TRENDING_DOWN", "LOW_VOL", "HIGH_VOL", "CRISIS", "NORMAL"] },
    ],
  },
  {
    type: "price_vs_vwap",
    label: "Price vs VWAP",
    category: "condition",
    description: "Price relative to VWAP",
    params: [
      { key: "operator", label: "Operator", type: "select", defaultValue: ">", options: ["<", ">", "<=", ">="] },
    ],
  },
  {
    type: "adx_trend",
    label: "ADX Trend",
    category: "condition",
    description: "Average Directional Index trend strength",
    params: [
      { key: "period", label: "Period", type: "number", defaultValue: 14, min: 5, max: 50, step: 1 },
      { key: "threshold", label: "Threshold", type: "number", defaultValue: 25, min: 10, max: 60, step: 1 },
    ],
  },
];

// ── Action blocks (green) ─────────────────────────────────

export const ACTION_BLOCKS: BlockDefinition[] = [
  {
    type: "buy",
    label: "BUY",
    category: "action",
    description: "Enter a long position",
    params: [
      { key: "quantity_pct", label: "Position Size %", type: "number", defaultValue: 100, min: 10, max: 100, step: 10 },
    ],
  },
  {
    type: "sell",
    label: "SELL",
    category: "action",
    description: "Enter a short position / exit long",
    params: [
      { key: "quantity_pct", label: "Position Size %", type: "number", defaultValue: 100, min: 10, max: 100, step: 10 },
    ],
  },
];

// ── Exit blocks (red) ─────────────────────────────────────

export const EXIT_BLOCKS: BlockDefinition[] = [
  {
    type: "stop_loss",
    label: "Stop Loss",
    category: "exit",
    description: "Fixed percentage stop loss",
    params: [
      { key: "pct", label: "Stop %", type: "number", defaultValue: 2, min: 0.5, max: 10, step: 0.5 },
    ],
  },
  {
    type: "take_profit",
    label: "Take Profit",
    category: "exit",
    description: "Fixed percentage take profit",
    params: [
      { key: "pct", label: "Target %", type: "number", defaultValue: 4, min: 0.5, max: 20, step: 0.5 },
    ],
  },
  {
    type: "trailing_stop",
    label: "Trailing Stop",
    category: "exit",
    description: "Trailing stop loss that follows price",
    params: [
      { key: "trail_pct", label: "Trail %", type: "number", defaultValue: 1.5, min: 0.5, max: 10, step: 0.5 },
    ],
  },
  {
    type: "time_exit",
    label: "Time Exit",
    category: "exit",
    description: "Exit position after N minutes",
    params: [
      { key: "minutes", label: "Minutes", type: "number", defaultValue: 60, min: 5, max: 375, step: 5 },
    ],
  },
];

/** All blocks combined for easy lookup */
export const ALL_BLOCKS: BlockDefinition[] = [
  ...CONDITION_BLOCKS,
  ...ACTION_BLOCKS,
  ...EXIT_BLOCKS,
];

/** Lookup block definition by type */
export function getBlockDefinition(type: string): BlockDefinition | undefined {
  return ALL_BLOCKS.find((b) => b.type === type);
}

/** Category color mapping */
export const CATEGORY_COLORS: Record<string, { bg: string; border: string; text: string; handle: string }> = {
  condition: {
    bg: "rgba(14, 165, 233, 0.12)",
    border: "#0ea5e9",
    text: "#0ea5e9",
    handle: "#0ea5e9",
  },
  action: {
    bg: "rgba(0, 200, 83, 0.12)",
    border: "#00c853",
    text: "#00c853",
    handle: "#00c853",
  },
  exit: {
    bg: "rgba(255, 23, 68, 0.12)",
    border: "#ff1744",
    text: "#ff1744",
    handle: "#ff1744",
  },
};
