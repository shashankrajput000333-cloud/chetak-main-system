/**
 * Tests for ReportsPage — including the AuditTrailPanel.
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import ReportsPage from "./ReportsPage";

describe("ReportsPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<ReportsPage />);
      expect(screen.getByText("Reports")).toBeInTheDocument();
    });

    it("should render the Trade Export panel", () => {
      render(<ReportsPage />);
      expect(screen.getByText("Trade Export")).toBeInTheDocument();
    });
  });

  describe("AuditTrailPanel", () => {
    it("should render the SEBI Audit Trail heading", () => {
      render(<ReportsPage />);
      expect(screen.getByText("SEBI Audit Trail")).toBeInTheDocument();
    });

    it("should render audit event rows for all 10 demo entries", () => {
      render(<ReportsPage />);
      // Table should have 10 data rows — one per demo entry
      const rows = screen.getAllByRole("row");
      // rows includes the header row, so total = 11
      expect(rows.length).toBeGreaterThanOrEqual(11);
    });

    it("should render order_placed event type badges", () => {
      render(<ReportsPage />);
      const badges = screen.getAllByText("order_placed");
      expect(badges.length).toBeGreaterThanOrEqual(1);
    });

    it("should render order_filled event type badges", () => {
      render(<ReportsPage />);
      const badges = screen.getAllByText("order_filled");
      expect(badges.length).toBeGreaterThanOrEqual(1);
    });

    it("should render kill_switch_activated event type badge", () => {
      render(<ReportsPage />);
      expect(screen.getByText("kill_switch_activated")).toBeInTheDocument();
    });

    it("should render risk_breach event type badges", () => {
      render(<ReportsPage />);
      const badges = screen.getAllByText("risk_breach");
      expect(badges.length).toBeGreaterThanOrEqual(1);
    });

    it("should render strategy_started event type badges", () => {
      render(<ReportsPage />);
      const badges = screen.getAllByText("strategy_started");
      expect(badges.length).toBeGreaterThanOrEqual(1);
    });

    it("should render algo_id values in the table", () => {
      render(<ReportsPage />);
      const algoIds = screen.getAllByText("ALGO-2024-001");
      expect(algoIds.length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("SYSTEM")).toBeInTheDocument();
    });

    it("should render the Export Audit Log button in a disabled state", () => {
      render(<ReportsPage />);
      const exportButton = screen.getByRole("button", { name: /export audit log/i });
      expect(exportButton).toBeInTheDocument();
      expect(exportButton).toBeDisabled();
    });

    it("should render status badges", () => {
      render(<ReportsPage />);
      // success, warning, and error badges should all appear
      const successBadges = screen.getAllByText("success");
      expect(successBadges.length).toBeGreaterThanOrEqual(1);
      const warningBadges = screen.getAllByText("warning");
      expect(warningBadges.length).toBeGreaterThanOrEqual(1);
      const errorBadges = screen.getAllByText("error");
      expect(errorBadges.length).toBeGreaterThanOrEqual(1);
    });

    it("should render the table column headers", () => {
      render(<ReportsPage />);
      expect(screen.getByText("Timestamp")).toBeInTheDocument();
      expect(screen.getByText("Event Type")).toBeInTheDocument();
      expect(screen.getByText("Details")).toBeInTheDocument();
      expect(screen.getByText("algo_id")).toBeInTheDocument();
      expect(screen.getByText("Status")).toBeInTheDocument();
    });

    it("should display the compliance description text", () => {
      render(<ReportsPage />);
      expect(
        screen.getByText(/immutable event log of all order, risk, and system events/i),
      ).toBeInTheDocument();
    });
  });
});
