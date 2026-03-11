/**
 * Tests for CorrelationMatrixPage.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import CorrelationMatrixPage from "./CorrelationMatrixPage";

describe("CorrelationMatrixPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<CorrelationMatrixPage />);
      expect(screen.getByText("Strategy Correlations")).toBeInTheDocument();
    });

    it("should render the lookback period selector", () => {
      render(<CorrelationMatrixPage />);
      expect(screen.getByText("30 days")).toBeInTheDocument();
    });
  });

  describe("heatmap", () => {
    it("should display the correlation heatmap after loading", async () => {
      render(<CorrelationMatrixPage />);
      await waitFor(() => {
        expect(screen.getByText("Correlation Heatmap")).toBeInTheDocument();
      });
    });

    it("should render strategy names in the matrix", async () => {
      render(<CorrelationMatrixPage />);
      await waitFor(() => {
        // Strategy names appear in both header and row labels
        expect(screen.getAllByText("momentum_rsi").length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText("breakout_vol").length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText("mean_reversion").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display diagonal cells as 1.00", async () => {
      render(<CorrelationMatrixPage />);
      await waitFor(() => {
        const diagonalCells = screen.getAllByText("1.00");
        expect(diagonalCells.length).toBe(4); // 4 strategies on diagonal
      });
    });
  });

  describe("high correlation warnings", () => {
    it("should display high correlation pairs section", async () => {
      render(<CorrelationMatrixPage />);
      await waitFor(() => {
        expect(screen.getByText("High Correlation Pairs")).toBeInTheDocument();
      });
    });

    it("should flag the momentum_rsi / breakout_vol pair", async () => {
      render(<CorrelationMatrixPage />);
      await waitFor(() => {
        // The high correlation pair should be displayed
        expect(screen.getByText("+0.720")).toBeInTheDocument();
      });
    });
  });
});
