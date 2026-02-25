/**
 * MSW handlers for ML API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

export const mlHandlers = [
  // GET /ml/status
  http.get(`${API_BASE}/ml/status`, async () => {
    await delay(50);
    return HttpResponse.json({
      anomaly_detector: {
        active: true,
        warmup_current: 200,
        warmup_required: 200,
        threshold: 4.5,
      },
      drift_monitor: {
        active: false,
        reference_set: false,
        reference_samples: 0,
      },
      model_server: {
        champion: { name: "xgb", version: "v2.1", accuracy: 0.623, predictions: 847 },
        challenger: { name: "lgbm", version: "v1.0", accuracy: 0.581, predictions: 312 },
      },
      adaptive_sizer: {
        active: true,
        current_penalty: 0.85,
      },
    });
  }),

  // GET /ml/drift/:strategyId
  http.get(`${API_BASE}/ml/drift/:strategyId`, async () => {
    await delay(50);
    return HttpResponse.json({
      strategy_id: "strat-001",
      features: [
        { feature: "RSI(14)", psi: 0.08, severity: "ok" },
        { feature: "MACD Hist", psi: 0.15, severity: "warn" },
        { feature: "ATR%", psi: 0.05, severity: "ok" },
        { feature: "EMA Spread", psi: 0.28, severity: "high" },
      ],
      overall_penalty: 0.72,
    });
  }),

  // GET /ml/inference/:strategyId
  http.get(`${API_BASE}/ml/inference/:strategyId`, async () => {
    await delay(50);
    return HttpResponse.json({
      strategy_id: "strat-001",
      records: [
        {
          timestamp: "2026-02-26T10:32:00Z",
          symbol: "RELIANCE",
          model_score: 0.45,
          anomaly_penalty: 1.0,
          drift_penalty: 0.85,
          regime_penalty: 0.90,
          correlation_penalty: 0.94,
          final_confidence: 0.77,
          quantity: 73,
          signal: "BUY",
        },
        {
          timestamp: "2026-02-26T10:32:00Z",
          symbol: "TCS",
          model_score: -0.12,
          anomaly_penalty: 0.5,
          drift_penalty: 1.0,
          regime_penalty: 0.90,
          correlation_penalty: 1.0,
          final_confidence: 0.45,
          quantity: 0,
          signal: "HOLD",
        },
      ],
    });
  }),
];
