import { z } from "zod";
import api from "../client";

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const DashboardSummarySchema = z.object({
  portfolio_value: z.number().default(0),
  day_pnl: z.number().default(0),
  total_pnl: z.number().default(0),
  open_positions: z.number().int().default(0),
  win_rate: z.number().default(0),
  sharpe_ratio: z.number().default(0),
  max_drawdown_pct: z.number().default(0),
  todays_orders: z.number().int().default(0),
  realized_pnl: z.number().default(0),
  unrealized_pnl: z.number().default(0),
});

export type DashboardSummary = z.infer<typeof DashboardSummarySchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const dashboardApi = {
  async getSummary(): Promise<DashboardSummary> {
    const { data } = await api.get("/dashboard/summary");
    return DashboardSummarySchema.parse(data);
  },
};
