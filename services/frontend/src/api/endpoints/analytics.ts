import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const StrategyAttributionSchema = z.object({
  strategy_id: z.string(),
  pnl: z.number(),
  trade_count: z.number(),
  win_rate: z.number(),
});

const SymbolAttributionSchema = z.object({
  symbol: z.string(),
  pnl: z.number(),
  trade_count: z.number(),
});

const AttributionResponseSchema = z.object({
  total_pnl: z.number(),
  total_trades: z.number(),
  win_rate: z.number(),
  sharpe_ratio: z.number(),
  by_strategy: z.array(StrategyAttributionSchema),
  by_symbol: z.array(SymbolAttributionSchema),
});
export type AttributionResponse = z.infer<typeof AttributionResponseSchema>;

const MonthlyEntrySchema = z.object({
  year: z.number(),
  month: z.number(),
  pnl: z.number(),
  return_pct: z.number(),
  trade_count: z.number(),
});

const MonthlyResponseSchema = z.object({
  entries: z.array(MonthlyEntrySchema),
  best_month_pnl: z.number(),
  worst_month_pnl: z.number(),
});
export type MonthlyResponse = z.infer<typeof MonthlyResponseSchema>;

const ByStrategyEntrySchema = z.object({
  strategy_id: z.string(),
  total_pnl: z.number(),
  trade_count: z.number(),
  win_rate: z.number(),
  sharpe: z.number(),
  max_drawdown_pct: z.number(),
});

const ByStrategyResponseSchema = z.object({
  strategies: z.array(ByStrategyEntrySchema),
});
export type ByStrategyResponse = z.infer<typeof ByStrategyResponseSchema>;

const DrawdownResponseSchema = z.object({
  current_drawdown_pct: z.number(),
  max_drawdown_pct: z.number(),
  max_drawdown_date: z.string().optional(),
  recovery_days: z.number().int().optional(),
  underwater_curve: z.array(z.object({
    date: z.string(),
    drawdown_pct: z.number(),
  })).default([]),
});
export type DrawdownResponse = z.infer<typeof DrawdownResponseSchema>;

const RollingMetricsResponseSchema = z.object({
  windows: z.array(z.object({
    window_days: z.number().int(),
    sharpe: z.number(),
    sortino: z.number(),
    calmar: z.number().optional(),
  })),
});
export type RollingMetricsResponse = z.infer<typeof RollingMetricsResponseSchema>;

const ReturnsHistogramSchema = z.object({
  buckets: z.array(z.object({
    range_start: z.number(),
    range_end: z.number(),
    count: z.number().int(),
  })),
  mean: z.number(),
  std_dev: z.number(),
  skew: z.number().optional(),
  kurtosis: z.number().optional(),
});
export type ReturnsHistogram = z.infer<typeof ReturnsHistogramSchema>;

const FillQualityResponseSchema = z.object({
  avg_slippage_bps: z.number(),
  fill_rate_pct: z.number(),
  avg_latency_ms: z.number().optional(),
  vwap_deviation_bps: z.number().optional(),
});
export type FillQualityResponse = z.infer<typeof FillQualityResponseSchema>;

const SentimentResponseSchema = z.object({
  market_score: z.number(),
  symbols: z.array(z.object({
    symbol: z.string(),
    score: z.number(),
    article_count: z.number().int(),
    direction: z.string(),
  })),
  headlines: z.array(z.object({
    title: z.string(),
    source: z.string().optional(),
    score: z.number(),
  })).default([]),
});
export type SentimentResponse = z.infer<typeof SentimentResponseSchema>;

const CorrelationRiskResponseSchema = z.object({
  penalty: z.number(),
  high_corr_pairs: z.number().int(),
  total_pairs: z.number().int(),
});
export type CorrelationRiskResponse = z.infer<typeof CorrelationRiskResponseSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const analyticsApi = {
  async getAttribution(params?: { start_date?: string; end_date?: string }): Promise<AttributionResponse> {
    const { data } = await api.get('/analytics/attribution', { params });
    return AttributionResponseSchema.parse(data);
  },

  async getMonthly(): Promise<MonthlyResponse> {
    const { data } = await api.get('/analytics/monthly');
    return MonthlyResponseSchema.parse(data);
  },

  async getByStrategy(): Promise<ByStrategyResponse> {
    const { data } = await api.get('/analytics/by-strategy');
    return ByStrategyResponseSchema.parse(data);
  },

  async getDrawdown(): Promise<DrawdownResponse> {
    const { data } = await api.get('/analytics/drawdown');
    return DrawdownResponseSchema.parse(data);
  },

  async getRollingMetrics(): Promise<RollingMetricsResponse> {
    const { data } = await api.get('/analytics/rolling-metrics');
    return RollingMetricsResponseSchema.parse(data);
  },

  async getReturnsHistogram(): Promise<ReturnsHistogram> {
    const { data } = await api.get('/analytics/returns-histogram');
    return ReturnsHistogramSchema.parse(data);
  },

  async getFillQuality(): Promise<FillQualityResponse> {
    const { data } = await api.get('/analytics/fill-quality');
    return FillQualityResponseSchema.parse(data);
  },

  async getSentiment(): Promise<SentimentResponse> {
    const { data } = await api.get('/analytics/sentiment');
    return SentimentResponseSchema.parse(data);
  },

  async getCorrelationRisk(): Promise<CorrelationRiskResponse> {
    const { data } = await api.get('/analytics/correlation-risk');
    return CorrelationRiskResponseSchema.parse(data);
  },
};
