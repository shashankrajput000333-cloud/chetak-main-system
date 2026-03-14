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

const RegimeSchema = z.object({
  regime: z.string(),
  confidence: z.number(),
  hurst: z.number().optional(),
  adx: z.number().optional(),
});
export type RegimeInfo = z.infer<typeof RegimeSchema>;

const OtrSchema = z.object({
  otr: z.number(),
  limit: z.number().default(50),
  order_count: z.number().int().default(0),
  trade_count: z.number().int().default(0),
});
export type OtrInfo = z.infer<typeof OtrSchema>;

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

  async getRegime(): Promise<RegimeInfo> {
    const { data } = await api.get('/risk/regime');
    return RegimeSchema.parse(data);
  },

  async getOtr(): Promise<OtrInfo> {
    const { data } = await api.get('/risk/otr');
    return OtrSchema.parse(data);
  },
};
