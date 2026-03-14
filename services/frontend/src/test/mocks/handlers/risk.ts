/**
 * MSW handlers for risk API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

export const riskHandlers = [
  // GET /risk/kill-switch
  http.get(`${API_BASE}/risk/kill-switch`, async () => {
    await delay(50);
    return HttpResponse.json({ active: false });
  }),

  // POST /risk/kill-switch/toggle
  http.post(`${API_BASE}/risk/kill-switch/toggle`, async ({ request }) => {
    await delay(50);
    const pin = request.headers.get("X-Trading-PIN");
    if (!pin) {
      return HttpResponse.json({ detail: "Trading PIN required" }, { status: 403 });
    }
    return HttpResponse.json({ active: true, message: "Kill switch toggled" });
  }),

  // GET /risk/var
  http.get(`${API_BASE}/risk/var`, async () => {
    await delay(50);
    return HttpResponse.json({
      var_95: 210000,
      var_99: 350000,
      cvar_95: 410000,
      cvar_99: 520000,
      portfolio_value: 2000000,
      method: "historical",
    });
  }),

  // POST /risk/stress-test
  http.post(`${API_BASE}/risk/stress-test`, async () => {
    await delay(50);
    return HttpResponse.json({
      results: [
        { scenario_name: "Flash Crash -10%", impact: -520000, impact_pct: -26.0, stressed_value: 1480000 },
        { scenario_name: "Rate Hike", impact: -180000, impact_pct: -9.0, stressed_value: 1820000 },
      ],
      portfolio_value: 2000000,
    });
  }),

  // GET /risk/concentration
  http.get(`${API_BASE}/risk/concentration`, async () => {
    await delay(50);
    return HttpResponse.json({
      hhi: 2300,
      is_concentrated: false,
      entries: [
        { symbol: "RELIANCE", sector: "Energy", weight_pct: 25.0, value: 500000 },
        { symbol: "TCS", sector: "IT", weight_pct: 20.0, value: 400000 },
        { symbol: "INFY", sector: "IT", weight_pct: 15.0, value: 300000 },
      ],
    });
  }),

  // GET /risk/correlations
  http.get(`${API_BASE}/risk/correlations`, async () => {
    await delay(50);
    return HttpResponse.json({
      pairs: [
        { symbol_a: "TCS", symbol_b: "INFY", correlation: 0.85 },
        { symbol_a: "RELIANCE", symbol_b: "HDFC", correlation: 0.45 },
      ],
      high_correlation_count: 1,
    });
  }),

  // GET /risk/otr
  http.get(`${API_BASE}/risk/otr`, async () => {
    await delay(50);
    return HttpResponse.json({
      otr: 8.5,
      limit: 50,
      order_count: 17,
      trade_count: 2,
    });
  }),

  // GET /risk/regime
  http.get(`${API_BASE}/risk/regime`, async () => {
    await delay(50);
    return HttpResponse.json({
      regime: "TRENDING",
      confidence: 0.75,
      hurst: 0.62,
    });
  }),
];
