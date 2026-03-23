/**
 * Integration tests for untested API endpoint modules:
 * - dashboard.ts (dashboardApi.getSummary)
 * - journal.ts (journalApi.getTrades, journalApi.getStats)
 * - analytics.ts (analyticsApi.getAttribution, analyticsApi.getMonthly, analyticsApi.getByStrategy)
 *
 * Tests verify correct HTTP calls, parameter passing, Zod parsing, and error handling.
 */
import { vi, describe, it, expect, beforeEach } from "vitest";

// Mock the Axios client used by all endpoint modules
vi.mock("../client", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

import api from "../client";
import { dashboardApi } from "./dashboard";
import { journalApi } from "./journal";
import { analyticsApi } from "./analytics";

const mockGet = vi.mocked(api.get);

beforeEach(() => {
  vi.clearAllMocks();
});

// ---------------------------------------------------------------------------
// Dashboard API
// ---------------------------------------------------------------------------

describe("dashboardApi", () => {
  describe("getSummary", () => {
    it("calls GET /dashboard/summary and returns parsed data", async () => {
      const mockData = {
        portfolio_value: 5_000_000,
        day_pnl: 12_500,
        total_pnl: 340_000,
        open_positions: 5,
        win_rate: 0.62,
        sharpe_ratio: 1.85,
        max_drawdown_pct: 4.3,
        todays_orders: 18,
        realized_pnl: 280_000,
        unrealized_pnl: 60_000,
      };
      mockGet.mockResolvedValueOnce({ data: mockData });

      const result = await dashboardApi.getSummary();

      expect(mockGet).toHaveBeenCalledWith("/dashboard/summary");
      expect(result).toEqual(mockData);
    });

    it("applies Zod defaults for missing optional fields", async () => {
      // Empty object -- all fields have .default(0)
      mockGet.mockResolvedValueOnce({ data: {} });

      const result = await dashboardApi.getSummary();

      expect(result.portfolio_value).toBe(0);
      expect(result.day_pnl).toBe(0);
      expect(result.open_positions).toBe(0);
      expect(result.win_rate).toBe(0);
      expect(result.sharpe_ratio).toBe(0);
    });

    it("rejects non-numeric values via Zod", async () => {
      mockGet.mockResolvedValueOnce({
        data: { portfolio_value: "not-a-number", day_pnl: 0 },
      });

      await expect(dashboardApi.getSummary()).rejects.toThrow();
    });
  });
});

// ---------------------------------------------------------------------------
// Journal API
// ---------------------------------------------------------------------------

describe("journalApi", () => {
  describe("getTrades", () => {
    const validTrade = {
      id: "trade-001",
      symbol: "NSE:RELIANCE",
      side: "BUY",
      strategy_id: "momentum-1",
      strategy_name: "Momentum V1",
      entry_time: "2026-02-27T09:30:00Z",
      exit_time: "2026-02-27T14:00:00Z",
      entry_price: 2450.5,
      exit_price: 2480.0,
      quantity: 10,
      realized_pnl: 295.0,
      slippage_bps: 2.1,
      hold_duration_sec: 16200,
      exit_reason: "target_hit",
    };

    it("calls GET /analytics/journal with filters and returns parsed data", async () => {
      const mockResponse = {
        trades: [validTrade],
        total_count: 1,
        page: 1,
        page_size: 50,
      };
      mockGet.mockResolvedValueOnce({ data: mockResponse });

      const filters = { strategy_id: "momentum-1", page: 1, page_size: 50 };
      const result = await journalApi.getTrades(filters);

      expect(mockGet).toHaveBeenCalledWith("/analytics/journal", {
        params: filters,
      });
      expect(result.trades).toHaveLength(1);
      expect(result.trades[0].symbol).toBe("NSE:RELIANCE");
      expect(result.total_count).toBe(1);
    });

    it("calls without filters when none provided", async () => {
      const mockResponse = {
        trades: [],
        total_count: 0,
        page: 1,
        page_size: 50,
      };
      mockGet.mockResolvedValueOnce({ data: mockResponse });

      const result = await journalApi.getTrades();

      expect(mockGet).toHaveBeenCalledWith("/analytics/journal", {
        params: undefined,
      });
      expect(result.trades).toEqual([]);
    });

    it("returns fallback on API error", async () => {
      mockGet.mockRejectedValueOnce(new Error("Network Error"));

      const result = await journalApi.getTrades();

      expect(result).toEqual({
        trades: [],
        total_count: 0,
        page: 1,
        page_size: 50,
      });
    });
  });

  describe("getStats", () => {
    const validStats = {
      total_trades: 150,
      winning_trades: 90,
      losing_trades: 60,
      win_rate: 0.6,
      avg_win: 3200,
      avg_loss: -1800,
      profit_factor: 2.67,
      avg_hold_sec: 14400,
      avg_slippage_bps: 1.5,
      best_trade_pnl: 15000,
      worst_trade_pnl: -8000,
      total_pnl: 180000,
      expectancy: 1200,
    };

    it("calls GET /analytics/journal/stats with filters", async () => {
      mockGet.mockResolvedValueOnce({ data: validStats });

      const filters = {
        strategy_id: "momentum-1",
        start_date: "2026-01-01",
        end_date: "2026-02-27",
      };
      const result = await journalApi.getStats(filters);

      expect(mockGet).toHaveBeenCalledWith("/analytics/journal/stats", {
        params: filters,
      });
      expect(result.total_trades).toBe(150);
      expect(result.win_rate).toBe(0.6);
      expect(result.profit_factor).toBe(2.67);
    });

    it("returns zero-value fallback on API error", async () => {
      mockGet.mockRejectedValueOnce(new Error("Server Error"));

      const result = await journalApi.getStats();

      expect(result.total_trades).toBe(0);
      expect(result.winning_trades).toBe(0);
      expect(result.win_rate).toBe(0);
      expect(result.total_pnl).toBe(0);
      expect(result.expectancy).toBe(0);
    });
  });
});

// ---------------------------------------------------------------------------
// Analytics API
// ---------------------------------------------------------------------------

describe("analyticsApi", () => {
  describe("getAttribution", () => {
    const validAttribution = {
      total_pnl: 340_000,
      total_trades: 250,
      win_rate: 0.62,
      sharpe_ratio: 1.85,
      by_strategy: [
        { strategy_id: "momentum-1", pnl: 200_000, trade_count: 150, win_rate: 0.65 },
        { strategy_id: "mean-rev-1", pnl: 140_000, trade_count: 100, win_rate: 0.58 },
      ],
      by_symbol: [
        { symbol: "NSE:RELIANCE", pnl: 95_000, trade_count: 45 },
        { symbol: "NSE:TCS", pnl: 80_000, trade_count: 38 },
      ],
    };

    it("calls GET /analytics/attribution with date params", async () => {
      mockGet.mockResolvedValueOnce({ data: validAttribution });

      const params = { start_date: "2026-01-01", end_date: "2026-02-27" };
      const result = await analyticsApi.getAttribution(params);

      expect(mockGet).toHaveBeenCalledWith("/analytics/attribution", { params });
      expect(result.total_pnl).toBe(340_000);
      expect(result.by_strategy).toHaveLength(2);
      expect(result.by_symbol).toHaveLength(2);
    });

    it("calls without params when none provided", async () => {
      mockGet.mockResolvedValueOnce({ data: validAttribution });

      const result = await analyticsApi.getAttribution();

      expect(mockGet).toHaveBeenCalledWith("/analytics/attribution", {
        params: undefined,
      });
      expect(result.sharpe_ratio).toBe(1.85);
    });

    it("rejects invalid response via Zod", async () => {
      mockGet.mockResolvedValueOnce({
        data: { total_pnl: "bad", by_strategy: "not-an-array" },
      });

      await expect(analyticsApi.getAttribution()).rejects.toThrow();
    });
  });

  describe("getMonthly", () => {
    const validMonthly = {
      entries: [
        { year: 2026, month: 1, pnl: 45_000, return_pct: 2.3, trade_count: 42 },
        { year: 2026, month: 2, pnl: -12_000, return_pct: -0.6, trade_count: 38 },
      ],
      best_month_pnl: 45_000,
      worst_month_pnl: -12_000,
    };

    it("calls GET /analytics/monthly and returns parsed data", async () => {
      mockGet.mockResolvedValueOnce({ data: validMonthly });

      const result = await analyticsApi.getMonthly();

      expect(mockGet).toHaveBeenCalledWith("/analytics/monthly");
      expect(result.entries).toHaveLength(2);
      expect(result.best_month_pnl).toBe(45_000);
      expect(result.worst_month_pnl).toBe(-12_000);
    });

    it("validates empty entries array", async () => {
      mockGet.mockResolvedValueOnce({
        data: { entries: [], best_month_pnl: 0, worst_month_pnl: 0 },
      });

      const result = await analyticsApi.getMonthly();

      expect(result.entries).toEqual([]);
    });
  });

  describe("getByStrategy", () => {
    const validByStrategy = {
      strategies: [
        {
          strategy_id: "momentum-1",
          total_pnl: 200_000,
          trade_count: 150,
          win_rate: 0.65,
          sharpe: 2.1,
          max_drawdown_pct: 3.2,
        },
        {
          strategy_id: "mean-rev-1",
          total_pnl: 140_000,
          trade_count: 100,
          win_rate: 0.58,
          sharpe: 1.4,
          max_drawdown_pct: 5.1,
        },
      ],
    };

    it("calls GET /analytics/by-strategy and returns parsed data", async () => {
      mockGet.mockResolvedValueOnce({ data: validByStrategy });

      const result = await analyticsApi.getByStrategy();

      expect(mockGet).toHaveBeenCalledWith("/analytics/by-strategy");
      expect(result.strategies).toHaveLength(2);
      expect(result.strategies[0].strategy_id).toBe("momentum-1");
      expect(result.strategies[0].sharpe).toBe(2.1);
    });

    it("rejects if strategy entry is missing required fields", async () => {
      mockGet.mockResolvedValueOnce({
        data: {
          strategies: [{ strategy_id: "broken" }], // missing required fields
        },
      });

      await expect(analyticsApi.getByStrategy()).rejects.toThrow();
    });
  });
});
