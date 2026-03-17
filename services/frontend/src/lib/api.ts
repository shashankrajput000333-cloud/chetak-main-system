import axios from "axios";
import type {
  BacktestResult,
  BrokerStatus,
  ConflictLog,
  Order,
  OrchestratorSession,
  Position,
  Strategy,
  SubscriptionMapping,
} from "./types";
import { useAuthStore } from "@/stores/authStore";
import { API_BASE_URL } from "@/config";

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }

  // CSRF protection: read csrf_token cookie and attach as header
  const csrfMatch = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]*)/);
  if (csrfMatch) {
    config.headers["X-CSRF-Token"] = decodeURIComponent(csrfMatch[1]);
  }

  // Mark as AJAX request for server-side origin checks
  config.headers["X-Requested-With"] = "XMLHttpRequest";

  return config;
});

let isRefreshing = false;
let refreshQueue: Array<(token: string | null) => void> = [];

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error?.config;
    const status = error?.response?.status as number | undefined;
    const isAuthRoute = String(originalRequest?.url ?? "").includes("/auth/");

    if (status === 401 && originalRequest && !originalRequest._retry && !isAuthRoute) {
      originalRequest._retry = true;

      if (isRefreshing) {
        const token = await new Promise<string | null>((resolve) => {
          refreshQueue.push(resolve);
        });
        if (token) {
          originalRequest.headers.Authorization = `Bearer ${token}`;
        }
        return api(originalRequest);
      }

      isRefreshing = true;
      try {
        const refreshRes = await api.post<{ access_token: string }>("/auth/refresh");
        const token = refreshRes.data.access_token;
        const { username, role } = useAuthStore.getState();
        useAuthStore.getState().login(token, username ?? "", role);
        refreshQueue.forEach((resolve) => resolve(token));
        refreshQueue = [];
        originalRequest.headers.Authorization = `Bearer ${token}`;
        return api(originalRequest);
      } catch (refreshErr) {
        refreshQueue.forEach((resolve) => resolve(null));
        refreshQueue = [];
        useAuthStore.getState().logout();
        throw refreshErr;
      } finally {
        isRefreshing = false;
      }
    }
    throw error;
  }
);

export const authApi = {
  login: (username: string, password: string) =>
    api.post<{ access_token: string; token_type: string; role: "admin" | "trader" | "viewer" }>("/auth/login", {
      username,
      password,
    }),
  register: (username: string, email: string, password: string) =>
    api.post("/auth/register", { username, email, password }),
  refresh: () => api.post<{ access_token: string; token_type: string }>("/auth/refresh"),
  logout: () => api.post("/auth/logout"),
  me: () => api.get<{ username: string; role: string }>("/auth/me"),
};

export const strategiesApi = {
  list: () => api.get<Strategy[]>("/strategies/"),
  create: (data: Record<string, unknown>) => api.post<Strategy>("/strategies/", data),
  get: (id: string) => api.get<Strategy>(`/strategies/${id}`),
  update: (id: string, data: Record<string, unknown>) => api.patch<Strategy>(`/strategies/${id}`, data),
  delete: (id: string) => api.delete(`/strategies/${id}`),
  enable: (id: string) => api.post<Strategy>(`/strategies/${id}/enable`),
  disable: (id: string) => api.post<Strategy>(`/strategies/${id}/disable`),
  getMetrics: (id: string) =>
    api.get<{ total_pnl: number; win_rate: number; total_trades: number; active_positions: number }>(
      `/strategies/${id}/metrics`,
    ),
};

export const tradingApi = {
  placeOrder: (
    data: {
      symbol: string;
      side: "BUY" | "SELL" | "buy" | "sell";
      quantity: number;
      price?: number;
      price_paisa?: number;
      order_type?: string;
      stop_loss?: number;
      target?: number;
    },
    pin?: string,
  ) =>
    api.post<Order>(
      "/trading/orders",
      {
        ...data,
        side: String(data.side).toLowerCase(),
        price_paisa:
          data.price_paisa ??
          (typeof data.price === "number" ? Math.round(data.price * 100) : undefined),
      },
      pin ? { headers: { "X-Trading-PIN": pin } } : undefined,
    ),
  listOrders: () => api.get<Order[]>("/trading/orders/"),
  getOrder: (orderId: string) => api.get<Order>(`/trading/orders/${orderId}`),
  cancelOrder: (orderId: string, pin?: string) =>
    api.delete<Order>(
      `/trading/orders/${orderId}`,
      pin ? { headers: { "X-Trading-PIN": pin } } : undefined,
    ),
  listPositions: () => api.get<Position[]>("/trading/positions/"),
  livePnl: () =>
    api.get<{
      total_realized: number;
      total_unrealized: number;
      net_pnl: number;
      positions: Position[];
      open_count: number;
      filled_count: number;
    }>("/trading/live-pnl"),
  closePosition: (symbol: string, pin?: string) =>
    api.post<{ status: string }>(
      `/trading/positions/${symbol}/close`,
      null,
      pin ? { headers: { "X-Trading-PIN": pin } } : undefined,
    ),
  getOrderDecision: (orderId: string) =>
    api.get<{
      order_id: string;
      signal_type: string;
      signal_confidence: number;
      regime: string;
      ml_penalty: number;
      regime_penalty: number;
      correlation_penalty: number;
      combined_penalty: number;
      sizing_method: string;
      timestamp: string;
    }>(`/trading/orders/${orderId}/decision`),
};

export const brokersApi = {
  list: () => api.get<BrokerStatus[]>("/brokers/"),
  get: (brokerName: string) => api.get<BrokerStatus>(`/brokers/${brokerName}`),
  updateCredentials: (
    brokerName: string,
    creds: { api_key?: string; api_secret?: string; totp_secret?: string },
  ) => api.put<{ status: string }>(`/brokers/${brokerName}/credentials`, creds),
  testConnection: (brokerName: string) =>
    api.post<{ connected: boolean; message?: string }>(`/brokers/${brokerName}/test`),
};

export const orchestratorApi = {
  status: () =>
    api.get<{
      sessions?: OrchestratorSession[];
      subscriptions?: SubscriptionMapping[];
      conflicts?: ConflictLog[];
      active_sessions?: number;
      total_strategies?: number;
    }>("/orchestrator/status"),
  deploy: (data: { strategy_id: string; params?: Record<string, unknown> }, pin?: string) =>
    api.post<{ session_id: string; status: string; message?: string }>(
      "/orchestrator/deploy",
      data,
      pin ? { headers: { "X-Trading-PIN": pin } } : undefined,
    ),
  undeploy: (strategyId: string, pin?: string) =>
    api.post<{ status: string; strategy_id: string }>("/orchestrator/undeploy", null, {
      params: { strategy_id: strategyId },
      ...(pin ? { headers: { "X-Trading-PIN": pin } } : {}),
    }),
  pause: (strategyId: string) =>
    api.post<{ status: string; strategy_id: string }>("/orchestrator/pause", null, {
      params: { strategy_id: strategyId },
    }),
  resume: (strategyId: string) =>
    api.post<{ status: string; strategy_id: string }>("/orchestrator/resume", null, {
      params: { strategy_id: strategyId },
    }),
};

export const simulationApi = {
  runBacktest: (data: Record<string, unknown>) =>
    api.post<BacktestResult>("/backtest/run", data),
  startPaperTrading: (data: Record<string, unknown>) =>
    api.post<{
      session_id: string;
      status: string;
      strategy: string;
      symbols: string[];
    }>("/paper-trading/start", data),
  stopPaperTrading: (sessionId: string) =>
    api.post<{
      session_id: string;
      status: string;
      total_pnl: number;
      total_fees: number;
      trade_count: number;
      max_drawdown_pct: number;
      final_equity: number;
    }>(`/paper-trading/${sessionId}/stop`),
  getPaperStatus: (sessionId: string) =>
    api.get<{
      session_id: string;
      running: boolean;
      equity: number;
      available_capital: number;
      total_pnl: number;
      total_fees: number;
      trade_count: number;
      open_positions: number;
      max_drawdown_pct: number;
      tick_count: number;
      signal_count: number;
    }>(`/paper-trading/${sessionId}/status`),
  getPaperPortfolio: (sessionId: string) =>
    api.get<{
      session_id: string;
      positions: Array<{
        symbol: string;
        side: string;
        quantity: number;
        avg_price: number;
        unrealized_pnl: number;
        realized_pnl: number;
      }>;
    }>(`/paper-trading/${sessionId}/portfolio`),
  listPaperSessions: () =>
    api.get<Array<Record<string, unknown>>>("/paper-trading/sessions"),
  runScan: (data: Record<string, unknown>) =>
    api.post<{ results: Array<Record<string, unknown>> }>("/scanner/run", data),
  runPortfolioBacktest: (data: Record<string, unknown>) =>
    api.post("/backtest/portfolio", data),
  runStressTest: (data: Record<string, unknown>) =>
    api.post("/backtest/stress", data),
  runMlBacktest: (data: Record<string, unknown>) =>
    api.post("/backtest/ml", data),
};

export const intelligenceApi = {
  getLeaderboard: () => api.get("/intelligence/leaderboard"),
  getAllocation: () => api.get("/intelligence/allocation"),
  getMlComparison: () => api.get("/intelligence/ml-comparison"),
  getAutopilotLog: (page = 1, limit = 50) =>
    api.get(`/intelligence/autopilot-log?page=${page}&limit=${limit}`),
  override: (data: { strategy_type: string; symbol: string; active: boolean }) =>
    api.post("/intelligence/override", data),
  getConfig: () => api.get("/intelligence/config"),
  updateConfig: (data: Record<string, unknown>) =>
    api.put("/intelligence/config", data),
};
