export interface AttributionResponse {
  total_pnl: number;
  total_trades: number;
  win_rate: number;
  sharpe_ratio: number;
  by_strategy: StrategyAttribution[];
  by_symbol: SymbolAttribution[];
}

export interface StrategyAttribution {
  strategy_id: string;
  pnl: number;
  trade_count: number;
  win_rate: number;
}

export interface SymbolAttribution {
  symbol: string;
  pnl: number;
  trade_count: number;
}

export interface MonthlyPnLResponse {
  entries: MonthlyEntry[];
  best_month_pnl: number;
  worst_month_pnl: number;
}

export interface MonthlyEntry {
  year: number;
  month: number;
  pnl: number;
  return_pct: number;
  trade_count: number;
}

export interface ByStrategyResponse {
  strategies: ByStrategyEntry[];
}

export interface ByStrategyEntry {
  strategy_id: string;
  total_pnl: number;
  trade_count: number;
  win_rate: number;
  sharpe: number;
  max_drawdown_pct: number;
}

export interface PerformanceData {
  dates: string[];
  equity_curve: number[];
  daily_returns: number[];
  drawdown: number[];
}
