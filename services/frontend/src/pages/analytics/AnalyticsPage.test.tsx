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

  describe("stats row", () => {
    it("should display total P&L after loading", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("Total P&L")).toBeInTheDocument();
      });
    });

    it("should display total trades count", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("Total Trades")).toBeInTheDocument();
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
        expect(screen.getByText("Sharpe Ratio")).toBeInTheDocument();
      });
    });
  });

  describe("P&L attribution", () => {
    it("should display strategy P&L breakdown", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("P&L by Strategy")).toBeInTheDocument();
      });
    });

    it("should display strategy names in attribution", async () => {
      render(<AnalyticsPage />);
      await waitFor(() => {
        expect(screen.getByText("momentum_rsi")).toBeInTheDocument();
        expect(screen.getByText("breakout_vol")).toBeInTheDocument();
        expect(screen.getByText("mean_reversion")).toBeInTheDocument();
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
