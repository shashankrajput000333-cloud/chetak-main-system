import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const VaRResponseSchema = z.object({
  var_95: z.number(),
  var_99: z.number(),
  cvar_95: z.number(),
  cvar_99: z.number(),
  portfolio_value: z.number(),
  method: z.string(),
});
export type VaRResponse = z.infer<typeof VaRResponseSchema>;

const StressTestResultSchema = z.object({
  scenario_name: z.string(),
  impact: z.number(),
  impact_pct: z.number(),
  stressed_value: z.number(),
});

const StressTestResponseSchema = z.object({
  results: z.array(StressTestResultSchema),
  portfolio_value: z.number(),
});
export type StressTestResponse = z.infer<typeof StressTestResponseSchema>;

const ConcentrationEntrySchema = z.object({
  symbol: z.string(),
  sector: z.string(),
  weight_pct: z.number(),
  value: z.number(),
});

const ConcentrationResponseSchema = z.object({
  hhi: z.number(),
  is_concentrated: z.boolean(),
  entries: z.array(ConcentrationEntrySchema),
});
export type ConcentrationResponse = z.infer<typeof ConcentrationResponseSchema>;

const CorrelationPairSchema = z.object({
  symbol_a: z.string(),
  symbol_b: z.string(),
  correlation: z.number(),
});

const CorrelationResponseSchema = z.object({
  pairs: z.array(CorrelationPairSchema),
  high_correlation_count: z.number(),
});
export type CorrelationResponse = z.infer<typeof CorrelationResponseSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const riskApi = {
  async getVaR(lookbackDays = 252): Promise<VaRResponse> {
    const { data } = await api.get('/risk/var', { params: { lookback_days: lookbackDays } });
    return VaRResponseSchema.parse(data);
  },

  async runStressTest(): Promise<StressTestResponse> {
    const { data } = await api.post('/risk/stress-test', {});
    return StressTestResponseSchema.parse(data);
  },

  async getConcentration(): Promise<ConcentrationResponse> {
    const { data } = await api.get('/risk/concentration');
    return ConcentrationResponseSchema.parse(data);
  },

  async getCorrelations(): Promise<CorrelationResponse> {
    const { data } = await api.get('/risk/correlations');
    return CorrelationResponseSchema.parse(data);
  },
};
