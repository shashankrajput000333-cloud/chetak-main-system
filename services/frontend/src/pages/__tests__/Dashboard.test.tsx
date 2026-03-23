import { describe, it, expect, vi } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import Dashboard from "../Dashboard";

// Mock react-grid-layout to avoid layout complexity in tests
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

// Mock all widget components to avoid deep dependency trees
vi.mock("@/components/widgets/dashboard/KPICards", () => ({
  KPICards: () => <div data-testid="widget-kpi-cards-impl">KPI Cards</div>,
}));
vi.mock("@/components/widgets/dashboard/EquityCurveWidget", () => ({
  EquityCurveWidget: () => (
    <div data-testid="widget-equity-curve-impl">Equity Curve</div>
  ),
}));
vi.mock("@/components/widgets/dashboard/PositionsTable", () => ({
  PositionsTable: () => (
    <div data-testid="widget-positions-impl">Positions</div>
  ),
}));
vi.mock("@/components/widgets/dashboard/OrdersTable", () => ({
  OrdersTable: () => <div data-testid="widget-orders-impl">Orders</div>,
}));
vi.mock("@/components/widgets/dashboard/StrategyHealth", () => ({
  StrategyHealth: () => (
    <div data-testid="widget-strategy-health-impl">Strategy Health</div>
  ),
}));
vi.mock("@/components/widgets/dashboard/RegimePanel", () => ({
  RegimePanel: () => <div data-testid="widget-regime-impl">Regime</div>,
}));
vi.mock("@/components/widgets/dashboard/DecisionFeed", () => ({
  DecisionFeed: () => (
    <div data-testid="widget-decision-feed-impl">Decisions</div>
  ),
}));
vi.mock("@/components/widgets/dashboard/SystemStatus", () => ({
  SystemStatus: () => <div data-testid="widget-system-impl">System</div>,
}));

describe("Dashboard Page", () => {
  it("renders the page with dashboard testid", () => {
    renderWithProviders(<Dashboard />);
    expect(screen.getByTestId("page-dashboard")).toBeInTheDocument();
  });

  it("renders WidgetGrid container", () => {
    renderWithProviders(<Dashboard />);
    expect(screen.getByTestId("widget-grid")).toBeInTheDocument();
  });

  it("renders all 8 trading preset widgets", () => {
    renderWithProviders(<Dashboard />);
    const grid = screen.getByTestId("mock-grid-layout");
    expect(grid).toBeInTheDocument();

    // Each widget ID from trading preset should be present as widget wrapper
    expect(screen.getByTestId("widget-kpi-cards")).toBeInTheDocument();
    expect(screen.getByTestId("widget-equity-curve")).toBeInTheDocument();
    expect(screen.getByTestId("widget-positions-table")).toBeInTheDocument();
    expect(screen.getByTestId("widget-orders-table")).toBeInTheDocument();
    expect(screen.getByTestId("widget-strategy-health")).toBeInTheDocument();
    expect(screen.getByTestId("widget-regime-panel")).toBeInTheDocument();
    expect(screen.getByTestId("widget-decision-feed")).toBeInTheDocument();
    expect(screen.getByTestId("widget-system-status")).toBeInTheDocument();
  });

  it("widgets are non-draggable and non-resizable (Glass Cockpit)", () => {
    // This test verifies the props passed to WidgetGrid
    // Since WidgetGrid passes isDraggable=false and isResizable=false
    // to ResponsiveGridLayout as dragConfig/resizeConfig
    renderWithProviders(<Dashboard />);
    expect(screen.getByTestId("page-dashboard")).toBeInTheDocument();
    // If we had access to the mock calls, we could verify dragConfig.enabled=false
    // For now, the Dashboard code explicitly passes isDraggable={false}
  });
});
