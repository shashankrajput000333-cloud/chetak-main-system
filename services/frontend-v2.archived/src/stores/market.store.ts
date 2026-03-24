import { create } from "zustand";
import type { Tick, Candle } from "@/types/market";

interface MarketState {
  ticks: Map<string, Tick>;
  candles: Map<string, Candle[]>;
  subscribedSymbols: Set<string>;
  updateTick: (tick: Tick) => void;
  updateCandle: (symbol: string, candle: Candle) => void;
  setCandles: (symbol: string, candles: Candle[]) => void;
  addSubscription: (symbol: string) => void;
  removeSubscription: (symbol: string) => void;
}

export const useMarketStore = create<MarketState>()((set) => ({
  ticks: new Map(),
  candles: new Map(),
  subscribedSymbols: new Set(),

  updateTick: (tick) =>
    set((state) => {
      const newTicks = new Map(state.ticks);
      newTicks.set(tick.symbol, tick);
      return { ticks: newTicks };
    }),

  updateCandle: (symbol, candle) =>
    set((state) => {
      const newCandles = new Map(state.candles);
      const existing = newCandles.get(symbol) ?? [];
      // Update last candle if same time, otherwise append
      if (existing.length > 0 && existing[existing.length - 1].time === candle.time) {
        const updated = [...existing];
        updated[updated.length - 1] = candle;
        newCandles.set(symbol, updated);
      } else {
        newCandles.set(symbol, [...existing, candle]);
      }
      return { candles: newCandles };
    }),

  setCandles: (symbol, candles) =>
    set((state) => {
      const newCandles = new Map(state.candles);
      newCandles.set(symbol, candles);
      return { candles: newCandles };
    }),

  addSubscription: (symbol) =>
    set((state) => {
      const newSubs = new Set(state.subscribedSymbols);
      newSubs.add(symbol);
      return { subscribedSymbols: newSubs };
    }),

  removeSubscription: (symbol) =>
    set((state) => {
      const newSubs = new Set(state.subscribedSymbols);
      newSubs.delete(symbol);
      return { subscribedSymbols: newSubs };
    }),
}));
