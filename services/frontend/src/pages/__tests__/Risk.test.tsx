import { describe, it, expect, vi } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import Risk from "../Risk";

// Mock react-grid-layout
vi.mock("react-grid-layout", () => ({
  ResponsiveGridLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-grid">{children}</div>
  ),
  useContainerWidth: () => ({
    width: 1200,
    containerRef: { current: null },
    mounted: true,
  }),
}));

// Mock all lazy-loaded risk widget components
vi.mock("@/components/widgets/risk/VaRGauge", () => ({
  VaRGauge: () => <div data-testid="widget-var-gauge-content">VaR Gauge</div>,
}));
vi.mock("@/components/widgets/risk/CorrelationHeatmap", () => ({
  CorrelationHeatmap: () => <div data-testid="widget-correlation-content">Correlation</div>,
}));
vi.mock("@/components/widgets/risk/ExposureTreemap", () => ({
  ExposureTreemap: () => <div data-testid="widget-exposure-content">Exposure</div>,
}));
vi.mock("@/components/widgets/risk/DailyLossProgress", () => ({
  DailyLossProgress: () => <div data-testid="widget-loss-content">Loss</div>,
}));
vi.mock("@/components/widgets/risk/OTRMonitor", () => ({
  OTRMonitor: () => <div data-testid="widget-otr-content">OTR</div>,
}));
vi.mock("@/components/widgets/risk/MarginUsage", () => ({
  MarginUsage: () => <div data-testid="widget-margin-content">Margin</div>,
}));
vi.mock("@/components/widgets/risk/RiskSunburst", () => ({
  RiskSunburst: () => <div data-testid="widget-sunburst-content">Sunburst</div>,
}));
vi.mock("@/components/widgets/risk/KillSwitchPanel", () => ({
  KillSwitchPanel: () => <div data-testid="widget-ks-content">Kill Switch</div>,
}));
vi.mock("@/components/widgets/risk/AdaptiveRiskState", () => ({
  AdaptiveRiskState: () => <div data-testid="widget-ars-content">Risk State</div>,
}));

describe("Risk Page", () => {
  it("renders the page with data-testid", () => {
    renderWithProviders(<Risk />);
    expect(screen.getByTestId("page-risk")).toBeInTheDocument();
  });

  it("renders the widget grid", () => {
    renderWithProviders(<Risk />);
    expect(screen.getByTestId("widget-grid")).toBeInTheDocument();
  });

  it("includes all 9 risk widget slots in the grid", () => {
    renderWithProviders(<Risk />);
    // Check for widget wrapper divs
    expect(screen.getByTestId("widget-var-gauge")).toBeInTheDocument();
    expect(screen.getByTestId("widget-correlation-heatmap")).toBeInTheDocument();
    expect(screen.getByTestId("widget-exposure-treemap")).toBeInTheDocument();
    expect(screen.getByTestId("widget-daily-loss-progress")).toBeInTheDocument();
    expect(screen.getByTestId("widget-otr-monitor")).toBeInTheDocument();
    expect(screen.getByTestId("widget-margin-usage")).toBeInTheDocument();
    expect(screen.getByTestId("widget-risk-sunburst")).toBeInTheDocument();
    expect(screen.getByTestId("widget-kill-switch-panel")).toBeInTheDocument();
    expect(screen.getByTestId("widget-adaptive-risk-state")).toBeInTheDocument();
  });
});
