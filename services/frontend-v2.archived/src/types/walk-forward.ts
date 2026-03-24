export interface WalkForwardRequest {
  strategy_type: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  in_sample_pct?: number;
  num_folds?: number;
  optimize_metric?: string;
  params_grid?: Record<string, unknown>;
}

export interface WalkForwardResult {
  result_uid: string;
  strategy_type: string;
  status: "pending" | "running" | "completed" | "failed";
  folds: WalkForwardFold[];
  aggregate_sharpe: number;
  aggregate_return_pct: number;
  best_params: Record<string, unknown>;
  created_at: string;
  error?: string;
}

export interface WalkForwardFold {
  fold_number: number;
  in_sample_start: string;
  in_sample_end: string;
  out_sample_start: string;
  out_sample_end: string;
  in_sample_sharpe: number;
  out_sample_sharpe: number;
  best_params: Record<string, unknown>;
  total_trades: number;
  return_pct: number;
}
