/**
 * MSW handlers for trading API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

// Mock data stores
let mockOrders: Array<{
  id: string;
  symbol: string;
  side: "buy" | "sell";
  quantity: number;
  price_paisa: number;
  status: string;
  order_type: string;
  created_at: string;
}> = [];

let mockPositions: Array<{
  symbol: string;
  quantity: number;
  avg_price_paisa: number;
  current_price_paisa: number;
  unrealized_pnl_paisa: number;
  side: "long" | "short";
}> = [];

let orderIdCounter = 1;

export const tradingHandlers = [
  // POST /trading/orders
  http.post(`${API_BASE}/trading/orders`, async ({ request }) => {
    await delay(50);
    const body = (await request.json()) as {
      symbol: string;
      side: string;
      quantity: number;
      price_paisa?: number;
      order_type?: string;
    };

    const pin = request.headers.get("X-Trading-PIN");
    if (!pin) {
      return HttpResponse.json(
        { detail: "Trading PIN required" },
        { status: 403 }
      );
    }

    const order = {
      id: `ORD-${String(orderIdCounter++).padStart(6, "0")}`,
      symbol: body.symbol,
      side: body.side.toLowerCase() as "buy" | "sell",
      quantity: body.quantity,
      price_paisa: body.price_paisa || 0,
      status: "pending",
      order_type: body.order_type || "market",
      created_at: new Date().toISOString(),
    };

    mockOrders.push(order);

    return HttpResponse.json(order, { status: 201 });
  }),

  // GET /trading/orders
  http.get(`${API_BASE}/trading/orders`, async () => {
    await delay(50);
    return HttpResponse.json(mockOrders);
  }),

  // GET /trading/orders/:orderId
  http.get(`${API_BASE}/trading/orders/:orderId`, async ({ params }) => {
    await delay(50);
    const order = mockOrders.find((o) => o.id === params.orderId);

    if (!order) {
      return HttpResponse.json(
        { detail: "Order not found" },
        { status: 404 }
      );
    }

    return HttpResponse.json(order);
  }),

  // DELETE /trading/orders/:orderId
  http.delete(`${API_BASE}/trading/orders/:orderId`, async ({ request, params }) => {
    await delay(50);
    const pin = request.headers.get("X-Trading-PIN");
    if (!pin) {
      return HttpResponse.json(
        { detail: "Trading PIN required" },
        { status: 403 }
      );
    }

    const orderIndex = mockOrders.findIndex((o) => o.id === params.orderId);
    if (orderIndex === -1) {
      return HttpResponse.json(
        { detail: "Order not found" },
        { status: 404 }
      );
    }

    const order = mockOrders[orderIndex];
    if (order.status !== "pending") {
      return HttpResponse.json(
        { detail: "Cannot cancel non-pending order" },
        { status: 400 }
      );
    }

    mockOrders[orderIndex] = { ...order, status: "cancelled" };
    return HttpResponse.json(mockOrders[orderIndex]);
  }),

  // GET /trading/positions
  http.get(`${API_BASE}/trading/positions`, async () => {
    await delay(50);
    return HttpResponse.json(mockPositions);
  }),

  // POST /trading/positions/:symbol/close
  http.post(`${API_BASE}/trading/positions/:symbol/close`, async ({ request, params }) => {
    await delay(50);
    const pin = request.headers.get("X-Trading-PIN");
    if (!pin) {
      return HttpResponse.json(
        { detail: "Trading PIN required" },
        { status: 403 }
      );
    }

    const positionIndex = mockPositions.findIndex(
      (p) => p.symbol === params.symbol
    );
    if (positionIndex === -1) {
      return HttpResponse.json(
        { detail: "Position not found" },
        { status: 404 }
      );
    }

    mockPositions.splice(positionIndex, 1);
    return HttpResponse.json({ status: "closed" });
  }),
];

// Test helpers
export const setMockOrders = (
  orders: typeof mockOrders
): void => {
  mockOrders = orders;
};

export const setMockPositions = (
  positions: typeof mockPositions
): void => {
  mockPositions = positions;
};

export const resetTradingMocks = (): void => {
  mockOrders = [];
  mockPositions = [];
  orderIdCounter = 1;
};

export const addMockPosition = (position: (typeof mockPositions)[0]): void => {
  mockPositions.push(position);
};
