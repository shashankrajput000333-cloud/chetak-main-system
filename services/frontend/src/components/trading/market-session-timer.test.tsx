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
    // Timer shows "→ HH:MM" for next phase boundary
    expect(screen.getByText(/→/)).toBeInTheDocument();
  });

  it("should show a countdown timer", () => {
    render(<MarketSessionTimer />);
    // Countdown format: HH:MM:SS or --:--:--
    expect(screen.getByText(/\d{2}:\d{2}:\d{2}|--:--:--/)).toBeInTheDocument();
  });
});
