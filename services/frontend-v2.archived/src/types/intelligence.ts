export interface LeaderboardEntry {
  strategy_id: string;
  symbol: string;
  score: number;
  pnl: number;
  trades: number;
  win_rate: number;
  sharpe: number;
  allocation_pct: number;
}

export interface AllocationEntry {
  strategy_type: string;
  capital: number;
  weight_pct: number;
  strategy_count: number;
}

export interface MLComparison {
  models: MLModelCompare[];
}

export interface MLModelCompare {
  model_type: string;
  symbol: string;
  accuracy: number;
  profit_attribution: number;
  total_predictions: number;
}

export interface AutopilotLogEntry {
  date: string;
  action: string;
  strategy_id: string;
  details: string;
  outcome?: string;
}

export interface AutopilotConfig {
  enabled: boolean;
  min_sharpe: number;
  max_allocation_pct: number;
  rebalance_time: string;
  lookback_days: number;
}
