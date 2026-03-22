export const mockStrategies = [
  {
    id: "strat-001",
    strategy_id: "ema_crossover",
    name: "EMA Crossover",
    strategy_type: "ema_crossover",
    type: "ema_crossover",
    is_active: true,
    enabled: true,
    parameters: { fast_ema: 9, slow_ema: 21, symbol: "NSE:RELIANCE" },
    capital_allocated: 100000,
    created_at: "2026-01-15T10:00:00Z",
    updated_at: "2026-03-01T08:00:00Z",
  },
  {
    id: "strat-002",
    strategy_id: "rsi_mean_reversion",
    name: "RSI Mean Reversion",
    strategy_type: "mean_reversion",
    type: "mean_reversion",
    is_active: true,
    enabled: true,
    parameters: { lookback: 20, z_threshold: 2.0, symbol: "NSE:TCS" },
    capital_allocated: 50000,
    created_at: "2026-02-01T10:00:00Z",
    updated_at: "2026-03-01T08:00:00Z",
  },
];

export const mockStrategyMetrics = {
  total_trades: 45,
  win_rate: 0.622,
  avg_profit: 320,
  avg_loss: -180,
  sharpe_ratio: 1.45,
  max_drawdown: -2.1,
  profit_factor: 1.78,
  total_pnl: 5250,
};
