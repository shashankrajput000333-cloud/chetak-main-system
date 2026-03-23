/** Shared types for strategy widgets */

export interface StrategyData {
  id: string;
  name: string;
  type: string;
  is_active: boolean;
  status?: "active" | "degraded" | "disabled" | "paused" | "halted";
  symbols?: string[];
  today_pnl?: number;
  total_pnl?: number;
  sharpe_ratio?: number;
  sortino_ratio?: number;
  win_rate?: number;
  profit_factor?: number;
  calmar_ratio?: number;
  recovery_factor?: number;
  max_drawdown?: number;
  total_trades?: number;
  pnl_history?: number[];
  regime_affinity?: Record<string, number>;
}

/** Strategy type category mapping */
export const STRATEGY_TYPE_CATEGORY: Record<string, StrategyCategory> = {
  ema_crossover: "momentum",
  multi_ema_trend: "momentum",
  macd_histogram: "momentum",
  momentum_rsi: "momentum",
  atr_breakout: "momentum",
  volume_breakout: "momentum",
  opening_range_breakout: "momentum",
  gap_and_go: "momentum",
  chartink_momentum: "momentum",
  fibonacci_retracement: "mean-reversion",
  rsi_divergence: "mean-reversion",
  bollinger_squeeze: "mean-reversion",
  cci_mean_reversion: "mean-reversion",
  obv_divergence: "mean-reversion",
  pivot_bounce: "mean-reversion",
  supertrend_follow: "trend-following",
  ichimoku_cloud: "trend-following",
  mtf_confluence: "trend-following",
  pair_trading: "statistical",
  ml_signal: "ml",
  covered_call: "options",
  bull_call_spread: "options",
  iron_condor: "options",
  straddle: "options",
};

export type StrategyCategory =
  | "momentum"
  | "mean-reversion"
  | "trend-following"
  | "statistical"
  | "ml"
  | "options";

/** Category color configuration */
export const CATEGORY_CONFIG: Record<
  StrategyCategory,
  { label: string; color: string; bg: string }
> = {
  momentum: {
    label: "Momentum",
    color: "#3b82f6",
    bg: "rgba(59, 130, 246, 0.15)",
  },
  "mean-reversion": {
    label: "Mean Reversion",
    color: "#a855f7",
    bg: "rgba(168, 85, 247, 0.15)",
  },
  "trend-following": {
    label: "Trend Following",
    color: "#0ea5e9",
    bg: "rgba(14, 165, 233, 0.15)",
  },
  statistical: {
    label: "Statistical",
    color: "#ec4899",
    bg: "rgba(236, 72, 153, 0.15)",
  },
  ml: {
    label: "ML",
    color: "#22c55e",
    bg: "rgba(34, 197, 94, 0.15)",
  },
  options: {
    label: "Options",
    color: "#f59e0b",
    bg: "rgba(245, 158, 11, 0.15)",
  },
};

/** Get the category for a strategy type */
export function getStrategyCategory(type: string): StrategyCategory {
  return STRATEGY_TYPE_CATEGORY[type] ?? "momentum";
}

/** Status dot color mapping */
export const STATUS_CONFIG: Record<string, { color: string; label: string }> = {
  active: { color: "var(--color-profit)", label: "Active" },
  degraded: { color: "var(--color-warn)", label: "Degraded" },
  disabled: { color: "var(--color-text-muted)", label: "Disabled" },
  paused: { color: "var(--color-warn)", label: "Paused" },
  halted: { color: "var(--color-loss)", label: "Halted" },
};

/** Funnel stage data */
export interface FunnelStage {
  name: string;
  value: number;
  fill: string;
}

/** Trade entry for scatter/audit */
export interface TradeEntry {
  id: string;
  timestamp: number;
  strategy_id: string;
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  entry_price: number;
  exit_price?: number;
  pnl?: number;
  holding_time_minutes?: number;
  regime?: string;
  ml_score?: number;
  indicators?: Record<string, number>;
  risk_checks?: Array<{ name: string; passed: boolean; detail?: string }>;
  sizing?: { method: string; raw_qty: number; final_qty: number; reason?: string };
}
