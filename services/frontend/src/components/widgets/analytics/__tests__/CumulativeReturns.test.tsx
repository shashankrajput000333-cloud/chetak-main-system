import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { CumulativeReturns } from "../CumulativeReturns";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  Legend: () => null,
}));

const sampleData = [
  { date: "2026-01-01", strategy: 100, benchmark: 100 },
  { date: "2026-01-15", strategy: 108, benchmark: 103 },
  { date: "2026-02-01", strategy: 105, benchmark: 102 },
];

describe("CumulativeReturns", () => {
  it("renders loading state", () => {
    render(<CumulativeReturns data={[]} isLoading />);
    expect(screen.getByTestId("cumulative-returns-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<CumulativeReturns data={[]} error={new Error("fail")} />);
    expect(screen.getByTestId("cumulative-returns-error")).toBeInTheDocument();
    expect(screen.getByText("Failed to load chart data")).toBeInTheDocument();
  });

  it("renders empty state when no data", () => {
    render(<CumulativeReturns data={[]} />);
    expect(screen.getByTestId("cumulative-returns-empty")).toBeInTheDocument();
  });

  it("renders chart with data", () => {
    render(<CumulativeReturns data={sampleData} />);
    expect(screen.getByTestId("cumulative-returns")).toBeInTheDocument();
    expect(screen.getByTestId("line-chart")).toBeInTheDocument();
  });
});
