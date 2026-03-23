import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { UniverseHeatmap } from "../UniverseHeatmap";
import { TopPerformers } from "../TopPerformers";
import { DSRRanking } from "../DSRRanking";
import type { BatchBacktestResult } from "../types";

// Mock recharts
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="recharts-container">{children}</div>
  ),
  ScatterChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="scatter-chart">{children}</div>
  ),
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  Scatter: () => <div data-testid="scatter" />,
  Bar: () => <div data-testid="bar" />,
  XAxis: () => <div />,
  YAxis: () => <div />,
  ZAxis: () => <div />,
  Tooltip: () => <div />,
  CartesianGrid: () => <div />,
  Legend: () => <div />,
  ReferenceLine: () => <div />,
}));

const MOCK_BATCH: BatchBacktestResult = {
  scan_results: [
    { symbol: "NSE:RELIANCE", strategy: "ema_crossover", sharpe: 1.5 },
    { symbol: "NSE:TCS", strategy: "ema_crossover", sharpe: -0.3 },
    { symbol: "NSE:RELIANCE", strategy: "mean_reversion", sharpe: 0.8 },
    { symbol: "NSE:TCS", strategy: "mean_reversion", sharpe: 2.1 },
  ],
  strategies: ["ema_crossover", "mean_reversion"],
  symbols: ["NSE:RELIANCE", "NSE:TCS"],
  top_performers: [
    { strategy: "ema_crossover", symbol: "NSE:RELIANCE", sharpe: 1.5, win_rate: 0.6, trade_count: 50, strategy_type: "momentum" },
    { strategy: "mean_reversion", symbol: "NSE:TCS", sharpe: 2.1, win_rate: 0.7, trade_count: 30, strategy_type: "mean_reversion" },
  ],
  dsr_ranking: [
    { label: "EMA/RELIANCE", raw_sharpe: 1.5, deflated_sharpe: 0.9 },
    { label: "MR/TCS", raw_sharpe: 2.1, deflated_sharpe: 1.4 },
  ],
};

let mockBatchResult: BatchBacktestResult | null = null;
let mockIsRunning = false;

vi.mock("../useSimulationStore", () => ({
  useSimulationStore: (
    selector: (s: {
      backtestResult: null;
      batchResult: BatchBacktestResult | null;
      isRunning: boolean;
    }) => unknown,
  ) =>
    selector({
      backtestResult: null,
      batchResult: mockBatchResult,
      isRunning: mockIsRunning,
    }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  mockBatchResult = null;
  mockIsRunning = false;
});

// -------------------------------------------------------
// UniverseHeatmap
// -------------------------------------------------------
describe("UniverseHeatmap", () => {
  it("renders widget container", () => {
    renderWithProviders(<UniverseHeatmap />);
    expect(screen.getByTestId("universe-heatmap-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<UniverseHeatmap />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders grid with data", () => {
    mockBatchResult = MOCK_BATCH;
    renderWithProviders(<UniverseHeatmap />);
    // Symbol labels (NSE: prefix removed)
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
    expect(screen.getByText("TCS")).toBeInTheDocument();
  });

  it("renders strategy column headers", () => {
    mockBatchResult = MOCK_BATCH;
    renderWithProviders(<UniverseHeatmap />);
    expect(screen.getByText("ema_cro...")).toBeInTheDocument();
    expect(screen.getByText("mean_re...")).toBeInTheDocument();
  });

  it("renders sharpe values in cells", () => {
    mockBatchResult = MOCK_BATCH;
    renderWithProviders(<UniverseHeatmap />);
    expect(screen.getByText("1.5")).toBeInTheDocument();
    expect(screen.getByText("-0.3")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// TopPerformers
// -------------------------------------------------------
describe("TopPerformers", () => {
  it("renders widget container", () => {
    renderWithProviders(<TopPerformers />);
    expect(screen.getByTestId("top-performers-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<TopPerformers />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders scatter chart with data", () => {
    mockBatchResult = MOCK_BATCH;
    renderWithProviders(<TopPerformers />);
    expect(screen.getByTestId("recharts-container")).toBeInTheDocument();
  });
});

// -------------------------------------------------------
// DSRRanking
// -------------------------------------------------------
describe("DSRRanking", () => {
  it("renders widget container", () => {
    renderWithProviders(<DSRRanking />);
    expect(screen.getByTestId("dsr-ranking-widget")).toBeInTheDocument();
  });

  it("shows empty state when no data", () => {
    renderWithProviders(<DSRRanking />);
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders dual bar chart with data", () => {
    mockBatchResult = MOCK_BATCH;
    renderWithProviders(<DSRRanking />);
    expect(screen.getByTestId("recharts-container")).toBeInTheDocument();
  });
});
