/**
 * Shared TypeScript types for Simulation Lab widgets.
 */

/** Backtest configuration form values */
export interface BacktestFormValues {
  strategy_type: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  timeframe: "1m" | "5m" | "15m" | "1h" | "1d";
  initial_capital: number;
}

/** A single point on the equity curve with MC bands */
export interface EquityMCPoint {
  date: string;
  equity: number;
  p5?: number;
  p25?: number;
  p50?: number;
  p75?: number;
  p95?: number;
}

/** Multi-timeframe matrix cell */
export interface TFMatrixCell {
  timeframe: string;
  metric: string;
  value: number;
}

/** Multi-timeframe matrix row */
export interface TFMatrixRow {
  timeframe: string;
  sharpe: number;
  win_pct: number;
  max_dd: number;
  profit_factor: number;
}

/** Regime-conditional performance row */
export interface RegimePerformanceRow {
  regime: string;
  sharpe: number;
  win_pct: number;
  trades: number;
  max_dd: number;
  time_pct: number;
  pnl_contribution: number;
}

/** Trade scatter point */
export interface TradeScatterPoint {
  holding_minutes: number;
  pnl: number;
  regime: string;
  qty: number;
  symbol?: string;
}

/** Cost waterfall step */
export interface CostWaterfallStep {
  name: string;
  value: number;
  cumulative: number;
}

/** Walk-forward validation window */
export interface WalkForwardWindow {
  window: number;
  is_sharpe: number;
  oos_sharpe: number;
  degradation_pct: number;
  conclusion: "robust" | "weak" | "overfit";
}

/** Universe scan cell result */
export interface UniverseScanCell {
  symbol: string;
  strategy: string;
  sharpe: number;
}

/** Top performer bubble data */
export interface TopPerformerBubble {
  strategy: string;
  symbol: string;
  sharpe: number;
  win_rate: number;
  trade_count: number;
  strategy_type: string;
}

/** Deflated Sharpe ratio entry */
export interface DSREntry {
  label: string;
  raw_sharpe: number;
  deflated_sharpe: number;
}

/** Drawdown point for simulation */
export interface SimDrawdownPoint {
  date: string;
  drawdown: number;
  duration_days?: number;
}

/** Monthly return cell for calendar */
export interface MonthlyReturnCell {
  year: number;
  month: number;
  return_pct: number;
}

/** Full backtest result from backend */
export interface BacktestResult {
  id: string;
  equity_curve: EquityMCPoint[];
  trades: TradeScatterPoint[];
  regime_performance: RegimePerformanceRow[];
  cost_breakdown: CostWaterfallStep[];
  walk_forward: WalkForwardWindow[];
  drawdown_series: SimDrawdownPoint[];
  monthly_returns: MonthlyReturnCell[];
  tf_matrix?: TFMatrixRow[];
  summary: {
    total_return: number;
    sharpe: number;
    max_dd: number;
    win_rate: number;
    total_trades: number;
    profit_factor: number;
  };
}

/** Batch backtest result (universe scan) */
export interface BatchBacktestResult {
  scan_results: UniverseScanCell[];
  top_performers: TopPerformerBubble[];
  dsr_ranking: DSREntry[];
  strategies: string[];
  symbols: string[];
}
