import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { DrawdownChart } from "../DrawdownChart";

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
}));

const sampleData = [
  { date: "2026-01-01", drawdown: 0 },
  { date: "2026-01-15", drawdown: -5.2 },
  { date: "2026-02-01", drawdown: -3.1 },
];

describe("DrawdownChart", () => {
  it("renders loading state", () => {
    render(<DrawdownChart data={[]} isLoading />);
    expect(screen.getByTestId("drawdown-chart-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<DrawdownChart data={[]} error={new Error("fail")} />);
    expect(screen.getByTestId("drawdown-chart-error")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    render(<DrawdownChart data={[]} />);
    expect(screen.getByTestId("drawdown-chart-empty")).toBeInTheDocument();
  });

  it("renders chart with data", () => {
    render(<DrawdownChart data={sampleData} />);
    expect(screen.getByTestId("drawdown-chart")).toBeInTheDocument();
    expect(screen.getByTestId("area-chart")).toBeInTheDocument();
  });
});
