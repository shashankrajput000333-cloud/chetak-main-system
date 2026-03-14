/**
 * Tests for WalkForwardPage v3.0 (Glass Cockpit — read-only results display).
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import WalkForwardPage from "./WalkForwardPage";

describe("WalkForwardPage v3.0", () => {
  beforeEach(() => {
    // Default: no results available
    server.use(
      http.get("/api/v1/walk-forward/", () => {
        return HttpResponse.json([]);
      }),
    );
  });

  it("should render the page heading", () => {
    render(<WalkForwardPage />);
    expect(screen.getByText("Walk-Forward Analysis")).toBeInTheDocument();
  });

  it("should display AI Chat guidance text when no results", async () => {
    render(<WalkForwardPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run walk-forward validation/i),
      ).toBeInTheDocument();
    });
  });

  it("should display parameter guidance in subtext when no results", async () => {
    render(<WalkForwardPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/configure strategy, symbols, date range, and window parameters/i),
      ).toBeInTheDocument();
    });
  });

  it("should have correct data-testid", () => {
    render(<WalkForwardPage />);
    expect(screen.getByTestId("walkforward-page")).toBeInTheDocument();
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have a Run Analysis button", async () => {
      render(<WalkForwardPage />);
      await waitFor(() => {
        expect(
          screen.getByText(/use ai chat/i),
        ).toBeInTheDocument();
      });
      expect(screen.queryByRole("button", { name: /run analysis/i })).not.toBeInTheDocument();
    });

    it("should NOT have any form inputs", async () => {
      render(<WalkForwardPage />);
      await waitFor(() => {
        expect(
          screen.getByText(/use ai chat/i),
        ).toBeInTheDocument();
      });
      expect(screen.queryByLabelText("Strategy")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Symbols (comma)")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Start Date")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("End Date")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Windows")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Train %")).not.toBeInTheDocument();
    });
  });

  describe("with results", () => {
    beforeEach(() => {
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
    });

    it("should display summary stats cards", async () => {
      render(<WalkForwardPage />);
      await waitFor(() => {
        expect(screen.getByText("In-Sample Sharpe")).toBeInTheDocument();
      });
      expect(screen.getByText("Out-of-Sample Sharpe")).toBeInTheDocument();
      expect(screen.getByText("Parameter Stability")).toBeInTheDocument();
      expect(screen.getByText("Overfitting Ratio")).toBeInTheDocument();
    });

    it("should display window results table", async () => {
      render(<WalkForwardPage />);
      await waitFor(() => {
        expect(screen.getByText("Window Results")).toBeInTheDocument();
      });
    });

    it("should display aggregated OOS Sharpe", async () => {
      render(<WalkForwardPage />);
      await waitFor(() => {
        expect(screen.getByText("Aggregated OOS Sharpe")).toBeInTheDocument();
      });
    });
  });
});
