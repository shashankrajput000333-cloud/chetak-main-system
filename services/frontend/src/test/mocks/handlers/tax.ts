/**
 * MSW handlers for tax dashboard API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

export const taxHandlers = [
  // GET /reports/tax-summary
  http.get(`${API_BASE}/reports/tax-summary`, async () => {
    await delay(50);
    return HttpResponse.json({
      financial_year: "2025-26",
      total_realized_pnl: 285000,
      total_estimated_tax: 42750,
      total_stt_paid: 1420,
      total_brokerage: 2840,
      net_pnl_after_costs: 237990,
      categories: [
        {
          category: "intraday_speculative",
          label: "Intraday (Speculative)",
          realized_pnl: 85000,
          tax_rate: 0.30,
          estimated_tax: 25500,
          trade_count: 156,
        },
        {
          category: "stcg_equity",
          label: "STCG - Equity",
          realized_pnl: 120000,
          tax_rate: 0.15,
          estimated_tax: 18000,
          trade_count: 42,
        },
        {
          category: "ltcg_equity",
          label: "LTCG - Equity",
          realized_pnl: 45000,
          tax_rate: 0.10,
          estimated_tax: 0,
          trade_count: 8,
        },
        {
          category: "business_non_speculative",
          label: "F&O (Non-Speculative)",
          realized_pnl: -12500,
          tax_rate: 0.30,
          estimated_tax: 0,
          trade_count: 28,
        },
      ],
      advance_tax: [
        {
          quarter: "Q1 (Jun 15)",
          due_date: "2025-06-15T00:00:00Z",
          cumulative_pct: 15,
          amount_due: 6413,
          paid: true,
        },
        {
          quarter: "Q2 (Sep 15)",
          due_date: "2025-09-15T00:00:00Z",
          cumulative_pct: 45,
          amount_due: 19238,
          paid: true,
        },
        {
          quarter: "Q3 (Dec 15)",
          due_date: "2025-12-15T00:00:00Z",
          cumulative_pct: 75,
          amount_due: 32063,
          paid: false,
        },
        {
          quarter: "Q4 (Mar 15)",
          due_date: "2026-03-15T00:00:00Z",
          cumulative_pct: 100,
          amount_due: 42750,
          paid: false,
        },
      ],
      ltcg_exemption_used: 45000,
      ltcg_exemption_limit: 125000,
    });
  }),
];
