export interface Strategy {
  id: string;
  strategy_id: string;
  name: string;
  type: string;
  strategy_type: string;
  symbols: string[];
  parameters: Record<string, unknown>;
  params: Record<string, unknown>;
  enabled: boolean;
  is_active: boolean;
  max_position_size: number;
  risk_budget: number;
  created_at: number;
  updated_at: number;
}

export interface StrategyMetrics {
  strategy_id: string;
  total_pnl: number;
  win_rate: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  active_positions: number;
  sharpe_ratio?: number;
  max_drawdown?: number;
  avg_holding_time?: number;
  avg_pnl?: number;
}

export interface StrategyStatus {
  strategy_id: string;
  status: "running" | "paused" | "error" | "stopped";
  message?: string;
  today_pnl?: number;
  today_trades?: number;
}

export interface StrategyCreate {
  name: string;
  strategy_type: string;
  symbols: string[];
  params?: Record<string, unknown>;
  risk_budget?: number;
  max_position_size?: number;
}

export interface StrategyUpdate {
  name?: string;
  params?: Record<string, unknown>;
  risk_budget?: number;
  enabled?: boolean;
}

export interface StrategyVersion {
  version: number;
  parameters: Record<string, unknown>;
  change_reason: string;
  created_at: string;
}
