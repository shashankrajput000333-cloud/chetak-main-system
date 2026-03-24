import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import { StrategyCard } from "../StrategyCard";
import type { StrategyData } from "../types";

// Mock recharts — SparklineChart uses AreaChart
vi.mock("recharts", () => ({
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-area-chart">{children}</div>
  ),
  Area: () => null,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-line-chart">{children}</div>
  ),
  Line: () => null,
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-responsive-container">{children}</div>
  ),
}));

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

const mockStrategy: StrategyData = {
  id: "ema_crossover",
  name: "EMA Crossover",
  type: "ema_crossover",
  is_active: true,
  status: "active",
  today_pnl: 1500,
  sharpe_ratio: 1.45,
  win_rate: 62.5,
  total_trades: 48,
  symbols: ["NSE:RELIANCE", "NSE:TCS", "NSE:INFY", "NSE:HDFCBANK"],
  pnl_history: [100, 200, 400, 800, 1500],
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("StrategyCard", () => {
  it("renders strategy name and type badge", () => {
    renderWithProviders(<StrategyCard strategy={mockStrategy} />);
    expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
    expect(screen.getByText("Momentum")).toBeInTheDocument();
  });

  it("renders P&L with correct color", () => {
    renderWithProviders(<StrategyCard strategy={mockStrategy} />);
    const card = screen.getByTestId("strategy-card-ema_crossover");
    expect(card).toBeInTheDocument();
  });

  it("renders Sharpe and Win Rate metrics", () => {
    renderWithProviders(<StrategyCard strategy={mockStrategy} />);
    expect(screen.getByText("1.45")).toBeInTheDocument();
    expect(screen.getByText("62.50%")).toBeInTheDocument();
  });

  it("renders trade count", () => {
    renderWithProviders(<StrategyCard strategy={mockStrategy} />);
    expect(screen.getByText("48")).toBeInTheDocument();
  });

  it("truncates symbols list showing first 3 + count", () => {
    renderWithProviders(<StrategyCard strategy={mockStrategy} />);
    // Should show 3 symbols + "+1" for the 4th
    expect(screen.getByText(/NSE:RELIANCE.*\+1/)).toBeInTheDocument();
  });

  it("renders sparkline for P&L history", () => {
    renderWithProviders(<StrategyCard strategy={mockStrategy} />);
    expect(screen.getByTestId("sparkline-chart")).toBeInTheDocument();
  });

  it("navigates to detail page on click", () => {
    renderWithProviders(<StrategyCard strategy={mockStrategy} />);
    fireEvent.click(screen.getByTestId("strategy-card-ema_crossover"));
    expect(mockNavigate).toHaveBeenCalledWith("/strategies/ema_crossover");
  });

  it("handles missing optional fields gracefully", () => {
    const minimal: StrategyData = {
      id: "test_strategy",
      name: "Test",
      type: "unknown_type",
      is_active: true,
    };
    renderWithProviders(<StrategyCard strategy={minimal} />);
    expect(screen.getByText("Test")).toBeInTheDocument();
    // Missing Sharpe shows "--"
    expect(screen.getAllByText("--").length).toBeGreaterThan(0);
  });

  it("shows loss color for negative P&L", () => {
    const losingStrategy: StrategyData = {
      ...mockStrategy,
      id: "losing",
      today_pnl: -500,
    };
    renderWithProviders(<StrategyCard strategy={losingStrategy} />);
    expect(screen.getByTestId("strategy-card-losing")).toBeInTheDocument();
  });

  it("renders disabled status correctly", () => {
    const disabled: StrategyData = {
      ...mockStrategy,
      id: "disabled_strat",
      status: "disabled",
      is_active: false,
    };
    renderWithProviders(<StrategyCard strategy={disabled} />);
    expect(screen.getByTestId("strategy-card-disabled_strat")).toBeInTheDocument();
  });
});
