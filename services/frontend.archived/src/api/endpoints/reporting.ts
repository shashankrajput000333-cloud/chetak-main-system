import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const PnLEntrySchema = z.object({
  symbol: z.string(),
  realized_pnl: z.number(),
  unrealized_pnl: z.number(),
  charges: z.number(),
});

const PnLResponseSchema = z.object({
  total_realized: z.number(),
  total_unrealized: z.number(),
  total_charges: z.number(),
  entries: z.array(PnLEntrySchema),
});
export type PnLResponse = z.infer<typeof PnLResponseSchema>;

const TaxCategorySchema = z.object({
  category: z.string(),
  gross_pnl: z.number(),
  net_pnl: z.number(),
  tax_amount: z.number(),
  tax_rate_pct: z.number(),
});

const TaxSummaryResponseSchema = z.object({
  financial_year: z.string(),
  categories: z.array(TaxCategorySchema),
  total_tax: z.number(),
  total_net_pnl: z.number(),
});
export type TaxSummaryResponse = z.infer<typeof TaxSummaryResponseSchema>;

const MarginSnapshotSchema = z.object({
  timestamp: z.string(),
  used_margin: z.number(),
  available_margin: z.number(),
  utilization_pct: z.number(),
});

const MarginResponseSchema = z.object({
  peak_utilization_pct: z.number(),
  avg_utilization_pct: z.number(),
  snapshots: z.array(MarginSnapshotSchema),
  breach_count: z.number(),
});
export type MarginResponse = z.infer<typeof MarginResponseSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const reportingApi = {
  async exportTrades(params?: {
    start_date?: string;
    end_date?: string;
    strategy_id?: string;
    symbol?: string;
  }): Promise<Blob> {
    const { data } = await api.get('/reports/trades/export', {
      params,
      responseType: 'blob',
    });
    return data as Blob;
  },

  async getPnL(): Promise<PnLResponse> {
    const { data } = await api.get('/reports/pnl');
    return PnLResponseSchema.parse(data);
  },

  async getTaxSummary(financialYear?: string): Promise<TaxSummaryResponse> {
    const { data } = await api.get('/reports/tax-summary', {
      params: financialYear ? { financial_year: financialYear } : undefined,
    });
    return TaxSummaryResponseSchema.parse(data);
  },

  async getMargin(): Promise<MarginResponse> {
    const { data } = await api.get('/reports/margin');
    return MarginResponseSchema.parse(data);
  },
};
