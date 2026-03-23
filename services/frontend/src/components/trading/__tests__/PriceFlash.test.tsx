import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { PriceFlash } from "../PriceFlash";

describe("PriceFlash", () => {
  it("renders the formatted value", () => {
    render(<PriceFlash value={1234.56} />);
    expect(screen.getByTestId("price-flash")).toHaveTextContent("1234.56");
  });

  it("uses custom format function", () => {
    const format = (v: number) => `$${v.toFixed(0)}`;
    render(<PriceFlash value={42} format={format} />);
    expect(screen.getByTestId("price-flash")).toHaveTextContent("$42");
  });

  it("flashes up when value increases", () => {
    const { rerender } = render(<PriceFlash value={100} />);
    rerender(<PriceFlash value={105} />);
    const el = screen.getByTestId("price-flash");
    expect(el.className).toContain("animate-price-flash-up");
    expect(el.className).toContain("text-[var(--color-profit)]");
  });

  it("flashes down when value decreases", () => {
    const { rerender } = render(<PriceFlash value={100} />);
    rerender(<PriceFlash value={95} />);
    const el = screen.getByTestId("price-flash");
    expect(el.className).toContain("animate-price-flash-down");
    expect(el.className).toContain("text-[var(--color-loss)]");
  });

  it("applies additional className", () => {
    render(<PriceFlash value={100} className="font-mono text-lg" />);
    const el = screen.getByTestId("price-flash");
    expect(el.className).toContain("font-mono");
    expect(el.className).toContain("text-lg");
  });

  it("uses previousValue prop for comparison", () => {
    render(<PriceFlash value={200} previousValue={150} />);
    const el = screen.getByTestId("price-flash");
    expect(el.className).toContain("animate-price-flash-up");
  });
});
