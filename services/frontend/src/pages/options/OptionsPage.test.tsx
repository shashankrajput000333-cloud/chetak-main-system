/**
 * Tests for OptionsPage.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import OptionsPage from "./OptionsPage";

// Mock options API — no backend in tests
vi.mock("@/api/endpoints/options", () => ({
  optionsApi: {
    computeGreeks: vi.fn().mockResolvedValue({
      delta: 0.52,
      gamma: 0.018,
      theta: -14.5,
      vega: 22.3,
      rho: 4.8,
      price: 245.0,
    }),
    computePayoff: vi.fn().mockResolvedValue({
      points: [],
      max_profit: 0,
      max_loss: 0,
      breakeven_points: [],
    }),
    buildStrategy: vi.fn().mockResolvedValue({
      name: "Bull Call Spread",
      description: "",
      legs: [],
      net_premium: 0,
    }),
  },
}));

describe("OptionsPage", () => {
  describe("rendering", () => {
    it("renders the page heading", () => {
      render(<OptionsPage />);
      expect(screen.getByText("Options Trading")).toBeInTheDocument();
    });

    it("renders the Greeks Calculator card", () => {
      render(<OptionsPage />);
      expect(screen.getByText("Greeks Calculator")).toBeInTheDocument();
    });

    it("renders the Compute Greeks button", () => {
      render(<OptionsPage />);
      expect(screen.getByRole("button", { name: /compute greeks/i })).toBeInTheDocument();
    });
  });

  describe("Greeks Calculator form fields", () => {
    it("renders the Spot Price input", () => {
      render(<OptionsPage />);
      expect(screen.getByLabelText("Spot Price")).toBeInTheDocument();
    });

    it("renders the Strike Price input", () => {
      render(<OptionsPage />);
      expect(screen.getByLabelText("Strike Price")).toBeInTheDocument();
    });

    it("renders the Time to Expiry input", () => {
      render(<OptionsPage />);
      expect(screen.getByLabelText("Time to Expiry")).toBeInTheDocument();
    });

    it("renders the Volatility input", () => {
      render(<OptionsPage />);
      expect(screen.getByLabelText("Volatility")).toBeInTheDocument();
    });

    it("renders the Risk-Free Rate input", () => {
      render(<OptionsPage />);
      expect(screen.getByLabelText("Risk-Free Rate")).toBeInTheDocument();
    });

    it("renders the option type selector with CE as default", () => {
      render(<OptionsPage />);
      expect(screen.getByText("Call (CE)")).toBeInTheDocument();
    });
  });

  describe("payoff chart empty state", () => {
    it("renders empty payoff state when no payoff computed", () => {
      render(<OptionsPage />);
      expect(
        screen.getByText("Compute a payoff to see the chart")
      ).toBeInTheDocument();
    });
  });

  describe("greeks result display", () => {
    it("shows delta label after greeks are computed", async () => {
      const { getByRole } = render(<OptionsPage />);
      // Trigger the mutation
      const computeBtn = getByRole("button", { name: /compute greeks/i });
      computeBtn.click();
      await waitFor(() => {
        expect(screen.getByText("delta")).toBeInTheDocument();
      });
    });

    it("shows gamma label after greeks are computed", async () => {
      const { getByRole } = render(<OptionsPage />);
      const computeBtn = getByRole("button", { name: /compute greeks/i });
      computeBtn.click();
      await waitFor(() => {
        expect(screen.getByText("gamma")).toBeInTheDocument();
      });
    });

    it("shows theta label after greeks are computed", async () => {
      const { getByRole } = render(<OptionsPage />);
      const computeBtn = getByRole("button", { name: /compute greeks/i });
      computeBtn.click();
      await waitFor(() => {
        expect(screen.getByText("theta")).toBeInTheDocument();
      });
    });
  });
});
