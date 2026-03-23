import { create } from "zustand";

interface AnalyticsState {
  /** Selected strategy ID (undefined = all strategies aggregated) */
  selectedStrategyId: string | undefined;
  setSelectedStrategyId: (id: string | undefined) => void;
}

/**
 * Shared client state for the Analytics page.
 * All 9 widgets read from this store to filter by strategy.
 */
export const useAnalyticsStore = create<AnalyticsState>((set) => ({
  selectedStrategyId: undefined,
  setSelectedStrategyId: (id) => set({ selectedStrategyId: id }),
}));
