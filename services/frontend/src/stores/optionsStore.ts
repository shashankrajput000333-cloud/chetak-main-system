import { create } from 'zustand';
import type { GreeksResponse, PayoffResponse, StrategyBuildResponse } from '../api/endpoints/options';

interface OptionsState {
  greeksResult: GreeksResponse | null;
  payoffResult: PayoffResponse | null;
  strategyResult: StrategyBuildResponse | null;
  setGreeksResult: (result: GreeksResponse) => void;
  setPayoffResult: (result: PayoffResponse) => void;
  setStrategyResult: (result: StrategyBuildResponse) => void;
  reset: () => void;
}

export const useOptionsStore = create<OptionsState>((set) => ({
  greeksResult: null,
  payoffResult: null,
  strategyResult: null,
  setGreeksResult: (result) => set({ greeksResult: result }),
  setPayoffResult: (result) => set({ payoffResult: result }),
  setStrategyResult: (result) => set({ strategyResult: result }),
  reset: () => set({ greeksResult: null, payoffResult: null, strategyResult: null }),
}));
