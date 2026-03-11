import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const StrategyCorrelationPairSchema = z.object({
  strategy_a: z.string(),
  strategy_b: z.string(),
  correlation: z.number(),
});

const StrategyCorrelationResponseSchema = z.object({
  strategies: z.array(z.string()),
  matrix: z.array(z.array(z.number())),
  pairs: z.array(StrategyCorrelationPairSchema),
  high_correlation_count: z.number(),
  lookback_days: z.number(),
});
export type StrategyCorrelationResponse = z.infer<typeof StrategyCorrelationResponseSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const correlationApi = {
  async getStrategyCorrelations(lookbackDays = 30): Promise<StrategyCorrelationResponse> {
    const { data } = await api.get('/analytics/strategy-correlations', {
      params: { lookback_days: lookbackDays },
    });
    return StrategyCorrelationResponseSchema.parse(data);
  },
};
