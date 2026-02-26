/**
 * Tests for MonteCarloPage.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import MonteCarloPage from "./MonteCarloPage";

// The Axios client uses baseURL = /api/v1, so all endpoint paths are prefixed.
const MONTE_CARLO_URL = "/api/v1/monte-carlo/run";

describe("MonteCarloPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<MonteCarloPage />);
      expect(screen.getByText("Monte Carlo Simulation")).toBeInTheDocument();
    });

    it("should render the simulation config card", () => {
      render(<MonteCarloPage />);
      expect(screen.getByText("Simulation Config")).toBeInTheDocument();
    });
  });

  describe("form fields", () => {
    it("should render the Trade P&Ls textarea", () => {
      render(<MonteCarloPage />);
      expect(screen.getByLabelText("Trade P&Ls (comma-separated)")).toBeInTheDocument();
    });

    it("should pre-populate the P&L textarea with default values", () => {
      render(<MonteCarloPage />);
      const textarea = screen.getByLabelText(
        "Trade P&Ls (comma-separated)",
      ) as HTMLTextAreaElement;
      expect(textarea.value).toBe("100,-50,200,-30,150,-80,120,-40");
    });

    it("should render the Simulations input field", () => {
      render(<MonteCarloPage />);
      expect(screen.getByText("Simulations")).toBeInTheDocument();
    });

    it("should render the Initial Capital input field", () => {
      render(<MonteCarloPage />);
      expect(screen.getByText("Initial Capital (₹)")).toBeInTheDocument();
    });

    it("should render the Ruin Threshold input field", () => {
      render(<MonteCarloPage />);
      expect(screen.getByText("Ruin Threshold")).toBeInTheDocument();
    });

    it("should render the Trades Forward input field", () => {
      render(<MonteCarloPage />);
      expect(screen.getByText("Trades Forward")).toBeInTheDocument();
    });

    it("should render the Run Monte Carlo button", () => {
      render(<MonteCarloPage />);
      expect(
        screen.getByRole("button", { name: /run monte carlo/i }),
      ).toBeInTheDocument();
    });
  });

  describe("empty results state", () => {
    it("should show empty results panel before running simulation", () => {
      render(<MonteCarloPage />);
      expect(
        screen.getByText("Run a simulation to see results"),
      ).toBeInTheDocument();
    });
  });

  describe("results panel", () => {
    it("should display results after a successful simulation", async () => {
      server.use(
        http.post(MONTE_CARLO_URL, () => {
          return HttpResponse.json({
            result_uid: "mc-001",
            status: "completed",
            probability_of_ruin: 0.12,
            median_final_capital: 1250000,
            mean_final_capital: 1300000,
            percentile_5: 800000,
            percentile_25: 1000000,
            percentile_75: 1500000,
            percentile_95: 1800000,
            median_max_dd: 0.15,
            p95_max_dd: 0.3,
            fan_chart: [],
            message: "",
          });
        }),
      );

      render(<MonteCarloPage />);

      screen.getByRole("button", { name: /run monte carlo/i }).click();

      await waitFor(() => {
        expect(screen.getByText("Results")).toBeInTheDocument();
        expect(screen.getByText("Probability of Ruin")).toBeInTheDocument();
        expect(screen.getByText("Median Final Capital")).toBeInTheDocument();
        expect(screen.getByText("5th Percentile")).toBeInTheDocument();
        expect(screen.getByText("95th Percentile")).toBeInTheDocument();
      });
    });

    it("should display formatted probability of ruin", async () => {
      server.use(
        http.post(MONTE_CARLO_URL, () => {
          return HttpResponse.json({
            result_uid: "mc-002",
            status: "completed",
            probability_of_ruin: 0.25,
            median_final_capital: 1100000,
            mean_final_capital: 1150000,
            percentile_5: 700000,
            percentile_25: 900000,
            percentile_75: 1400000,
            percentile_95: 1700000,
            median_max_dd: 0.18,
            p95_max_dd: 0.35,
            fan_chart: [],
            message: "",
          });
        }),
      );

      render(<MonteCarloPage />);
      screen.getByRole("button", { name: /run monte carlo/i }).click();

      await waitFor(() => {
        // 0.25 * 100 = 25.0%
        expect(screen.getByText("25.0%")).toBeInTheDocument();
      });
    });
  });
});
