import { create } from "zustand";
import type { Order, Position, Signal, Fill } from "@/types/trading";
import type { KillSwitchState, RiskMetrics } from "@/types/risk";
import type { StrategyStatus } from "@/types/strategy";
import type { ActivityEvent } from "@/types/ui";

interface TradingState {
  orders: Order[];
  positions: Position[];
  signals: Signal[];
  fills: Fill[];
  activityLog: ActivityEvent[];
  killSwitch: KillSwitchState;
  riskMetrics: RiskMetrics | null;
  strategyStatuses: Map<string, StrategyStatus>;

  // Setters
  setOrders: (orders: Order[]) => void;
  setPositions: (positions: Position[]) => void;
  upsertOrder: (order: Order) => void;
  upsertPosition: (position: Position) => void;
  addSignal: (signal: Signal) => void;
  addFill: (fill: Fill) => void;
  addActivity: (event: Omit<ActivityEvent, "id" | "timestamp">) => void;
  setKillSwitch: (state: KillSwitchState) => void;
  setRiskMetrics: (metrics: RiskMetrics) => void;
  updateStrategyStatus: (status: StrategyStatus) => void;
}

let activityCounter = 0;

export const useTradingStore = create<TradingState>()((set) => ({
  orders: [],
  positions: [],
  signals: [],
  fills: [],
  activityLog: [],
  killSwitch: { triggered: false, reason: "", triggered_at: null, triggered_by: null },
  riskMetrics: null,
  strategyStatuses: new Map(),

  setOrders: (orders) => set({ orders }),
  setPositions: (positions) => set({ positions }),

  upsertOrder: (order) =>
    set((state) => {
      const idx = state.orders.findIndex((o) => o.id === order.id || o.order_id === order.order_id);
      if (idx >= 0) {
        const updated = [...state.orders];
        updated[idx] = order;
        return { orders: updated };
      }
      return { orders: [...state.orders, order] };
    }),

  upsertPosition: (position) =>
    set((state) => {
      const idx = state.positions.findIndex((p) => p.symbol === position.symbol);
      if (idx >= 0) {
        const updated = [...state.positions];
        updated[idx] = position;
        return { positions: updated };
      }
      return { positions: [...state.positions, position] };
    }),

  addSignal: (signal) =>
    set((state) => ({
      signals: [signal, ...state.signals].slice(0, 200),
    })),

  addFill: (fill) =>
    set((state) => ({
      fills: [fill, ...state.fills].slice(0, 200),
    })),

  addActivity: (event) =>
    set((state) => ({
      activityLog: [
        { ...event, id: `evt-${++activityCounter}`, timestamp: Date.now() },
        ...state.activityLog,
      ].slice(0, 500),
    })),

  setKillSwitch: (killSwitch) => set({ killSwitch }),
  setRiskMetrics: (riskMetrics) => set({ riskMetrics }),

  updateStrategyStatus: (status) =>
    set((state) => {
      const newStatuses = new Map(state.strategyStatuses);
      newStatuses.set(status.strategy_id, status);
      return { strategyStatuses: newStatuses };
    }),
}));
