import { describe, it, expect, vi } from "vitest";
import { render } from "@/test/utils/render";
import { NumberTicker } from "./number-ticker";

// Mock motion/react — useTransform must return a renderable value, not an object
vi.mock("motion/react", () => {
  const motionValue = { set: vi.fn(), get: () => 0 };
  return {
    useMotionValue: vi.fn(() => motionValue),
    useSpring: vi.fn(() => motionValue),
    useTransform: vi.fn(() => "0"),
    motion: {
      span: (props: Record<string, unknown>) => {
        const { children, className } = props;
        return <span className={className as string}>{children ?? "0"}</span>;
      },
    },
  };
});

describe("NumberTicker", () => {
  it("should render without crashing", () => {
    const { container } = render(<NumberTicker value={100} />);
    expect(container.firstChild).toBeTruthy();
  });

  it("should apply custom className", () => {
    const { container } = render(
      <NumberTicker value={100} className="test-class" />,
    );
    const el = container.firstChild as HTMLElement;
    expect(el.className).toContain("test-class");
  });
});
