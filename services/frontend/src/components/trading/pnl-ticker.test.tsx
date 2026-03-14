import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import { PnlTicker } from "./pnl-ticker";

describe("PnlTicker (E1)", () => {
  const items = [
    { symbol: "RELIANCE", pnl: 820 },
    { symbol: "TCS", pnl: -120 },
    { symbol: "INFY", pnl: 340 },
  ];

  it("should render the ticker container", () => {
    render(<PnlTicker items={items} />);
    expect(screen.getByTestId("pnl-ticker")).toBeInTheDocument();
  });

  it("should display symbol names", () => {
    render(<PnlTicker items={items} />);
    // Duplicated for seamless scroll — each symbol appears at least twice
    const reliance = screen.getAllByText("RELIANCE");
    expect(reliance.length).toBeGreaterThanOrEqual(2);
  });

  it("should format positive P&L with + prefix", () => {
    render(<PnlTicker items={[{ symbol: "TEST", pnl: 500 }]} />);
    const values = screen.getAllByText(/\+/);
    expect(values.length).toBeGreaterThanOrEqual(1);
  });

  it("should render nothing when items empty", () => {
    const { container } = render(<PnlTicker items={[]} />);
    expect(container.querySelector("[data-testid='pnl-ticker']")).toBeNull();
  });

  it("should have the ticker-track CSS class for animation", () => {
    const { container } = render(<PnlTicker items={items} />);
    expect(container.querySelector(".pnl-ticker-track")).toBeTruthy();
  });
});
