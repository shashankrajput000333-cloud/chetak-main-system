import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import { MarginGauge } from "./margin-gauge";

describe("MarginGauge", () => {
  it("should render utilization percentage", () => {
    render(<MarginGauge used={600_000} total={1_000_000} />);
    expect(screen.getByText("60%")).toBeInTheDocument();
  });

  it("should render total and used labels", () => {
    render(<MarginGauge used={200_000} total={2_000_000} />);
    expect(screen.getByText("Total:")).toBeInTheDocument();
    expect(screen.getByText("Used:")).toBeInTheDocument();
    expect(screen.getByText("Available:")).toBeInTheDocument();
  });

  it("should handle zero total gracefully", () => {
    render(<MarginGauge used={0} total={0} />);
    expect(screen.getByText("0%")).toBeInTheDocument();
  });
});
