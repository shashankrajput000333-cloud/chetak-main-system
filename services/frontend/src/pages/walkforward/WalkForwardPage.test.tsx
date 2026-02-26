/**
 * Tests for WalkForwardPage.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import WalkForwardPage from "./WalkForwardPage";

// The Axios client uses baseURL = /api/v1, so all endpoint paths are prefixed.
const WALK_FORWARD_URL = "/api/v1/walk-forward/run";

describe("WalkForwardPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<WalkForwardPage />);
      expect(screen.getByText("Walk-Forward Analysis")).toBeInTheDocument();
    });

    it("should render the Walk-Forward Config card", () => {
      render(<WalkForwardPage />);
      expect(screen.getByText("Walk-Forward Config")).toBeInTheDocument();
    });
  });

  describe("form fields", () => {
    it("should render the Strategy input", () => {
      render(<WalkForwardPage />);
      expect(screen.getByLabelText("Strategy")).toBeInTheDocument();
    });

    it("should render the Symbols input", () => {
      render(<WalkForwardPage />);
      expect(screen.getByLabelText("Symbols (comma)")).toBeInTheDocument();
    });

    it("should render the Start Date input", () => {
      render(<WalkForwardPage />);
      expect(screen.getByLabelText("Start Date")).toBeInTheDocument();
    });

    it("should render the End Date input", () => {
      render(<WalkForwardPage />);
      expect(screen.getByLabelText("End Date")).toBeInTheDocument();
    });

    it("should render the Windows input", () => {
      render(<WalkForwardPage />);
      expect(screen.getByLabelText("Windows")).toBeInTheDocument();
    });

    it("should render the Train % input", () => {
      render(<WalkForwardPage />);
      expect(screen.getByLabelText("Train %")).toBeInTheDocument();
    });

    it("should render the Run Analysis button", () => {
      render(<WalkForwardPage />);
      expect(
        screen.getByRole("button", { name: /run analysis/i }),
      ).toBeInTheDocument();
    });

    it("should pre-populate fields with default values", () => {
      render(<WalkForwardPage />);
      const symbolsInput = screen.getByLabelText(
        "Symbols (comma)",
      ) as HTMLInputElement;
      expect(symbolsInput.value).toBe("NIFTY");

      const startInput = screen.getByLabelText(
        "Start Date",
      ) as HTMLInputElement;
      expect(startInput.value).toBe("2024-01-01");

      const endInput = screen.getByLabelText("End Date") as HTMLInputElement;
      expect(endInput.value).toBe("2024-12-31");
    });
  });

  describe("empty results state", () => {
    it("should show empty results panel before running analysis", () => {
      render(<WalkForwardPage />);
      expect(
        screen.getByText("Run walk-forward analysis to see results"),
      ).toBeInTheDocument();
    });
  });

  describe("results table", () => {
    it("should display results table after successful analysis", async () => {
      server.use(
        http.post(WALK_FORWARD_URL, () => {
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
      screen.getByRole("button", { name: /run analysis/i }).click();

      await waitFor(() => {
        expect(screen.getByText("Window Results")).toBeInTheDocument();
        expect(screen.getByText("Train Sharpe")).toBeInTheDocument();
        expect(screen.getByText("Test Sharpe")).toBeInTheDocument();
        // Window #1
        expect(screen.getByText("#1")).toBeInTheDocument();
        // Window #2
        expect(screen.getByText("#2")).toBeInTheDocument();
      });
    });

    it("should display aggregated Sharpe ratio in results heading", async () => {
      server.use(
        http.post(WALK_FORWARD_URL, () => {
          return HttpResponse.json({
            result_uid: "wf-002",
            status: "completed",
            windows: [
              { window_idx: 0, train_sharpe: 1.4, test_sharpe: 1.1, best_params: {} },
            ],
            aggregated_sharpe: 1.1,
            message: "",
          });
        }),
      );

      render(<WalkForwardPage />);
      screen.getByRole("button", { name: /run analysis/i }).click();

      await waitFor(() => {
        expect(
          screen.getByText(/Aggregated Sharpe: 1.10/),
        ).toBeInTheDocument();
      });
    });

    it("should render window sharpe values in the results table", async () => {
      server.use(
        http.post(WALK_FORWARD_URL, () => {
          return HttpResponse.json({
            result_uid: "wf-003",
            status: "completed",
            windows: [
              { window_idx: 0, train_sharpe: 2.0, test_sharpe: -0.5, best_params: {} },
            ],
            aggregated_sharpe: -0.5,
            message: "",
          });
        }),
      );

      render(<WalkForwardPage />);
      screen.getByRole("button", { name: /run analysis/i }).click();

      await waitFor(() => {
        expect(screen.getByText("2.00")).toBeInTheDocument();
        expect(screen.getByText("-0.50")).toBeInTheDocument();
      });
    });
  });
});
