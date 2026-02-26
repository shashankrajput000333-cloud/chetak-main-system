import { describe, it, expect, vi } from "vitest";
import { render } from "@/test/utils/render";
import { SparkChart } from "./spark-chart";

// Mock recharts to avoid canvas/SVG issues in jsdom
vi.mock("recharts", async () => {
  const actual = await vi.importActual("recharts");
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div data-testid="responsive-container">{children}</div>
    ),
  };
});

describe("SparkChart", () => {
  it("should render nothing for empty data", () => {
    const { container } = render(<SparkChart data={[]} />);
    expect(container.firstChild).toBeNull();
  });

  it("should render for valid data", () => {
    const { container } = render(
      <SparkChart data={[10, 20, 15, 25, 30]} />,
    );
    expect(container.firstChild).toBeTruthy();
  });

  it("should apply custom width and height", () => {
    const { container } = render(
      <SparkChart data={[10, 20]} width={100} height={40} />,
    );
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.style.width).toBe("100px");
    expect(wrapper.style.height).toBe("40px");
  });

  it("should render line type", () => {
    const { container } = render(
      <SparkChart data={[10, 20, 30]} type="line" />,
    );
    expect(container.firstChild).toBeTruthy();
  });

  it("should apply custom className", () => {
    const { container } = render(
      <SparkChart data={[10, 20]} className="test-class" />,
    );
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("test-class");
  });
});
