import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const SlippageEntrySchema = z.object({
  order_id: z.string(),
  symbol: z.string(),
  side: z.enum(['buy', 'sell']),
  expected_price: z.number(),
  fill_price: z.number(),
  slippage_bps: z.number(),
  latency_ms: z.number(),
  broker: z.string(),
  filled_at: z.string(),
});
export type SlippageEntry = z.infer<typeof SlippageEntrySchema>;

const BrokerScoreSchema = z.object({
  broker: z.string(),
  avg_slippage_bps: z.number(),
  avg_latency_ms: z.number(),
  fill_rate: z.number(),
  total_orders: z.number(),
  total_filled: z.number(),
  total_rejected: z.number(),
});
export type BrokerScore = z.infer<typeof BrokerScoreSchema>;

const ExecutionQualityResponseSchema = z.object({
  summary: z.object({
    avg_slippage_bps: z.number(),
    median_slippage_bps: z.number(),
    p95_slippage_bps: z.number(),
    avg_latency_ms: z.number(),
    median_latency_ms: z.number(),
    p95_latency_ms: z.number(),
    fill_rate: z.number(),
    total_orders: z.number(),
    implementation_shortfall_bps: z.number(),
  }),
  by_broker: z.array(BrokerScoreSchema),
  recent_fills: z.array(SlippageEntrySchema),
  slippage_distribution: z.array(z.object({
    bucket: z.string(),
    count: z.number(),
  })),
});
export type ExecutionQualityResponse = z.infer<typeof ExecutionQualityResponseSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const executionApi = {
  async getExecutionQuality(params?: { days?: number }): Promise<ExecutionQualityResponse> {
    const { data } = await api.get('/analytics/execution-quality', { params });
    return ExecutionQualityResponseSchema.parse(data);
  },
};
