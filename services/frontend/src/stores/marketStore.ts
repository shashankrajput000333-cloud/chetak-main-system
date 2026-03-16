import { create } from "zustand";

export interface CandleData {
  time: number; // Unix timestamp in seconds
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface TickData {
  symbol: string;
  ltp: number; // Last traded price in paisa
  volume: number;
  timestamp: number;
}

interface MarketState {
  // Symbol -> latest candle data
  candles: Map<string, CandleData[]>;
  
  // Symbol -> latest tick
  ticks: Map<string, TickData>;
  
  // Watchlist of symbols
  watchlist: Set<string>;
  
  // Update tick data for a symbol
  updateTick: (tick: TickData) => void;

  // Batch update multiple ticks in one render cycle
  batchUpdateTicks: (ticks: TickData[]) => void;
  
  // Update candle data for a symbol
  updateCandle: (symbol: string, candle: CandleData) => void;
  
  // Set initial candle data
  setCandles: (symbol: string, candles: CandleData[]) => void;
  
  // Get candles for a symbol
  getCandles: (symbol: string) => CandleData[];
  
  // Get latest tick for a symbol
  getTick: (symbol: string) => TickData | undefined;
  
  // Add symbol to watchlist
  addToWatchlist: (symbol: string) => void;
  
  // Remove symbol from watchlist
  removeFromWatchlist: (symbol: string) => void;
}

export const useMarketStore = create<MarketState>((set, get) => ({
  candles: new Map(),
  ticks: new Map(),
  watchlist: new Set(),

  updateTick: (tick: TickData) => {
    set((state) => {
      const newTicks = new Map(state.ticks);
      newTicks.set(tick.symbol, tick);
      return { ticks: newTicks };
    });
  },

  batchUpdateTicks: (ticks: TickData[]) => {
    if (ticks.length === 0) return;
    set((state) => {
      const newTicks = new Map(state.ticks);
      for (const tick of ticks) {
        newTicks.set(tick.symbol, tick);
      }
      return { ticks: newTicks };
    });
  },

  updateCandle: (symbol: string, candle: CandleData) => {
    set((state) => {
      const newCandles = new Map(state.candles);
      const existing = newCandles.get(symbol) || [];
      
      // Check if we should update the last candle or add a new one
      if (existing.length > 0) {
        const lastCandle = existing[existing.length - 1];
        if (lastCandle.time === candle.time) {
          // Update existing candle
          existing[existing.length - 1] = candle;
        } else {
          // Add new candle
          existing.push(candle);
        }
      } else {
        existing.push(candle);
      }
      
      newCandles.set(symbol, existing);
      return { candles: newCandles };
    });
  },

  setCandles: (symbol: string, candles: CandleData[]) => {
    set((state) => {
      const newCandles = new Map(state.candles);
      newCandles.set(symbol, candles);
      return { candles: newCandles };
    });
  },

  getCandles: (symbol: string) => {
    return get().candles.get(symbol) || [];
  },

  getTick: (symbol: string) => {
    return get().ticks.get(symbol);
  },

  addToWatchlist: (symbol: string) => {
    set((state) => {
      const newWatchlist = new Set(state.watchlist);
      newWatchlist.add(symbol);
      return { watchlist: newWatchlist };
    });
  },

  removeFromWatchlist: (symbol: string) => {
    set((state) => {
      const newWatchlist = new Set(state.watchlist);
      newWatchlist.delete(symbol);
      return { watchlist: newWatchlist };
    });
  },
}));
