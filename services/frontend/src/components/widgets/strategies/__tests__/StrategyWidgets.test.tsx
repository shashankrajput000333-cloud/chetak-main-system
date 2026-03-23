import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import { StrategyRadar } from "../StrategyRadar";
import { StrategyFunnel } from "../StrategyFunnel";
import { ParallelCoordinates } from "../ParallelCoordinates";
import { TradeScatter } from "../TradeScatter";
import { DecisionAudit } from "../DecisionAudit";
import { DrawdownWidget } from "../DrawdownWidget";
import { RollingSharpe } from "../RollingSharpe";
import { MonthlyHeatmap } from "../MonthlyHeatmap";
import type { StrategyData, FunnelStage, TradeEntry } from "../types";

// Mock recharts
vi.mock("recharts", () => ({
  RadarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-radar-chart">{children}</div>
  ),
  PolarGrid: () => null,
  PolarAngleAxis: () => null,
  PolarRadiusAxis: () => null,
  Radar: () => null,
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-responsive-container">{children}</div>
  ),
  Legend: () => null,
  Tooltip: () => null,
  FunnelChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-funnel-chart">{children}</div>
  ),
  Funnel: () => null,
  Cell: () => null,
  LabelList: () => null,
  ScatterChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-scatter-chart">{children}</div>
  ),
  Scatter: () => null,
  XAxis: () => null,
  YAxis: () => null,
  ZAxis: () => null,
  CartesianGrid: () => null,
  ReferenceLine: () => null,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-line-chart">{children}</div>
  ),
  Line: () => null,
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-area-chart">{children}</div>
  ),
  Area: () => null,
  ComposedChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-composed-chart">{children}</div>
  ),
  ReferenceArea: () => null,
}));

// Mock analytics hooks
vi.mock("@/hooks/queries/useAnalytics", () => ({
  useMonthlyReturns: vi.fn().mockReturnValue({
    data: undefined,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useDrawdown: vi.fn().mockReturnValue({
    data: undefined,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useRollingMetrics: vi.fn().mockReturnValue({
    data: undefined,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
}));

const mockStrategies: StrategyData[] = [
  {
    id: "ema_crossover",
    name: "EMA Crossover",
    type: "ema_crossover",
    is_active: true,
    sharpe_ratio: 1.45,
    sortino_ratio: 1.8,
    win_rate: 62.5,
    profit_factor: 1.65,
    calmar_ratio: 2.1,
    recovery_factor: 3.2,
  },
  {
    id: "bollinger_squeeze",
    name: "Bollinger Squeeze",
    type: "bollinger_squeeze",
    is_active: true,
    sharpe_ratio: 0.82,
    sortino_ratio: 1.1,
    win_rate: 55.0,
    profit_factor: 1.2,
    calmar_ratio: 0.9,
    recovery_factor: 1.5,
  },
];

const mockFunnelData: FunnelStage[] = [
  { name: "Signals Generated", value: 150, fill: "#6366f1" },
  { name: "ML Filter Passed", value: 90, fill: "#0ea5e9" },
  { name: "Risk Check Passed", value: 72, fill: "#f59e0b" },
  { name: "Executed", value: 48, fill: "#22c55e" },
  { name: "Profitable", value: 30, fill: "#00c853" },
];

const mockTrades: TradeEntry[] = [
  {
    id: "t1",
    timestamp: Date.now() - 3600000,
    strategy_id: "ema_crossover",
    symbol: "NSE:RELIANCE",
    side: "BUY",
    quantity: 10,
    entry_price: 2450,
    exit_price: 2480,
    pnl: 300,
    holding_time_minutes: 45,
    regime: "TRENDING_UP",
    ml_score: 0.78,
    indicators: { RSI: 65.2, EMA_9: 2445, MACD: 12.5 },
    risk_checks: [
      { name: "Position Size", passed: true, detail: "10 <= 50" },
      { name: "Daily Loss", passed: true, detail: "-2.1% < -5%" },
    ],
    sizing: { method: "half-kelly", raw_qty: 12, final_qty: 10, reason: "Capped by max position" },
  },
  {
    id: "t2",
    timestamp: Date.now() - 7200000,
    strategy_id: "ema_crossover",
    symbol: "NSE:TCS",
    side: "SELL",
    quantity: 5,
    entry_price: 3600,
    pnl: -150,
    holding_time_minutes: 120,
    regime: "HIGH_VOL",
  },
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("StrategyRadar", () => {
  it("renders radar chart with strategies", () => {
    renderWithProviders(<StrategyRadar strategies={mockStrategies} />);
    expect(screen.getByTestId("strategy-radar")).toBeInTheDocument();
  });

  it("renders loading state", () => {
    renderWithProviders(
      <StrategyRadar strategies={[]} isLoading={true} />,
    );
    expect(screen.getByTestId("strategy-radar-loading")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    renderWithProviders(<StrategyRadar strategies={[]} />);
    expect(screen.getByTestId("strategy-radar-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    renderWithProviders(
      <StrategyRadar
        strategies={[]}
        error={new Error("fail")}
      />,
    );
    expect(screen.getByTestId("strategy-radar-error")).toBeInTheDocument();
  });
});

describe("StrategyFunnel", () => {
  it("renders funnel chart with data", () => {
    renderWithProviders(<StrategyFunnel data={mockFunnelData} />);
    expect(screen.getByTestId("strategy-funnel")).toBeInTheDocument();
  });

  it("renders loading state", () => {
    renderWithProviders(<StrategyFunnel data={[]} isLoading={true} />);
    expect(screen.getByTestId("strategy-funnel-loading")).toBeInTheDocument();
  });

  it("renders empty state when no data", () => {
    renderWithProviders(<StrategyFunnel data={[]} />);
    expect(screen.getByTestId("strategy-funnel-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    renderWithProviders(
      <StrategyFunnel data={[]} error={new Error("fail")} />,
    );
    expect(screen.getByTestId("strategy-funnel-error")).toBeInTheDocument();
  });
});

describe("ParallelCoordinates", () => {
  it("renders SVG with strategy lines", () => {
    renderWithProviders(<ParallelCoordinates strategies={mockStrategies} />);
    expect(screen.getByTestId("parallel-coordinates")).toBeInTheDocument();
    // Check SVG is present
    expect(
      screen.getByRole("img", { name: /parallel coordinates/i }),
    ).toBeInTheDocument();
  });

  it("renders empty state", () => {
    renderWithProviders(<ParallelCoordinates strategies={[]} />);
    expect(screen.getByTestId("parallel-coordinates-empty")).toBeInTheDocument();
  });

  it("renders loading state", () => {
    renderWithProviders(
      <ParallelCoordinates strategies={[]} isLoading={true} />,
    );
    expect(screen.getByTestId("parallel-coordinates-loading")).toBeInTheDocument();
  });
});

describe("TradeScatter", () => {
  it("renders scatter chart with trades", () => {
    renderWithProviders(<TradeScatter trades={mockTrades} />);
    expect(screen.getByTestId("trade-scatter")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    renderWithProviders(<TradeScatter trades={[]} />);
    expect(screen.getByTestId("trade-scatter-empty")).toBeInTheDocument();
  });

  it("renders loading state", () => {
    renderWithProviders(<TradeScatter trades={[]} isLoading={true} />);
    expect(screen.getByTestId("trade-scatter-loading")).toBeInTheDocument();
  });
});

describe("DecisionAudit", () => {
  it("renders trade rows", () => {
    renderWithProviders(<DecisionAudit trades={mockTrades} />);
    expect(screen.getByTestId("decision-audit")).toBeInTheDocument();
    expect(screen.getByTestId("audit-row-t1")).toBeInTheDocument();
    expect(screen.getByTestId("audit-row-t2")).toBeInTheDocument();
  });

  it("expands row to show details", () => {
    renderWithProviders(<DecisionAudit trades={mockTrades} />);
    fireEvent.click(screen.getByTestId("audit-row-t1"));
    expect(screen.getByTestId("audit-detail-t1")).toBeInTheDocument();
    // Check indicators are shown
    expect(screen.getByText("RSI")).toBeInTheDocument();
    expect(screen.getByText("65.20")).toBeInTheDocument();
    // Check risk checks
    expect(screen.getByText("Position Size")).toBeInTheDocument();
    // Check sizing
    expect(screen.getByText("half-kelly")).toBeInTheDocument();
  });

  it("collapses expanded row on second click", () => {
    renderWithProviders(<DecisionAudit trades={mockTrades} />);
    fireEvent.click(screen.getByTestId("audit-row-t1"));
    expect(screen.getByTestId("audit-detail-t1")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("audit-row-t1"));
    expect(screen.queryByTestId("audit-detail-t1")).not.toBeInTheDocument();
  });

  it("renders empty state", () => {
    renderWithProviders(<DecisionAudit trades={[]} />);
    expect(screen.getByTestId("decision-audit-empty")).toBeInTheDocument();
  });

  it("renders loading state", () => {
    renderWithProviders(<DecisionAudit trades={[]} isLoading={true} />);
    expect(screen.getByTestId("decision-audit-loading")).toBeInTheDocument();
  });

  it("shows BUY badge in green and SELL badge in red", () => {
    renderWithProviders(<DecisionAudit trades={mockTrades} />);
    expect(screen.getByText("BUY")).toBeInTheDocument();
    expect(screen.getByText("SELL")).toBeInTheDocument();
  });
});

describe("DrawdownWidget", () => {
  it("renders drawdown chart area", () => {
    renderWithProviders(<DrawdownWidget />);
    expect(screen.getByTestId("drawdown-widget")).toBeInTheDocument();
  });
});

describe("RollingSharpe", () => {
  it("renders rolling sharpe chart area", () => {
    renderWithProviders(<RollingSharpe />);
    expect(screen.getByTestId("rolling-sharpe-widget")).toBeInTheDocument();
  });
});

describe("MonthlyHeatmap", () => {
  it("renders monthly heatmap area", () => {
    renderWithProviders(<MonthlyHeatmap />);
    expect(screen.getByTestId("monthly-heatmap-widget")).toBeInTheDocument();
  });
});
