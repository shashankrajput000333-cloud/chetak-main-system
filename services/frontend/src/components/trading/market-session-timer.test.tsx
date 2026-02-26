import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import { MarketSessionTimer } from "./market-session-timer";

describe("MarketSessionTimer", () => {
  it("should render a session phase label", () => {
    render(<MarketSessionTimer />);
    // Should show one of the phase labels
    const labels = ["PRE-OPEN", "MARKET OPEN", "CLOSING", "POST-MARKET", "CLOSED"];
    const found = labels.some((label) =>
      screen.queryByText(label) !== null,
    );
    expect(found).toBe(true);
  });

  it("should show next transition time", () => {
    render(<MarketSessionTimer />);
    expect(screen.getByText(/Next:/)).toBeInTheDocument();
  });
});
