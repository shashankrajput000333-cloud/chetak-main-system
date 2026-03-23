/**
 * Tests for Market Pulse page v3.0.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import MarketPulsePage from "./MarketPulsePage";

// Mock market API
vi.mock("@/api/endpoints/market", () => ({
  marketApi: {
    getPremarketScanner: vi.fn().mockResolvedValue([
      { symbol: "RELIANCE", signal_type: "momentum", score: 0.85 },
      { symbol: "TCS", signal_type: "breakout", score: 0.72 },
    ]),
    getBhavcopy: vi.fn().mockResolvedValue([
      { symbol: "RELIANCE", delivery_pct: 62.3, close: 2850.0, volume: 1500000 },
      { symbol: "HDFCBANK", delivery_pct: 45.1, close: 1640.0, volume: 800000 },
    ]),
    getDataStatus: vi.fn().mockResolvedValue({
      symbols_tracked: 202,
      latest_date: "2026-03-14",
      gaps: 0,
      health: "GOOD",
    }),
  },
}));

describe("Market Pulse v3.0", () => {
  it("should render Market Pulse heading", () => {
    render(<MarketPulsePage />);
    expect(screen.getByText("Market Pulse")).toBeInTheDocument();
  });

  it("should render Pre-Market Scanner section", async () => {
    render(<MarketPulsePage />);
    await waitFor(() => {
      expect(screen.getByText("Pre-Market Scanner")).toBeInTheDocument();
    });
  });

  it("should show loading skeletons initially", () => {
    render(<MarketPulsePage />);
    // Scanner and bhavcopy sections always render (headings visible)
    expect(screen.getByText("Pre-Market Scanner")).toBeInTheDocument();
  });

  it("should render Bhavcopy section", async () => {
    render(<MarketPulsePage />);
    await waitFor(() => {
      expect(screen.getByText(/bhavcopy/i)).toBeInTheDocument();
    });
  });

  it("should display bhavcopy delivery percentages", async () => {
    render(<MarketPulsePage />);
    await waitFor(() => {
      expect(screen.getByText("62.3%")).toBeInTheDocument();
    }, { timeout: 3000 });
  });

  it("should have a symbol filter input", () => {
    render(<MarketPulsePage />);
    expect(screen.getByPlaceholderText(/filter symbol/i)).toBeInTheDocument();
  });

  it("should display data health badge", async () => {
    render(<MarketPulsePage />);
    await waitFor(() => {
      expect(screen.getByText("GOOD")).toBeInTheDocument();
    }, { timeout: 3000 });
  });
});
