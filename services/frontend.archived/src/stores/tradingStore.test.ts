/**
 * Tests for tradingStore.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useTradingStore } from "./tradingStore";
import { createMockOrder, createMockOrders, createMockPosition, createMockPositions } from "@/test/utils/testData";
import type { Order, Position } from "../lib/types";

describe("tradingStore", () => {
  beforeEach(() => {
    // Reset store state before each test
    useTradingStore.setState({
      orders: [],
      positions: [],
    });
  });

  describe("initial state", () => {
    it("should have empty orders array", () => {
      const state = useTradingStore.getState();
      expect(state.orders).toEqual([]);
    });

    it("should have empty positions array", () => {
      const state = useTradingStore.getState();
      expect(state.positions).toEqual([]);
    });
  });

  describe("setOrders", () => {
    it("should set orders array", () => {
      const { setOrders } = useTradingStore.getState();
      const mockOrders = createMockOrders(5) as unknown as Order[];

      setOrders(mockOrders);

      const state = useTradingStore.getState();
      expect(state.orders).toHaveLength(5);
    });

    it("should replace existing orders", () => {
      const { setOrders } = useTradingStore.getState();

      setOrders(createMockOrders(10) as unknown as Order[]);
      setOrders(createMockOrders(3) as unknown as Order[]);

      const state = useTradingStore.getState();
      expect(state.orders).toHaveLength(3);
    });

    it("should handle empty array", () => {
      const { setOrders } = useTradingStore.getState();

      setOrders(createMockOrders(5) as unknown as Order[]);
      setOrders([]);

      const state = useTradingStore.getState();
      expect(state.orders).toEqual([]);
    });

    it("should preserve order properties", () => {
      const { setOrders } = useTradingStore.getState();
      const mockOrder = createMockOrder({
        symbol: "TCS",
        side: "sell",
        quantity: 50,
        status: "filled",
      });

      setOrders([mockOrder as unknown as Order]);

      const state = useTradingStore.getState();
      expect(state.orders[0]).toMatchObject({
        symbol: "TCS",
        side: "sell",
        quantity: 50,
        status: "filled",
      });
    });

    it("should handle orders with different statuses", () => {
      const { setOrders } = useTradingStore.getState();
      const orders = [
        createMockOrder({ status: "pending" }),
        createMockOrder({ status: "filled" }),
        createMockOrder({ status: "cancelled" }),
        createMockOrder({ status: "rejected" }),
      ] as unknown as Order[];

      setOrders(orders);

      const state = useTradingStore.getState();
      expect(state.orders).toHaveLength(4);
      expect(state.orders.map((o) => o.status)).toEqual([
        "pending",
        "filled",
        "cancelled",
        "rejected",
      ]);
    });
  });

  describe("setPositions", () => {
    it("should set positions array", () => {
      const { setPositions } = useTradingStore.getState();
      const mockPositions = createMockPositions(3) as unknown as Position[];

      setPositions(mockPositions);

      const state = useTradingStore.getState();
      expect(state.positions).toHaveLength(3);
    });

    it("should replace existing positions", () => {
      const { setPositions } = useTradingStore.getState();

      setPositions(createMockPositions(5) as unknown as Position[]);
      setPositions(createMockPositions(2) as unknown as Position[]);

      const state = useTradingStore.getState();
      expect(state.positions).toHaveLength(2);
    });

    it("should handle empty array", () => {
      const { setPositions } = useTradingStore.getState();

      setPositions(createMockPositions(3) as unknown as Position[]);
      setPositions([]);

      const state = useTradingStore.getState();
      expect(state.positions).toEqual([]);
    });

    it("should preserve position properties", () => {
      const { setPositions } = useTradingStore.getState();
      const mockPosition = createMockPosition({
        symbol: "HDFC",
        quantity: 200,
        side: "short",
      });

      setPositions([mockPosition as unknown as Position]);

      const state = useTradingStore.getState();
      expect(state.positions[0]).toMatchObject({
        symbol: "HDFC",
        quantity: 200,
        side: "short",
      });
    });

    it("should handle positions with PnL calculations", () => {
      const { setPositions } = useTradingStore.getState();
      const mockPosition = createMockPosition({
        avg_price_paisa: 100000,
        current_price_paisa: 110000,
        quantity: 100,
        side: "long",
      });

      setPositions([mockPosition as unknown as Position]);

      const state = useTradingStore.getState();
      // Long position profit: (110000 - 100000) * 100 = 1000000 paisa
      expect(state.positions[0].unrealized_pnl_paisa).toBe(1000000);
    });
  });

  describe("integration scenarios", () => {
    it("should handle order placement flow", () => {
      const { setOrders, setPositions } = useTradingStore.getState();

      // Place order
      const pendingOrder = createMockOrder({
        symbol: "INFY",
        side: "buy",
        status: "pending",
      });
      setOrders([pendingOrder as unknown as Order]);

      expect(useTradingStore.getState().orders[0].status).toBe("pending");

      // Order gets filled
      const filledOrder = { ...pendingOrder, status: "filled" };
      setOrders([filledOrder as unknown as Order]);

      // Position opens
      const position = createMockPosition({
        symbol: "INFY",
        side: "long",
      });
      setPositions([position as unknown as Position]);

      const state = useTradingStore.getState();
      expect(state.orders[0].status).toBe("filled");
      expect(state.positions).toHaveLength(1);
    });

    it("should handle position closing flow", () => {
      const { setOrders, setPositions } = useTradingStore.getState();

      // Initial position
      setPositions([
        createMockPosition({ symbol: "TCS", side: "long" }) as unknown as Position,
      ]);

      // Close order placed
      setOrders([
        createMockOrder({ symbol: "TCS", side: "sell", status: "pending" }) as unknown as Order,
      ]);

      // Order filled, position closed
      setOrders([
        createMockOrder({ symbol: "TCS", side: "sell", status: "filled" }) as unknown as Order,
      ]);
      setPositions([]);

      const state = useTradingStore.getState();
      expect(state.positions).toHaveLength(0);
      expect(state.orders[0].status).toBe("filled");
    });
  });
});
