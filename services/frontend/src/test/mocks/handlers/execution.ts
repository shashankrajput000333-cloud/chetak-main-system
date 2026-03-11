/**
 * MSW handlers for execution quality API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

export const executionHandlers = [
  // GET /analytics/execution-quality
  http.get(`${API_BASE}/analytics/execution-quality`, async () => {
    await delay(50);
    return HttpResponse.json({
      summary: {
        avg_slippage_bps: 3.2,
        median_slippage_bps: 2.1,
        p95_slippage_bps: 8.5,
        avg_latency_ms: 87,
        median_latency_ms: 72,
        p95_latency_ms: 210,
        fill_rate: 0.964,
        total_orders: 142,
        implementation_shortfall_bps: 4.8,
      },
      by_broker: [
        {
          broker: "fyers",
          avg_slippage_bps: 2.8,
          avg_latency_ms: 78,
          fill_rate: 0.97,
          total_orders: 85,
          total_filled: 82,
          total_rejected: 3,
        },
        {
          broker: "zerodha",
          avg_slippage_bps: 3.9,
          avg_latency_ms: 102,
          fill_rate: 0.95,
          total_orders: 57,
          total_filled: 54,
          total_rejected: 3,
        },
      ],
      recent_fills: [
        {
          order_id: "ord-001",
          symbol: "NSE:RELIANCE",
          side: "buy",
          expected_price: 2450,
          fill_price: 2452,
          slippage_bps: 0.8,
          latency_ms: 65,
          broker: "fyers",
          filled_at: "2026-03-11T10:30:15.000Z",
        },
        {
          order_id: "ord-002",
          symbol: "NSE:TCS",
          side: "sell",
          expected_price: 3850,
          fill_price: 3847,
          slippage_bps: -0.8,
          latency_ms: 92,
          broker: "zerodha",
          filled_at: "2026-03-11T11:15:42.000Z",
        },
      ],
      slippage_distribution: [
        { bucket: "<-5", count: 3 },
        { bucket: "-5 to -2", count: 12 },
        { bucket: "-2 to 0", count: 28 },
        { bucket: "0 to 2", count: 45 },
        { bucket: "2 to 5", count: 35 },
        { bucket: "5 to 10", count: 14 },
        { bucket: ">10", count: 5 },
      ],
    });
  }),
];
