import api from "@/api/client";
import type { Candle } from "@/types/market";

export const marketDataApi = {
  getCandles: (symbol: string, timeframe: string = "1m", limit: number = 100) =>
    api.get<Candle[]>("/market-data/candles/", { params: { symbol, timeframe, limit } }),
};
