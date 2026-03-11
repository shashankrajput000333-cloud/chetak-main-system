/**
 * MSW handlers for strategy correlation API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

export const correlationHandlers = [
  // GET /analytics/strategy-correlations
  http.get(`${API_BASE}/analytics/strategy-correlations`, async () => {
    await delay(50);
    return HttpResponse.json({
      strategies: ["momentum_rsi", "breakout_vol", "mean_reversion", "pairs_stat_arb"],
      matrix: [
        [1.0, 0.72, -0.15, 0.08],
        [0.72, 1.0, -0.22, 0.11],
        [-0.15, -0.22, 1.0, 0.45],
        [0.08, 0.11, 0.45, 1.0],
      ],
      pairs: [
        { strategy_a: "momentum_rsi", strategy_b: "breakout_vol", correlation: 0.72 },
        { strategy_a: "momentum_rsi", strategy_b: "mean_reversion", correlation: -0.15 },
        { strategy_a: "momentum_rsi", strategy_b: "pairs_stat_arb", correlation: 0.08 },
        { strategy_a: "breakout_vol", strategy_b: "mean_reversion", correlation: -0.22 },
        { strategy_a: "breakout_vol", strategy_b: "pairs_stat_arb", correlation: 0.11 },
        { strategy_a: "mean_reversion", strategy_b: "pairs_stat_arb", correlation: 0.45 },
      ],
      high_correlation_count: 1,
      lookback_days: 30,
    });
  }),
];
