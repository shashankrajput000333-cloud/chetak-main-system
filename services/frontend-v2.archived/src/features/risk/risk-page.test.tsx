import { describe, it, expect, beforeAll, afterEach, afterAll, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "@/test/test-utils";
import { server } from "@/test/mocks/server";

// Mock sub-components that have deep dependency trees (Recharts, charts)
vi.mock("./components/kill-switch-panel", () => ({
  KillSwitchPanel: () => <div data-testid="kill-switch-panel">KillSwitch</div>,
}));
vi.mock("./components/daily-loss-panel", () => ({
  DailyLossPanel: ({ metrics }: { metrics: { daily_pnl: number } }) => (
    <div data-testid="daily-loss-panel">P&L: {metrics.daily_pnl}</div>
  ),
}));
vi.mock("./components/otr-gauge", () => ({
  OTRGauge: ({ metrics }: { metrics: { otr_current: number } }) => (
    <div data-testid="otr-gauge">OTR: {metrics.otr_current}</div>
  ),
}));
vi.mock("./components/var-display", () => ({
  VaRDisplay: () => <div data-testid="var-display">VaR</div>,
}));
vi.mock("./components/concentration-chart", () => ({
  ConcentrationChart: () => <div data-testid="concentration-chart">Concentration</div>,
}));
vi.mock("./components/correlation-table", () => ({
  CorrelationTable: () => <div data-testid="correlation-table">Correlations</div>,
}));

// Import after mocks
import RiskPage from "./risk-page";

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("RiskPage", () => {
  it("renders page title", async () => {
    renderWithProviders(<RiskPage />);
    await waitFor(() => {
      expect(screen.getByText("Risk Monitor")).toBeInTheDocument();
    });
  });

  it("renders all risk panels after data loads", async () => {
    renderWithProviders(<RiskPage />);
    await waitFor(() => {
      expect(screen.getByTestId("kill-switch-panel")).toBeInTheDocument();
      expect(screen.getByTestId("daily-loss-panel")).toBeInTheDocument();
      expect(screen.getByTestId("otr-gauge")).toBeInTheDocument();
    });
  });

  it("renders VaR and concentration sections", async () => {
    renderWithProviders(<RiskPage />);
    await waitFor(() => {
      expect(screen.getByTestId("var-display")).toBeInTheDocument();
      expect(screen.getByTestId("concentration-chart")).toBeInTheDocument();
    });
  });

  it("renders correlation table", async () => {
    renderWithProviders(<RiskPage />);
    await waitFor(() => {
      expect(screen.getByTestId("correlation-table")).toBeInTheDocument();
    });
  });

  it("displays daily P&L from risk metrics", async () => {
    renderWithProviders(<RiskPage />);
    await waitFor(() => {
      expect(screen.getByText("P&L: 245.5")).toBeInTheDocument();
    });
  });

  it("displays OTR from risk metrics", async () => {
    renderWithProviders(<RiskPage />);
    await waitFor(() => {
      expect(screen.getByText("OTR: 12")).toBeInTheDocument();
    });
  });
});
