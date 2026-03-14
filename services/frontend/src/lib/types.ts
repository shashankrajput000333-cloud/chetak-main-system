export interface TokenResponse {
  access_token: string;
  token_type: string;
  role?: "admin" | "trader" | "viewer";
}

export interface RegisterResponse {
  message?: string;
  username: string;
  email?: string;
}

export interface Strategy {
  id: string;
  strategy_id?: string;
  name: string;
  type?: string;
  strategy_type?: string;
  status?: string;
  symbols: string[];
  parameters?: Record<string, unknown>;
  params?: Record<string, unknown>;
  enabled: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface StrategyCreateInput {
  name: string;
  strategy_type: string;
  symbols: string[];
  params?: Record<string, unknown>;
  risk_budget?: number;
}

export interface StrategyUpdateInput {
  name?: string;
  params?: Record<string, unknown>;
  risk_budget?: number;
  enabled?: boolean;
}

export interface PlaceOrderRequest {
  symbol: string;
  side: "BUY" | "SELL";
  order_type: "MARKET" | "LIMIT" | "SL" | "SL-M";
  quantity: number;
  price?: number;
  price_paisa?: number;
  stop_loss?: number;
  target?: number;
}

export interface Order {
  id: string;
  order_id?: string;
  symbol: string;
  side: string;
  order_type: string;
  quantity: number;
  price?: number;
  price_paisa?: number;
  stop_loss?: number;
  target?: number;
  status: string;
  strategy_id?: string;
  created_at?: string;
  updated_at?: string;
}

export interface Position {
  symbol: string;
  side: string;
  quantity: number;
  avg_price?: number;
  avg_entry?: number;
  current_price?: number;
  ltp?: number;
  pnl?: number;
  pnl_percent?: number;
  strategy_id?: string;
}

export interface BrokerStatus {
  broker: string;
  connected: boolean;
  symbols?: number;
  last_tick?: string;
}

export interface OrchestratorSession {
  strategy_id: string;
  session_id: string;
  state: string;
  symbols: string[];
  broker?: string;
  uptime_seconds?: number;
}

export interface SubscriptionMapping {
  symbol: string;
  strategies: string[];
}

export interface ConflictLog {
  id?: string;
  symbol: string;
  strategies: string[];
  resolution: string;
  resolved_at?: string;
}

export interface OrchestratorStatus {
  sessions: OrchestratorSession[];
  subscriptions: SubscriptionMapping[];
  conflicts: ConflictLog[];
}

export interface DeployRequest {
  strategy_id: string;
  params?: Record<string, unknown>;
}

export interface DeployResponse {
  session_id: string;
  status: string;
  message?: string;
}

export interface BacktestConfig {
  strategy_id: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  initial_capital: number;
}

export interface BacktestResult {
  backtest_id?: string;
  strategy_name?: string;
  status?: string;
  metrics?: {
    total_pnl?: number;
    total_trades?: number;
    win_rate?: number;
    sharpe_ratio?: number;
    sortino_ratio?: number;
    max_drawdown?: number;
    profit_factor?: number;
    elapsed_ms?: number;
  };
  message?: string;
  equity_curve?: { timestamp: string; equity: number }[];
}

export interface ScanFilter {
  indicator: string;
  operator: string;
  value: number | string;
}

export interface ScanResult {
  symbol: string;
  last_price: number;
  rsi?: number;
  volume?: number;
  score?: number;
}
