/**
 * Tests for WalkForwardPage v3.0 (Glass Cockpit — read-only).
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import WalkForwardPage from "./WalkForwardPage";

describe("WalkForwardPage v3.0", () => {
  it("should render the page heading", () => {
    render(<WalkForwardPage />);
    expect(screen.getByText("Walk-Forward Analysis")).toBeInTheDocument();
  });

  it("should display AI Chat guidance text", () => {
    render(<WalkForwardPage />);
    expect(
      screen.getByText(/use ai chat to run walk-forward validation/i),
    ).toBeInTheDocument();
  });

  it("should display parameter guidance in subtext", () => {
    render(<WalkForwardPage />);
    expect(
      screen.getByText(/configure strategy, symbols, date range, and window parameters/i),
    ).toBeInTheDocument();
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have a Run Analysis button", () => {
      render(<WalkForwardPage />);
      expect(screen.queryByRole("button", { name: /run analysis/i })).not.toBeInTheDocument();
    });

    it("should NOT have any form inputs", () => {
      render(<WalkForwardPage />);
      expect(screen.queryByLabelText("Strategy")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Symbols (comma)")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Start Date")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("End Date")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Windows")).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Train %")).not.toBeInTheDocument();
    });

    it("should NOT have any buttons", () => {
      render(<WalkForwardPage />);
      expect(screen.queryAllByRole("button")).toHaveLength(0);
    });
  });
});
