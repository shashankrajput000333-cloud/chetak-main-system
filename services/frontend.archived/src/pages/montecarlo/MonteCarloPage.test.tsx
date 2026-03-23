/**
 * Tests for MonteCarloPage v3.0 (Glass Cockpit — read-only results display).
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import MonteCarloPage from "./MonteCarloPage";

describe("MonteCarloPage v3.0", () => {
  beforeEach(() => {
    // Default: no results available
    server.use(
      http.get("/api/v1/monte-carlo/results", () => {
        return new HttpResponse(null, { status: 404 });
      }),
    );
  });

  it("should render the page heading", () => {
    render(<MonteCarloPage />);
    expect(screen.getByText("Monte Carlo Simulation")).toBeInTheDocument();
  });

  it("should display AI Chat guidance text when no results", async () => {
    render(<MonteCarloPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run monte carlo simulations/i),
      ).toBeInTheDocument();
    });
  });

  it("should display parameter guidance in subtext when no results", async () => {
    render(<MonteCarloPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/specify trade p&ls, number of simulations, initial capital/i),
      ).toBeInTheDocument();
    });
  });

  it("should have correct data-testid", () => {
    render(<MonteCarloPage />);
    expect(screen.getByTestId("montecarlo-page")).toBeInTheDocument();
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have a Run Monte Carlo button", async () => {
      render(<MonteCarloPage />);
      await waitFor(() => {
        expect(
          screen.getByText(/use ai chat/i),
        ).toBeInTheDocument();
      });
      expect(screen.queryByRole("button", { name: /run monte carlo/i })).not.toBeInTheDocument();
    });

    it("should NOT have any form inputs", async () => {
      render(<MonteCarloPage />);
      await waitFor(() => {
        expect(
          screen.getByText(/use ai chat/i),
        ).toBeInTheDocument();
      });
      expect(screen.queryByLabelText("Trade P&Ls (comma-separated)")).not.toBeInTheDocument();
    });
  });

  describe("with results", () => {
    beforeEach(() => {
      server.use(
        http.get("/api/v1/monte-carlo/results", () => {
          return HttpResponse.json({
            result_uid: "mc-001",
            status: "completed",
            probability_of_ruin: 0.03,
            median_final_capital: 125000,
            mean_final_capital: 130000,
            percentile_5: 85000,
            percentile_25: 105000,
            percentile_75: 150000,
            percentile_95: 185000,
            median_max_dd: 0.12,
            p95_max_dd: 0.25,
            fan_chart: [],
            message: "",
          });
        }),
      );
    });

    it("should display KPI cards", async () => {
      render(<MonteCarloPage />);
      await waitFor(() => {
        expect(screen.getByText("Probability of Ruin")).toBeInTheDocument();
      });
      expect(screen.getByText("Median Terminal Equity")).toBeInTheDocument();
      expect(screen.getByText("Worst Case (5th pctl)")).toBeInTheDocument();
      expect(screen.getByText("Best Case (95th pctl)")).toBeInTheDocument();
    });

    it("should display percentile table", async () => {
      render(<MonteCarloPage />);
      await waitFor(() => {
        expect(screen.getByText("Terminal Equity Percentiles")).toBeInTheDocument();
      });
    });

    it("should display drawdown distribution", async () => {
      render(<MonteCarloPage />);
      await waitFor(() => {
        expect(screen.getByText("Max Drawdown Distribution")).toBeInTheDocument();
      });
    });

    it("should display mean terminal equity", async () => {
      render(<MonteCarloPage />);
      await waitFor(() => {
        expect(screen.getByText("Mean Terminal Equity")).toBeInTheDocument();
      });
    });
  });
});
