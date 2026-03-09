import api from "@/api/client";
import type { PnLSummary, TaxSummary, MarginHistory } from "@/types/report";

export const reportsApi = {
  exportTrades: (params?: { start_date?: string; end_date?: string; strategy_id?: string; symbol?: string }) =>
    api.get("/reports/trades/export", { params, responseType: "blob" }),
  getPnL: () => api.get<PnLSummary>("/reports/pnl"),
  getTaxSummary: (fy?: string) =>
    api.get<TaxSummary>("/reports/tax-summary", { params: { fy } }),
  getMarginHistory: () => api.get<MarginHistory>("/reports/margin"),
};
