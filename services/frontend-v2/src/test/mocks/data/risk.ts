export const mockRiskMetrics = {
  daily_pnl: 245.5,
  daily_loss_limit: -5000,
  current_drawdown: -0.8,
  max_drawdown: -2.1,
  otr_current: 12,
  otr_limit: 50,
  var_95: -1250,
  positions_count: 3,
  margin_utilization: 0.16,
};

export const mockKillSwitchStatus = {
  is_active: false,
  state: "armed",
  triggered_by: null,
  triggered_at_ms: null,
  reason: "",
};

export const mockVaR = {
  var_95: -1250,
  var_99: -2100,
  cvar_95: -1800,
  method: "historical",
  window_days: 252,
};

export const mockConcentration = {
  by_symbol: [
    { symbol: "NSE:RELIANCE", weight: 0.45 },
    { symbol: "NSE:TCS", weight: 0.35 },
    { symbol: "NSE:HDFCBANK", weight: 0.20 },
  ],
  hhi: 0.355,
};

export const mockCorrelations = {
  symbols: ["NSE:RELIANCE", "NSE:TCS", "NSE:HDFCBANK"],
  matrix: [
    [1.0, 0.32, 0.28],
    [0.32, 1.0, 0.45],
    [0.28, 0.45, 1.0],
  ],
};
