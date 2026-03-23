import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { EquityMonteCarlo } from "../EquityMonteCarlo";
import { MultiTFMatrix } from "../MultiTFMatrix";
import { RegimeTearsheet } from "../RegimeTearsheet";
import { TradeScatterSim } from "../TradeScatterSim";
import { CostWaterfall } from "../CostWaterfall";
import { WalkForwardTable } from "../WalkForwardTable";
import { DrawdownSim } from "../DrawdownSim";
import { MonthlyCalendar } from "../MonthlyCalendar";
import type { BacktestResult } from "../types";

// Mock recharts — renders children as-is
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="recharts-container">{children}</div>
  ),
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="area-chart">{children}</div>
  ),
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  ScatterChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="scatter-chart">{children}</div>
  ),
  Area: () => <div data-testid="area" />,
  Bar: () => <div data-testid="bar" />,
  Scatter: () => <div data-testid="scatter" />,
  XAxis: () => <div />,
  YAxis: () => <div />,
  ZAxis: () => <div />,
  Tooltip: () => <div />,
  CartesianGrid: () => <div />,
  Legend: () => <div />,
  Cell: () => <div />,
  ReferenceLine: () => <div />,
}));

// Mock HeatmapChart
vi.mock("@/components/charts/HeatmapChart", () => ({
  HeatmapChart: ({ isLoading }: { isLoading?: boolean }) => (
    <div data-testid="heatmap-chart">
      {isLoading ? "Loading..." : "Heatmap"}
    </div>
  ),
}));

// Sample backtest result
const MOCK_RESULT: BacktestResult = {
  id: "test-bt-1",
  equity_curve: [
    { date: "2025-01-01", equity: 10000, p5: 9500, p25: 9800, p50: 10000, p75: 10200, p95: 10500 },
    { date: "2025-02-01", equity: 10500, p5: 9800, p25: 10100, p50: 10500, p75: 10900, p95: 11200 },
  ],
  trades: [
    { holding_minutes: 30, pnl: 150, regime: "TRENDING_UP", qty: 2 },
    { holding_minutes: 120, pnl: -80, regime: "HIGH_VOL", qty: 1 },
  ],
  regime_performance: [
    { regime: "TRENDING_UP", sharpe: 1.5, win_pct: 65, trades: 20, max_dd: -5.2, time_pct: 35, pnl_contribution: 60 },
    { regime: "HIGH_VOL", sharpe: -0.3, win_pct: 40, trades: 10, max_dd: -12.1, time_pct: 25, pnl_contribution: -15 },
  ],
  cost_breakdown: [
    { name: "Gross P&L", value: 1000, cumulative: 1000 },
    { name: "Brokerage", value: -40, cumulative: 960 },
    { name: "STT", value: -25, cumulative: 935 },
    { name: "Exchange", value: -15, cumulative: 920 },
    { name: "GST", value: -7, cumulative: 913 },
    { name: "SEBI", value: -1, cumulative: 912 },
    { name: "Stamp", value: -3, cumulative: 909 },
    { name: "Slippage", value: -50, cumulative: 859 },
    { name: "Net P&L", value: 859, cumulative: 859 },
  ],
  walk_forward: [
    { window: 1, is_sharpe: 1.8, oos_sharpe: 1.2, degradation_pct: 33.3, conclusion: "robust" as const },
    { window: 2, is_sharpe: 2.1, oos_sharpe: 0.5, degradation_pct: 76.2, conclusion: "overfit" as const },
    { window: 3, is_sharpe: 1.5, oos_sharpe: 1.1, degradation_pct: 26.7, conclusion: "robust" as const },
  ],
  drawdown_series: [
    { date: "2025-01-15", drawdown: -2.5 },
    { date: "2025-02-01", drawdown: -0.5 },
  ],
  monthly_returns: [
    { year: 2025, month: 1, return_pct: 3.2 },
    { year: 2025, month: 2, return_pct: -1.5 },
  ],
  tf_matrix: [
    { timeframe: "5m", sharpe: 1.2, win_pct: 55, max_dd: -8.5, profit_factor: 1.6 },
    { timeframe: "15m", sharpe: 0.8, win_pct: 50, max_dd: -12.3, profit_factor: 1.3 },
  ],
  summary: {
    total_return: 8.59,
    sharpe: 1.2,
    max_dd: -12.3,
    win_rate: 55,
    total_trades: 30,
    profit_factor: 1.6,
  },
};

// Store mock — configurable per test
let mockResult: BacktestResult | null = null;
let mockIsRunning = false;

vi.mock("../useSimulationStore", () => ({
  useSimulationStore: (
    selector: (s: {
      backtestResult: BacktestResult | null;
      batchResult: null;
      isRunning: boolean;
    }) => unknown,
  ) =>
    selector({
      backtestResult: mockResult,
      batchResult: null,
      isRunning: mockIsRunning,
    }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  mockResult = null;
  mockIsRunning = false;
});

// -------------------------------------------------------
// EquityMonteCarlo
// -------------------------------------------------------
describe("EquityMonteCarlo", () => {
  it("renders widget container", () => {
    renderWithProviders(<EquityMonteCarlo />);
    expect(screen.getByTestId("equity-mc-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<EquityMonteCarlo />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders chart when data is present", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<EquityMonteCarlo />);
    expect(screen.getByTestId("recharts-container")).toBeInTheDocument();
  });

  it("shows loading state", () => {
    mockIsRunning = true;
    renderWithProviders(<EquityMonteCarlo />);
    expect(screen.getByTestId("equity-mc-chart-loading")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// MultiTFMatrix
// -------------------------------------------------------
describe("MultiTFMatrix", () => {
  it("renders widget container", () => {
    renderWithProviders(<MultiTFMatrix />);
    expect(screen.getByTestId("multi-tf-matrix-widget")).toBeInTheDocument();
  });

  it("renders heatmap when data is present", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<MultiTFMatrix />);
    expect(screen.getByTestId("heatmap-chart")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// RegimeTearsheet
// -------------------------------------------------------
describe("RegimeTearsheet", () => {
  it("renders widget container", () => {
    renderWithProviders(<RegimeTearsheet />);
    expect(screen.getByTestId("regime-tearsheet-widget")).toBeInTheDocument();
  });

  it("renders regime table with data", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<RegimeTearsheet />);
    expect(screen.getByTestId("regime-table")).toBeInTheDocument();
    // Check regime labels from REGIME_CONFIG
    expect(screen.getByText("Trending Up")).toBeInTheDocument();
    expect(screen.getByText("High Vol")).toBeInTheDocument();
  });

  it("shows P&L contribution chart when data present", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<RegimeTearsheet />);
    expect(screen.getByTestId("regime-pnl-bar")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// TradeScatterSim
// -------------------------------------------------------
describe("TradeScatterSim", () => {
  it("renders widget container", () => {
    renderWithProviders(<TradeScatterSim />);
    expect(screen.getByTestId("trade-scatter-widget")).toBeInTheDocument();
  });

  it("shows empty state when no trades", () => {
    renderWithProviders(<TradeScatterSim />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders scatter chart with data", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<TradeScatterSim />);
    expect(screen.getByTestId("recharts-container")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// CostWaterfall
// -------------------------------------------------------
describe("CostWaterfall", () => {
  it("renders widget container", () => {
    renderWithProviders(<CostWaterfall />);
    expect(screen.getByTestId("cost-waterfall-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<CostWaterfall />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders bar chart with cost data", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<CostWaterfall />);
    expect(screen.getByTestId("recharts-container")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// WalkForwardTable
// -------------------------------------------------------
describe("WalkForwardTable", () => {
  it("renders widget container", () => {
    renderWithProviders(<WalkForwardTable />);
    expect(screen.getByTestId("walk-forward-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<WalkForwardTable />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders walk-forward table rows", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<WalkForwardTable />);
    expect(screen.getByTestId("wf-table")).toBeInTheDocument();
    // Check window numbers
    expect(screen.getByText("#1")).toBeInTheDocument();
    expect(screen.getByText("#2")).toBeInTheDocument();
    expect(screen.getByText("#3")).toBeInTheDocument();
  });

  it("shows conclusion badges", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<WalkForwardTable />);
    expect(screen.getAllByText("Robust")).toHaveLength(2);
    expect(screen.getByText("Overfit")).toBeInTheDocument();
  });

  it("shows average degradation in footer", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<WalkForwardTable />);
    const avgEl = screen.getByTestId("wf-avg-degradation");
    expect(avgEl).toBeInTheDocument();
    // (33.3 + 76.2 + 26.7) / 3 = 45.4
    expect(avgEl.textContent).toContain("45.4");
  });
});

// -------------------------------------------------------
// DrawdownSim
// -------------------------------------------------------
describe("DrawdownSim", () => {
  it("renders widget container", () => {
    renderWithProviders(<DrawdownSim />);
    expect(screen.getByTestId("drawdown-sim-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<DrawdownSim />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders chart with data", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<DrawdownSim />);
    expect(screen.getByTestId("recharts-container")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// MonthlyCalendar
// -------------------------------------------------------
describe("MonthlyCalendar", () => {
  it("renders widget container", () => {
    renderWithProviders(<MonthlyCalendar />);
    expect(screen.getByTestId("monthly-calendar-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<MonthlyCalendar />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders calendar grid with data", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<MonthlyCalendar />);
    // Year row
    expect(screen.getByText("2025")).toBeInTheDocument();
    // Month values
    expect(screen.getByText("+3.2")).toBeInTheDocument();
    expect(screen.getByText("-1.5")).toBeInTheDocument();
  });

  it("renders month headers", () => {
    mockResult = MOCK_RESULT;
    renderWithProviders(<MonthlyCalendar />);
    expect(screen.getByText("Jan")).toBeInTheDocument();
    expect(screen.getByText("Dec")).toBeInTheDocument();
  });
});
