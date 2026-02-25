/**
 * Tests for RiskPage.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@/test/utils/render";
import RiskPage from "./RiskPage";

describe("RiskPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<RiskPage />);
      expect(screen.getByText("Risk Management")).toBeInTheDocument();
    });
  });

  describe("kill switch", () => {
    it("should display kill switch status as INACTIVE by default", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("INACTIVE")).toBeInTheDocument();
      });
    });

    it("should display the activate button when inactive", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("Activate Kill Switch")).toBeInTheDocument();
      });
    });

    it("should show normal operation message when inactive", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText(/system is operating normally/i)).toBeInTheDocument();
      });
    });

    it("should open PIN dialog when activate button is clicked", async () => {
      render(<RiskPage />);
      await waitFor(() => {
        expect(screen.getByText("Activate Kill Switch")).toBeInTheDocument();
      });
      fireEvent.click(screen.getByText("Activate Kill Switch"));
      await waitFor(() => {
        // PinChallenge dialog should appear
        const dialog = document.querySelector("[role='dialog']");
        expect(dialog).toBeTruthy();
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
});
