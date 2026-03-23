import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import Analytics from "../Analytics";

// Mock react-grid-layout
vi.mock("react-grid-layout", () => ({
  ResponsiveGridLayout: ({
    children,
  }: {
    children: React.ReactNode;
  }) => <div data-testid="mock-grid-layout">{children}</div>,
  useContainerWidth: () => ({
    width: 1200,
    containerRef: { current: null },
    mounted: true,
  }),
}));

// Mock all 9 analytics widget components
vi.mock("@/components/widgets/analytics/CumulativeReturnsWidget", () => ({
  CumulativeReturnsWidget: () => (
    <div data-testid="widget-cumulative-returns-impl">Cumulative Returns</div>
  ),
}));
vi.mock("@/components/widgets/analytics/DrawdownWidget", () => ({
  DrawdownWidget: () => (
    <div data-testid="widget-drawdown-impl">Drawdown</div>
  ),
}));
vi.mock("@/components/widgets/analytics/QQPlotWidget", () => ({
  QQPlotWidget: () => (
    <div data-testid="widget-qq-plot-impl">QQ Plot</div>
  ),
}));
vi.mock("@/components/widgets/analytics/ReturnViolinWidget", () => ({
  ReturnViolinWidget: () => (
    <div data-testid="widget-return-violin-impl">Return Violin</div>
  ),
}));
vi.mock("@/components/widgets/analytics/YearlyReturnsWidget", () => ({
  YearlyReturnsWidget: () => (
    <div data-testid="widget-yearly-returns-impl">Yearly Returns</div>
  ),
}));
vi.mock("@/components/widgets/analytics/PnLWaterfallWidget", () => ({
  PnLWaterfallWidget: () => (
    <div data-testid="widget-pnl-waterfall-impl">P&L Waterfall</div>
  ),
}));
vi.mock("@/components/widgets/analytics/FactorAttributionWidget", () => ({
  FactorAttributionWidget: () => (
    <div data-testid="widget-factor-attribution-impl">Factor Attribution</div>
  ),
}));
vi.mock("@/components/widgets/analytics/CapitalSankeyWidget", () => ({
  CapitalSankeyWidget: () => (
    <div data-testid="widget-capital-sankey-impl">Capital Sankey</div>
  ),
}));
vi.mock("@/components/widgets/analytics/CalendarHeatmapWidget", () => ({
  CalendarHeatmapWidget: () => (
    <div data-testid="widget-calendar-heatmap-impl">Calendar Heatmap</div>
  ),
}));

// Mock useStrategies hook
vi.mock("@/hooks/queries/useStrategies", () => ({
  useStrategies: vi.fn(() => ({
    data: [
      { id: "ema_crossover", name: "EMA Crossover" },
      { id: "mean_reversion", name: "Mean Reversion" },
    ],
    isLoading: false,
    error: null,
  })),
}));

// Mock analytics store
const mockSetSelectedStrategyId = vi.fn();
let mockSelectedStrategyId: string | undefined = undefined;

vi.mock("@/components/widgets/analytics/useAnalyticsStore", () => ({
  useAnalyticsStore: (selector: (s: { selectedStrategyId: string | undefined; setSelectedStrategyId: (id: string | undefined) => void }) => unknown) =>
    selector({
      selectedStrategyId: mockSelectedStrategyId,
      setSelectedStrategyId: mockSetSelectedStrategyId,
    }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  mockSelectedStrategyId = undefined;
});

describe("Analytics Page", () => {
  it("renders the page with analytics testid", () => {
    renderWithProviders(<Analytics />);
    expect(screen.getByTestId("page-analytics")).toBeInTheDocument();
  });

  it("renders strategy selector dropdown", () => {
    renderWithProviders(<Analytics />);
    const select = screen.getByTestId("strategy-selector");
    expect(select).toBeInTheDocument();
    expect(select).toHaveValue("");
  });

  it("renders strategy options from useStrategies", () => {
    renderWithProviders(<Analytics />);
    const select = screen.getByTestId("strategy-selector");
    const options = select.querySelectorAll("option");
    // "All Strategies" + 2 strategy options = 3
    expect(options).toHaveLength(3);
    expect(options[1]).toHaveTextContent("EMA Crossover");
    expect(options[2]).toHaveTextContent("Mean Reversion");
  });

  it("calls setSelectedStrategyId when strategy is selected", () => {
    renderWithProviders(<Analytics />);
    const select = screen.getByTestId("strategy-selector");
    fireEvent.change(select, { target: { value: "ema_crossover" } });
    expect(mockSetSelectedStrategyId).toHaveBeenCalledWith("ema_crossover");
  });

  it("calls setSelectedStrategyId with undefined for 'All Strategies'", () => {
    mockSelectedStrategyId = "ema_crossover";
    renderWithProviders(<Analytics />);
    const select = screen.getByTestId("strategy-selector");
    fireEvent.change(select, { target: { value: "" } });
    expect(mockSetSelectedStrategyId).toHaveBeenCalledWith(undefined);
  });

  it("renders WidgetGrid container", () => {
    renderWithProviders(<Analytics />);
    expect(screen.getByTestId("widget-grid")).toBeInTheDocument();
  });

  it("renders all 9 analytics widgets", () => {
    renderWithProviders(<Analytics />);
    const grid = screen.getByTestId("mock-grid-layout");
    expect(grid).toBeInTheDocument();

    expect(screen.getByTestId("widget-cumulative-returns")).toBeInTheDocument();
    expect(screen.getByTestId("widget-drawdown")).toBeInTheDocument();
    expect(screen.getByTestId("widget-qq-plot")).toBeInTheDocument();
    expect(screen.getByTestId("widget-return-violin")).toBeInTheDocument();
    expect(screen.getByTestId("widget-yearly-bars")).toBeInTheDocument();
    expect(screen.getByTestId("widget-pnl-waterfall")).toBeInTheDocument();
    expect(screen.getByTestId("widget-factor-attribution")).toBeInTheDocument();
    expect(screen.getByTestId("widget-capital-sankey")).toBeInTheDocument();
    expect(screen.getByTestId("widget-calendar-heatmap")).toBeInTheDocument();
  });

  it("shows filtering label when strategy is selected", () => {
    mockSelectedStrategyId = "ema_crossover";
    renderWithProviders(<Analytics />);
    expect(screen.getByText("Filtering: EMA Crossover")).toBeInTheDocument();
  });
});
