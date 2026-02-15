import { create } from 'zustand';
import type { PnLResponse, TaxSummaryResponse, MarginResponse } from '../api/endpoints/reporting';

interface ReportingState {
  pnl: PnLResponse | null;
  taxSummary: TaxSummaryResponse | null;
  margin: MarginResponse | null;
  exportLoading: boolean;
  setPnl: (data: PnLResponse) => void;
  setTaxSummary: (data: TaxSummaryResponse) => void;
  setMargin: (data: MarginResponse) => void;
  setExportLoading: (loading: boolean) => void;
  reset: () => void;
}

export const useReportingStore = create<ReportingState>((set) => ({
  pnl: null,
  taxSummary: null,
  margin: null,
  exportLoading: false,
  setPnl: (data) => set({ pnl: data }),
  setTaxSummary: (data) => set({ taxSummary: data }),
  setMargin: (data) => set({ margin: data }),
  setExportLoading: (loading) => set({ exportLoading: loading }),
  reset: () => set({ pnl: null, taxSummary: null, margin: null, exportLoading: false }),
}));
