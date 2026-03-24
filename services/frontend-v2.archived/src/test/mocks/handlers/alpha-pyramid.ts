import { http, HttpResponse } from "msw";

export const alphaPyramidHandlers = [
  http.get("/api/v1/alpha-pyramid/universe", () => {
    return HttpResponse.json({
      rankings: [
        { rank: 1, symbol: "NSE:RELIANCE", predicted_return: 0.82, sector: "Oil & Gas", confidence: 0.65, selected: true },
        { rank: 2, symbol: "NSE:TCS", predicted_return: 0.75, sector: "IT", confidence: 0.61, selected: true },
        { rank: 3, symbol: "NSE:HDFCBANK", predicted_return: 0.68, sector: "Banking", confidence: 0.58, selected: false },
      ],
      selected_count: 2,
    });
  }),

  http.get("/api/v1/alpha-pyramid/layers", () => {
    return HttpResponse.json({
      layers: [
        { layer: "Single-TF Technicals", sharpe_contribution: 0.45, feature_count: 42 },
        { layer: "Regime Adaptation", sharpe_contribution: 0.35, feature_count: 5 },
        { layer: "Multi-Timeframe", sharpe_contribution: 0.28, feature_count: 40 },
      ],
      total_sharpe: 1.08,
    });
  }),

  http.get("/api/v1/alpha-pyramid/features/status", () => {
    return HttpResponse.json({
      total_vectors: 5760000,
      symbols_covered: 198,
      latest: "2026-03-22T10:25:00+00:00",
      version: "v3_126d",
    });
  }),

  http.get("/api/v1/alpha-pyramid/features/importance", () => {
    return HttpResponse.json([
      { feature: "rsi_14", importance: 0.15 },
      { feature: "sector_momentum_rank", importance: 0.12 },
      { feature: "delivery_zscore", importance: -0.09 },
    ]);
  }),

  http.get("/api/v1/alpha-pyramid/features/freshness", () => {
    return HttpResponse.json({
      symbols: [
        { symbol: "NSE:RELIANCE", latest: "2026-03-22T10:24:00", age_minutes: 1.2, stale: false },
        { symbol: "NSE:TCS", latest: null, age_minutes: 999.0, stale: true },
      ],
      stale_count: 1,
    });
  }),

  http.get("/api/v1/alpha-pyramid/models", () => {
    return HttpResponse.json([
      { symbol: "NSE:RELIANCE", model_type: "lightgbm", version: "v3_20260322", cv_log_loss: 0.42, created_at: "2026-03-22T06:00:00" },
      { symbol: "NSE:TCS", model_type: "xgboost", version: "v3_20260322", cv_log_loss: 0.38, created_at: "2026-03-22T06:00:00" },
    ]);
  }),

  http.get("/api/v1/alpha-pyramid/reconciliation", () => {
    return HttpResponse.json({
      entries: [
        { date: "2026-03-21", accuracy: 0.58, profit_factor: 1.2, sharpe_estimate: 0.85 },
        { date: "2026-03-20", accuracy: 0.55, profit_factor: 1.1, sharpe_estimate: 0.78 },
      ],
      overall_accuracy: 0.56,
      period_days: 30,
    });
  }),

  http.get("/api/v1/alpha-pyramid/backtest-comparison", () => {
    return HttpResponse.json({
      backtest_sharpe: 1.45,
      live_sharpe: 1.12,
      gap: -0.33,
    });
  }),

  http.get("/api/v1/alpha-pyramid/alpha-decay", () => {
    return HttpResponse.json({
      decay_half_life_min: 45,
      decay_curve: [
        { minutes_after_signal: 1, remaining_alpha_pct: 95 },
        { minutes_after_signal: 15, remaining_alpha_pct: 72 },
        { minutes_after_signal: 45, remaining_alpha_pct: 50 },
        { minutes_after_signal: 90, remaining_alpha_pct: 25 },
      ],
    });
  }),

  http.get("/api/v1/alpha-pyramid/sectors", () => {
    return HttpResponse.json({
      sectors: [
        { sector: "Banking", avg_alpha: 0.78, stock_count: 35, top_stock: "HDFCBANK" },
        { sector: "IT", avg_alpha: 0.45, stock_count: 28, top_stock: "TCS" },
      ],
      date: "2026-03-22",
    });
  }),

  http.get("/api/v1/alpha-pyramid/pipeline", () => {
    return HttpResponse.json({
      active_symbols: 198,
      signals_today: 42,
      avg_latency_ms: 12.5,
    });
  }),
];
