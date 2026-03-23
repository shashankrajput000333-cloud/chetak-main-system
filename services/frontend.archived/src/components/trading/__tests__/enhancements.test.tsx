/**
 * Tests for E4-E17 trading enhancement components.
 * Each component gets 2-3 tests: renders without crash, shows key data, correct data-testid.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@/test/utils/render";

// Mock recharts — replace chart components with simple divs
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-responsive-container">{children}</div>
  ),
  PieChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-pie-chart">{children}</div>
  ),
  Pie: () => <div data-testid="mock-pie" />,
  Cell: () => <div data-testid="mock-cell" />,
  Tooltip: () => <div data-testid="mock-tooltip" />,
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-bar-chart">{children}</div>
  ),
  Bar: () => <div data-testid="mock-bar" />,
  XAxis: () => <div data-testid="mock-xaxis" />,
  YAxis: () => <div data-testid="mock-yaxis" />,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-line-chart">{children}</div>
  ),
  Line: () => <div data-testid="mock-line" />,
  ReferenceLine: () => <div data-testid="mock-reference-line" />,
}));

import {
  TradeExplanationCard,
  type TradeExplanation,
} from "../trade-explanation";
import {
  SignalRejectionLog,
  type SignalRejection,
} from "../signal-rejection-log";
import {
  OrderRejectionAnalytics,
  type OrderRejectionData,
} from "../order-rejection-analytics";
import {
  CircuitBreakerStatus,
  type CircuitBreakerSymbol,
} from "../circuit-breaker-status";
import {
  ExecutionQualityPanel,
  type ExecutionQualityData,
} from "../execution-quality";
import {
  TwrrToggle,
  type ReturnModeData,
} from "../twrr-toggle";
import {
  WinRateHeatmap,
  type WinRateHeatmapRow,
} from "../win-rate-heatmap";
import {
  PnlAttributionDrilldown,
  type PnlAttributionData,
} from "../pnl-attribution-drilldown";

// ─────────────────────────────────────────────────────────
// E6: Trade Explanation Card
// ─────────────────────────────────────────────────────────

const mockTrade: TradeExplanation = {
  symbol: "RELIANCE",
  side: "BUY",
  qty: 5,
  price: 2850,
  confidence: 0.78,
  supporting: ["Momentum", "RSI<30", "Volume 2.3x"],
  contradicting: ["VIX elevated"],
  sizeRationale: "5 shares (0.5% of portfolio)",
  riskGates: 11,
  model: "XGBoost v3",
};

describe("TradeExplanationCard", () => {
  it("should render without crash", () => {
    render(<TradeExplanationCard trade={mockTrade} />);
    expect(screen.getByTestId("trade-explanation-card")).toBeInTheDocument();
  });

  it("should show symbol, side, and quantity", () => {
    render(<TradeExplanationCard trade={mockTrade} />);
    expect(screen.getByText("BUY")).toBeInTheDocument();
    expect(screen.getByText(/5 RELIANCE/)).toBeInTheDocument();
  });

  it("should show supporting and contradicting factors", () => {
    render(<TradeExplanationCard trade={mockTrade} />);
    expect(screen.getByText("+Momentum")).toBeInTheDocument();
    expect(screen.getByText("-VIX elevated")).toBeInTheDocument();
  });

  it("should show model name", () => {
    render(<TradeExplanationCard trade={mockTrade} />);
    expect(screen.getByText("XGBoost v3")).toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E7: Signal Rejection Log
// ─────────────────────────────────────────────────────────

const mockRejections: SignalRejection[] = [
  {
    symbol: "TCS",
    direction: "BUY",
    confidence: 0.65,
    reason: "Kill switch active",
    timestamp: Date.now(),
    historicalWinRate: 58,
  },
  {
    symbol: "INFY",
    direction: "SELL",
    confidence: 0.42,
    reason: "Below confidence threshold",
    timestamp: Date.now() - 60_000,
  },
];

describe("SignalRejectionLog", () => {
  it("should render without crash", () => {
    render(<SignalRejectionLog rejections={mockRejections} />);
    expect(screen.getByTestId("signal-rejection-log")).toBeInTheDocument();
  });

  it("should show rejection count", () => {
    render(<SignalRejectionLog rejections={mockRejections} />);
    expect(screen.getByText("2 signals rejected today")).toBeInTheDocument();
  });

  it("should show rejected symbol and reason", () => {
    render(<SignalRejectionLog rejections={mockRejections} />);
    expect(screen.getByText("TCS")).toBeInTheDocument();
    expect(screen.getByText("Kill switch active")).toBeInTheDocument();
  });

  it("should show empty state when no rejections", () => {
    render(<SignalRejectionLog rejections={[]} />);
    expect(screen.getByText("No rejected signals")).toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E9: Order Rejection Analytics
// ─────────────────────────────────────────────────────────

const mockRejectionData: OrderRejectionData = {
  reasons: [
    { reason: "Insufficient margin", count: 12 },
    { reason: "Circuit limit", count: 5 },
    { reason: "Kill switch", count: 3 },
  ],
  hourly: [
    { hour: "09", count: 4 },
    { hour: "10", count: 6 },
    { hour: "11", count: 3 },
  ],
  rejectionRate: 3.5,
};

describe("OrderRejectionAnalytics", () => {
  it("should render without crash", () => {
    render(<OrderRejectionAnalytics data={mockRejectionData} />);
    expect(screen.getByTestId("order-rejection-analytics")).toBeInTheDocument();
  });

  it("should show rejection rate badge", () => {
    render(<OrderRejectionAnalytics data={mockRejectionData} />);
    expect(screen.getByText("3.5% Moderate")).toBeInTheDocument();
  });

  it("should show total rejection count", () => {
    render(<OrderRejectionAnalytics data={mockRejectionData} />);
    expect(screen.getByText("20 total")).toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E17: Circuit Breaker Status
// ─────────────────────────────────────────────────────────

const mockCircuitSymbols: CircuitBreakerSymbol[] = [
  {
    symbol: "RELIANCE",
    upperCircuit: 3000,
    lowerCircuit: 2500,
    ltp: 2850,
    distancePct: 5.3,
  },
  {
    symbol: "TCS",
    upperCircuit: 4000,
    lowerCircuit: 3500,
    ltp: 3520,
    distancePct: 0.6,
  },
  {
    symbol: "INFY",
    upperCircuit: 2000,
    lowerCircuit: 1600,
    ltp: 1750,
    distancePct: 3.1,
  },
];

describe("CircuitBreakerStatus", () => {
  it("should render without crash", () => {
    render(<CircuitBreakerStatus symbols={mockCircuitSymbols} />);
    expect(screen.getByTestId("circuit-breaker-status")).toBeInTheDocument();
  });

  it("should show danger count badge", () => {
    render(<CircuitBreakerStatus symbols={mockCircuitSymbols} />);
    // TCS has distancePct=0.6 → Danger
    expect(screen.getByText("1 Danger")).toBeInTheDocument();
  });

  it("should show symbol names and status badges", () => {
    render(<CircuitBreakerStatus symbols={mockCircuitSymbols} />);
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
    expect(screen.getByText("TCS")).toBeInTheDocument();
    expect(screen.getByText("Danger")).toBeInTheDocument();
    expect(screen.getByText("Safe")).toBeInTheDocument();
  });

  it("should show All Safe when no warnings", () => {
    const safeSymbols = [{ ...mockCircuitSymbols[0], distancePct: 10 }];
    render(<CircuitBreakerStatus symbols={safeSymbols} />);
    expect(screen.getByText("All Safe")).toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E4: Execution Quality Panel
// ─────────────────────────────────────────────────────────

const mockExecData: ExecutionQualityData = {
  marketImpact: 1.5,
  timing: 0.8,
  venue: 0.3,
  total: 2.6,
  fillQualityTrend: [
    { date: "Mon", score: 0.92 },
    { date: "Tue", score: 0.88 },
    { date: "Wed", score: 0.95 },
  ],
};

describe("ExecutionQualityPanel", () => {
  it("should render without crash", () => {
    render(<ExecutionQualityPanel data={mockExecData} />);
    expect(screen.getByTestId("execution-quality-panel")).toBeInTheDocument();
  });

  it("should show total slippage in bps", () => {
    render(<ExecutionQualityPanel data={mockExecData} />);
    expect(screen.getByText("2.60 bps")).toBeInTheDocument();
  });

  it("should show avg fill quality badge", () => {
    render(<ExecutionQualityPanel data={mockExecData} />);
    expect(screen.getByText("Avg fill: 92%")).toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E5: TWRR Toggle
// ─────────────────────────────────────────────────────────

const mockReturnData: Record<"simple" | "twrr" | "mwrr", ReturnModeData> = {
  simple: {
    value: 0.12,
    annualized: 0.15,
    periods: 90,
    label: "Simple return: P&L divided by initial capital.",
  },
  twrr: {
    value: 0.11,
    annualized: 0.14,
    periods: 90,
    label: "Time-weighted: eliminates cash flow impact.",
  },
  mwrr: {
    value: 0.13,
    annualized: 0.16,
    periods: 90,
    label: "Money-weighted: IRR-based, reflects timing of flows.",
  },
};

describe("TwrrToggle", () => {
  it("should render without crash", () => {
    const onChange = vi.fn();
    render(
      <TwrrToggle mode="simple" onModeChange={onChange} data={mockReturnData} />,
    );
    expect(screen.getByTestId("twrr-toggle")).toBeInTheDocument();
  });

  it("should show all three tab triggers", () => {
    const onChange = vi.fn();
    render(
      <TwrrToggle mode="simple" onModeChange={onChange} data={mockReturnData} />,
    );
    expect(screen.getByText("Simple")).toBeInTheDocument();
    expect(screen.getByText("TWRR")).toBeInTheDocument();
    expect(screen.getByText("MWRR")).toBeInTheDocument();
  });

  it("should show selected mode data", () => {
    const onChange = vi.fn();
    render(
      <TwrrToggle mode="simple" onModeChange={onChange} data={mockReturnData} />,
    );
    // Simple mode: 12.00%
    expect(screen.getByText("+12.00%")).toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E11: Win Rate Heatmap
// ─────────────────────────────────────────────────────────

const mockHeatmapData: WinRateHeatmapRow[] = [
  {
    strategy: "EMA Crossover",
    hours: [
      { hour: "09", winRate: 65 },
      { hour: "10", winRate: 52 },
      { hour: "11", winRate: 38 },
    ],
  },
  {
    strategy: "RSI Mean Reversion",
    hours: [
      { hour: "09", winRate: 45 },
      { hour: "10", winRate: 70 },
      { hour: "11", winRate: 60 },
    ],
  },
];

describe("WinRateHeatmap", () => {
  it("should render without crash", () => {
    render(<WinRateHeatmap data={mockHeatmapData} />);
    expect(screen.getByTestId("win-rate-heatmap")).toBeInTheDocument();
  });

  it("should show strategy names", () => {
    render(<WinRateHeatmap data={mockHeatmapData} />);
    expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
    expect(screen.getByText("RSI Mean Reversion")).toBeInTheDocument();
  });

  it("should show hour headers", () => {
    render(<WinRateHeatmap data={mockHeatmapData} />);
    expect(screen.getByText("09")).toBeInTheDocument();
    expect(screen.getByText("10")).toBeInTheDocument();
    expect(screen.getByText("11")).toBeInTheDocument();
  });

  it("should show empty state when no data", () => {
    render(<WinRateHeatmap data={[]} />);
    expect(screen.getByText("No win rate data available")).toBeInTheDocument();
  });
});

// ─────────────────────────────────────────────────────────
// E13: PnL Attribution Drilldown
// ─────────────────────────────────────────────────────────

const mockAttributionData: PnlAttributionData = {
  total: 15000,
  byStrategy: [
    { name: "EMA Crossover", pnl: 12000 },
    { name: "RSI Mean Rev", pnl: 5000 },
    { name: "Gap and Go", pnl: -2000 },
  ],
  bySymbol: [
    { symbol: "RELIANCE", pnl: 8000 },
    { symbol: "TCS", pnl: 4000 },
    { symbol: "INFY", pnl: 3000 },
  ],
};

describe("PnlAttributionDrilldown", () => {
  it("should render without crash", () => {
    render(<PnlAttributionDrilldown data={mockAttributionData} />);
    expect(screen.getByTestId("pnl-attribution-drilldown")).toBeInTheDocument();
  });

  it("should show total P&L", () => {
    render(<PnlAttributionDrilldown data={mockAttributionData} />);
    // formatINR(15000) produces ₹15,000
    expect(screen.getByText(/15,000/)).toBeInTheDocument();
  });

  it("should show drill level headers", () => {
    render(<PnlAttributionDrilldown data={mockAttributionData} />);
    expect(screen.getByText("By Strategy")).toBeInTheDocument();
    expect(screen.getByText("By Symbol")).toBeInTheDocument();
  });
});
