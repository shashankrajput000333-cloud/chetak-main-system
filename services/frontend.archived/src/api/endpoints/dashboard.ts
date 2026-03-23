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

const LivePnlSchema = z.object({
  total_pnl: z.number(),
  realized_pnl: z.number(),
  unrealized_pnl: z.number(),
  day_pnl: z.number(),
  capital_deployed: z.number().default(0),
});

export type LivePnl = z.infer<typeof LivePnlSchema>;

const StrategyStatusSchema = z.object({
  id: z.string(),
  name: z.string(),
  status: z.string(),
  type: z.string().optional(),
  pnl: z.number().default(0),
  signal_count: z.number().int().default(0),
});

export type StrategyStatus = z.infer<typeof StrategyStatusSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const dashboardApi = {
  async getSummary(): Promise<DashboardSummary> {
    const { data } = await api.get("/dashboard/summary");
    return DashboardSummarySchema.parse(data);
  },

  async getLivePnl(): Promise<LivePnl> {
    const { data } = await api.get("/trading/live-pnl");
    return LivePnlSchema.parse(data);
  },
};
