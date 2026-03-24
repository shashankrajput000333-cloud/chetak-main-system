export interface BacktestRequest {
  strategy_type: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_capital?: number;
  params?: Record<string, unknown>;
}

export interface BacktestResult {
  backtest_id: string;
  strategy_type: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_capital: number;
  final_equity: number;
  total_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  total_trades: number;
  win_rate: number;
  profit_factor: number;
  trades: BacktestTrade[];
  equity_curve: EquityPoint[];
  status: "pending" | "running" | "completed" | "failed";
  error?: string;
  created_at: string;
}

export interface BacktestTrade {
  symbol: string;
  side: "BUY" | "SELL";
  entry_price: number;
  exit_price: number;
  quantity: number;
  pnl: number;
  return_pct: number;
  entry_time: string;
  exit_time: string;
}

export interface EquityPoint {
  timestamp: string;
  equity: number;
  drawdown: number;
}

export interface PortfolioBacktestRequest {
  strategies: { strategy_type: string; symbols: string[]; params?: Record<string, unknown> }[];
  start_date: string;
  end_date: string;
  initial_capital?: number;
  rebalance_frequency?: string;
}

export interface StressTestRequest {
  symbols: string[];
  scenarios?: string[];
}

export interface StressTestResult {
  scenarios: StressScenario[];
  worst_case_loss: number;
  portfolio_value: number;
}

export interface StressScenario {
  name: string;
  description: string;
  portfolio_impact_pct: number;
  portfolio_value: number;
}

export interface PaperSession {
  session_id: string;
  strategy_type: string;
  symbols: string[];
  status: "active" | "stopped";
  initial_capital: number;
  current_equity: number;
  pnl: number;
  trade_count: number;
  started_at: string;
  stopped_at?: string;
}

export interface ScannerRequest {
  scan_type: string;
  universe?: string[];
  params?: Record<string, unknown>;
}

export interface ScannerResult {
  symbol: string;
  score: number;
  signal: string;
  metrics: Record<string, number>;
}
