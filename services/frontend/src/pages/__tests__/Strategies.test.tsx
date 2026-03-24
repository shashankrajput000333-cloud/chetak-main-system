import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent, waitFor, userEvent } from "@/test/test-utils";
import Strategies from "../Strategies";

// Mock query hooks
vi.mock("@/hooks/queries/useStrategies", () => ({
  useStrategies: vi.fn(),
}));

// Mock recharts (avoids ResizeObserver issues in tests)
vi.mock("recharts", () => ({
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-line-chart">{children}</div>
  ),
  Line: () => null,
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-responsive-container">{children}</div>
  ),
  RadarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-radar-chart">{children}</div>
  ),
  PolarGrid: () => null,
  PolarAngleAxis: () => null,
  PolarRadiusAxis: () => null,
  Radar: () => null,
  FunnelChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-funnel-chart">{children}</div>
  ),
  Funnel: () => null,
  Cell: () => null,
  LabelList: () => null,
  Legend: () => null,
  Tooltip: () => null,
  ScatterChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-scatter-chart">{children}</div>
  ),
  Scatter: () => null,
  XAxis: () => null,
  YAxis: () => null,
  ZAxis: () => null,
  CartesianGrid: () => null,
  ReferenceLine: () => null,
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-area-chart">{children}</div>
  ),
  Area: () => null,
}));

// Mock useNavigate
const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

import { useStrategies } from "@/hooks/queries/useStrategies";
const mockUseStrategies = vi.mocked(useStrategies);

const mockStrategies = [
  {
    id: "ema_crossover",
    name: "EMA Crossover",
    type: "ema_crossover",
    is_active: true,
    status: "active",
    today_pnl: 1500,
    sharpe_ratio: 1.45,
    win_rate: 62.5,
    total_trades: 48,
    pnl_history: [100, 200, 400, 800, 1500],
  },
  {
    id: "bollinger_squeeze",
    name: "Bollinger Squeeze",
    type: "bollinger_squeeze",
    is_active: true,
    status: "active",
    today_pnl: -300,
    sharpe_ratio: 0.82,
    win_rate: 55.0,
    total_trades: 32,
    pnl_history: [0, -100, -200, -250, -300],
  },
  {
    id: "ml_signal",
    name: "ML Signal",
    type: "ml_signal",
    is_active: false,
    status: "disabled",
    today_pnl: 0,
    sharpe_ratio: -0.1,
    win_rate: 45.0,
    total_trades: 5,
  },
  {
    id: "iron_condor",
    name: "Iron Condor",
    type: "iron_condor",
    is_active: true,
    status: "degraded",
    today_pnl: 200,
    sharpe_ratio: 1.1,
    win_rate: 70.0,
    total_trades: 15,
  },
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("Strategies Page", () => {
  it("renders loading state", () => {
    mockUseStrategies.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);
    expect(screen.getByTestId("page-strategies-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockUseStrategies.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);
    expect(screen.getByTestId("page-strategies-error")).toBeInTheDocument();
    expect(screen.getByText("Failed to load strategies")).toBeInTheDocument();
  });

  it("renders card grid view by default", () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);
    expect(screen.getByTestId("page-strategies")).toBeInTheDocument();
    expect(screen.getByTestId("strategy-grid")).toBeInTheDocument();
    expect(screen.getAllByText("EMA Crossover").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Bollinger Squeeze").length).toBeGreaterThan(0);
    expect(screen.getAllByText("ML Signal").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Iron Condor").length).toBeGreaterThan(0);
  });

  it("shows strategy count in header", () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);
    expect(screen.getByText("4 of 4 autonomous strategies")).toBeInTheDocument();
  });

  it("filters by status", () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);

    // Click "Active" filter
    fireEvent.click(screen.getByTestId("filter-status-active"));

    // Only active strategies should show
    expect(screen.getAllByText("EMA Crossover").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Bollinger Squeeze").length).toBeGreaterThan(0);
    expect(screen.queryByText("ML Signal")).not.toBeInTheDocument();
  });

  it("filters by search", () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);

    const searchInput = screen.getByTestId("strategy-search");
    fireEvent.change(searchInput, { target: { value: "ema" } });

    expect(screen.getAllByText("EMA Crossover").length).toBeGreaterThan(0);
    expect(screen.queryByText("Bollinger Squeeze")).not.toBeInTheDocument();
    expect(screen.queryByText("Iron Condor")).not.toBeInTheDocument();
  });

  it("switches to table view", async () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    const user = userEvent.setup();
    renderWithProviders(<Strategies />);

    await user.click(screen.getByTestId("view-table"));
    await waitFor(() => {
      expect(screen.getByTestId("strategy-table")).toBeInTheDocument();
    });
  });

  it("switches to performance view", async () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    const user = userEvent.setup();
    renderWithProviders(<Strategies />);

    await user.click(screen.getByTestId("view-performance"));
    await waitFor(() => {
      expect(screen.getByTestId("strategy-performance")).toBeInTheDocument();
    });
  });

  it("handles nested strategies response format", () => {
    mockUseStrategies.mockReturnValue({
      data: { strategies: mockStrategies },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);
    expect(screen.getByTestId("page-strategies")).toBeInTheDocument();
    expect(screen.getAllByText("EMA Crossover").length).toBeGreaterThan(0);
  });

  it("shows empty state when no strategies match filters", () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);

    const searchInput = screen.getByTestId("strategy-search");
    fireEvent.change(searchInput, { target: { value: "nonexistent_strategy_xyz" } });

    expect(screen.getByText("No strategies match")).toBeInTheDocument();
    expect(screen.getByText("Try adjusting your search or filter criteria")).toBeInTheDocument();
  });

  it("renders category badges correctly", () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    renderWithProviders(<Strategies />);
    // EMA Crossover is momentum, Bollinger is mean-reversion, ML Signal is ml, Iron Condor is options
    expect(screen.getAllByText("Momentum").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Mean Reversion").length).toBeGreaterThan(0);
    expect(screen.getAllByText("ML").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Options").length).toBeGreaterThan(0);
  });

  it("performance view sorts by Sharpe descending", async () => {
    mockUseStrategies.mockReturnValue({
      data: mockStrategies,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useStrategies>);

    const user = userEvent.setup();
    renderWithProviders(<Strategies />);
    await user.click(screen.getByTestId("view-performance"));

    await waitFor(() => {
      expect(screen.getByTestId("strategy-performance")).toBeInTheDocument();
    });

    const rows = screen.getAllByTestId(/perf-row/);
    // EMA Crossover (1.45) > Iron Condor (1.1) > Bollinger (0.82) > ML Signal (-0.1)
    expect(rows[0]).toHaveAttribute("data-testid", "perf-row-ema_crossover");
    expect(rows[1]).toHaveAttribute("data-testid", "perf-row-iron_condor");
    expect(rows[2]).toHaveAttribute("data-testid", "perf-row-bollinger_squeeze");
    expect(rows[3]).toHaveAttribute("data-testid", "perf-row-ml_signal");
  });
});
