/**
 * Tests for Zone 3 Intelligence Pages: WalkForward, MonteCarlo, ConfidenceInterval.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import WalkForwardPage from "../walkforward/WalkForwardPage";
import MonteCarloPage from "../montecarlo/MonteCarloPage";
import { ConfidenceInterval } from "@/components/trading/confidence-interval";

// ─── Walk-Forward Page ──────────────────────────────────────

describe("WalkForwardPage", () => {
  beforeEach(() => {
    // Default: return empty list (no results)
    server.use(
      http.get("/api/v1/walk-forward/", () => {
        return HttpResponse.json([]);
      }),
    );
  });

  it("renders page title 'Walk-Forward Analysis'", () => {
    render(<WalkForwardPage />);
    expect(screen.getByText("Walk-Forward Analysis")).toBeInTheDocument();
  });

  it("shows empty state message when no data", async () => {
    render(<WalkForwardPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run walk-forward validation/i),
      ).toBeInTheDocument();
    });
  });

  it("has correct data-testid", () => {
    render(<WalkForwardPage />);
    expect(screen.getByTestId("walkforward-page")).toBeInTheDocument();
  });

  it("shows results when walk-forward data is available", async () => {
    server.use(
      http.get("/api/v1/walk-forward/", () => {
        return HttpResponse.json([
          { result_uid: "wf-001", strategy_name: "ema_crossover", status: "completed", created_at: "2026-03-10" },
        ]);
      }),
      http.get("/api/v1/walk-forward/wf-001", () => {
        return HttpResponse.json({
          result_uid: "wf-001",
          status: "completed",
          windows: [
            { window_idx: 0, train_sharpe: 1.5, test_sharpe: 1.2, best_params: {} },
            { window_idx: 1, train_sharpe: 1.8, test_sharpe: 0.9, best_params: {} },
          ],
          aggregated_sharpe: 1.05,
          message: "",
        });
      }),
    );

    render(<WalkForwardPage />);

    await waitFor(() => {
      expect(screen.getByText("Window Results")).toBeInTheDocument();
    });

    // Summary cards should show computed values
    expect(screen.getByText("In-Sample Sharpe")).toBeInTheDocument();
    expect(screen.getByText("Out-of-Sample Sharpe")).toBeInTheDocument();
    expect(screen.getByText("Overfitting Ratio")).toBeInTheDocument();
    expect(screen.getByText("Aggregated OOS Sharpe")).toBeInTheDocument();
  });
});

// ─── Monte Carlo Page ────────────────────────────────────────

describe("MonteCarloPage", () => {
  beforeEach(() => {
    // Default: return 404 (no results)
    server.use(
      http.get("/api/v1/monte-carlo/results", () => {
        return new HttpResponse(null, { status: 404 });
      }),
    );
  });

  it("renders page title 'Monte Carlo Simulation'", () => {
    render(<MonteCarloPage />);
    expect(screen.getByText("Monte Carlo Simulation")).toBeInTheDocument();
  });

  it("shows empty state message when no data", async () => {
    render(<MonteCarloPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run monte carlo simulations/i),
      ).toBeInTheDocument();
    });
  });

  it("has correct data-testid", () => {
    render(<MonteCarloPage />);
    expect(screen.getByTestId("montecarlo-page")).toBeInTheDocument();
  });

  it("shows results when Monte Carlo data is available", async () => {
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

    render(<MonteCarloPage />);

    await waitFor(() => {
      expect(screen.getByText("Probability of Ruin")).toBeInTheDocument();
    });

    expect(screen.getByText("Median Terminal Equity")).toBeInTheDocument();
    expect(screen.getByText("Terminal Equity Percentiles")).toBeInTheDocument();
  });
});

// ─── ConfidenceInterval Component ────────────────────────────

describe("ConfidenceInterval", () => {
  it("renders value and range", () => {
    render(
      <ConfidenceInterval value={0.75} lower={0.62} upper={0.88} />,
    );
    expect(screen.getByText("0.75")).toBeInTheDocument();
    expect(screen.getByText(/0\.62/)).toBeInTheDocument();
    expect(screen.getByText(/0\.88/)).toBeInTheDocument();
  });

  it("shows CI label", () => {
    render(
      <ConfidenceInterval value={0.75} lower={0.62} upper={0.88} confidence={95} />,
    );
    expect(screen.getByText("95% CI")).toBeInTheDocument();
  });

  it("has correct data-testid", () => {
    render(
      <ConfidenceInterval value={0.75} lower={0.62} upper={0.88} />,
    );
    expect(screen.getByTestId("confidence-interval")).toBeInTheDocument();
  });

  it("displays custom label when provided", () => {
    render(
      <ConfidenceInterval value={1.85} lower={1.2} upper={2.5} label="Sharpe" />,
    );
    expect(screen.getByText("Sharpe")).toBeInTheDocument();
  });

  it("uses custom formatter", () => {
    const fmt = (n: number) => `${(n * 100).toFixed(0)}%`;
    render(
      <ConfidenceInterval value={0.75} lower={0.62} upper={0.88} format={fmt} />,
    );
    expect(screen.getByText("75%")).toBeInTheDocument();
  });
});
