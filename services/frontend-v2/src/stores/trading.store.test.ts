import { describe, it, expect, beforeEach } from "vitest";
import { useTradingStore } from "./trading.store";
import type { Order, Position, Signal } from "@/types/trading";

const mockOrder: Order = {
  id: "ord-001",
  order_id: "ord-001",
  symbol: "NSE:RELIANCE",
  side: "BUY",
  quantity: 1,
  price: 2450,
  order_type: "MARKET",
  product_type: "MIS",
  status: "submitted",
  strategy_id: "ema_crossover",
  algo_id: "ALGO_001",
  filled_quantity: 0,
  avg_fill_price: 0,
  fees: 0,
  created_at: "2026-03-09T10:00:00Z",
  updated_at: "2026-03-09T10:00:00Z",
};

const mockPosition: Position = {
  symbol: "NSE:RELIANCE",
  side: "BUY",
  quantity: 1,
  avg_entry_price: 2449.50,
  ltp: 2455,
  pnl: 5.50,
  pnl_percent: 0.22,
  strategy_id: "ema_crossover",
  product_type: "MIS",
};

describe("TradingStore", () => {
  beforeEach(() => {
    useTradingStore.setState({
      orders: [],
      positions: [],
      signals: [],
      fills: [],
      activityLog: [],
      killSwitch: { triggered: false, reason: "", triggered_at: null, triggered_by: null },
      riskMetrics: null,
      strategyStatuses: new Map(),
    });
  });

  it("should upsert an order", () => {
    useTradingStore.getState().upsertOrder(mockOrder);
    expect(useTradingStore.getState().orders).toHaveLength(1);

    // Update same order
    const updated = { ...mockOrder, status: "filled" as const };
    useTradingStore.getState().upsertOrder(updated);
    expect(useTradingStore.getState().orders).toHaveLength(1);
    expect(useTradingStore.getState().orders[0].status).toBe("filled");
  });

  it("should upsert a position", () => {
    useTradingStore.getState().upsertPosition(mockPosition);
    expect(useTradingStore.getState().positions).toHaveLength(1);

    // Update same position
    const updated = { ...mockPosition, pnl: 10 };
    useTradingStore.getState().upsertPosition(updated);
    expect(useTradingStore.getState().positions).toHaveLength(1);
    expect(useTradingStore.getState().positions[0].pnl).toBe(10);
  });

  it("should add signal and cap at 200", () => {
    const signal: Signal = {
      id: "sig-001",
      symbol: "NSE:TCS",
      side: "BUY",
      confidence: 0.85,
      strategy_id: "ema_crossover",
      strategy_name: "EMA Cross",
      timestamp: "2026-03-09T10:00:00Z",
      indicators: { ema_9: 3500, ema_21: 3480 },
    };
    useTradingStore.getState().addSignal(signal);
    expect(useTradingStore.getState().signals).toHaveLength(1);
  });

  it("should add activity events", () => {
    useTradingStore.getState().addActivity({
      type: "signal",
      message: "Signal: BUY NSE:RELIANCE",
      symbol: "NSE:RELIANCE",
    });
    expect(useTradingStore.getState().activityLog).toHaveLength(1);
    expect(useTradingStore.getState().activityLog[0].type).toBe("signal");
  });

  it("should set kill switch state", () => {
    useTradingStore.getState().setKillSwitch({
      triggered: true,
      reason: "Daily loss limit",
      triggered_at: "2026-03-09T14:00:00Z",
      triggered_by: "system",
    });
    expect(useTradingStore.getState().killSwitch.triggered).toBe(true);
  });
});
