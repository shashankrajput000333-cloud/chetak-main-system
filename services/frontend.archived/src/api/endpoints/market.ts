import { z } from "zod";
import api from "../client";

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const CandleSchema = z.object({
  timestamp: z.number(),
  open: z.number(),
  high: z.number(),
  low: z.number(),
  close: z.number(),
  volume: z.number(),
});

export type Candle = z.infer<typeof CandleSchema>;

const BhavcopyRowSchema = z.object({
  symbol: z.string(),
  delivery_pct: z.number(),
  close: z.number(),
  volume: z.number(),
});

export type BhavcopyRow = z.infer<typeof BhavcopyRowSchema>;

const PremarketScannerResultSchema = z.object({
  symbol: z.string(),
  signal_type: z.string(),
  score: z.number(),
  reason: z.string().optional(),
});

export type PremarketScannerResult = z.infer<typeof PremarketScannerResultSchema>;

const DataStatusSchema = z.object({
  symbols_tracked: z.number().int().default(0),
  latest_date: z.string().optional(),
  gaps: z.number().int().default(0),
  health: z.string().default("unknown"),
});

export type DataStatus = z.infer<typeof DataStatusSchema>;

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const marketApi = {
  async getCandles(symbol: string, timeframe = "1m"): Promise<Candle[]> {
    const { data } = await api.get("/market-data/candles", {
      params: { symbol, timeframe },
    });
    return z.array(CandleSchema).parse(data);
  },

  async getBhavcopy(): Promise<BhavcopyRow[]> {
    const { data } = await api.get("/market-data/bhavcopy");
    return z.array(BhavcopyRowSchema).parse(data);
  },

  async getPremarketScanner(): Promise<PremarketScannerResult[]> {
    const { data } = await api.get("/market-data/scanner/premarket");
    return z.array(PremarketScannerResultSchema).parse(data);
  },

  async getDataStatus(): Promise<DataStatus> {
    const { data } = await api.get("/autonomous/data-status");
    return DataStatusSchema.parse(data);
  },
};
