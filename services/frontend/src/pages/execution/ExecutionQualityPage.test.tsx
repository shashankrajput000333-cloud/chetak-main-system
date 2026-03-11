/**
 * Tests for ExecutionQualityPage.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import ExecutionQualityPage from "./ExecutionQualityPage";

describe("ExecutionQualityPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<ExecutionQualityPage />);
      expect(screen.getByText("Execution Quality")).toBeInTheDocument();
    });

    it("should render the lookback period selector", () => {
      render(<ExecutionQualityPage />);
      expect(screen.getByText("Last 30 days")).toBeInTheDocument();
    });
  });

  describe("summary cards", () => {
    it("should display average slippage after loading", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        // Appears in summary card and broker table header
        expect(screen.getAllByText("Avg Slippage").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display average latency", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        expect(screen.getAllByText("Avg Latency").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display fill rate", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        expect(screen.getAllByText("Fill Rate").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should display implementation shortfall", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        expect(screen.getByText("Impl. Shortfall")).toBeInTheDocument();
      });
    });
  });

  describe("broker comparison", () => {
    it("should display broker execution comparison table", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        expect(screen.getByText("Broker Execution Comparison")).toBeInTheDocument();
      });
    });

    it("should show broker names from mock data", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        // Broker names appear in comparison table and recent fills
        expect(screen.getAllByText("fyers").length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText("zerodha").length).toBeGreaterThanOrEqual(1);
      });
    });
  });

  describe("slippage distribution", () => {
    it("should display the distribution chart", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        expect(screen.getByText("Slippage Distribution")).toBeInTheDocument();
      });
    });
  });

  describe("recent fills", () => {
    it("should display recent fills table", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        expect(screen.getByText("Recent Fills")).toBeInTheDocument();
      });
    });

    it("should show symbol names from mock data", async () => {
      render(<ExecutionQualityPage />);
      await waitFor(() => {
        expect(screen.getByText("NSE:RELIANCE")).toBeInTheDocument();
        expect(screen.getByText("NSE:TCS")).toBeInTheDocument();
      });
    });
  });
});
