/**
 * Tests for Command Center (DashboardPage) v3.0.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import DashboardPage from "./DashboardPage";
import {
  setMockOrders,
  setMockPositions,
  setMockStrategies,
} from "@/test/mocks/handlers";

// Mock the dashboard API endpoint
vi.mock("@/api/endpoints/dashboard", () => ({
  dashboardApi: {
    getSummary: vi.fn().mockResolvedValue({
      portfolio_value: 2000000,
      day_pnl: 15000,
      total_pnl: 75000,
      open_positions: 3,
      win_rate: 62.5,
      sharpe_ratio: 1.45,
      max_drawdown_pct: 4.2,
      todays_orders: 12,
      realized_pnl: 45000,
      unrealized_pnl: 30000,
    }),
    getLivePnl: vi.fn().mockResolvedValue({
      total_pnl: 75000,
      realized_pnl: 45000,
      unrealized_pnl: 30000,
      day_pnl: 15000,
      capital_deployed: 500000,
    }),
  },
}));

// Mock risk API
vi.mock("@/api/endpoints/risk", () => ({
  riskApi: {
    getRegime: vi.fn().mockResolvedValue({
      regime: "TRENDING",
      confidence: 0.82,
    }),
  },
}));

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: { active: false } }),
  },
}));

describe("Command Center v3.0", () => {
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

  describe("mission control layout", () => {
    it("should render the Command Center heading", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText((_, el) => el?.tagName === "H1" && /Command Center/.test(el.textContent ?? ""))).toBeInTheDocument();
      });
    });

    it("should display system GO/NO-GO status dot", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("system-status-dot")).toBeInTheDocument();
      });
    });

    it("should show IST clock", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("ist-clock")).toBeInTheDocument();
      });
    });
  });

  describe("KPI row", () => {
    it("should display portfolio value card", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Portfolio Value")).toBeInTheDocument();
      });
    });

    it("should display max drawdown card", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Max Drawdown")).toBeInTheDocument();
      });
    });

    it("should display active strategies count", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Active Strategies")).toBeInTheDocument();
      });
    });

    it("should display capital deployed", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Capital Deployed")).toBeInTheDocument();
      });
    });
  });

  describe("strategy status grid", () => {
    it("should render strategy status section", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Strategy Status")).toBeInTheDocument();
      });
    });

    it("should display strategy names from API", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      });
    });
  });

  describe("market regime", () => {
    it("should display market regime section", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Market Regime")).toBeInTheDocument();
      });
    });
  });

  describe("system footer", () => {
    it("should display service status dots", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("service-status")).toBeInTheDocument();
      });
    });
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have any order entry buttons", () => {
      render(<DashboardPage />);
      expect(screen.queryByText("Place Order")).not.toBeInTheDocument();
      expect(screen.queryByText("Submit")).not.toBeInTheDocument();
    });

    it("should NOT have strategy toggle switches", () => {
      render(<DashboardPage />);
      expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    });

    it("should NOT have widget library or add/remove controls", () => {
      render(<DashboardPage />);
      expect(screen.queryByText("Add Widget")).not.toBeInTheDocument();
      expect(screen.queryByText("Reset Layout")).not.toBeInTheDocument();
    });
  });

  describe("recent fills", () => {
    it("should display recent fills section", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Recent Fills")).toBeInTheDocument();
      });
    });
  });
});
