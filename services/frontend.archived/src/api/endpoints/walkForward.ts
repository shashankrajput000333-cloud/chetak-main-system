import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const WalkForwardWindowSchema = z.object({
  window_idx: z.number(),
  train_sharpe: z.number(),
  test_sharpe: z.number(),
  best_params: z.record(z.string(), z.unknown()),
});

const WalkForwardResponseSchema = z.object({
  result_uid: z.string(),
  status: z.string(),
  windows: z.array(WalkForwardWindowSchema),
  aggregated_sharpe: z.number(),
  message: z.string().default(''),
});
export type WalkForwardResponse = z.infer<typeof WalkForwardResponseSchema>;

export interface WalkForwardRequest {
  strategy_name: string;
  symbols: string[];
  start_date: string;
  end_date: string;
  param_grid: Record<string, unknown[]>;
  n_windows?: number;
  train_pct?: number;
  initial_capital?: number;
}

const WalkForwardListItemSchema = z.object({
  result_uid: z.string(),
  strategy_name: z.string(),
  status: z.string(),
  created_at: z.string().default(''),
});

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const walkForwardApi = {
  async runAnalysis(params: WalkForwardRequest): Promise<WalkForwardResponse> {
    const { data } = await api.post('/walk-forward/run', params);
    return WalkForwardResponseSchema.parse(data);
  },

  async getResult(resultUid: string): Promise<WalkForwardResponse> {
    const { data } = await api.get(`/walk-forward/${resultUid}`);
    return WalkForwardResponseSchema.parse(data);
  },

  async listResults(limit = 20): Promise<z.infer<typeof WalkForwardListItemSchema>[]> {
    const { data } = await api.get('/walk-forward/', { params: { limit } });
    return z.array(WalkForwardListItemSchema).parse(data);
  },
};
