export interface ApiResponse<T> {
  data: T;
  message?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  limit: number;
}

export interface DashboardSummary {
  total_strategies: number;
  active_strategies: number;
  total_orders_today: number;
  open_orders: number;
  filled_orders: number;
  total_positions: number;
  total_realized_pnl: number;
  total_pnl: number;
  equity: number;
  margin_used: number;
  margin_available: number;
  kill_switch_active: boolean;
  kill_switch_reason: string;
  market_session: string;
  timestamp_ms: number;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  username: string;
  role: string;
}

export interface OrchestratorStatus {
  state: string;
  phase: string;
  subscriptions: string[];
  conflicts: string[];
  total_strategies: number;
}
