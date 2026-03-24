export interface PnLSummary {
  entries: PnLEntry[];
  total_pnl: number;
  total_fees: number;
  net_pnl: number;
}

export interface PnLEntry {
  symbol: string;
  realized_pnl: number;
  unrealized_pnl: number;
  fees: number;
  trade_count: number;
}

export interface TaxSummary {
  financial_year: string;
  short_term_gain: number;
  long_term_gain: number;
  total_turnover: number;
  stt_paid: number;
  gst_paid: number;
  tax_rate_stcg: number;
  tax_rate_ltcg: number;
  estimated_tax: number;
  categories: TaxCategory[];
}

export interface TaxCategory {
  category: string;
  gain: number;
  turnover: number;
  tax: number;
}

export interface MarginHistory {
  snapshots: MarginSnapshot[];
  peak_utilization_pct: number;
  avg_utilization_pct: number;
}

export interface MarginSnapshot {
  timestamp: string;
  used: number;
  available: number;
  utilization_pct: number;
}
