/**
 * Tests for OptionsPage v3.0 (Glass Cockpit — read-only).
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@/test/utils/render";
import OptionsPage from "./OptionsPage";

// Mock the options store — greeksResult starts null (no pre-computed data)
vi.mock("@/stores/optionsStore", () => ({
  useOptionsStore: vi.fn(() => ({
    greeksResult: null,
    payoffResult: null,
  })),
}));

describe("OptionsPage v3.0", () => {
  describe("rendering", () => {
    it("renders the page heading", () => {
      render(<OptionsPage />);
      expect(screen.getByText("Options Trading")).toBeInTheDocument();
    });

    it("renders the Options Greeks card", () => {
      render(<OptionsPage />);
      expect(screen.getByText("Options Greeks")).toBeInTheDocument();
    });

    it("renders the AI Chat guidance text", () => {
      render(<OptionsPage />);
      expect(
        screen.getByText(/use ai chat to calculate options greeks/i),
      ).toBeInTheDocument();
    });

    it("renders empty payoff state when no payoff computed", () => {
      render(<OptionsPage />);
      expect(
        screen.getByText("Compute a payoff to see the chart"),
      ).toBeInTheDocument();
    });
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have a Compute Greeks button", () => {
      render(<OptionsPage />);
      expect(screen.queryByRole("button", { name: /compute greeks/i })).not.toBeInTheDocument();
    });

    it("should NOT have form inputs for Spot Price, Strike Price, etc.", () => {
      render(<OptionsPage />);
      expect(screen.queryByLabelText("Spot Price")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Strike Price")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Time to Expiry")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Volatility")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Risk-Free Rate")).not.toBeInTheDocument();
    });

    it("should NOT have any buttons", () => {
      render(<OptionsPage />);
      expect(screen.queryAllByRole("button")).toHaveLength(0);
    });
  });
});
