/**
 * MSW handlers for analytics API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

export const analyticsHandlers = [
  // GET /analytics/attribution
  http.get(`${API_BASE}/analytics/attribution`, async () => {
    await delay(50);
    return HttpResponse.json({
      total_pnl: 45230,
      total_trades: 87,
      win_rate: 0.62,
      sharpe_ratio: 1.85,
      by_strategy: [
        { strategy_id: "momentum_rsi", pnl: 28400, trade_count: 42, win_rate: 0.71 },
        { strategy_id: "breakout_vol", pnl: 12800, trade_count: 28, win_rate: 0.64 },
        { strategy_id: "mean_reversion", pnl: -3200, trade_count: 17, win_rate: 0.35 },
      ],
      by_symbol: [
        { symbol: "RELIANCE", pnl: 18500, trade_count: 30 },
        { symbol: "TCS", pnl: 12400, trade_count: 25 },
      ],
    });
  }),

  // GET /analytics/monthly
  http.get(`${API_BASE}/analytics/monthly`, async () => {
    await delay(50);
    return HttpResponse.json({
      entries: [
        { year: 2026, month: 1, pnl: 32000, return_pct: 3.2, trade_count: 45 },
        { year: 2026, month: 2, pnl: -8500, return_pct: -0.82, trade_count: 38 },
      ],
      best_month_pnl: 32000,
      worst_month_pnl: -8500,
    });
  }),

  // GET /analytics/by-strategy
  http.get(`${API_BASE}/analytics/by-strategy`, async () => {
    await delay(50);
    return HttpResponse.json({
      strategies: [
        { strategy_id: "momentum_rsi", total_pnl: 28400, trade_count: 42, win_rate: 0.71, sharpe: 2.1, max_drawdown_pct: 3.2 },
      ],
    });
  }),
];
