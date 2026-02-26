/**
 * Tests for JournalPage.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import JournalPage from "./JournalPage";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

vi.mock("@/api/endpoints/journal");
vi.mock("@/lib/api");

// Mock ScrollArea — Radix UI scroll primitives don't work in jsdom
vi.mock("@/components/ui/scroll-area", () => ({
  ScrollArea: ({ children, ...props }: { children: React.ReactNode }) => (
    <div data-testid="scroll-area" {...props}>{children}</div>
  ),
}));

import { journalApi } from "@/api/endpoints/journal";
import { strategiesApi } from "@/lib/api";

const mockGetTrades = journalApi.getTrades as ReturnType<typeof vi.fn>;
const mockGetStats = journalApi.getStats as ReturnType<typeof vi.fn>;
const mockStrategiesList = strategiesApi.list as ReturnType<typeof vi.fn>;

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const EMPTY_STATS = {
  total_trades: 0,
  winning_trades: 0,
  losing_trades: 0,
  win_rate: 0,
  avg_win: 0,
  avg_loss: 0,
  profit_factor: 0,
  avg_hold_sec: 0,
  avg_slippage_bps: 0,
  best_trade_pnl: 0,
  worst_trade_pnl: 0,
  total_pnl: 0,
  expectancy: 0,
};

const MOCK_STATS = {
  total_trades: 42,
  winning_trades: 28,
  losing_trades: 14,
  win_rate: 0.667,
  avg_win: 2500,
  avg_loss: -1200,
  profit_factor: 2.08,
  avg_hold_sec: 5400,
  avg_slippage_bps: 3.2,
  best_trade_pnl: 12000,
  worst_trade_pnl: -4500,
  total_pnl: 53200,
  expectancy: 1266,
};

const MOCK_TRADES = [
  {
    id: "t-001",
    symbol: "RELIANCE",
    side: "BUY" as const,
    strategy_id: "strat-001",
    strategy_name: "EMA Crossover",
    entry_time: "2026-02-20T10:15:00Z",
    exit_time: "2026-02-20T11:30:00Z",
    entry_price: 2450.5,
    exit_price: 2480.0,
    quantity: 10,
    realized_pnl: 2950,
    slippage_bps: 2.1,
    hold_duration_sec: 4500,
    exit_reason: "target_hit",
    algo_id: "ALGO-001",
    order_id: "ORD-001",
    broker: "fyers",
  },
  {
    id: "t-002",
    symbol: "TCS",
    side: "SELL" as const,
    strategy_id: "strat-002",
    strategy_name: "Mean Reversion",
    entry_time: "2026-02-20T09:30:00Z",
    exit_time: "2026-02-20T14:00:00Z",
    entry_price: 3800.0,
    exit_price: 3820.0,
    quantity: 5,
    realized_pnl: -1000,
    slippage_bps: 4.5,
    hold_duration_sec: 16200,
    exit_reason: "stop_loss",
    algo_id: "ALGO-002",
    order_id: "ORD-002",
    broker: "zerodha",
  },
];

const MOCK_STRATEGIES = [
  {
    id: "strat-001",
    name: "EMA Crossover",
    description: "EMA crossover strategy",
    type: "momentum",
    status: "active",
    parameters: {},
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "strat-002",
    name: "Mean Reversion",
    description: "Bollinger band mean reversion",
    type: "mean_reversion",
    status: "active",
    parameters: {},
    created_at: "2026-01-02T00:00:00Z",
    updated_at: "2026-01-02T00:00:00Z",
  },
];

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------

beforeEach(() => {
  mockGetTrades.mockResolvedValue({ trades: [], total_count: 0, page: 1, page_size: 50 });
  mockGetStats.mockResolvedValue(EMPTY_STATS);
  mockStrategiesList.mockResolvedValue({ data: MOCK_STRATEGIES });
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("JournalPage", () => {
  describe("rendering", () => {
    it('should render "Trade Journal" heading', () => {
      render(<JournalPage />);
      expect(screen.getByText("Trade Journal")).toBeInTheDocument();
    });
  });

  describe("empty state", () => {
    it("should show empty state when no trades", async () => {
      render(<JournalPage />);
      await waitFor(() => {
        expect(
          screen.getByText(/No trades recorded yet/i),
        ).toBeInTheDocument();
      });
    });
  });

  describe("stats cards", () => {
    it("should show stats cards when stats have data", async () => {
      mockGetStats.mockResolvedValue(MOCK_STATS);
      render(<JournalPage />);
      await waitFor(() => {
        expect(screen.getByText("Win Rate")).toBeInTheDocument();
        expect(screen.getByText("Total P&L")).toBeInTheDocument();
        expect(screen.getByText("Profit Factor")).toBeInTheDocument();
        expect(screen.getByText("Avg Hold Time")).toBeInTheDocument();
        expect(screen.getByText("Avg Slippage")).toBeInTheDocument();
        expect(screen.getByText("Expectancy")).toBeInTheDocument();
      });
    });
  });

  describe("trade rows", () => {
    it("should show trade rows when trades exist", async () => {
      mockGetTrades.mockResolvedValue({
        trades: MOCK_TRADES,
        total_count: 2,
        page: 1,
        page_size: 50,
      });
      mockGetStats.mockResolvedValue(MOCK_STATS);
      render(<JournalPage />);
      await waitFor(() => {
        expect(screen.getByText("RELIANCE")).toBeInTheDocument();
        expect(screen.getByText("TCS")).toBeInTheDocument();
      });
    });
  });

  describe("filters", () => {
    it("should render strategy options in dropdown", async () => {
      render(<JournalPage />);
      await waitFor(() => {
        expect(screen.getByLabelText("Strategy filter")).toBeInTheDocument();
      });
    });
  });

  describe("badges", () => {
    it("should render BUY and SELL badges correctly", async () => {
      mockGetTrades.mockResolvedValue({
        trades: MOCK_TRADES,
        total_count: 2,
        page: 1,
        page_size: 50,
      });
      mockGetStats.mockResolvedValue(MOCK_STATS);
      render(<JournalPage />);
      await waitFor(() => {
        expect(screen.getByText("BUY")).toBeInTheDocument();
        expect(screen.getByText("SELL")).toBeInTheDocument();
      });
    });
  });
});
