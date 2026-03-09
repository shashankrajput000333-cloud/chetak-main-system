import { describe, it, expect, beforeAll, afterEach, afterAll, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "@/test/test-utils";
import { server } from "@/test/mocks/server";
import StrategiesPage from "./strategies-page";

// Mock StrategyCard to avoid deep rendering of chart/grid deps
vi.mock("./components/strategy-card", () => ({
  StrategyCard: ({ strategy }: { strategy: { name: string } }) => (
    <div data-testid="strategy-card">{strategy.name}</div>
  ),
}));

// Mock StrategyForm dialog
vi.mock("./components/strategy-form", () => ({
  StrategyForm: () => null,
}));

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("StrategiesPage", () => {
  it("renders loading skeletons initially", () => {
    renderWithProviders(<StrategiesPage />);
    // While loading, skeletons are shown (not the strategy cards)
    expect(screen.queryByTestId("strategy-card")).toBeNull();
  });

  it("renders strategy cards after data loads", async () => {
    renderWithProviders(<StrategiesPage />);
    await waitFor(() => {
      expect(screen.getAllByTestId("strategy-card")).toHaveLength(2);
    });
  });

  it("shows strategy names from API", async () => {
    renderWithProviders(<StrategiesPage />);
    await waitFor(() => {
      expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      expect(screen.getByText("RSI Mean Reversion")).toBeInTheDocument();
    });
  });

  it("displays summary counts", async () => {
    renderWithProviders(<StrategiesPage />);
    await waitFor(() => {
      // Both Total and Active show "2", Paused shows "0"
      expect(screen.getAllByText("2")).toHaveLength(2);
      expect(screen.getByText("0")).toBeInTheDocument();
    });
  });

  it("renders page title and New Strategy button", () => {
    renderWithProviders(<StrategiesPage />);
    expect(screen.getByText("Strategies")).toBeInTheDocument();
    expect(screen.getByText("New Strategy")).toBeInTheDocument();
  });

  it("has a search input", () => {
    renderWithProviders(<StrategiesPage />);
    expect(screen.getByPlaceholderText("Search by name, type, or symbol...")).toBeInTheDocument();
  });
});
