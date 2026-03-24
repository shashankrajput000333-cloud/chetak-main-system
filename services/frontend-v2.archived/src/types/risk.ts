export interface KillSwitchState {
  triggered: boolean;
  reason: string;
  triggered_at: string | null;
  triggered_by: string | null;
}

export interface KillSwitchStatus {
  is_active: boolean;
  state: string;
  triggered_by: string;
  triggered_at_ms: number;
  reason: string;
  history: KillSwitchEvent[];
}

export interface KillSwitchEvent {
  state: string;
  triggered_by: string;
  reason: string;
  timestamp_ms: number;
  cancelled_orders: number;
}

export interface RiskMetrics {
  daily_pnl: number;
  daily_loss_limit: number;
  otr_current: number;
  otr_limit: number;
  max_drawdown: number;
  var_95: number;
  positions_count: number;
  total_exposure: number;
}

export interface VaRResponse {
  var_95: number;
  var_99: number;
  cvar_95: number;
  cvar_99: number;
  portfolio_value: number;
  method: string;
}

export interface ConcentrationResponse {
  hhi: number;
  is_concentrated: boolean;
  entries: ConcentrationEntry[];
}

export interface ConcentrationEntry {
  symbol: string;
  sector: string;
  weight_pct: number;
  value: number;
}

export interface CorrelationResponse {
  pairs: CorrelationPair[];
  high_correlation_count: number;
}

export interface CorrelationPair {
  symbol_a: string;
  symbol_b: string;
  correlation: number;
}
