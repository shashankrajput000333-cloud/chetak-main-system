import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { StrategyHealth } from "../StrategyHealth";

vi.mock("@/hooks/queries/useStrategies", () => ({
  useStrategies: vi.fn(),
}));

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

import { useStrategies } from "@/hooks/queries/useStrategies";
const mockHook = vi.mocked(useStrategies);

const mockStrategies = [
  {
    id: "ema_crossover",
    name: "EMA Crossover",
    type: "ema_crossover",
    is_active: true,
    status: "active",
    today_pnl: 500,
    pnl_history: [100, 200, 300, 400, 500],
  },
  {
    id: "fibonacci_retracement",
    name: "Fibonacci Retracement",
    type: "fibonacci_retracement",
    is_active: true,
    status: "active",
    today_pnl: -200,
    pnl_history: [100, 50, -50, -150, -200],
  },
  {
    id: "rsi_divergence",
    name: "RSI Divergence",
    type: "rsi_divergence",
    is_active: false,
    status: "disabled",
    today_pnl: 0,
    pnl_history: [],
  },
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("StrategyHealth", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<StrategyHealth />);
    expect(screen.getByTestId("strategy-health-loading")).toBeInTheDocument();
  });

  it("renders active strategies only", () => {
    mockHook.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<StrategyHealth />);
    expect(screen.getByTestId("strategy-health")).toBeInTheDocument();
    expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
    expect(screen.getByText("Fibonacci Retracement")).toBeInTheDocument();
    // Disabled strategy should NOT appear
    expect(screen.queryByText("RSI Divergence")).not.toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<StrategyHealth />);
    expect(screen.getByTestId("strategy-health-error")).toBeInTheDocument();
  });

  it("renders empty state when no active strategies", () => {
    mockHook.mockReturnValue({
      data: [mockStrategies[2]], // only disabled strategy
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<StrategyHealth />);
    expect(screen.getByTestId("strategy-health-empty")).toBeInTheDocument();
    expect(screen.getByText("No active strategies")).toBeInTheDocument();
  });

  it("sorts strategies by P&L descending", () => {
    mockHook.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<StrategyHealth />);
    // EMA Crossover (500) should appear before Fibonacci (-200)
    const cards = screen.getAllByTestId(/strategy-card/);
    expect(cards.length).toBe(2);
    expect(cards[0]).toHaveAttribute(
      "data-testid",
      "strategy-card-ema_crossover",
    );
  });

  it("handles nested strategies response format", () => {
    mockHook.mockReturnValue({
      data: { strategies: mockStrategies },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<StrategyHealth />);
    expect(screen.getByTestId("strategy-health")).toBeInTheDocument();
  });
});
