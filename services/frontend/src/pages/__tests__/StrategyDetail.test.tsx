import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent, waitFor, userEvent } from "@/test/test-utils";
import StrategyDetail from "../StrategyDetail";

// Mock query hooks
vi.mock("@/hooks/queries/useStrategies", () => ({
  useStrategy: vi.fn(),
  useStrategyMetrics: vi.fn(),
}));

vi.mock("@/hooks/queries/useJournal", () => ({
  useJournalEntries: vi.fn(),
}));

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

// Mock recharts
vi.mock("recharts", () => ({
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-line-chart">{children}</div>
  ),
  Line: () => null,
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-responsive-container">{children}</div>
  ),
  ComposedChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-composed-chart">{children}</div>
  ),
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-area-chart">{children}</div>
  ),
  Area: () => null,
  ReferenceArea: () => null,
  ReferenceLine: () => null,
  XAxis: () => null,
  YAxis: () => null,
  CartesianGrid: () => null,
  Tooltip: () => null,
  Legend: () => null,
  ScatterChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-scatter-chart">{children}</div>
  ),
  Scatter: () => null,
  ZAxis: () => null,
}));

// Mock lightweight-charts
vi.mock("lightweight-charts", () => ({
  createChart: vi.fn(() => ({
    addSeries: vi.fn(() => ({
      setData: vi.fn(),
      priceScale: vi.fn(() => ({ applyOptions: vi.fn() })),
    })),
    timeScale: vi.fn(() => ({ fitContent: vi.fn() })),
    applyOptions: vi.fn(),
    remove: vi.fn(),
  })),
  CandlestickSeries: "CandlestickSeries",
  HistogramSeries: "HistogramSeries",
}));

// Mock useParams and useNavigate
const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useParams: () => ({ id: "ema_crossover" }),
    useNavigate: () => mockNavigate,
  };
});

// Mock axios
vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: [] }),
    post: vi.fn().mockResolvedValue({ data: {} }),
  },
}));

import { useStrategy, useStrategyMetrics } from "@/hooks/queries/useStrategies";
import { useJournalEntries } from "@/hooks/queries/useJournal";

const mockUseStrategy = vi.mocked(useStrategy);
const mockUseStrategyMetrics = vi.mocked(useStrategyMetrics);
const mockUseJournalEntries = vi.mocked(useJournalEntries);

const mockStrategy = {
  id: "ema_crossover",
  name: "EMA Crossover",
  type: "ema_crossover",
  is_active: true,
  status: "active",
  today_pnl: 1500,
  sharpe_ratio: 1.45,
  win_rate: 62.5,
  total_trades: 48,
  symbols: ["NSE:RELIANCE"],
};

const mockMetrics = {
  sharpe_ratio: 1.45,
  sortino_ratio: 1.8,
  win_rate: 62.5,
  total_trades: 48,
  max_drawdown: -8.5,
  profit_factor: 1.65,
};

beforeEach(() => {
  vi.clearAllMocks();
  mockUseJournalEntries.mockReturnValue({
    data: [],
    isLoading: false,
    error: null,
  } as ReturnType<typeof useJournalEntries>);
});

describe("StrategyDetail Page", () => {
  it("renders loading state", () => {
    mockUseStrategy.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    renderWithProviders(<StrategyDetail />);
    expect(screen.getByTestId("page-strategy-detail-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockUseStrategy.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("Not found"),
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    renderWithProviders(<StrategyDetail />);
    expect(screen.getByTestId("page-strategy-detail-error")).toBeInTheDocument();
    expect(screen.getByText("Failed to load strategy")).toBeInTheDocument();
  });

  it("renders strategy header with name, badge, and P&L", () => {
    mockUseStrategy.mockReturnValue({
      data: mockStrategy,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    renderWithProviders(<StrategyDetail />);
    expect(screen.getByTestId("page-strategy-detail")).toBeInTheDocument();
    expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
    expect(screen.getByText("Momentum")).toBeInTheDocument();
  });

  it("renders KPI cards with metrics", () => {
    mockUseStrategy.mockReturnValue({
      data: mockStrategy,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    renderWithProviders(<StrategyDetail />);
    expect(screen.getByText("Sharpe Ratio")).toBeInTheDocument();
    expect(screen.getByText("1.45")).toBeInTheDocument();
    expect(screen.getByText("Win Rate")).toBeInTheDocument();
    expect(screen.getByText("Total Trades")).toBeInTheDocument();
    expect(screen.getByText("48")).toBeInTheDocument();
  });

  it("renders overview tab with candlestick chart", () => {
    mockUseStrategy.mockReturnValue({
      data: mockStrategy,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    renderWithProviders(<StrategyDetail />);
    expect(screen.getByText("NSE:RELIANCE Price Chart")).toBeInTheDocument();
    expect(screen.getByTestId("candlestick-widget")).toBeInTheDocument();
  });

  it("switches to performance tab", async () => {
    mockUseStrategy.mockReturnValue({
      data: mockStrategy,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    const user = userEvent.setup();
    renderWithProviders(<StrategyDetail />);
    await user.click(screen.getByTestId("tab-performance"));
    await waitFor(() => {
      expect(screen.getByText("Regime-Shaded Equity Curve")).toBeInTheDocument();
    });
    expect(screen.getByText("Monthly Returns Heatmap")).toBeInTheDocument();
    expect(screen.getByText("Rolling 20-Day Sharpe")).toBeInTheDocument();
    expect(screen.getByText("Drawdown")).toBeInTheDocument();
  });

  it("switches to trades tab", async () => {
    mockUseStrategy.mockReturnValue({
      data: mockStrategy,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    const user = userEvent.setup();
    renderWithProviders(<StrategyDetail />);
    await user.click(screen.getByTestId("tab-trades"));
    await waitFor(() => {
      expect(screen.getByText("Trade Distribution")).toBeInTheDocument();
    });
    expect(screen.getByText("Decision Audit Trail")).toBeInTheDocument();
  });

  it("switches to backtest tab (placeholder)", async () => {
    mockUseStrategy.mockReturnValue({
      data: mockStrategy,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    const user = userEvent.setup();
    renderWithProviders(<StrategyDetail />);
    await user.click(screen.getByTestId("tab-backtest"));
    await waitFor(() => {
      expect(screen.getByTestId("backtest-placeholder")).toBeInTheDocument();
    });
  });

  it("navigates back to strategies on back button", () => {
    mockUseStrategy.mockReturnValue({
      data: mockStrategy,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    renderWithProviders(<StrategyDetail />);
    fireEvent.click(screen.getByTestId("back-to-strategies"));
    expect(mockNavigate).toHaveBeenCalledWith("/strategies");
  });

  it("handles strategy without symbols gracefully", () => {
    mockUseStrategy.mockReturnValue({
      data: { ...mockStrategy, symbols: [] },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategy>);
    mockUseStrategyMetrics.mockReturnValue({
      data: mockMetrics,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategyMetrics>);

    renderWithProviders(<StrategyDetail />);
    expect(screen.getByText("No symbol configured for this strategy")).toBeInTheDocument();
  });
});
