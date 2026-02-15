import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const GreeksResponseSchema = z.object({
  delta: z.number(),
  gamma: z.number(),
  theta: z.number(),
  vega: z.number(),
  rho: z.number(),
  price: z.number(),
});
export type GreeksResponse = z.infer<typeof GreeksResponseSchema>;

export interface GreeksRequest {
  spot: number;
  strike: number;
  time_to_expiry: number;
  volatility: number;
  option_type?: string;
  risk_free_rate?: number;
  dividend_yield?: number;
}

const PayoffPointSchema = z.object({ spot: z.number(), pnl: z.number() });

const PayoffResponseSchema = z.object({
  points: z.array(PayoffPointSchema),
  max_profit: z.number(),
  max_loss: z.number(),
  breakeven_points: z.array(z.number()),
});
export type PayoffResponse = z.infer<typeof PayoffResponseSchema>;

export interface PayoffLeg {
  option_type: string;
  strike: number;
  premium: number;
  qty?: number;
  is_buy?: boolean;
  lot_size?: number;
}

export interface PayoffRequest {
  legs: PayoffLeg[];
  spot: number;
  range_pct?: number;
  num_points?: number;
}

const StrategyBuildResponseSchema = z.object({
  name: z.string(),
  description: z.string().default(''),
  legs: z.array(z.record(z.string(), z.unknown())),
  net_premium: z.number(),
});
export type StrategyBuildResponse = z.infer<typeof StrategyBuildResponseSchema>;

export interface StrategyLeg {
  option_type: string;
  strike: number;
  premium?: number;
  qty?: number;
  is_buy?: boolean;
  expiry?: string;
}

export interface StrategyBuildRequest {
  name: string;
  legs: StrategyLeg[];
  description?: string;
  lot_size?: number;
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const optionsApi = {
  async computeGreeks(params: GreeksRequest): Promise<GreeksResponse> {
    const { data } = await api.post('/options/greeks', params);
    return GreeksResponseSchema.parse(data);
  },

  async computePayoff(params: PayoffRequest): Promise<PayoffResponse> {
    const { data } = await api.post('/options/payoff', params);
    return PayoffResponseSchema.parse(data);
  },

  async buildStrategy(params: StrategyBuildRequest): Promise<StrategyBuildResponse> {
    const { data } = await api.post('/options/strategy-builder', params);
    return StrategyBuildResponseSchema.parse(data);
  },
};
