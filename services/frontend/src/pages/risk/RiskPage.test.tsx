/**
 * Tests for RiskPage v3.0 (Glass Cockpit — read-only).
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import RiskPage from "./RiskPage";

// Mock risk API and client — no backend in tests
vi.mock("@/api/endpoints/risk", () => ({
  riskApi: {
    getVaR: vi.fn().mockResolvedValue({
      var_95: -12000, var_99: -18000, cvar_95: -22000, cvar_99: -30000,
      portfolio_value: 500000, method: "historical",
    }),
    runStressTest: vi.fn().mockResolvedValue({
      results: [
        { scenario_name: "Flash Crash -10%", impact: -50000, impact_pct: -10, stressed_value: 450000 },
        { scenario_name: "Rate Hike", impact: -15000, impact_pct: -3, stressed_value: 485000 },
      ],
      portfolio_value: 500000,
    }),
    getConcentration: vi.fn().mockResolvedValue({
      hhi: 2300, is_concentrated: true,
      entries: [
        { symbol: "RELIANCE", sector: "Energy", weight_pct: 35, value: 175000 },
        { symbol: "TCS", sector: "IT", weight_pct: 25, value: 125000 },
      ],
    }),
    getCorrelations: vi.fn().mockResolvedValue({
      pairs: [{ symbol_a: "TCS", symbol_b: "INFY", correlation: 0.85 }],
      high_correlation_count: 1,
    }),
  },
}));

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: { active: false } }),
  },
}));

describe("RiskPage v3.0", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<RiskPage />);
      expect(screen.getByText(/risk/i)).toBeInTheDocument();
    });
  });

  describe("kill switch status (read-only)", () => {
    it("should display kill switch status as INACTIVE by default", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("INACTIVE")).toBeInTheDocument();
      });
    });

    it("should show normal operation message when inactive", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText(/system is operating normally/i)).toBeInTheDocument();
      });
    });

    it("should display AI Chat guidance for kill switch", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText(/use ai chat to toggle kill switch/i)).toBeInTheDocument();
      });
    });
  });

  describe("VaR dashboard", () => {
    it("should display VaR 95% value after loading", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("VaR 95%")).toBeInTheDocument();
      });
    });

    it("should display VaR 99% value after loading", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("VaR 99%")).toBeInTheDocument();
      });
    });

    it("should display CVaR 95% value after loading", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("CVaR 95%")).toBeInTheDocument();
      });
    });

    it("should display Portfolio Value label", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("Portfolio Value")).toBeInTheDocument();
      });
    });
  });

  describe("stress test", () => {
    it("should display stress test scenario names", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("Flash Crash -10%")).toBeInTheDocument();
        expect(screen.getByText("Rate Hike")).toBeInTheDocument();
      });
    });
  });

  describe("concentration", () => {
    it("should display HHI value", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("2300")).toBeInTheDocument();
      });
    });

    it("should display top holdings", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("RELIANCE")).toBeInTheDocument();
        expect(screen.getByText("TCS")).toBeInTheDocument();
      });
    });
  });

  describe("correlations", () => {
    it("should display high correlation count", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("1")).toBeInTheDocument();
      });
    });

    it("should display correlation pairs", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("TCS / INFY")).toBeInTheDocument();
      });
    });
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have an Activate Kill Switch button", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("INACTIVE")).toBeInTheDocument();
      });
      expect(screen.queryByText("Activate Kill Switch")).not.toBeInTheDocument();
      expect(screen.queryByText("Deactivate Kill Switch")).not.toBeInTheDocument();
    });

    it("should NOT have any toggle or action buttons", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("INACTIVE")).toBeInTheDocument();
      });
      expect(screen.queryAllByRole("button")).toHaveLength(0);
    });
  });
});
