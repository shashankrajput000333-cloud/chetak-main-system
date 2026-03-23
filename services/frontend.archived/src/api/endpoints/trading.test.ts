/**
 * Tests for trading API endpoints.
 */
import { describe, it, expect } from "vitest";
import { tradingApi } from "./trading";
import { server } from "@/test/mocks/server";
import { http, HttpResponse } from "msw";

describe("tradingApi", () => {
  describe("placeOrder", () => {
    it("should place a market order", async () => {
      server.use(
        http.post("/api/v1/trading/orders", async ({ request }) => {
          const pin = request.headers.get("X-Trading-PIN");
          if (!pin) {
            return HttpResponse.json(
              { detail: "Trading PIN required" },
              { status: 403 }
            );
          }

          const body = await request.json() as Record<string, unknown>;
          return HttpResponse.json({
            order_id: "ORD-001",
            status: "pending",
            message: "Order placed",
            ...body,
          }, { status: 201 });
        })
      );

      const result = await tradingApi.placeOrder(
        {
          symbol: "RELIANCE",
          side: "buy",
          quantity: 100,
          order_type: "market",
        },
        "1234"
      );

      expect(result.order_id).toBe("ORD-001");
      expect(result.status).toBe("pending");
    });

    it("should place a limit order with price", async () => {
      server.use(
        http.post("/api/v1/trading/orders", async ({ request }) => {
          const body = await request.json() as Record<string, unknown>;
          return HttpResponse.json({
            order_id: "ORD-002",
            status: "pending",
            ...body,
          }, { status: 201 });
        })
      );

      const result = await tradingApi.placeOrder(
        {
          symbol: "TCS",
          side: "sell",
          quantity: 50,
          order_type: "limit",
          price_paisa: 350000,
        },
        "1234"
      );

      expect(result.order_id).toBe("ORD-002");
    });

    it("should fail without trading PIN", async () => {
      server.use(
        http.post("/api/v1/trading/orders", ({ request }) => {
          const pin = request.headers.get("X-Trading-PIN");
          if (!pin) {
            return HttpResponse.json(
              { detail: "Trading PIN required" },
              { status: 403 }
            );
          }
          return HttpResponse.json({}, { status: 201 });
        })
      );

      await expect(
        tradingApi.placeOrder(
          { symbol: "INFY", side: "buy", quantity: 10, order_type: "market" },
          ""
        )
      ).rejects.toThrow();
    });
  });

  describe("listOrders", () => {
    it("should list all orders", async () => {
      server.use(
        http.get("/api/v1/trading/orders", () => {
          return HttpResponse.json([
            { order_id: "ORD-001", symbol: "RELIANCE", side: "buy", status: "filled", quantity: 100, price_paisa: 250000, order_type: "market", created_at: "2024-01-01T10:00:00Z" },
            { order_id: "ORD-002", symbol: "TCS", side: "sell", status: "pending", quantity: 50, price_paisa: 350000, order_type: "limit", created_at: "2024-01-01T11:00:00Z" },
          ]);
        })
      );

      const orders = await tradingApi.listOrders();

      expect(orders).toHaveLength(2);
      expect(orders[0].symbol).toBe("RELIANCE");
      expect(orders[1].status).toBe("pending");
    });

    it("should filter orders by symbol", async () => {
      server.use(
        http.get("/api/v1/trading/orders", ({ request }) => {
          const url = new URL(request.url);
          const symbol = url.searchParams.get("symbol");

          const orders = [
            { order_id: "ORD-001", symbol: "RELIANCE", side: "buy", status: "filled", quantity: 100, price_paisa: 250000, order_type: "market", created_at: "2024-01-01T10:00:00Z" },
            { order_id: "ORD-002", symbol: "TCS", side: "sell", status: "pending", quantity: 50, price_paisa: 350000, order_type: "limit", created_at: "2024-01-01T11:00:00Z" },
          ];

          if (symbol) {
            return HttpResponse.json(orders.filter(o => o.symbol === symbol));
          }
          return HttpResponse.json(orders);
        })
      );

      const orders = await tradingApi.listOrders({ symbol: "RELIANCE" });

      expect(orders).toHaveLength(1);
      expect(orders[0].symbol).toBe("RELIANCE");
    });
  });

  describe("getOrder", () => {
    it("should get order by ID", async () => {
      server.use(
        http.get("/api/v1/trading/orders/:orderId", ({ params }) => {
          return HttpResponse.json({
            order_id: params.orderId,
            symbol: "HDFC",
            side: "buy",
            status: "filled",
            quantity: 200,
            price_paisa: 160000,
            order_type: "market",
            created_at: "2024-01-01T12:00:00Z",
          });
        })
      );

      const order = await tradingApi.getOrder("ORD-003");

      expect(order.order_id).toBe("ORD-003");
      expect(order.symbol).toBe("HDFC");
    });

    it("should throw for non-existent order", async () => {
      server.use(
        http.get("/api/v1/trading/orders/:orderId", () => {
          return HttpResponse.json(
            { detail: "Order not found" },
            { status: 404 }
          );
        })
      );

      await expect(tradingApi.getOrder("INVALID")).rejects.toThrow();
    });
  });

  describe("cancelOrder", () => {
    it("should cancel pending order", async () => {
      server.use(
        http.delete("/api/v1/trading/orders/:orderId", ({ request }) => {
          const pin = request.headers.get("X-Trading-PIN");
          if (!pin) {
            return HttpResponse.json(
              { detail: "Trading PIN required" },
              { status: 403 }
            );
          }

          return HttpResponse.json({
            order_id: "ORD-001",
            status: "cancelled",
            message: "Order cancelled",
          });
        })
      );

      const result = await tradingApi.cancelOrder("ORD-001", "1234");

      expect(result.status).toBe("cancelled");
    });
  });

  describe("listPositions", () => {
    it("should list all positions", async () => {
      server.use(
        http.get("/api/v1/trading/positions", () => {
          return HttpResponse.json([
            {
              symbol: "RELIANCE",
              quantity: 100,
              side: "long",
              avg_price_paisa: 250000,
              current_price_paisa: 255000,
              unrealized_pnl_paisa: 500000,
            },
          ]);
        })
      );

      const positions = await tradingApi.listPositions();

      expect(positions).toHaveLength(1);
      expect(positions[0].symbol).toBe("RELIANCE");
      expect(positions[0].unrealized_pnl_paisa).toBe(500000);
    });

    it("should return empty array when no positions", async () => {
      server.use(
        http.get("/api/v1/trading/positions", () => {
          return HttpResponse.json([]);
        })
      );

      const positions = await tradingApi.listPositions();

      expect(positions).toEqual([]);
    });
  });

  describe("getPosition", () => {
    it("should get position for symbol", async () => {
      server.use(
        http.get("/api/v1/trading/positions/:symbol", ({ params }) => {
          return HttpResponse.json({
            symbol: params.symbol,
            quantity: 100,
            side: "long",
            avg_price_paisa: 250000,
            current_price_paisa: 260000,
            unrealized_pnl_paisa: 1000000,
          });
        })
      );

      const position = await tradingApi.getPosition("RELIANCE");

      expect(position).not.toBeNull();
      expect(position?.symbol).toBe("RELIANCE");
    });

    it("should return null for non-existent position", async () => {
      server.use(
        http.get("/api/v1/trading/positions/:symbol", () => {
          return HttpResponse.json(
            { detail: "Position not found" },
            { status: 404 }
          );
        })
      );

      const position = await tradingApi.getPosition("UNKNOWN");

      expect(position).toBeNull();
    });
  });

  describe("closePosition", () => {
    it("should close position", async () => {
      server.use(
        http.post("/api/v1/trading/positions/:symbol/close", ({ request }) => {
          const pin = request.headers.get("X-Trading-PIN");
          if (!pin) {
            return HttpResponse.json(
              { detail: "Trading PIN required" },
              { status: 403 }
            );
          }

          return HttpResponse.json({
            order_id: "ORD-CLOSE-001",
            status: "pending",
            message: "Close order placed",
          });
        })
      );

      const result = await tradingApi.closePosition("RELIANCE", "1234");

      expect(result.order_id).toBe("ORD-CLOSE-001");
      expect(result.status).toBe("pending");
    });
  });
});
