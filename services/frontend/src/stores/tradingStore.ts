import { create } from "zustand";
import type { Order, Position } from "../lib/types";

interface TradingState {
  orders: Order[];
  positions: Position[];
  setOrders: (orders: Order[]) => void;
  setPositions: (positions: Position[]) => void;
}

export const useTradingStore = create<TradingState>((set) => ({
  orders: [],
  positions: [],

  setOrders: (orders: Order[]) => set({ orders }),
  setPositions: (positions: Position[]) => set({ positions }),
}));
