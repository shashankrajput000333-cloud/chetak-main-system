import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ChartWrapper } from "../ChartWrapper";
import { EquityCurve } from "../EquityCurve";
import { GaugeChart } from "../GaugeChart";
import { HeatmapChart } from "../HeatmapChart";
import { SparklineChart } from "../SparklineChart";
import { RegimeShadedChart } from "../RegimeShadedChart";

// Mock recharts to avoid canvas rendering issues in jsdom
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="area-chart">{children}</div>
  ),
  Area: () => null,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: () => null,
  ComposedChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="composed-chart">{children}</div>
  ),
  PieChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="pie-chart">{children}</div>
  ),
  Pie: () => null,
  Cell: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  ReferenceArea: () => null,
}));

describe("ChartWrapper", () => {
  it("shows loading skeleton when isLoading", () => {
    render(
      <ChartWrapper isLoading testId="test">
        <div>chart</div>
      </ChartWrapper>,
    );
    expect(screen.getByTestId("test-loading")).toBeInTheDocument();
  });

  it("shows error message on error", () => {
    render(
      <ChartWrapper error={new Error("fail")} testId="test">
        <div>chart</div>
      </ChartWrapper>,
    );
    expect(screen.getByTestId("test-error")).toBeInTheDocument();
    expect(screen.getByText("Failed to load chart data")).toBeInTheDocument();
  });

  it("shows retry button when onRetry provided", () => {
    const onRetry = vi.fn();
    render(
      <ChartWrapper error={new Error("fail")} onRetry={onRetry} testId="test">
        <div>chart</div>
      </ChartWrapper>,
    );
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("shows empty message when isEmpty", () => {
    render(
      <ChartWrapper isEmpty testId="test">
        <div>chart</div>
      </ChartWrapper>,
    );
    expect(screen.getByTestId("test-empty")).toBeInTheDocument();
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders children when data available", () => {
    render(
      <ChartWrapper testId="test">
        <div>chart content</div>
      </ChartWrapper>,
    );
    expect(screen.getByText("chart content")).toBeInTheDocument();
  });
});

describe("EquityCurve", () => {
  const sampleData = [
    { date: "2026-01-01", value: 10000 },
    { date: "2026-01-02", value: 10500 },
    { date: "2026-01-03", value: 10200 },
  ];

  it("renders loading state", () => {
    render(<EquityCurve data={[]} isLoading />);
    expect(screen.getByTestId("equity-curve-loading")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    render(<EquityCurve data={[]} />);
    expect(screen.getByTestId("equity-curve-empty")).toBeInTheDocument();
  });

  it("renders chart with data", () => {
    render(<EquityCurve data={sampleData} />);
    expect(screen.getByTestId("equity-curve")).toBeInTheDocument();
    expect(screen.getByTestId("area-chart")).toBeInTheDocument();
  });
});

describe("RegimeShadedChart", () => {
  const sampleData = [
    { date: "2026-01-01", value: 100, regime: "TRENDING_UP" },
    { date: "2026-01-02", value: 105, regime: "TRENDING_UP" },
    { date: "2026-01-03", value: 98, regime: "HIGH_VOL" },
  ];

  it("renders loading state", () => {
    render(<RegimeShadedChart data={[]} isLoading />);
    expect(
      screen.getByTestId("regime-shaded-chart-loading"),
    ).toBeInTheDocument();
  });

  it("renders chart with data", () => {
    render(<RegimeShadedChart data={sampleData} />);
    expect(screen.getByTestId("regime-shaded-chart")).toBeInTheDocument();
    expect(screen.getByTestId("composed-chart")).toBeInTheDocument();
  });
});

describe("GaugeChart", () => {
  const thresholds = [
    { value: 0, color: "#00c853" },
    { value: 50, color: "#f59e0b" },
    { value: 80, color: "#ff1744" },
  ];

  it("renders gauge with value", () => {
    render(
      <GaugeChart
        value={65}
        min={0}
        max={100}
        thresholds={thresholds}
        label="VaR"
      />,
    );
    expect(screen.getByTestId("gauge-value")).toHaveTextContent("65.0");
    expect(screen.getByText("VaR")).toBeInTheDocument();
  });

  it("renders loading state", () => {
    render(
      <GaugeChart
        value={0}
        min={0}
        max={100}
        thresholds={thresholds}
        isLoading
      />,
    );
    expect(screen.getByTestId("gauge-chart-loading")).toBeInTheDocument();
  });
});

describe("HeatmapChart", () => {
  const data = [
    [1.5, -2.3, 0.8],
    [3.1, 0.2, -1.4],
  ];
  const xLabels = ["Jan", "Feb", "Mar"];
  const yLabels = ["2025", "2026"];

  it("renders heatmap grid", () => {
    render(
      <HeatmapChart data={data} xLabels={xLabels} yLabels={yLabels} />,
    );
    expect(screen.getByTestId("heatmap-chart")).toBeInTheDocument();
    expect(screen.getByRole("grid")).toBeInTheDocument();
    // Check cell values
    expect(screen.getByTitle("2025 / Jan: 1.5")).toBeInTheDocument();
    expect(screen.getByTitle("2026 / Mar: -1.4")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    render(
      <HeatmapChart data={[]} xLabels={[]} yLabels={[]} />,
    );
    expect(screen.getByTestId("heatmap-chart-empty")).toBeInTheDocument();
  });
});

describe("SparklineChart", () => {
  it("renders sparkline with data", () => {
    render(<SparklineChart data={[1, 2, 3, 2, 4]} />);
    expect(screen.getByTestId("sparkline-chart")).toBeInTheDocument();
    expect(screen.getByTestId("line-chart")).toBeInTheDocument();
  });

  it("renders nothing with empty data", () => {
    const { container } = render(<SparklineChart data={[]} />);
    expect(container.firstChild).toBeNull();
  });
});
