export interface MonteCarloRequest {
  trade_pnls: number[];
  num_simulations?: number;
  initial_capital?: number;
  ruin_threshold?: number;
  num_trades_forward?: number;
}

export interface MonteCarloResult {
  simulations: number;
  initial_capital: number;
  median_final_equity: number;
  mean_final_equity: number;
  percentile_5: number;
  percentile_95: number;
  probability_of_ruin: number;
  ruin_threshold: number;
  equity_paths: number[][];
  distribution: { bucket: number; count: number }[];
}
