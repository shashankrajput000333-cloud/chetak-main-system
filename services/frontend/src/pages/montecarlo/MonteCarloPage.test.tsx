/**
 * Tests for MonteCarloPage v3.0 (Glass Cockpit — read-only).
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import MonteCarloPage from "./MonteCarloPage";

describe("MonteCarloPage v3.0", () => {
  it("should render the page heading", () => {
    render(<MonteCarloPage />);
    expect(screen.getByText("Monte Carlo Simulation")).toBeInTheDocument();
  });

  it("should display AI Chat guidance text", () => {
    render(<MonteCarloPage />);
    expect(
      screen.getByText(/use ai chat to run monte carlo simulations/i),
    ).toBeInTheDocument();
  });

  it("should display parameter guidance in subtext", () => {
    render(<MonteCarloPage />);
    expect(
      screen.getByText(/specify trade p&ls, number of simulations, initial capital/i),
    ).toBeInTheDocument();
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have a Run Monte Carlo button", () => {
      render(<MonteCarloPage />);
      expect(screen.queryByRole("button", { name: /run monte carlo/i })).not.toBeInTheDocument();
    });

    it("should NOT have any form inputs", () => {
      render(<MonteCarloPage />);
      expect(screen.queryByLabelText("Trade P&Ls (comma-separated)")).not.toBeInTheDocument();
      expect(screen.queryByText("Simulations")).not.toBeInTheDocument();
      expect(screen.queryByText("Initial Capital")).not.toBeInTheDocument();
      expect(screen.queryByText("Ruin Threshold")).not.toBeInTheDocument();
    });

    it("should NOT have any buttons", () => {
      render(<MonteCarloPage />);
      expect(screen.queryAllByRole("button")).toHaveLength(0);
    });
  });
});
