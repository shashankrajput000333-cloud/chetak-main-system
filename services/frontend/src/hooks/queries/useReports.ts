import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

// ---------------------------------------------------------------------------
// Types (matching backend Pydantic models in reporting.py)
// ---------------------------------------------------------------------------

export interface PnLEntry {
  symbol: string;
  realized_pnl: number;
  unrealized_pnl: number;
  charges: number;
}

export interface PnLResponse {
  total_realized: number;
  total_unrealized: number;
  total_charges: number;
  entries: PnLEntry[];
}

export interface TaxCategory {
  category: string;
  gross_pnl: number;
  net_pnl: number;
  tax_amount: number;
  tax_rate_pct: number;
}

export interface TaxSummaryResponse {
  financial_year: string;
  categories: TaxCategory[];
  total_tax: number;
  total_net_pnl: number;
}

export interface MarginSnapshotEntry {
  timestamp: string;
  used_margin: number;
  available_margin: number;
  utilization_pct: number;
}

export interface MarginResponse {
  peak_utilization_pct: number;
  avg_utilization_pct: number;
  snapshots: MarginSnapshotEntry[];
  breach_count: number;
}

// ---------------------------------------------------------------------------
// Query hooks
// ---------------------------------------------------------------------------

/** P&L statement (realized + unrealized) */
export function useReportPnL() {
  return useQuery<PnLResponse>({
    queryKey: ["reports", "pnl"],
    queryFn: () => api.get("/reports/pnl").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Tax computation summary (STCG/LTCG/speculative) */
export function useTaxSummary(financialYear?: string) {
  return useQuery<TaxSummaryResponse>({
    queryKey: ["reports", "tax-summary", financialYear],
    queryFn: () =>
      api
        .get("/reports/tax-summary", {
          params: financialYear ? { financial_year: financialYear } : undefined,
        })
        .then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Margin utilization report */
export function useMarginReport() {
  return useQuery<MarginResponse>({
    queryKey: ["reports", "margin"],
    queryFn: () => api.get("/reports/margin").then((r) => r.data),
    refetchInterval: 60_000,
  });
}
