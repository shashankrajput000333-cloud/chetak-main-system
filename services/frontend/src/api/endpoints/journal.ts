import { z } from "zod";
import api from "../client";

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const TradeEntrySchema = z.object({
  id: z.string(),
  symbol: z.string(),
  side: z.enum(["BUY", "SELL"]),
  strategy_id: z.string(),
  strategy_name: z.string().optional(),
  entry_time: z.string(),
  exit_time: z.string().nullable(),
  entry_price: z.number(),
  exit_price: z.number().nullable(),
  quantity: z.number(),
  realized_pnl: z.number(),
  slippage_bps: z.number(),
  hold_duration_sec: z.number().nullable(),
  exit_reason: z.string().nullable(),
  algo_id: z.string().optional(),
  order_id: z.string().optional(),
  broker: z.string().optional(),
});
export type TradeEntry = z.infer<typeof TradeEntrySchema>;

const TradeJournalResponseSchema = z.object({
  trades: z.array(TradeEntrySchema),
  total_count: z.number(),
  page: z.number(),
  page_size: z.number(),
});
export type TradeJournalResponse = z.infer<typeof TradeJournalResponseSchema>;

const TradeStatsSchema = z.object({
  total_trades: z.number(),
  winning_trades: z.number(),
  losing_trades: z.number(),
  win_rate: z.number(),
  avg_win: z.number(),
  avg_loss: z.number(),
  profit_factor: z.number(),
  avg_hold_sec: z.number(),
  avg_slippage_bps: z.number(),
  best_trade_pnl: z.number(),
  worst_trade_pnl: z.number(),
  total_pnl: z.number(),
  expectancy: z.number(),
});
export type TradeStats = z.infer<typeof TradeStatsSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export interface JournalFilters {
  strategy_id?: string;
  symbol?: string;
  side?: "BUY" | "SELL";
  start_date?: string;
  end_date?: string;
  page?: number;
  page_size?: number;
}

export const journalApi = {
  async getTrades(filters?: JournalFilters): Promise<TradeJournalResponse> {
    try {
      const { data } = await api.get("/analytics/journal", { params: filters });
      return TradeJournalResponseSchema.parse(data);
    } catch {
      return { trades: [], total_count: 0, page: 1, page_size: 50 };
    }
  },

  async getStats(
    filters?: Pick<JournalFilters, "strategy_id" | "start_date" | "end_date">,
  ): Promise<TradeStats> {
    try {
      const { data } = await api.get("/analytics/journal/stats", {
        params: filters,
      });
      return TradeStatsSchema.parse(data);
    } catch {
      return {
        total_trades: 0, winning_trades: 0, losing_trades: 0, win_rate: 0,
        avg_win: 0, avg_loss: 0, profit_factor: 0, avg_hold_sec: 0,
        avg_slippage_bps: 0, best_trade_pnl: 0, worst_trade_pnl: 0,
        total_pnl: 0, expectancy: 0,
      };
    }
  },
};
