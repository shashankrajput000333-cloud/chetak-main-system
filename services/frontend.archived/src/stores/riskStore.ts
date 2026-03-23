import { create } from 'zustand';
import type { VaRResponse, StressTestResponse, ConcentrationResponse, CorrelationResponse } from '../api/endpoints/risk';

interface RiskState {
  varData: VaRResponse | null;
  stressResults: StressTestResponse | null;
  concentration: ConcentrationResponse | null;
  correlations: CorrelationResponse | null;
  setVarData: (data: VaRResponse) => void;
  setStressResults: (data: StressTestResponse) => void;
  setConcentration: (data: ConcentrationResponse) => void;
  setCorrelations: (data: CorrelationResponse) => void;
  reset: () => void;
}

export const useRiskStore = create<RiskState>((set) => ({
  varData: null,
  stressResults: null,
  concentration: null,
  correlations: null,
  setVarData: (data) => set({ varData: data }),
  setStressResults: (data) => set({ stressResults: data }),
  setConcentration: (data) => set({ concentration: data }),
  setCorrelations: (data) => set({ correlations: data }),
  reset: () => set({ varData: null, stressResults: null, concentration: null, correlations: null }),
}));
