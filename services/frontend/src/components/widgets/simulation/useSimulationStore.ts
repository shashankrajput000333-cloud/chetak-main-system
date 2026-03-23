import { create } from "zustand";
import type { BacktestResult, BatchBacktestResult } from "./types";

interface SimulationState {
  /** Active tab in the simulation page */
  activeTab: "single" | "universe" | "walkforward" | "statistics";
  setActiveTab: (tab: SimulationState["activeTab"]) => void;

  /** Selected strategy for single backtest */
  selectedStrategy: string;
  setSelectedStrategy: (s: string) => void;

  /** Selected symbols for single backtest */
  selectedSymbols: string[];
  setSelectedSymbols: (s: string[]) => void;

  /** Date range */
  startDate: string;
  setStartDate: (d: string) => void;
  endDate: string;
  setEndDate: (d: string) => void;

  /** Timeframe */
  timeframe: "1m" | "5m" | "15m" | "1h" | "1d";
  setTimeframe: (t: SimulationState["timeframe"]) => void;

  /** Initial capital */
  initialCapital: number;
  setInitialCapital: (c: number) => void;

  /** Single backtest result */
  backtestResult: BacktestResult | null;
  setBacktestResult: (r: BacktestResult | null) => void;

  /** Batch/universe scan result */
  batchResult: BatchBacktestResult | null;
  setBatchResult: (r: BatchBacktestResult | null) => void;

  /** Running state */
  isRunning: boolean;
  setIsRunning: (v: boolean) => void;
}

/**
 * Shared client state for the Simulation Lab page.
 * All 12 widgets read from this store for backtest config and results.
 */
export const useSimulationStore = create<SimulationState>((set) => ({
  activeTab: "single",
  setActiveTab: (tab) => set({ activeTab: tab }),

  selectedStrategy: "ema_crossover",
  setSelectedStrategy: (s) => set({ selectedStrategy: s }),

  selectedSymbols: ["NSE:RELIANCE"],
  setSelectedSymbols: (s) => set({ selectedSymbols: s }),

  startDate: "2025-01-01",
  setStartDate: (d) => set({ startDate: d }),
  endDate: "2026-03-01",
  setEndDate: (d) => set({ endDate: d }),

  timeframe: "5m",
  setTimeframe: (t) => set({ timeframe: t }),

  initialCapital: 10000,
  setInitialCapital: (c) => set({ initialCapital: c }),

  backtestResult: null,
  setBacktestResult: (r) => set({ backtestResult: r }),

  batchResult: null,
  setBatchResult: (r) => set({ batchResult: r }),

  isRunning: false,
  setIsRunning: (v) => set({ isRunning: v }),
}));
