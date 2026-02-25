/**
 * Tests for DashboardPage.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@/test/utils/render";
import DashboardPage from "./DashboardPage";
import {
  setMockOrders,
  setMockPositions,
  setMockStrategies,
} from "@/test/mocks/handlers";

// Mock react-grid-layout — renders children without layout engine
vi.mock("react-grid-layout", () => ({
  Responsive: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="grid-layout">{children}</div>
  ),
}));

// Mock lightweight-charts — avoid canvas errors in jsdom
vi.mock("lightweight-charts", () => ({
  createChart: () => ({
    addSeries: () => ({ setData: vi.fn(), update: vi.fn(), priceScale: () => ({ applyOptions: vi.fn() }) }),
    applyOptions: vi.fn(),
    timeScale: () => ({ fitContent: vi.fn() }),
    remove: vi.fn(),
  }),
  CandlestickSeries: {},
  HistogramSeries: {},
}));

// Override ResizeObserver to actually fire callback so width > 0
let resizeTimers: ReturnType<typeof setTimeout>[] = [];
beforeEach(() => {
  resizeTimers = [];
  global.ResizeObserver = vi.fn().mockImplementation((callback: ResizeObserverCallback) => {
    const t = setTimeout(() => {
      try {
        callback([{ contentRect: { width: 1200, height: 800 } }] as unknown as ResizeObserverEntry[], {} as ResizeObserver);
      } catch { /* ignore post-teardown calls */ }
    }, 10);
    resizeTimers.push(t);
    return {
      observe: vi.fn(),
      unobserve: vi.fn(),
      disconnect: vi.fn(),
    };
  });
});

afterEach(() => {
  resizeTimers.forEach(clearTimeout);
});

describe("DashboardPage", () => {
  beforeEach(() => {
    setMockOrders([
      { id: "ORD-001", symbol: "RELIANCE", side: "buy", quantity: 100, price_paisa: 285000, status: "filled", order_type: "market", created_at: "2026-02-26T10:00:00Z" },
      { id: "ORD-002", symbol: "TCS", side: "sell", quantity: 50, price_paisa: 342000, status: "pending", order_type: "limit", created_at: "2026-02-26T10:30:00Z" },
    ]);
    setMockPositions([
      { symbol: "RELIANCE", quantity: 100, avg_price_paisa: 284000, current_price_paisa: 285000, unrealized_pnl_paisa: 100000, side: "long" },
    ]);
    setMockStrategies([
      { id: "strat-001", name: "EMA Crossover", description: "Simple EMA crossover", type: "momentum", status: "active", parameters: { fast_period: 9, slow_period: 21 }, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" },
    ]);
  });

  describe("rendering", () => {
    it("should render the dashboard heading", () => {
      render(<DashboardPage />);
      expect(screen.getByText("Dashboard")).toBeInTheDocument();
    });

    it("should render reset layout button", () => {
      render(<DashboardPage />);
      expect(screen.getByText("Reset Layout")).toBeInTheDocument();
    });

    it("should render P&L widget heading", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Portfolio P&L")).toBeInTheDocument();
      });
    });

    it("should render Active Positions widget heading", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Active Positions")).toBeInTheDocument();
      });
    });

    it("should render Recent Orders widget heading", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Recent Orders")).toBeInTheDocument();
      });
    });
  });

  describe("positions widget", () => {
    it("should display position symbol once loaded", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        // Position symbol rendered in PositionsWidget table
        const cells = screen.getAllByText("RELIANCE");
        expect(cells.length).toBeGreaterThanOrEqual(1);
      });
    });
  });

  describe("orders widget", () => {
    it("should display order symbols once loaded", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        // OrdersWidget renders o.symbol in table cells
        const cells = screen.getAllByText("RELIANCE");
        expect(cells.length).toBeGreaterThanOrEqual(1);
      });
    });
  });

  describe("strategies widget", () => {
    it("should display strategy names once loaded", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      });
    });
  });

  describe("layout persistence", () => {
    it("should call localStorage on reset layout click", () => {
      render(<DashboardPage />);
      fireEvent.click(screen.getByText("Reset Layout"));
      expect(window.localStorage.removeItem).toHaveBeenCalled();
    });
  });
});
