import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { KpiStrip } from "./kpi-strip";

// Mock the dashboard API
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
  },
}));

describe("KpiStrip", () => {
  it("should render all KPI labels", async () => {
    render(<KpiStrip />);
    await waitFor(() => {
      expect(screen.getByText("Portfolio Value")).toBeInTheDocument();
      expect(screen.getByText("Day P&L")).toBeInTheDocument();
      expect(screen.getByText("Total P&L")).toBeInTheDocument();
      expect(screen.getByText("Open Positions")).toBeInTheDocument();
      expect(screen.getByText("Win Rate")).toBeInTheDocument();
      expect(screen.getByText("Sharpe Ratio")).toBeInTheDocument();
      expect(screen.getByText("Max Drawdown")).toBeInTheDocument();
      expect(screen.getByText("Today's Orders")).toBeInTheDocument();
    });
  });

  it("should display the number of open positions", async () => {
    render(<KpiStrip />);
    await waitFor(() => {
      expect(screen.getByText("3")).toBeInTheDocument();
    });
  });

  it("should display today's orders count", async () => {
    render(<KpiStrip />);
    await waitFor(() => {
      expect(screen.getByText("12")).toBeInTheDocument();
    });
  });
});
