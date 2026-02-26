import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import { CalendarHeatmap } from "./calendar-heatmap";

describe("CalendarHeatmap", () => {
  it("should render without crashing", () => {
    const { container } = render(
      <CalendarHeatmap weightedDates={[]} numberOfMonths={1} />,
    );
    expect(container.firstChild).toBeTruthy();
  });

  it("should render month headers", () => {
    const now = new Date();
    const monthName = now.toLocaleString("en-US", { month: "short" });
    render(<CalendarHeatmap weightedDates={[]} numberOfMonths={1} />);
    expect(screen.getByText(new RegExp(monthName))).toBeInTheDocument();
  });

  it("should render weekday headers", () => {
    render(<CalendarHeatmap weightedDates={[]} numberOfMonths={1} />);
    // Should have all 7 weekday indicators
    const allHeaders = screen.getAllByText(/^[SMTWF]$/);
    expect(allHeaders.length).toBe(7);
  });

  it("should show positive P&L dates with profit color", () => {
    const today = new Date();
    const { container } = render(
      <CalendarHeatmap
        weightedDates={[{ date: today, weight: 50000 }]}
        numberOfMonths={1}
      />,
    );
    // Find cell with profit background class
    const profitCells = container.querySelectorAll("[class*='bg-profit']");
    expect(profitCells.length).toBeGreaterThanOrEqual(1);
  });
});
