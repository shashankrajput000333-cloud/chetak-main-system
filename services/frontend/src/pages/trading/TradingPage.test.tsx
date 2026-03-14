/**
 * Tests for Positions & Orders (TradingPage) v3.0.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import TradingPage from "./TradingPage";

// Mock trading API directly
vi.mock("@/lib/api", () => ({
  tradingApi: {
    listOrders: vi.fn().mockResolvedValue({ data: [] }),
    listPositions: vi.fn().mockResolvedValue({ data: [] }),
  },
  strategiesApi: { list: vi.fn().mockResolvedValue({ data: [] }) },
  orchestratorApi: { status: vi.fn().mockResolvedValue({}) },
}));

describe("Positions & Orders v3.0", () => {
  describe("page heading", () => {
    it("should render Positions & Orders heading", () => {
      render(<TradingPage />);
      expect(screen.getByText("Positions & Orders")).toBeInTheDocument();
    });

    it("should show initial subtitle text", () => {
      render(<TradingPage />);
      expect(screen.getByText(/orders today/i)).toBeInTheDocument();
    });
  });

  describe("positions table", () => {
    it("should render Active Positions section", () => {
      render(<TradingPage />);
      expect(screen.getByText("Active Positions")).toBeInTheDocument();
    });

    it("should show empty state when no positions", async () => {
      render(<TradingPage />);
      await waitFor(() => {
        expect(screen.getByText(/no open positions/i)).toBeInTheDocument();
      });
    });
  });

  describe("order blotter", () => {
    it("should have tab filters", () => {
      render(<TradingPage />);
      expect(screen.getByText(/all orders/i)).toBeInTheDocument();
    });
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have order entry form", () => {
      render(<TradingPage />);
      expect(screen.queryByText("Order Entry")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Symbol")).not.toBeInTheDocument();
      expect(screen.queryByText("Place Buy Order")).not.toBeInTheDocument();
      expect(screen.queryByText("Place Sell Order")).not.toBeInTheDocument();
    });

    it("should NOT have cancel or close buttons", () => {
      render(<TradingPage />);
      expect(screen.queryByLabelText("Cancel order")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Close position")).not.toBeInTheDocument();
    });

    it("should NOT have PIN challenge dialog", () => {
      render(<TradingPage />);
      expect(screen.queryByText("Enter Trading PIN")).not.toBeInTheDocument();
    });

    it("should show AI Chat guidance text", () => {
      render(<TradingPage />);
      expect(screen.getByText(/use ai chat/i)).toBeInTheDocument();
    });
  });

  describe("Net P&L display", () => {
    it("should show Net P&L label", () => {
      render(<TradingPage />);
      expect(screen.getByText("Net P&L")).toBeInTheDocument();
    });
  });
});
