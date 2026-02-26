/**
 * Tests for TradingPage.
 */
import { describe, it, expect, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { render, screen, waitFor } from "@/test/utils/render";
import TradingPage from "./TradingPage";

// Mock chart components to avoid canvas errors in jsdom
vi.mock("@/components/charts", () => ({
  CandlestickChart: () => <div data-testid="candlestick-chart" />,
  VolumeChart: () => <div data-testid="volume-chart" />,
}));

// Mock PinChallenge — not under test here
vi.mock("@/components/forms/PinChallenge", () => ({
  default: () => null,
}));

// Mock useMarketData — WebSocket won't connect in tests
vi.mock("@/hooks/useMarketData", () => ({
  useMarketData: () => ({ ticks: {}, isStale: false }),
}));

describe("TradingPage", () => {
  describe("rendering", () => {
    it("renders the page heading", () => {
      render(<TradingPage />);
      expect(screen.getByText("Trading")).toBeInTheDocument();
    });

    it("renders the Order Entry card", () => {
      render(<TradingPage />);
      expect(screen.getByText("Order Entry")).toBeInTheDocument();
    });

    it("renders the Symbol input field", () => {
      render(<TradingPage />);
      expect(screen.getByLabelText("Symbol")).toBeInTheDocument();
    });

    it("renders BUY and SELL side toggle buttons", () => {
      render(<TradingPage />);
      // Both BUY and SELL toggle buttons are always rendered in the form.
      // Use getAllByRole since "Place Buy Order" submit also matches /buy/i.
      const buyButtons = screen.getAllByRole("button", { name: /buy/i });
      const sellButtons = screen.getAllByRole("button", { name: /sell/i });
      expect(buyButtons.length).toBeGreaterThanOrEqual(1);
      expect(sellButtons.length).toBeGreaterThanOrEqual(1);
    });

    it("renders the order type selector showing MARKET default", () => {
      render(<TradingPage />);
      // MARKET appears at least once in the SelectTrigger display value
      const marketElements = screen.getAllByText("MARKET");
      expect(marketElements.length).toBeGreaterThanOrEqual(1);
    });

    it("renders the Quantity input", () => {
      render(<TradingPage />);
      expect(screen.getByLabelText("Quantity")).toBeInTheDocument();
    });

    it("renders the Price input", () => {
      render(<TradingPage />);
      expect(screen.getByLabelText("Price")).toBeInTheDocument();
    });

    it("renders the chart area", () => {
      render(<TradingPage />);
      expect(screen.getByTestId("candlestick-chart")).toBeInTheDocument();
      expect(screen.getByTestId("volume-chart")).toBeInTheDocument();
    });
  });

  describe("blotter tabs", () => {
    it("renders the Positions tab trigger", () => {
      render(<TradingPage />);
      expect(screen.getByRole("tab", { name: /positions/i })).toBeInTheDocument();
    });

    it("renders the Open Orders tab trigger", () => {
      render(<TradingPage />);
      expect(screen.getByRole("tab", { name: /open orders/i })).toBeInTheDocument();
    });

    it("renders the Order History tab trigger", () => {
      render(<TradingPage />);
      expect(screen.getByRole("tab", { name: /order history/i })).toBeInTheDocument();
    });
  });

  describe("empty states", () => {
    it("shows No positions empty state when positions list is empty", async () => {
      render(<TradingPage />);
      await waitFor(() => {
        expect(screen.getByText("No positions")).toBeInTheDocument();
      });
    });

    it("shows No orders empty state after switching to Open Orders tab", async () => {
      const user = userEvent.setup();
      render(<TradingPage />);
      const openOrdersTab = screen.getByRole("tab", { name: /open orders/i });
      await user.click(openOrdersTab);
      await waitFor(() => {
        expect(screen.getByText("No orders")).toBeInTheDocument();
      });
    });

    it("shows No order history empty state after switching to Order History tab", async () => {
      const user = userEvent.setup();
      render(<TradingPage />);
      const historyTab = screen.getByRole("tab", { name: /order history/i });
      await user.click(historyTab);
      await waitFor(() => {
        expect(screen.getByText("No order history")).toBeInTheDocument();
      });
    });
  });

  describe("order form defaults", () => {
    it("defaults to BUY side with Place Buy Order submit button", () => {
      render(<TradingPage />);
      expect(screen.getByRole("button", { name: /place buy order/i })).toBeInTheDocument();
    });

    it("renders the Stop Loss input field", () => {
      render(<TradingPage />);
      // Default order type is MARKET, label shows "SL (opt)"
      expect(screen.getByLabelText(/sl \(opt\)/i)).toBeInTheDocument();
    });
  });
});
