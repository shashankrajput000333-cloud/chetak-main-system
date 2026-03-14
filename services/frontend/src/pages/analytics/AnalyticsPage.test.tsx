/**
 * Tests for AnalyticsPage.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import AnalyticsPage from "./AnalyticsPage";

describe("AnalyticsPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<AnalyticsPage />);
      expect(screen.getByText("Performance Analytics")).toBeInTheDocument();
    });
  });

  describe("KPI cards", () => {
    it("should display total P&L after loading", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getAllByText("Total P&L").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display win rate", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("Win Rate")).toBeInTheDocument();
      });
    });

    it("should display Sharpe ratio", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getAllByText("Sharpe Ratio").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display max drawdown", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("Max Drawdown")).toBeInTheDocument();
      });
    });
  });

  describe("P&L attribution", () => {
    it("should display strategy P&L breakdown", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getAllByText("P&L by Strategy").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display strategy names in attribution", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getAllByText("momentum_rsi").length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText("breakout_vol").length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText("mean_reversion").length).toBeGreaterThanOrEqual(1);
      });
    });
  });

  describe("monthly heatmap", () => {
    it("should display monthly returns heading", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("Monthly Returns")).toBeInTheDocument();
      });
    });

    it("should render monthly entries with return percentages", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("+3.2%")).toBeInTheDocument();
        expect(screen.getByText("-0.8%")).toBeInTheDocument();
      });
    });
  });
});
