import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { YearlyReturns } from "../YearlyReturns";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  Bar: ({ children }: { children?: React.ReactNode }) => (
    <>{children}</>
  ),
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  Cell: () => null,
}));

const sampleData = [
  { year: 2024, return_pct: 12.5 },
  { year: 2025, return_pct: -3.2 },
  { year: 2026, return_pct: 8.7 },
];

describe("YearlyReturns", () => {
  it("renders loading state", () => {
    render(<YearlyReturns data={[]} isLoading />);
    expect(screen.getByTestId("yearly-returns-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<YearlyReturns data={[]} error={new Error("fail")} />);
    expect(screen.getByTestId("yearly-returns-error")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    render(<YearlyReturns data={[]} />);
    expect(screen.getByTestId("yearly-returns-empty")).toBeInTheDocument();
  });

  it("renders bar chart with data", () => {
    render(<YearlyReturns data={sampleData} />);
    expect(screen.getByTestId("yearly-returns")).toBeInTheDocument();
    expect(screen.getByTestId("bar-chart")).toBeInTheDocument();
  });
});
