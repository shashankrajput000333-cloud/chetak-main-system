import { create } from "zustand";
import type { Order, Position } from "../lib/types";

const MAX_ACTIVITY_LOG = 50;

export interface ActivityEvent {
  id: string;
  type: string;
  message: string;
  symbol?: string;
  timestamp: number;
  metadata?: Record<string, unknown>;
}

interface TradingState {
  orders: Order[];
  positions: Position[];
  activityLog: ActivityEvent[];
  setOrders: (orders: Order[]) => void;
  setPositions: (positions: Position[]) => void;
  addActivity: (event: Omit<ActivityEvent, "id" | "timestamp">) => void;
}

let activityCounter = 0;

export const useTradingStore = create<TradingState>((set) => ({
  orders: [],
  positions: [],
  activityLog: [],

  setOrders: (orders: Order[]) => set({ orders }),
  setPositions: (positions: Position[]) => set({ positions }),
  addActivity: (event) =>
    set((state) => ({
      activityLog: [
        ...state.activityLog.slice(-(MAX_ACTIVITY_LOG - 1)),
        {
          ...event,
          id: `act-${++activityCounter}`,
          timestamp: Date.now(),
        },
      ],
    })),
}));
