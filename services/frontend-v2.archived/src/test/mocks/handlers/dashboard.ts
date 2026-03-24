import { http, HttpResponse } from "msw";

export const dashboardHandlers = [
  http.get("/api/v1/dashboard/summary", () => {
    return HttpResponse.json({
      total_strategies: 19,
      active_strategies: 17,
      total_orders_today: 5,
      total_fills_today: 3,
      total_pnl: 245.50,
      equity: 1245.50,
      margin_used: 200,
      margin_available: 1045.50,
      kill_switch: {
        triggered: false,
        reason: "",
        triggered_at: null,
        triggered_by: null,
      },
      market_session: "open",
    });
  }),

  http.get("/api/v1/trading/orders", () => {
    return HttpResponse.json([
      {
        id: "ord-001",
        order_id: "ord-001",
        symbol: "NSE:RELIANCE",
        side: "BUY",
        quantity: 1,
        price: 2450,
        order_type: "MARKET",
        product_type: "MIS",
        status: "filled",
        strategy_id: "ema_crossover",
        algo_id: "ALGO_001",
        filled_quantity: 1,
        avg_fill_price: 2449.50,
        fees: 0.74,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ]);
  }),

  http.get("/api/v1/trading/positions", () => {
    return HttpResponse.json([
      {
        symbol: "NSE:RELIANCE",
        side: "BUY",
        quantity: 1,
        avg_entry_price: 2449.50,
        ltp: 2455.00,
        pnl: 5.50,
        pnl_percent: 0.22,
        strategy_id: "ema_crossover",
        product_type: "MIS",
      },
    ]);
  }),
];
