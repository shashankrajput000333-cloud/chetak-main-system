import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const TaxCategorySchema = z.object({
  category: z.enum(['intraday_speculative', 'stcg_equity', 'ltcg_equity', 'business_non_speculative']),
  label: z.string(),
  realized_pnl: z.number(),
  tax_rate: z.number(),
  estimated_tax: z.number(),
  trade_count: z.number(),
});
export type TaxCategory = z.infer<typeof TaxCategorySchema>;

const AdvanceTaxQuarterSchema = z.object({
  quarter: z.string(),
  due_date: z.string(),
  cumulative_pct: z.number(),
  amount_due: z.number(),
  paid: z.boolean(),
});
export type AdvanceTaxQuarter = z.infer<typeof AdvanceTaxQuarterSchema>;

const TaxSummaryResponseSchema = z.object({
  financial_year: z.string(),
  total_realized_pnl: z.number(),
  total_estimated_tax: z.number(),
  total_stt_paid: z.number(),
  total_brokerage: z.number(),
  net_pnl_after_costs: z.number(),
  categories: z.array(TaxCategorySchema),
  advance_tax: z.array(AdvanceTaxQuarterSchema),
  ltcg_exemption_used: z.number(),
  ltcg_exemption_limit: z.number(),
});
export type TaxSummaryResponse = z.infer<typeof TaxSummaryResponseSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const taxApi = {
  async getTaxSummary(fy?: string): Promise<TaxSummaryResponse> {
    const { data } = await api.get('/reports/tax-summary', { params: fy ? { fy } : {} });
    return TaxSummaryResponseSchema.parse(data);
  },
};
