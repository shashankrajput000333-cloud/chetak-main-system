import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { FactorAttribution } from "../FactorAttribution";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="area-chart">{children}</div>
  ),
  Area: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  Legend: () => null,
}));

const sampleData = [
  { date: "2026-01-01", allocation: 0.5, selection: 0.3, interaction: 0.1 },
  { date: "2026-01-15", allocation: 0.7, selection: -0.2, interaction: 0.15 },
  { date: "2026-02-01", allocation: -0.3, selection: 0.6, interaction: -0.05 },
];

describe("FactorAttribution", () => {
  it("renders loading state", () => {
    render(<FactorAttribution data={[]} isLoading />);
    expect(screen.getByTestId("factor-attribution-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<FactorAttribution data={[]} error={new Error("fail")} />);
    expect(screen.getByTestId("factor-attribution-error")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    render(<FactorAttribution data={[]} />);
    expect(screen.getByTestId("factor-attribution-empty")).toBeInTheDocument();
  });

  it("renders stacked area chart with data", () => {
    render(<FactorAttribution data={sampleData} />);
    expect(screen.getByTestId("factor-attribution")).toBeInTheDocument();
    expect(screen.getByTestId("area-chart")).toBeInTheDocument();
  });
});
