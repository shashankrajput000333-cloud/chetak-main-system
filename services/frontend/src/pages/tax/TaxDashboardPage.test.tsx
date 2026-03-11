/**
 * Tests for TaxDashboardPage.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import TaxDashboardPage from "./TaxDashboardPage";

describe("TaxDashboardPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<TaxDashboardPage />);
      expect(screen.getByText("Tax Dashboard")).toBeInTheDocument();
    });

    it("should render the FY selector", () => {
      render(<TaxDashboardPage />);
      expect(screen.getByText("FY 2025-26")).toBeInTheDocument();
    });
  });

  describe("summary cards", () => {
    it("should display realized P&L after loading", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Realized P&L")).toBeInTheDocument();
      });
    });

    it("should display estimated tax", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Est. Tax")).toBeInTheDocument();
      });
    });

    it("should display STT paid", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("STT Paid")).toBeInTheDocument();
      });
    });

    it("should display net after tax", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Net After Tax")).toBeInTheDocument();
      });
    });
  });

  describe("category breakdown", () => {
    it("should display tax category breakdown", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Tax Category Breakdown")).toBeInTheDocument();
      });
    });

    it("should display all four tax categories", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Intraday (Speculative)")).toBeInTheDocument();
        expect(screen.getByText("STCG — Equity")).toBeInTheDocument();
        expect(screen.getByText("LTCG — Equity")).toBeInTheDocument();
        expect(screen.getByText("F&O (Non-Speculative)")).toBeInTheDocument();
      });
    });

    it("should display tax rates for each category", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        // 30% appears twice (intraday + F&O)
        expect(screen.getAllByText("30% rate").length).toBe(2);
        expect(screen.getByText("15% rate")).toBeInTheDocument();
        expect(screen.getByText("10% rate")).toBeInTheDocument();
      });
    });
  });

  describe("LTCG exemption", () => {
    it("should display LTCG exemption usage section", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("LTCG Exemption Usage (Section 112A)")).toBeInTheDocument();
      });
    });
  });

  describe("advance tax schedule", () => {
    it("should display advance tax schedule", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Advance Tax Schedule")).toBeInTheDocument();
      });
    });

    it("should display quarterly entries", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Q1 (Jun 15)")).toBeInTheDocument();
        expect(screen.getByText("Q2 (Sep 15)")).toBeInTheDocument();
        expect(screen.getByText("Q3 (Dec 15)")).toBeInTheDocument();
        expect(screen.getByText("Q4 (Mar 15)")).toBeInTheDocument();
      });
    });

    it("should show paid/pending status badges", async () => {
      render(<TaxDashboardPage />);
      await waitFor(() => {
        const paidBadges = screen.getAllByText("Paid");
        const pendingBadges = screen.getAllByText("Pending");
        expect(paidBadges.length).toBe(2);
        expect(pendingBadges.length).toBe(2);
      });
    });
  });
});
