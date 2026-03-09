import { describe, it, expect, beforeAll, afterEach, afterAll, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "@/test/test-utils";
import { server } from "@/test/mocks/server";

// Mock sub-components with chart/grid dependencies
vi.mock("./components/attribution-chart", () => ({
  AttributionChart: ({ data }: { data: { total_pnl: number } }) => (
    <div data-testid="attribution-chart">Total P&L: {data.total_pnl}</div>
  ),
}));
vi.mock("./components/monthly-heatmap", () => ({
  MonthlyHeatmap: ({ data }: { data: { entries: unknown[] } }) => (
    <div data-testid="monthly-heatmap">{data.entries.length} months</div>
  ),
}));
vi.mock("./components/strategy-performance-table", () => ({
  StrategyPerformanceTable: ({ data }: { data: { strategies: unknown[] } }) => (
    <div data-testid="strategy-table">{data.strategies.length} strategies</div>
  ),
}));

import AnalyticsPage from "./analytics-page";

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("AnalyticsPage", () => {
  it("renders page title", async () => {
    renderWithProviders(<AnalyticsPage />);
    await waitFor(() => {
      expect(screen.getByText("Analytics")).toBeInTheDocument();
    });
  });

  it("renders attribution chart with data", async () => {
    renderWithProviders(<AnalyticsPage />);
    await waitFor(() => {
      expect(screen.getByTestId("attribution-chart")).toBeInTheDocument();
      expect(screen.getByText("Total P&L: 525")).toBeInTheDocument();
    });
  });

  it("renders monthly heatmap with data", async () => {
    renderWithProviders(<AnalyticsPage />);
    await waitFor(() => {
      expect(screen.getByTestId("monthly-heatmap")).toBeInTheDocument();
      expect(screen.getByText("3 months")).toBeInTheDocument();
    });
  });

  it("renders strategy performance table with data", async () => {
    renderWithProviders(<AnalyticsPage />);
    await waitFor(() => {
      expect(screen.getByTestId("strategy-table")).toBeInTheDocument();
      expect(screen.getByText("2 strategies")).toBeInTheDocument();
    });
  });

  it("shows section headers", async () => {
    renderWithProviders(<AnalyticsPage />);
    await waitFor(() => {
      expect(screen.getByText("P&L Attribution")).toBeInTheDocument();
      expect(screen.getByText("Monthly P&L")).toBeInTheDocument();
      expect(screen.getByText("Strategy Performance")).toBeInTheDocument();
    });
  });
});
