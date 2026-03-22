export const mockAttribution = {
  total_pnl: 525,
  by_strategy: [
    { strategy_id: "ema_crossover", pnl: 350, trades: 25 },
    { strategy_id: "mean_reversion", pnl: 175, trades: 20 },
  ],
};

export const mockMonthlyPnL = {
  entries: [
    { month: "2026-01", pnl: 1200 },
    { month: "2026-02", pnl: 800 },
    { month: "2026-03", pnl: 525 },
  ],
};

export const mockByStrategy = {
  strategies: [
    { strategy_id: "ema_crossover", name: "EMA Crossover", pnl: 350, trades: 25, win_rate: 0.64 },
    { strategy_id: "mean_reversion", name: "Mean Reversion", pnl: 175, trades: 20, win_rate: 0.55 },
  ],
};
