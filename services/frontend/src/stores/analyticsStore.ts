import { create } from 'zustand';
import type { AttributionResponse, MonthlyResponse, ByStrategyResponse } from '../api/endpoints/analytics';

interface AnalyticsState {
  attribution: AttributionResponse | null;
  monthly: MonthlyResponse | null;
  byStrategy: ByStrategyResponse | null;
  setAttribution: (data: AttributionResponse) => void;
  setMonthly: (data: MonthlyResponse) => void;
  setByStrategy: (data: ByStrategyResponse) => void;
  reset: () => void;
}

export const useAnalyticsStore = create<AnalyticsState>((set) => ({
  attribution: null,
  monthly: null,
  byStrategy: null,
  setAttribution: (data) => set({ attribution: data }),
  setMonthly: (data) => set({ monthly: data }),
  setByStrategy: (data) => set({ byStrategy: data }),
  reset: () => set({ attribution: null, monthly: null, byStrategy: null }),
}));
