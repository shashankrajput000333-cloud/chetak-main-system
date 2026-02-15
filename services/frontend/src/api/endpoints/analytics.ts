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
};
