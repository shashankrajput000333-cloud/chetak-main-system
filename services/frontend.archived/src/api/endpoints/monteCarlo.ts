import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const FanChartPointSchema = z.object({
  step: z.number(),
  p5: z.number(),
  p25: z.number(),
  p50: z.number(),
  p75: z.number(),
  p95: z.number(),
});

const MonteCarloResponseSchema = z.object({
  result_uid: z.string(),
  status: z.string(),
  probability_of_ruin: z.number(),
  median_final_capital: z.number(),
  mean_final_capital: z.number(),
  percentile_5: z.number(),
  percentile_25: z.number(),
  percentile_75: z.number(),
  percentile_95: z.number(),
  median_max_dd: z.number().default(0),
  p95_max_dd: z.number().default(0),
  fan_chart: z.array(FanChartPointSchema).default([]),
  message: z.string().default(''),
});
export type MonteCarloResponse = z.infer<typeof MonteCarloResponseSchema>;

export interface MonteCarloRequest {
  trade_pnls: number[];
  num_simulations?: number;
  initial_capital?: number;
  ruin_threshold?: number;
  num_trades_forward?: number;
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const monteCarloApi = {
  async runSimulation(params: MonteCarloRequest): Promise<MonteCarloResponse> {
    const { data } = await api.post('/monte-carlo/run', params);
    return MonteCarloResponseSchema.parse(data);
  },

  async getLatestResult(): Promise<MonteCarloResponse | null> {
    try {
      const { data } = await api.get('/monte-carlo/results');
      return MonteCarloResponseSchema.parse(data);
    } catch {
      return null;
    }
  },
};
